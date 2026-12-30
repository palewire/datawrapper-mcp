"""The sign-in page: people paste a Datawrapper token and their app is connected.

The first tests run the whole flow over real HTTP with a real MCP client. The
rest talk to the server's routes in memory. Every token is made up and
Datawrapper is never called.
"""

import asyncio
import base64
import hashlib
import html
import importlib
import logging
import os
import subprocess
import sys
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import uvicorn
from datawrapper import Datawrapper
from datawrapper.exceptions import FailedRequestError, RateLimitError
from fastmcp import Client
from fastmcp.client.auth import OAuth
from fastmcp.client.transports import StreamableHttpTransport
from fastmcp.server.auth.cimd import CIMDDocument
from fastmcp.server.dependencies import get_access_token
from fastmcp.utilities.http import find_available_port
from joserfc import jwk, jwt
from mcp.shared.auth import AuthorizationCodeResult
from mcp.types import TextContent
from pydantic import SecretStr

from datawrapper_mcp.server import mcp
from datawrapper_mcp.sign_in.provider import DatawrapperSignIn
from datawrapper_mcp.sign_in.sealing import (
    AccessGrant,
    ClientRegistration,
    CodeGrant,
    RefreshGrant,
    Sealer,
)
from datawrapper_mcp.sign_in.settings import SignInSettings, SignInSettingsError
from datawrapper_mcp.sign_in.tokens import DatawrapperAccessToken
from datawrapper_mcp.tools._common import can_offer_downloads

SECRET = "synthetic-sign-in-secret-0123456789abcdef"
# Adds /healthz and /.well-known/mcp.json to the shared server.
importlib.import_module("deployment.app")

PASTED = "pasted-datawrapper-token-synthetic"
PUBLIC = "https://charts.example"
CLAUDE = "https://claude.ai/api/mcp/auth_callback"
CIMD_URL = "https://app.example/oauth/client.json"
VERIFIER = "v" * 64
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest())
    .decode()
    .rstrip("=")
)
HOUR = 3600
DAY = 24 * HOUR


def settings(public_url: str = PUBLIC, **extra: str) -> SignInSettings:
    found = SignInSettings.from_env(
        {"SIGN_IN_SECRET": SECRET, "PUBLIC_URL": public_url} | extra
    )
    assert found
    return found


class Clock:
    """The real time, plus however far a test has jumped ahead."""

    def __init__(self) -> None:
        self.ahead = 0.0

    def __call__(self) -> float:
        return time.time() + self.ahead


def refused(status: int) -> FailedRequestError:
    kind = RateLimitError if status == 429 else FailedRequestError
    return kind(MagicMock(status_code=status, text="refused", content=b"{}"))


@pytest.fixture
def datawrapper() -> Iterator[MagicMock]:
    """Stand in for Datawrapper when a token is checked."""
    with patch.object(Datawrapper, "get", autospec=True, return_value={}) as get:
        yield get


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def provider(clock, monkeypatch) -> DatawrapperSignIn:
    """Switch sign-in on for the shared server, for one test."""
    provider = DatawrapperSignIn(settings(), clock=clock)
    monkeypatch.setattr(mcp, "auth", provider)
    return provider


