"""The page where a person pastes their Datawrapper token.

It is plain HTML with no JavaScript and nothing loaded from elsewhere.
"""

import base64
import hashlib
import html
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel, ConfigDict, SecretStr
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from datawrapper_mcp.sign_in.check import TokenStatus
from datawrapper_mcp.sign_in.redirects import is_loopback_redirect
from datawrapper_mcp.sign_in.sealing import SignInRequest

if TYPE_CHECKING:
    from datawrapper_mcp.sign_in.provider import DatawrapperSignIn

PAGE_PATH = "/sign-in"
TOKENS_URL = "https://app.datawrapper.de/account/api-tokens"
MAX_BODY_BYTES = 16_384
MAX_TOKEN_LENGTH = 500

SCOPES = {
    "chart:read": "open your charts and export images of them",
    "chart:write": "make, change, publish, move and delete charts",
    "folder:read": "list your folders",
    "folder:write": "make folders",
}
"""The Datawrapper permissions the tools use, and what each is for."""

PROBLEMS = {
    TokenStatus.REJECTED: (
        "Datawrapper didn't accept this token. Check that you copied all of it, "
        "or make a new one."
    ),
    TokenStatus.MISSING_SCOPES: (
        "This token is missing scopes. Make a new one with the boxes below ticked."
    ),
    TokenStatus.UNREACHABLE: (
        "Datawrapper can't be reached right now. Please try again in a minute."
    ),
}
EXPIRED = (
    "This sign-in link has expired or isn't valid. Go back to your app and "
    "connect again."
)
PASTE_AGAIN = "Paste your whole Datawrapper token, with no spaces or line breaks."

STYLE = """
:root { color-scheme: light dark; --bg: #fff; --fg: #1a1a1a; --line: #767676;
  --link: #0b57d0; --warn: #fff4ce; --bad: #a40000; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #121212; --fg: #ececec; --line: #8a8a8a; --link: #8ab4f8;
    --warn: #453800; --bad: #ff9c9c; }
}
body { background: var(--bg); color: var(--fg); margin: 0;
  font: 1rem/1.5 system-ui, sans-serif; }
main { max-width: 34rem; margin: 0 auto; padding: 1.5rem 1rem 3rem; }
h1 { font-size: 1.5rem; line-height: 1.25; }
a { color: var(--link); }
code, strong { overflow-wrap: anywhere; }
label { display: block; font-weight: 600; margin-top: 1.5rem; }
input[type=password] { box-sizing: border-box; width: 100%; font: inherit;
  padding: .6rem; border: 1px solid var(--line); border-radius: .4rem;
  background: var(--bg); color: var(--fg); }
button { font: inherit; font-weight: 600; margin-top: 1rem; width: 100%;
  padding: .7rem; border: 0; border-radius: .4rem; background: #0b57d0;
  color: #fff; cursor: pointer; }
.warning { background: var(--warn); padding: .75rem 1rem; border-radius: .4rem; }
.error { color: var(--bad); font-weight: 600; }
footer { margin-top: 2rem; font-size: .9rem; }
"""
_STYLE_HASH = base64.b64encode(hashlib.sha256(STYLE.encode()).digest()).decode()


async def read_form(request: Request) -> dict[str, str] | None:
    """Read the posted form, refusing a large one.

    Args:
        request: The POST.

    Returns:
        The first value of each field, or None if the body is too large.

    Examples:
        >>> form = await read_form(request)  # doctest: +SKIP
    """
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY_BYTES:
            return None
    fields = parse_qs(body.decode("utf-8", errors="replace"))
    return {name: values[0] for name, values in fields.items()}


def clean_token(text: str) -> SecretStr | None:
    """Tidy a pasted token and turn away anything that can't be one.

    Args:
        text: What the person pasted.

    Returns:
        The token, or None if it is empty, too long or has odd characters.

    Examples:
        >>> clean_token(" abc ").get_secret_value()
        'abc'
        >>> clean_token("two words") is None
        True
    """
    token = text.strip()
    if 0 < len(token) <= MAX_TOKEN_LENGTH and all("!" <= c <= "~" for c in token):
        return SecretStr(token)
    return None


