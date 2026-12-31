"""Asking for a token when the server runs on someone's own computer.

Real MCP clients call a tiny server, and the test plays the person: it opens the
link and posts a token. Only Datawrapper's answer and the keychain are faked.
"""

import asyncio
import os
import re
import threading

import httpx
import pytest
from fastmcp import Client, FastMCP
from fastmcp.client.elicitation import ElicitResult
from fastmcp.exceptions import ToolError
from keyring.errors import KeyringError

from datawrapper_mcp import local_token
from datawrapper_mcp.local_token import ENVIRONMENT_NAME, LocalTokenMiddleware
from datawrapper_mcp.sign_in.check import TokenCheck, TokenStatus

LINK = re.compile(r"http://127\.0\.0\.1:\d+/[\w-]{43}")
KEY = (local_token.KEYCHAIN_SERVICE, local_token.KEYCHAIN_ACCOUNT)


@pytest.fixture(autouse=True)
def no_token(monkeypatch):
    monkeypatch.setenv(ENVIRONMENT_NAME, "")
    monkeypatch.setattr(local_token, "WAIT_SECONDS", 0.3)


@pytest.fixture
def datawrapper(monkeypatch):
    """Tokens Datawrapper accepts. Anything else is rejected."""
    good = {"good-token"}

    def ask(self, token):
        works = token.get_secret_value() in good
        return TokenStatus.WORKS if works else TokenStatus.REJECTED

    monkeypatch.setattr(TokenCheck, "_ask", ask)
    return good


@pytest.fixture
def server(datawrapper):
    mcp = FastMCP(
        "test",
        middleware=[LocalTokenMiddleware(tools=frozenset({"uses_datawrapper"}))],
    )

    @mcp.tool
    def uses_datawrapper(access_token: str | None = None) -> str:
        token = access_token or os.environ[ENVIRONMENT_NAME]
        if token not in datawrapper:
            raise ToolError("401")
        return f"used {token}"

    @mcp.tool
    def needs_nothing() -> str:
        return "fine"

    return mcp


async def paste(url, pasted="good-token"):
    async with httpx.AsyncClient() as browser:
        return await browser.post(url, data={"token": pasted})


async def link_from(client):
    with pytest.raises(ToolError) as error:
        await client.call_tool("uses_datawrapper")
    return LINK.search(str(error.value)).group()


async def test_an_app_without_link_prompts_gets_the_link_as_text(
    server, memory_keychain
):
    async with Client(server) as client:
        url = await link_from(client)
        assert await link_from(client) == url
        page = await paste(url)
        assert "You're connected" in page.text
        assert "saved in this computer" in page.text
        result = await client.call_tool("uses_datawrapper")
    assert result.data == "used good-token"
    assert memory_keychain.saved == {KEY: "good-token"}


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_an_app_with_link_prompts_carries_on_by_itself(server, mode):
    shown = []

    async def person(message, response_type, params, context):
        shown.append(params.url)
        assert (await paste(params.url)).status_code == 200
        return ElicitResult(action="accept")

    async with Client(server, elicitation_handler=person, mode=mode) as client:
        result = await client.call_tool("uses_datawrapper")
        await client.call_tool("uses_datawrapper")
    assert result.data == "used good-token"
    assert len(shown) == 1
    assert LINK.fullmatch(shown[0])


@pytest.mark.parametrize("mode", ["auto", "legacy"])
@pytest.mark.parametrize(
    ("action", "message"),
    [("decline", "chose not to connect"), ("accept", "isn't connected yet")],
)
async def test_nothing_runs_until_there_is_a_token(server, mode, action, message):
    async def person(*args):
        return ElicitResult(action=action)

    async with Client(server, elicitation_handler=person, mode=mode) as client:
        with pytest.raises(ToolError, match=message):
            await client.call_tool("uses_datawrapper")


async def test_a_saved_token_is_used_without_asking(server, memory_keychain):
    memory_keychain.saved[KEY] = "good-token"
    async with Client(server) as client:
        result = await client.call_tool("uses_datawrapper")
    assert result.data == "used good-token"


async def test_a_saved_token_that_stopped_working_is_replaced(server, memory_keychain):
    memory_keychain.saved[KEY] = "deleted-token"
    async with Client(server) as client:
        with pytest.raises(ToolError, match="no longer works"):
            await client.call_tool("uses_datawrapper")
        assert memory_keychain.saved == {}
        await link_from(client)