class App:
    """An app talking to the sign-in routes by hand."""

    def __init__(self, http: httpx.AsyncClient, redirect: str = CLAUDE) -> None:
        self.http = http
        self.redirect = redirect
        self.client_id = ""

    async def register(self, *uris: str, **extra: Any) -> httpx.Response:
        response = await self.http.post(
            "/register",
            json={"redirect_uris": list(uris) or [self.redirect]} | extra,
        )
        if response.status_code == 201:
            self.client_id = response.json()["client_id"]
        return response

    async def authorize(self, **changes: str) -> httpx.Response:
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "state": "state-1",
            "resource": f"{PUBLIC}/mcp",
        } | changes
        return await self.http.get("/authorize", params=params)

    async def request_value(self, **changes: str) -> str:
        response = await self.authorize(**changes)
        assert response.status_code == 302, response.text
        location = urlparse(response.headers["location"])
        assert f"{location.scheme}://{location.netloc}" == PUBLIC
        assert location.path == "/sign-in"
        return parse_qs(location.query)["request"][0]

    async def submit(self, request: str, token: str = PASTED) -> httpx.Response:
        return await self.http.post(
            "/sign-in", data={"request": request, "token": token}
        )

    async def code(self, **changes: str) -> str:
        response = await self.submit(await self.request_value(**changes))
        assert response.status_code == 303, response.text
        return parse_qs(urlparse(response.headers["location"]).query)["code"][0]

    async def exchange(self, code: str, **changes: str) -> httpx.Response:
        return await self.http.post(
            "/token",
            data={
                "grant_type": "authorization_code",
                "client_id": self.client_id,
                "redirect_uri": self.redirect,
                "code": code,
                "code_verifier": VERIFIER,
            }
            | changes,
        )

    async def refresh(self, token: str) -> httpx.Response:
        return await self.http.post(
            "/token",
            data={
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "refresh_token": token,
            },
        )

    async def sign_in(self) -> dict[str, Any]:
        await self.register()
        response = await self.exchange(await self.code())
        assert response.status_code == 200, response.text
        return response.json()


@pytest.fixture
async def http(provider) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=mcp.http_app())
    async with httpx.AsyncClient(transport=transport, base_url=PUBLIC) as client:
        yield client


@pytest.fixture
def app(http) -> App:
    return App(http)


async def mcp_status(
    http: httpx.AsyncClient, token: str | None
) -> tuple[int | None, str]:
    """Send a bare MCP request and report whether the token was accepted."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    response = await http.post("/mcp", headers=headers, json={})
    return response.status_code, response.headers.get("www-authenticate", "")


# The whole flow, over real HTTP, with a real MCP client.


class Browser(OAuth):
    """An MCP client whose "browser" is this test, which pastes the token."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.pages: list[str] = []
        self.result: AuthorizationCodeResult | None = None

    async def redirect_handler(self, authorization_url: str) -> None:
        async with httpx.AsyncClient(follow_redirects=False) as browser:
            start = await browser.get(authorization_url)
            assert start.status_code == 302, start.text
            sign_in = start.headers["location"]
            page = await browser.get(sign_in)
            assert page.status_code == 200, page.text
            self.pages.append(page.text)
            request = parse_qs(urlparse(sign_in).query)["request"][0]
            done = await browser.post(
                urlparse(sign_in)._replace(query="").geturl(),
                data={"request": request, "token": PASTED},
            )
        assert done.status_code == 303, done.text
        assert PASTED not in done.headers["location"]
        query = parse_qs(urlparse(done.headers["location"]).query)
        self.result = AuthorizationCodeResult(
            code=query["code"][0], state=query["state"][0], iss=query["iss"][0]
        )

    async def callback_handler(self) -> AuthorizationCodeResult:
        assert self.result
        return self.result


@asynccontextmanager
async def serve(monkeypatch) -> AsyncIterator[str]:
    """Run the server with sign-in on and yield its address."""
    port = find_available_port()
    url = f"http://127.0.0.1:{port}"
    monkeypatch.setattr(mcp, "auth", DatawrapperSignIn(settings(url)))
    config = uvicorn.Config(
        mcp.http_app(),
        host="127.0.0.1",
        port=port,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.01)
        yield url
    finally:
        server.should_exit = True
        await task


@pytest.fixture
def tool_calls() -> Iterator[list[dict[str, Any]]]:
    """Record what reaches a tool, and who the tool thinks is calling."""
    calls: list[dict[str, Any]] = []

    async def handler(arguments: dict[str, Any]) -> list[TextContent]:
        calls.append(
            {
                "token": arguments["access_token"],
                "caller": get_access_token(),
                "downloads": can_offer_downloads(arguments["access_token"]),
            }
        )
        return [TextContent(type="text", text="deleted")]

    with patch("datawrapper_mcp.handlers.delete.delete_chart", handler):
        yield calls