class SignInPage(BaseModel):
    """One showing of the page.

    Attributes:
        request: What the app asked for, or None when that can't be read.
        sealed: The encrypted form of the request, sent back with the form.
        error: A problem to tell the person about.
    """

    model_config = ConfigDict(frozen=True)

    request: SignInRequest | None = None
    sealed: str = ""
    error: str = ""

    def response(self, status_code: int = 200) -> HTMLResponse:
        """Build the HTTP response.

        Args:
            status_code: The HTTP status.

        Returns:
            The page, with headers that lock down what it can do.

        Examples:
            >>> SignInPage(error="Sorry").response(400).status_code
            400
        """
        # There is no form-action rule. Chrome applies it to every redirect after
        # the form, so it would block apps whose return address passes the
        # person on to a second address, as VS Code's does.
        headers = {
            "Content-Security-Policy": (
                f"default-src 'none'; style-src 'sha256-{_STYLE_HASH}'; "
                "base-uri 'none'; frame-ancestors 'none'"
            ),
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        }
        return HTMLResponse(self.render(), status_code=status_code, headers=headers)

    def render(self) -> str:
        """Write the page's HTML.

        Returns:
            The HTML. Everything that came from outside is escaped.

        Examples:
            >>> "Sorry" in SignInPage(error="Sorry").render()
            True
        """
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            "<title>Connect to Datawrapper</title>"
            f"<style>{STYLE}</style></head><body><main>"
            f"<h1>Connect to Datawrapper</h1>{self.body()}"
            "<footer>This is a community project. It is not run by Datawrapper."
            "</footer></main></body></html>"
        )

    def body(self) -> str:
        """Write everything between the heading and the footer.

        Returns:
            The HTML.

        Examples:
            >>> "Sorry" in SignInPage(error="Sorry").body()
            True
        """
        return self._form() if self.request else self._error_only()

    def _error_only(self) -> str:
        """Write the body shown when there is nothing to sign in to.

        Returns:
            The HTML.

        Examples:
            >>> SignInPage(error="<b>")._error_only()
            '<p class="error" role="alert">&lt;b&gt;</p>'
        """
        return f'<p class="error" role="alert">{html.escape(self.error)}</p>'

    def _form(self) -> str:
        """Write who is asking, the advice and the form.

        Returns:
            The HTML.

        Examples:
            >>> page = SignInPage(request=request, sealed="x")  # doctest: +SKIP
            >>> "<form" in page._form()  # doctest: +SKIP
            True
        """
        assert self.request is not None
        scopes = "".join(
            f"<li><code>{name}</code>: {use}</li>" for name, use in SCOPES.items()
        )
        described = ""
        error = ""
        if self.error:
            described = ' aria-describedby="problem" aria-invalid="true"'
            error = (
                '<p class="error" role="alert" id="problem">'
                f"{html.escape(self.error)}</p>"
            )
        return (
            f"{self._who_is_asking()}"
            "<p>To continue, paste a Datawrapper API token. The app will then be "
            "able to work with your charts.</p>"
            f'<p><a href="{TOKENS_URL}" target="_blank" rel="noreferrer">Make a '
            "token in Datawrapper</a> with these scopes ticked:</p>"
            f"<ul>{scopes}</ul>"
            "<p>This server does not save your token. The app holds an encrypted "
            "copy. To cut off access, delete the token in Datawrapper.</p>"
            f'<form method="post" action="{PAGE_PATH}">'
            f'<input type="hidden" name="request" value="{html.escape(self.sealed)}">'
            f'<label for="token">Datawrapper API token</label>{error}'
            '<input type="password" id="token" name="token" required '
            f'autocomplete="off" spellcheck="false"{described}>'
            '<button type="submit">Connect</button></form>'
        )

    def _who_is_asking(self) -> str:
        """Describe the app by addresses it can't fake, never by its own name.

        Returns:
            The HTML.

        Examples:
            >>> html_text = page._who_is_asking()  # doctest: +SKIP
        """
        assert self.request is not None
        uri = self.request.redirect_uri
        parsed = urlparse(uri)
        local = is_loopback_redirect(uri) or parsed.scheme not in ("http", "https")
        back = parsed.netloc if parsed.scheme in ("http", "https") else uri
        described = (
            f"<p>The app described at <strong>{html.escape(self.request.document_host)}"
            "</strong> is asking to connect.</p>"
            if self.request.document_host
            else ""
        )
        if local:
            who = "An app on this computer"
            warning = (
                '<p class="warning">Only go on if you started connecting an app '
                "on this computer yourself, just now.</p>"
            )
        else:
            who = html.escape(parsed.hostname or "")
            warning = ""
        asking = described or f"<p><strong>{who}</strong> is asking to connect.</p>"
        return (
            f"{asking}<p>Afterwards you will be sent to "
            f"<strong>{html.escape(back)}</strong>.</p>{warning}"
        )


class SignInEndpoint:
    """Shows the page and takes the token."""

    def __init__(self, provider: "DatawrapperSignIn") -> None:
        """Keep the provider that makes codes.

        Args:
            provider: The server's sign-in provider.

        Examples:
            >>> endpoint = SignInEndpoint(provider)  # doctest: +SKIP
        """
        self._provider = provider

    async def handle(self, request: Request) -> Response:
        """Answer a request for the sign-in page.

        Args:
            request: A GET that shows the page, or a POST with the token.

        Returns:
            The page, or a redirect back to the app once the token works.

        Examples:
            >>> response = await endpoint.handle(request)  # doctest: +SKIP
        """
        if request.method != "POST":
            sealed = request.query_params.get("request", "")
            wanted = self._provider.read_request(sealed)
            if wanted is None:
                return SignInPage(error=EXPIRED).response(400)
            return SignInPage(request=wanted, sealed=sealed).response()

        form = await read_form(request)
        if form is None:
            return SignInPage(error="That was too much to send.").response(413)
        sealed = form.get("request", "")
        wanted = self._provider.read_request(sealed)
        if wanted is None:
            return SignInPage(error=EXPIRED).response(400)

        def again(error: str, status_code: int) -> Response:
            page = SignInPage(request=wanted, sealed=sealed, error=error)
            return page.response(status_code)

        secret = clean_token(form.get("token", ""))
        if secret is None:
            return again(PASTE_AGAIN, 400)
        status = await self._provider.token_check.check(secret)
        if status is not TokenStatus.WORKS:
            code = 502 if status is TokenStatus.UNREACHABLE else 400
            return again(PROBLEMS[status], code)
        return RedirectResponse(
            self._provider.finish_sign_in(wanted, secret),
            status_code=303,
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )
