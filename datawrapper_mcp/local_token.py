"""Ask for a Datawrapper token when the server runs on someone's own computer.

When a tool needs a token and there isn't one, the person gets a link to a page
on their own computer. They paste the token there, so it never passes through
the chat, and it is kept in the computer's keychain for next time.

Apps that can show link prompts get one. Others get the link as text, which the
assistant passes on.
"""

import asyncio
import contextlib
import logging
import os
import secrets
import socket
from collections.abc import Coroutine, Generator
from typing import cast

import keyring
import uvicorn
from fastmcp.exceptions import ToolError
from fastmcp.server.context import Context
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult
from fastmcp.tools.base import InputRequiredToolResult
from keyring.errors import KeyringError
from mcp.types import (
    ElicitRequest,
    ElicitRequestURLParams,
    ElicitResult,
    InputRequiredResult,
)
from starlette.applications import Starlette
from starlette.middleware import Middleware as WebMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from datawrapper_mcp.utils import is_hosted

logger = logging.getLogger("datawrapper_mcp")

ENVIRONMENT_NAME = "DATAWRAPPER_ACCESS_TOKEN"
KEYCHAIN_SERVICE = "datawrapper-mcp"
KEYCHAIN_ACCOUNT = "Datawrapper API token"
LINK_LASTS_SECONDS = 600
WAIT_SECONDS = 120
"""How long a tool call waits for the person to finish on the page."""

# Kept short because Claude Code cuts off long prompts.
PROMPT = "Paste your Datawrapper token into a page on this computer, not the chat."


def environment_token() -> str | None:
    """Read the token from the environment.

    Returns:
        The token, or None if it is missing, blank, or a placeholder such as
        ``${DATAWRAPPER_ACCESS_TOKEN}`` that an app failed to fill in.

    Examples:
        >>> token = environment_token()  # doctest: +SKIP
    """
    token = os.environ.get(ENVIRONMENT_NAME, "").strip()
    return None if not token or token.startswith("${") else token


class Keychain:
    """Keeps the token in the computer's own password store."""

    async def load(self) -> str | None:
        """Read the saved token.

        Returns:
            The token, or None if there isn't one or the store can't be read.

        Examples:
            >>> token = await Keychain().load()  # doctest: +SKIP
        """
        try:
            return await asyncio.to_thread(
                keyring.get_password, KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT
            )
        except KeyringError:
            logger.warning("The computer's keychain could not be read")
            return None

    async def save(self, token: str) -> bool:
        """Save the token, replacing any earlier one.

        Args:
            token: The token to save.

        Returns:
            True if it was saved. False if this computer has no usable store.

        Examples:
            >>> saved = await Keychain().save("abc")  # doctest: +SKIP
        """
        try:
            await asyncio.to_thread(
                keyring.set_password, KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT, token
            )
        except KeyringError:
            logger.warning("The token could not be saved in the computer's keychain")
            return False
        return True

    async def forget(self) -> None:
        """Delete the saved token, if there is one.

        Examples:
            >>> await Keychain().forget()  # doctest: +SKIP
        """
        with contextlib.suppress(KeyringError):
            await asyncio.to_thread(
                keyring.delete_password, KEYCHAIN_SERVICE, KEYCHAIN_ACCOUNT
            )


class _QuietServer(uvicorn.Server):
    """A web server that leaves Ctrl-C and shutdown to the MCP server."""

    @contextlib.contextmanager
    def capture_signals(self) -> Generator[None, None, None]:
        """Do nothing, where the original takes over the program's signals.

        Yields:
            None, once.
        """
        yield