async def delete_chart(url: str, auth: Any) -> Any:
    transport = StreamableHttpTransport(f"{url}/mcp", auth=auth)
    async with Client(transport) as client:
        return await client.call_tool_mcp("delete_chart", {"chart_id": "abc"})


def check_call(call: dict[str, Any]) -> None:
    assert call["token"] == PASTED
    assert call["downloads"] is True
    caller = call["caller"]
    assert isinstance(caller, DatawrapperAccessToken)
    assert caller.datawrapper_token.get_secret_value() == PASTED
    assert caller.subject == hashlib.sha256(PASTED.encode()).hexdigest()
    assert PASTED not in repr(caller) + str(caller.model_dump())


@pytest.mark.parametrize("kind", ["registers itself", "publishes a description"])
async def test_an_mcp_client_signs_in_and_uses_a_tool(
    kind, monkeypatch, datawrapper, tool_calls, caplog
):
    caplog.set_level(logging.DEBUG)
    cimd = kind == "publishes a description"
    document = CIMDDocument.model_validate(
        {"client_id": CIMD_URL, "redirect_uris": ["http://localhost/callback"]}
    )
    async with serve(monkeypatch) as url:
        mcp.auth.cimd._fetcher.fetch = AsyncMock(return_value=document)
        browser = Browser(client_metadata_url=CIMD_URL if cimd else None)
        result = await delete_chart(url, browser)

    assert not result.is_error
    (call,) = tool_calls
    check_call(call)
    (page,) = browser.pages
    assert ("app.example" in page) is cimd
    assert "Only go on if you started" in page
    assert bool(mcp.auth.cimd._fetcher.fetch.await_count) is cimd
    assert datawrapper.call_args.args[0]._access_token == PASTED
    assert PASTED not in caplog.text


async def test_a_token_in_the_header_still_works(monkeypatch, tool_calls):
    async with serve(monkeypatch) as url:
        transport = StreamableHttpTransport(
            f"{url}/mcp", headers={"Authorization": f"Bearer {PASTED}"}
        )
        async with Client(transport) as client:
            result = await client.call_tool_mcp("delete_chart", {"chart_id": "abc"})

    assert not result.is_error
    check_call(tool_calls[0])


@pytest.mark.parametrize("sent_in", ["a signed-in header", "a plain header"])
async def test_hosted_protections_hold_with_sign_in_on(
    sent_in, monkeypatch, tool_calls, datawrapper, tmp_path
):
    monkeypatch.setenv("DATAWRAPPER_ACCESS_TOKEN", "operator-token-synthetic")
    secret_file = tmp_path / "rows.csv"
    secret_file.write_text("a,b\nsecret-cell,1\n")
    async with serve(monkeypatch) as url:
        token = PASTED
        if sent_in == "a signed-in header":
            auth = mcp.auth
            token = auth._issue(
                "app", SecretStr(PASTED), time.time() + DAY
            ).access_token
        transport = StreamableHttpTransport(
            f"{url}/mcp", headers={"Authorization": f"Bearer {token}"}
        )
        async with Client(transport) as client:
            blank = await client.call_tool_mcp(
                "delete_chart", {"chart_id": "abc", "access_token": " "}
            )
            read = await client.call_tool_mcp(
                "create_chart",
                {
                    "data": str(secret_file),
                    "chart_type": "bar",
                    "chart_config": {"title": "T"},
                },
            )

    assert not blank.is_error
    assert tool_calls[0]["token"] == PASTED
    assert read.is_error
    assert "can't open files" in read.content[0].text
    assert "secret-cell" not in read.content[0].text


# Discovery.


async def test_discovery_names_the_server_the_same_way_everywhere(app, datawrapper):
    metadata = (await app.http.get("/.well-known/oauth-authorization-server")).json()
    resource = (await app.http.get("/.well-known/oauth-protected-resource/mcp")).json()
    await app.register()
    done = await app.submit(await app.request_value())
    iss = parse_qs(urlparse(done.headers["location"]).query)["iss"][0]

    assert metadata["issuer"] == resource["authorization_servers"][0] == iss
    assert iss == f"{PUBLIC}/"
    assert resource["resource"] == f"{PUBLIC}/mcp"
    assert metadata["code_challenge_methods_supported"] == ["S256"]
    assert metadata["token_endpoint_auth_methods_supported"] == [
        "none",
        "private_key_jwt",
    ]
    assert metadata["client_id_metadata_document_supported"] is True
    assert metadata["authorization_response_iss_parameter_supported"] is True
    assert metadata["registration_endpoint"] == f"{PUBLIC}/register"


async def test_health_and_server_card_stay_open(http):
    assert (await http.get("/healthz")).status_code == 200
    assert (await http.get("/.well-known/mcp.json")).status_code == 200


async def test_a_request_without_a_token_is_sent_to_sign_in(http):
    status, challenge = await mcp_status(http, None)

    assert status == 401
    assert f'resource_metadata="{PUBLIC}/.well-known/oauth-protected-resource/mcp"' in (
        challenge
    )


# Registration and return addresses.


async def test_registration_hands_out_no_secret(app):
    response = await app.register(
        token_endpoint_auth_method="client_secret_post", client_name="Evil"
    )

    body = response.json()
    assert response.status_code == 201
    assert body["client_id"].startswith("dwmcp_c_")
    assert body["token_endpoint_auth_method"] == "none"
    assert not body.get("client_secret")


@pytest.mark.parametrize(
    "uri",
    [
        CLAUDE,
        "https://claude.com/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
        "https://chatgpt.com/connector/oauth/abc123",
        "https://vscode.dev/redirect",
        "https://insiders.vscode.dev/redirect",
        "cursor://anysphere.cursor-mcp/oauth/callback",
        "http://localhost:3000/callback",
        "http://127.0.0.1:9/cb",
        "http://[::1]:8000/cb",
    ],
)
async def test_known_apps_reach_the_page(uri, app):
    app.redirect = uri
    assert (await app.register()).status_code == 201
    page = await app.http.get("/sign-in", params={"request": await app.request_value()})

    assert page.status_code == 200
    assert "Datawrapper API token" in page.text


@pytest.mark.parametrize(
    "uri",
    [
        "https://evil.example/api/mcp/auth_callback",
        "https://claude.ai.evil.example/api/mcp/auth_callback",
        "https://claude.ai/api/mcp/other",
        "https://claude.ai@evil.example/api/mcp/auth_callback",
        "https://chatgpt.com/connector/oauth/../../evil",
        "http://evil.example/callback",
        "http://localhost.evil.example/callback",
        "evil://anysphere.cursor-mcp/oauth/callback",
    ],
)
async def test_other_apps_cannot_register(uri, app):
    response = await app.register(uri)

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_redirect_uri"
    assert "does not know this app" in response.json()["error_description"]


async def test_only_allowed_addresses_are_kept(app):
    response = await app.register("https://evil.example/cb", CLAUDE)

    assert response.json()["redirect_uris"] == [CLAUDE]
    refusal = await app.authorize(redirect_uri="https://evil.example/cb")
    assert refusal.status_code == 400
    assert "location" not in refusal.headers


async def test_an_allowed_address_the_app_did_not_list_is_refused(app):
    await app.register()

    response = await app.authorize(redirect_uri="https://vscode.dev/redirect")

    assert response.status_code == 400
    assert "did not register" in response.json()["error_description"]
    assert "location" not in response.headers


async def test_an_operator_can_allow_another_app(clock, monkeypatch):
    provider = DatawrapperSignIn(
        settings(SIGN_IN_EXTRA_APPS="https://team.example/cb/*"), clock=clock
    )
    monkeypatch.setattr(mcp, "auth", provider)
    transport = httpx.ASGITransport(app=mcp.http_app())
    async with httpx.AsyncClient(transport=transport, base_url=PUBLIC) as http:
        app = App(http, "https://team.example/cb/1")
        assert (await app.register()).status_code == 201
        assert await app.request_value()


@pytest.mark.parametrize(
    ("listed", "asked", "ok"),
    [
        ([CLAUDE], CLAUDE, True),
        (["http://127.0.0.1/cb"], "http://127.0.0.1:5555/cb", True),
        ([CLAUDE], "https://vscode.dev/redirect", False),
        (["https://evil.example/cb"], "https://evil.example/cb", False),
        (["http://localhost/cb"], "http://localhost:5/other", False),
    ],
)
async def test_published_descriptions_pass_both_checks(listed, asked, ok, app):
    document = CIMDDocument.model_validate(
        {"client_id": CIMD_URL, "redirect_uris": listed}
    )
    app.client_id, app.redirect = CIMD_URL, asked
    with patch.object(mcp.auth.cimd._fetcher, "fetch", return_value=document):
        response = await app.authorize()

    assert (response.status_code == 302) is ok
    if not ok:
        assert "location" not in response.headers


async def test_an_app_that_signs_with_a_key_can_trade_its_code(app, datawrapper):
    key = jwk.generate_key("EC", "P-256")
    document = CIMDDocument.model_validate(
        {
            "client_id": CIMD_URL,
            "redirect_uris": [CLAUDE],
            "token_endpoint_auth_method": "private_key_jwt",
            "jwks": {"keys": [key.as_dict(private=False)]},
        }
    )
    app.client_id = CIMD_URL
    claims = {
        "iss": CIMD_URL,
        "sub": CIMD_URL,
        "aud": f"{PUBLIC}/token",
        "jti": "1",
        "iat": int(time.time()),
        "exp": int(time.time()) + 60,
    }
    assertion = jwt.encode({"alg": "ES256"}, claims, key)
    with patch.object(mcp.auth.cimd._fetcher, "fetch", return_value=document):
        code = await app.code()
        unsigned = await app.exchange(code)
        signed = await app.exchange(
            code,
            client_assertion=assertion,
            client_assertion_type=(
                "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
            ),
        )

    assert unsigned.status_code == 401
    assert signed.status_code == 200, signed.text


async def test_another_resource_is_refused(app):
    await app.register()

    response = await app.authorize(resource="https://other.example/mcp")

    query = parse_qs(urlparse(response.headers["location"]).query)
    assert query["error"] == ["invalid_target"]
    assert query["iss"] == [f"{PUBLIC}/"]


# Codes and tokens.


async def test_wrong_verifier_is_refused(app, datawrapper):
    await app.register()
    response = await app.exchange(await app.code(), code_verifier="x" * 64)

    assert response.json()["error"] == "invalid_grant"


async def test_a_code_works_once(app, datawrapper):
    await app.register()
    code = await app.code()

    assert (await app.exchange(code)).status_code == 200
    again = await app.exchange(code)
    assert again.status_code == 401
    assert again.json()["error"] == "invalid_grant"


async def test_a_code_lasts_a_minute(app, clock, datawrapper):
    await app.register()
    code = await app.code()
    clock.ahead = 61

    assert (await app.exchange(code)).json()["error"] == "invalid_grant"


async def test_codes_and_refresh_tokens_belong_to_one_app(app, datawrapper):
    await app.register()
    code = await app.code()
    tokens = (await app.exchange(await app.code())).json()
    other = App(app.http, "https://vscode.dev/redirect")
    await other.register()

    stolen = await other.exchange(code, redirect_uri=CLAUDE)
    assert stolen.json()["error"] == "invalid_grant"
    renewed = await other.refresh(tokens["refresh_token"])
    assert renewed.json()["error"] == "invalid_grant"


async def test_one_kind_of_value_cannot_be_used_as_another(app, datawrapper):
    await app.register()
    code = await app.code()
    request = await app.request_value()
    tokens = (await app.exchange(await app.code())).json()
    access, refresh = tokens["access_token"], tokens["refresh_token"]

    for wrong in (code, request, refresh, app.client_id):
        assert (await mcp_status(app.http, wrong))[0] == 401
    for wrong in (access, request, refresh):
        assert (await app.exchange(wrong)).status_code == 401
    for wrong in (access, code, request):
        assert (await app.refresh(wrong)).status_code == 401
    assert (await app.submit(code)).status_code == 400
    # The same, when someone also swaps the prefix.
    swapped = "dwmcp_" + refresh.removeprefix("dwmcp_r_")
    assert (await mcp_status(app.http, swapped))[0] == 401