async def test_a_token_the_person_set_themselves_is_never_replaced(
    server, memory_keychain, monkeypatch
):
    monkeypatch.setenv(ENVIRONMENT_NAME, "typo")
    memory_keychain.saved[KEY] = "good-token"
    async with Client(server) as client:
        with pytest.raises(ToolError, match="401"):
            await client.call_tool("uses_datawrapper")
    assert os.environ[ENVIRONMENT_NAME] == "typo"
    assert memory_keychain.saved == {KEY: "good-token"}


async def test_calls_that_need_no_saved_token_never_ask(server):
    async with Client(server) as client:
        assert (await client.call_tool("needs_nothing")).data == "fine"
        given = {"access_token": "good-token"}
        assert (await client.call_tool("uses_datawrapper", given)).data


async def test_an_unfilled_placeholder_counts_as_no_token(server, monkeypatch):
    monkeypatch.setenv(ENVIRONMENT_NAME, "${DATAWRAPPER_ACCESS_TOKEN}")
    async with Client(server) as client:
        await link_from(client)


async def test_a_hosted_server_never_opens_the_page(server, monkeypatch):
    monkeypatch.setattr(local_token, "is_hosted", lambda: True)
    async with Client(server) as client:
        with pytest.raises(ToolError) as error:
            await client.call_tool("uses_datawrapper")
    assert not LINK.search(str(error.value))


async def test_it_works_without_a_keychain(server, memory_keychain, monkeypatch):
    def broken(*args):
        raise KeyringError

    monkeypatch.setattr(memory_keychain, "get_password", broken)
    monkeypatch.setattr(memory_keychain, "set_password", broken)
    async with Client(server) as client:
        page = await paste(await link_from(client))
        assert "paste your token again next time" in page.text
        assert (await client.call_tool("uses_datawrapper")).data == "used good-token"


async def test_the_page_turns_away_bad_tokens_and_strangers(server, memory_keychain):
    async with Client(server) as client:
        url = await link_from(client)
        async with httpx.AsyncClient() as browser:
            form = await browser.get(url)
            wrong_key = await browser.get(url[:-1] + ("a" if url[-1] != "a" else "b"))
            other_site = await browser.get(url, headers={"Host": "evil.example"})
        assert "<form" in form.text
        assert form.headers["cache-control"] == "no-store"
        assert wrong_key.status_code == 404
        assert other_site.status_code == 400
        assert (await paste(url, "two words")).status_code == 400
        rejected = await paste(url, "bad-token")
        assert "accept this token" in rejected.text
        assert "bad-token" not in rejected.text
    assert memory_keychain.saved == {}


async def test_a_prompt_left_open_does_not_hold_up_a_finished_person(server):
    async def person(message, response_type, params, context):
        await paste(params.url)
        await asyncio.sleep(60)

    async with Client(server, elicitation_handler=person, mode="legacy") as client:
        async with asyncio.timeout(5):
            result = await client.call_tool("uses_datawrapper")
        # The connection still works afterwards.
        assert (await client.call_tool("needs_nothing")).data == "fine"
    assert result.data == "used good-token"


async def test_a_prompt_nobody_answers_ends_with_the_link(server, monkeypatch):
    monkeypatch.setattr(local_token, "LINK_LASTS_SECONDS", 0.3)

    async def person(*args):
        await asyncio.sleep(60)

    async with Client(server, elicitation_handler=person, mode="legacy") as client:
        async with asyncio.timeout(5):
            with pytest.raises(ToolError, match="isn't connected yet"):
                await client.call_tool("uses_datawrapper")


async def test_only_the_first_of_two_tokens_sent_together_is_kept(
    server, datawrapper, memory_keychain, monkeypatch
):
    datawrapper.add("other-token")
    both_checked = threading.Barrier(2, timeout=5)
    ask = TokenCheck._ask

    def ask_together(self, token):
        both_checked.wait()
        return ask(self, token)

    monkeypatch.setattr(TokenCheck, "_ask", ask_together)
    async with Client(server) as client:
        url = await link_from(client)
        pages = await asyncio.gather(paste(url), paste(url, "other-token"))
    assert sorted(page.status_code for page in pages) == [200, 410]
    kept = ("good-token", "other-token")[pages[1].status_code == 200]
    assert os.environ[ENVIRONMENT_NAME] == kept
    assert memory_keychain.saved == {KEY: kept}


async def test_the_page_closes_once_it_has_been_used(server):
    async with Client(server) as client:
        url = await link_from(client)
        await paste(url)
        await asyncio.sleep(0.5)
        with pytest.raises(httpx.ConnectError):
            await paste(url)