class TokenPage:
    """A page on this computer where a person pastes their token.

    Only this computer can open it. Its address holds a long random key, so other
    websites and programs can't guess it. It closes once a token has been given,
    or after ten minutes.
    """

    def __init__(self, keychain: Keychain) -> None:
        """Set where the token is kept.

        Args:
            keychain: The store to save the token in.
        """
        self._keychain = keychain
        self._key = secrets.token_urlsafe(32)
        self._server: _QuietServer | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self._done = asyncio.Event()
        self._saving = asyncio.Lock()
        self.url = ""

    @property
    def is_open(self) -> bool:
        """Say whether the page can still be used.

        Returns:
            True while the page is being served.
        """
        return self._server is not None and not self._server.should_exit

    async def open(self) -> None:
        """Start serving the page on a free port that only this computer can reach."""
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{listener.getsockname()[1]}/{self._key}"
        app = Starlette(
            routes=[Route("/{key}", self._handle, methods=["GET", "POST"])],
            # Stops other websites reaching the page under a name of their own.
            middleware=[
                WebMiddleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
            ],
        )
        # Over stdio, printing anything would break the connection to the app.
        self._server = _QuietServer(
            uvicorn.Config(app, log_config=None, access_log=False, lifespan="off")
        )
        self._start(self._serve(self._server, listener))
        self._start(self._close_later())

    def _start(self, work: Coroutine[None, None, None]) -> None:
        """Run something in the background until it finishes.

        Args:
            work: The coroutine to run.
        """
        task = asyncio.create_task(work)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    async def _serve(server: uvicorn.Server, listener: socket.socket) -> None:
        """Serve the page until it is told to close.

        Args:
            server: The web server.
            listener: The socket to listen on, closed afterwards.
        """
        with listener:
            await server.serve(sockets=[listener])

    async def _close_later(self) -> None:
        """Close the page once it is finished with, or after ten minutes."""
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._done.wait(), LINK_LASTS_SECONDS)
        if self._server:
            self._server.should_exit = True

    async def wait(self) -> bool:
        """Wait for the person to finish.

        Returns:
            True if they gave a working token in time.
        """
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(self._done.wait(), WAIT_SECONDS)
        return self._done.is_set()

    async def answer(
        self, prompt: Coroutine[None, None, ElicitResult]
    ) -> ElicitResult | None:
        """Wait for the app's prompt, but stop once the page is finished with.

        Some apps leave the prompt open after the person has used the page, or
        never answer it at all.

        Args:
            prompt: The request that shows the prompt in the app.

        Returns:
            The app's answer, an acceptance if the person gave a token first, or
            None if the link ran out.
        """
        asking = asyncio.create_task(prompt)
        finishing = asyncio.create_task(self._done.wait())
        try:
            await asyncio.wait(
                {asking, finishing},
                timeout=LINK_LASTS_SECONDS,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if self._done.is_set():
                return ElicitResult(action="accept")
            return asking.result() if asking.done() else None
        finally:
            asking.cancel()
            finishing.cancel()
            await asyncio.gather(asking, finishing, return_exceptions=True)

    async def _handle(self, request: Request) -> Response:
        """Show the form, or take the token from it.

        Args:
            request: The browser's request.

        Returns:
            The page to show.
        """
        # Imported here so the server starts without loading datawrapper.
        from datawrapper_mcp.local_token_page import LocalTokenPage
        from datawrapper_mcp.sign_in.check import TokenCheck, TokenStatus
        from datawrapper_mcp.sign_in.page import (
            PASTE_AGAIN,
            PROBLEMS,
            clean_token,
            read_form,
        )

        if not secrets.compare_digest(
            request.path_params["key"].encode(), self._key.encode()
        ):
            return Response("Not found", status_code=404)
        if request.method != "POST":
            return LocalTokenPage().response()
        form = await read_form(request)
        token = clean_token((form or {}).get("token", ""))
        if token is None:
            return LocalTokenPage(error=PASTE_AGAIN).response(400)
        status = await TokenCheck().check(token)
        if status is not TokenStatus.WORKS:
            return LocalTokenPage(error=PROBLEMS[status]).response(400)
        # One at a time, so a second token sent at the same moment can't replace
        # the first.
        async with self._saving:
            if self._done.is_set():
                return Response("This link has already been used.", status_code=410)
            saved = await self._keychain.save(token.get_secret_value())
            os.environ[ENVIRONMENT_NAME] = token.get_secret_value()
            self._done.set()
        return LocalTokenPage(connected=True, saved=saved).response()


class LocalTokenMiddleware(Middleware):
    """Find a token before a tool runs, asking the person if there isn't one.

    Hosted servers are left alone. There, each caller sends their own token.
    """

    def __init__(
        self, *, tools: frozenset[str], keychain: Keychain | None = None
    ) -> None:
        """Set which tools need a token.

        Args:
            tools: Names of the tools that use Datawrapper.
            keychain: Where the token is kept. Defaults to the computer's own.
        """
        self._tools = tools
        self._keychain = keychain or Keychain()
        self._page: TokenPage | None = None
        # True when we put the token in the environment, so we may replace it.
        self._ours = False

    async def on_call_tool(
        self, context: MiddlewareContext, call_next: CallNext
    ) -> ToolResult:
        """Make sure there is a token, then run the tool.

        Args:
            context: The incoming tool call.
            call_next: Runs the rest of the middleware chain and the tool.

        Returns:
            The tool's result, or a request to show the person a link.

        Raises:
            fastmcp.exceptions.ToolError: If there is still no token, or the
                saved one has stopped working.
        """
        message = context.message
        if (
            is_hosted()
            or message.name not in self._tools
            or (message.arguments or {}).get("access_token")
        ):
            return cast("ToolResult", await call_next(context))

        if environment_token() is None:
            self._ours = True
            saved = await self._keychain.load()
            if saved:
                os.environ[ENVIRONMENT_NAME] = saved
            else:
                request = await self._ask(cast("Context", context.fastmcp_context))
                if request is not None:
                    return request
        try:
            return cast("ToolResult", await call_next(context))
        except Exception:
            if self._ours and await self._was_rejected():
                await self._keychain.forget()
                os.environ.pop(ENVIRONMENT_NAME, None)
                raise ToolError(
                    "The saved Datawrapper token no longer works, so it was "
                    "removed. Call this tool again to connect a new one."
                ) from None
            raise

    @staticmethod
    async def _was_rejected() -> bool:
        """Ask Datawrapper whether the current token has stopped working.

        Returns:
            True only if Datawrapper clearly refused it.
        """
        from pydantic import SecretStr

        from datawrapper_mcp.sign_in.check import TokenCheck, TokenStatus

        token = SecretStr(environment_token() or "")
        return await TokenCheck().check(token) is TokenStatus.REJECTED

    async def _ask(self, ctx: Context) -> InputRequiredToolResult | None:
        """Give the person the link, in the best way their app allows.

        Args:
            ctx: The current tool call's context.

        Returns:
            A link prompt for the app to show, or None once there is a token.

        Raises:
            fastmcp.exceptions.ToolError: If the person hasn't connected. The
                message tells the assistant what to say.
        """
        if self._page is None or not self._page.is_open:
            self._page = TokenPage(self._keychain)
            await self._page.open()
        page = self._page
        as_text = (
            "Datawrapper isn't connected yet. Give the person this link, which "
            f"only works on their own computer: {page.url} There they can paste "
            "their Datawrapper API token. Never ask for the token in the chat. "
            "Once they say they are done, call this tool again."
        )
        capabilities = ctx.session.client_capabilities
        elicitation = capabilities.elicitation if capabilities else None
        if elicitation is None or elicitation.url is None:
            raise ToolError(as_text)

        if ctx.request_context and ctx.request_context.protocol_version >= "2026":
            answers = ctx.input_responses
            if answers is None:
                params = ElicitRequestURLParams(message=PROMPT, url=page.url)
                return InputRequiredToolResult(
                    InputRequiredResult(
                        result_type="input_required",
                        input_requests={
                            "connect": ElicitRequest(
                                method="elicitation/create", params=params
                            )
                        },
                    )
                )
            given = answers.get("connect")
            answer = given if isinstance(given, ElicitResult) else None
        else:
            answer = await page.answer(
                ctx.session.elicit_url(
                    PROMPT, page.url, secrets.token_urlsafe(8), ctx.request_id
                )
            )
        if answer is not None and answer.action == "decline":
            raise ToolError("The person chose not to connect Datawrapper.")
        if answer is None or answer.action != "accept" or not await page.wait():
            raise ToolError(as_text)
        return None