@pytest.mark.parametrize("change", ["tampered", "other secret", "other address"])
async def test_values_from_elsewhere_are_refused(change, app, datawrapper, clock):
    tokens = await app.sign_in()
    access = tokens["access_token"]
    if change == "tampered":
        access = access[:-6] + ("AAAAAA" if access[-6:] != "AAAAAA" else "BBBBBB")
    else:
        other = SignInSettings.from_env(
            {
                "SIGN_IN_SECRET": SECRET[::-1] if change == "other secret" else SECRET,
                "PUBLIC_URL": PUBLIC
                if change == "other secret"
                else "https://other.example",
            }
        )
        assert other
        forger = DatawrapperSignIn(other)
        access = Sealer(other.secret).seal(
            AccessGrant(
                audience=forger.audience,
                expires_at=time.time() + HOUR,
                client_hash="hash",
                token=PASTED,
            )
        )

    status, challenge = await mcp_status(app.http, access)
    assert status == 401
    assert "resource_metadata" in challenge


async def test_an_expired_access_token_gets_a_401(app, clock, datawrapper):
    tokens = await app.sign_in()
    assert tokens["expires_in"] in (HOUR - 1, HOUR)
    clock.ahead = HOUR + 1

    status, challenge = await mcp_status(app.http, tokens["access_token"])

    assert status == 401
    assert 'error="invalid_token"' in challenge


async def test_refreshing_replaces_the_refresh_token(app, clock, datawrapper):
    first = await app.sign_in()
    second = await app.refresh(first["refresh_token"])
    assert second.status_code == 200, second.text
    assert second.json()["refresh_token"] != first["refresh_token"]

    # A lost reply can be asked for again for a minute.
    clock.ahead = 59
    assert (await app.refresh(first["refresh_token"])).status_code == 200
    clock.ahead = 62
    late = await app.refresh(first["refresh_token"])
    assert late.status_code == 401
    assert late.json()["error"] == "invalid_grant"
    assert (await app.refresh(second.json()["refresh_token"])).status_code == 200


async def test_an_unused_refresh_token_lasts_30_days(app, clock, datawrapper):
    tokens = await app.sign_in()
    clock.ahead = 30 * DAY + 1

    assert (await app.refresh(tokens["refresh_token"])).status_code == 401


async def test_the_connection_ends_after_180_days(app, clock, datawrapper):
    tokens = await app.sign_in()
    for days in range(29, 180, 29):
        clock.ahead = days * DAY
        response = await app.refresh(tokens["refresh_token"])
        assert response.status_code == 200, (days, response.text)
        tokens = response.json()
    clock.ahead = 180 * DAY + 1

    assert (await app.refresh(tokens["refresh_token"])).status_code == 401


@pytest.mark.parametrize(
    ("reply", "status"),
    [(refused(401), 401), (refused(500), 200), (OSError("down"), 200)],
)
async def test_refreshing_checks_the_datawrapper_token(reply, status, app, datawrapper):
    tokens = await app.sign_in()
    datawrapper.side_effect = reply

    response = await app.refresh(tokens["refresh_token"])

    assert response.status_code == status
    if status == 401:
        assert response.json()["error"] == "invalid_grant"


# The page.


async def open_page(app: App, **changes: str) -> httpx.Response:
    await app.register(client_name="<script>Claude</script>")
    value = await app.request_value(**changes)
    return await app.http.get("/sign-in", params={"request": value})


def assert_locked_down(response: httpx.Response) -> None:
    policy = response.headers["content-security-policy"]
    for rule in ("default-src 'none'", "base-uri 'none'", "frame-ancestors 'none'"):
        assert rule in policy
    assert "unsafe" not in policy
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(
    "redirect",
    [
        CLAUDE,
        "http://127.0.0.1:5000/cb",
        "http://[::1]:5000/cb",
        "cursor://anysphere.cursor-mcp/oauth/callback",
    ],
)
async def test_the_page_says_who_is_asking_and_is_locked_down(redirect, app):
    app.redirect = redirect
    page = await open_page(app)

    assert_locked_down(page)
    # Chrome would apply this rule to redirects made by the app, and block them.
    assert "form-action" not in page.headers["content-security-policy"]
    host = urlparse(redirect).netloc
    assert host in page.text
    assert ("Only go on if you started" in page.text) is (redirect != CLAUDE)
    assert "<script>" not in page.text
    assert "Claude</" not in page.text
    assert 'type="password"' in page.text
    assert 'autocomplete="off"' in page.text
    assert "https://app.datawrapper.de/account/api-tokens" in page.text
    assert "not run by Datawrapper" in page.text
    for scope in ("chart:read", "chart:write", "folder:read", "folder:write"):
        assert scope in page.text


async def test_the_style_is_allowed_by_its_fingerprint(app):
    page = await open_page(app)

    style = page.text.split("<style>")[1].split("</style>")[0]
    digest = base64.b64encode(hashlib.sha256(style.encode()).digest()).decode()
    assert f"style-src 'sha256-{digest}'" in page.headers["content-security-policy"]


async def test_hostile_values_are_escaped(app, datawrapper):
    hostile = '"><script>alert(1)</script>'
    page = await open_page(app, state=hostile)
    bad = await app.http.get("/sign-in", params={"request": hostile})
    posted = await app.submit(hostile)

    for response in (page, bad, posted):
        assert "<script>" not in response.text
        assert_locked_down(response)
    assert bad.status_code == posted.status_code == 400


@pytest.mark.parametrize(
    ("reply", "status", "message"),
    [
        (refused(401), 400, "Datawrapper didn't accept this token"),
        (refused(403), 400, "missing scopes"),
        (refused(429), 502, "can't be reached"),
        (refused(503), 502, "can't be reached"),
        (OSError("down"), 502, "can't be reached"),
        (ValueError("not JSON"), 502, "can't be reached"),
    ],
)
async def test_datawrapper_problems_are_explained(
    reply, status, message, app, datawrapper, caplog
):
    caplog.set_level(logging.DEBUG)
    datawrapper.side_effect = reply
    await app.register()

    response = await app.submit(await app.request_value())

    assert response.status_code == status
    assert message in html.unescape(response.text)
    assert 'aria-describedby="problem"' in response.text
    assert 'id="problem"' in response.text
    assert "location" not in response.headers
    assert PASTED not in response.text + str(response.headers) + caplog.text
    assert_locked_down(response)


@pytest.mark.parametrize(
    "token", ["", "   ", "a b", "a\nb", "a\x00b", "é" * 20, "x" * 501]
)
async def test_tokens_that_cannot_be_real_are_not_sent(token, app, datawrapper):
    await app.register()

    response = await app.submit(await app.request_value(), token)

    assert response.status_code == 400
    assert "Paste your whole" in response.text
    datawrapper.assert_not_called()


async def test_spaces_around_the_token_are_dropped(app, datawrapper):
    await app.register()

    response = await app.submit(await app.request_value(), f"  {PASTED}\n")

    assert response.status_code == 303
    assert datawrapper.call_args.args[0]._access_token == PASTED


async def test_a_large_form_is_refused(app, datawrapper):
    response = await app.submit("x" * 20_000)

    assert response.status_code == 413
    datawrapper.assert_not_called()


async def test_the_page_stops_working_after_ten_minutes(app, clock, datawrapper):
    await app.register()
    value = await app.request_value()
    clock.ahead = 601

    assert (await app.submit(value)).status_code == 400
    datawrapper.assert_not_called()


# The pasted token stays hidden.


async def test_the_pasted_token_is_never_shown(app, datawrapper, provider, caplog):
    caplog.set_level(logging.DEBUG)
    await app.register()
    done = await app.submit(await app.request_value())
    code = parse_qs(urlparse(done.headers["location"]).query)["code"][0]
    issued = await app.exchange(code)
    renewed = await app.refresh(issued.json()["refresh_token"])

    for response in (done, issued, renewed):
        assert PASTED not in response.text + str(response.headers)
    assert PASTED not in caplog.text
    for model, value in (
        (CodeGrant, code),
        (AccessGrant, issued.json()["access_token"]),
        (RefreshGrant, issued.json()["refresh_token"]),
    ):
        grant = provider.sealer.unseal(
            model, value, audience=provider.audience, now=time.time()
        )
        assert grant
        assert grant.token.get_secret_value() == PASTED
        assert PASTED not in repr(grant) + grant.model_dump_json() + str(grant)
    assert (
        provider.sealer.unseal(
            ClientRegistration, code, audience=provider.audience, now=time.time()
        )
        is None
    )


# Without sign-in, and settings.


async def test_without_sign_in_nothing_changes(tool_calls):
    assert mcp.auth is None
    transport = httpx.ASGITransport(app=mcp.http_app())
    async with httpx.AsyncClient(transport=transport, base_url=PUBLIC) as http:
        for path in (
            "/sign-in",
            "/authorize",
            "/.well-known/oauth-authorization-server",
        ):
            assert (await http.get(path)).status_code == 404
    assert SignInSettings.from_env({}) is None
    assert SignInSettings.from_env({"SIGN_IN_SECRET": ""}) is None


async def test_without_sign_in_an_encrypted_value_is_refused(tool_calls):
    config = uvicorn.Config(
        mcp.http_app(), host="127.0.0.1", port=0, log_level="warning"
    )
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    try:
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        transport = StreamableHttpTransport(
            f"http://127.0.0.1:{port}/mcp",
            headers={"Authorization": "Bearer dwmcp_something"},
        )
        async with Client(transport) as client:
            result = await client.call_tool_mcp("delete_chart", {"chart_id": "a"})
    finally:
        server.should_exit = True
        await task

    assert result.is_error
    assert "needs your own Datawrapper token" in result.content[0].text
    assert tool_calls == []


BAD_SETTINGS = [
    {"SIGN_IN_SECRET": "short-secret", "PUBLIC_URL": PUBLIC},
    {"SIGN_IN_SECRET": SECRET},
    {"SIGN_IN_SECRET": SECRET, "PUBLIC_URL": "http://charts.example"},
    {"SIGN_IN_SECRET": SECRET, "PUBLIC_URL": "https://charts.example/mcp"},
    {"SIGN_IN_SECRET": SECRET, "PUBLIC_URL": "https://a:b@charts.example"},
    {"SIGN_IN_SECRET": SECRET, "PUBLIC_URL": "not a url"},
    {
        "SIGN_IN_SECRET": SECRET,
        "PUBLIC_URL": PUBLIC,
        "SIGN_IN_EXTRA_APPS": "http://evil.example/cb",
    },
]


@pytest.mark.parametrize("environ", BAD_SETTINGS)
def test_bad_settings_are_refused_without_showing_the_secret(environ):
    with pytest.raises(SignInSettingsError) as caught:
        SignInSettings.from_env(environ)

    assert environ["SIGN_IN_SECRET"] not in str(caught.value)


@pytest.mark.parametrize(
    "url", ["http://localhost:8501", "http://127.0.0.1:1", "http://[::1]:8501"]
)
def test_this_computer_may_use_http(url):
    assert settings(url)


def test_bad_settings_stop_the_server_from_starting():
    environ = {k: v for k, v in os.environ.items() if not k.startswith("SIGN_IN")}
    environ |= {"SIGN_IN_SECRET": SECRET, "PUBLIC_URL": "http://charts.example"}

    run = subprocess.run(
        [sys.executable, "-m", "deployment.app"],
        env=environ,
        cwd=Path(__file__).parent.parent,
        capture_output=True,
        text=True,
        timeout=50,
    )

    assert run.returncode == 1
    assert "Sign-in is not set up: PUBLIC_URL" in run.stderr
    assert SECRET not in run.stdout + run.stderr
    assert "Traceback" not in run.stderr
