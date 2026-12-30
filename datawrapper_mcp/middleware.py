"""FastMCP middleware for production hardening.

Provides error handling, rate limiting, and timing middleware
built on the FastMCP Middleware base class.
"""

import asyncio
import hashlib
import logging
import time
from typing import cast

from fastmcp.exceptions import ToolError
from fastmcp.server.dependencies import get_access_token, get_http_headers
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult
from mcp.types import TextContent

from datawrapper_mcp.sign_in.tokens import SEALED_PREFIX, DatawrapperAccessToken
from datawrapper_mcp.utils import is_hosted

logger = logging.getLogger("datawrapper_mcp")


SIGN_IN_MESSAGE = (
    "This hosted server needs your own Datawrapper token. Send it as the header "
    "`Authorization: Bearer <token>`. You can make a token at "
    "https://app.datawrapper.de/account/api-tokens"
)


def bearer_token() -> str | None:
    """Find the Datawrapper token that came with the current request.

    When the sign-in page is on, the header holds an encrypted value and the
    token is the one found inside it. Otherwise the header holds the token.

    Returns:
        The token, or None when there isn't one, as is always the case when the
        server runs over stdio. An encrypted value that nothing has opened is
        never returned, so it can't be sent to Datawrapper.

    Examples:
        >>> bearer_token() is None
        True
    """
    caller = get_access_token()
    if isinstance(caller, DatawrapperAccessToken):
        return caller.datawrapper_token.get_secret_value()
    auth = get_http_headers(include={"authorization"}).get("authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth.removeprefix("Bearer ").strip()
    if token.startswith(SEALED_PREFIX):
        return None
    return token or None


class BearerTokenMiddleware(Middleware):
    """Make sure every HTTP call that reaches Datawrapper uses the caller's token.

    Over HTTP, the token in the Authorization header is put in the
    ``access_token`` tool argument, but only for tools listed in *inject_for*.
    An explicit ``access_token`` that is not blank takes precedence. A call with
    neither is refused, so it can never fall back to the server's own
    DATAWRAPPER_ACCESS_TOKEN. Over stdio, calls pass through unchanged.
    """

    def __init__(self, *, inject_for: frozenset[str] | None = None) -> None:
        """Set which tools need the caller's token.

        Args:
            inject_for: Names of the tools that use Datawrapper. When None (the
                default), every tool call needs a token over HTTP. That may
                cause validation errors for tools that do not declare an
                ``access_token`` parameter.

        Examples:
            >>> middleware = BearerTokenMiddleware(inject_for=frozenset({"get_chart"}))
        """
        self._inject_for = inject_for

    async def on_call_tool(
        self,
        context: MiddlewareContext,
        call_next: CallNext,
    ) -> ToolResult:
        """Add the caller's token to the tool arguments, or refuse the call.

        Args:
            context: The incoming tool call.
            call_next: Runs the rest of the middleware chain and the tool.

        Returns:
            The tool's result.

        Raises:
            fastmcp.exceptions.ToolError: If an HTTP call to a tool that uses Datawrapper carries
                no token.

        Examples:
            >>> result = await middleware.on_call_tool(
            ...     context, call_next
            ... )  # doctest: +SKIP
        """
        message = context.message
        if is_hosted() and (
            self._inject_for is None or message.name in self._inject_for
        ):
            arguments = message.arguments or {}
            given = arguments.get("access_token")
            # A blank token would make the library use the server's own.
            if not (isinstance(given, str) and given.strip()):
                token = bearer_token()
                if token is None:
                    raise ToolError(SIGN_IN_MESSAGE)
                arguments["access_token"] = token
            message.arguments = arguments
        return cast("ToolResult", await call_next(context))


class ErrorHandlingMiddleware(Middleware):
    """Catch unhandled exceptions in tool handlers and return structured errors."""

    async def on_call_tool(
        self,
        context: MiddlewareContext,
        call_next: CallNext,
    ) -> ToolResult:
        """Run the tool and turn any unhandled error into a tool error.

        Args:
            context: The incoming tool call.
            call_next: Runs the rest of the middleware chain and the tool.

        Returns:
            The tool's result.

        Raises:
            asyncio.CancelledError: If the call was cancelled. It is passed on as is.
            fastmcp.exceptions.ToolError: If the tool raises any other unhandled exception.
        """
        try:
            return cast("ToolResult", await call_next(context))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            tool_name = context.message.name if context.message else "unknown"
            logger.exception("Unhandled error in tool '%s'", tool_name)
            raise ToolError(f"Error in {tool_name}: {e}") from e


DEFAULT_RATE_LIMIT_KEY = "__default__"


class RateLimitingMiddleware(Middleware):
    """Protect against runaway LLM loops that hammer the Datawrapper API.

    Uses a sliding-window counter per rate-limit key: tracks call timestamps
    within the current period and rejects calls that exceed the limit.

    Calls are keyed by the Datawrapper access token they'll actually affect,
    so one caller's runaway loop can't exhaust another caller's budget on a
    shared HTTP deployment. This middleware must run after
    BearerTokenMiddleware so an injected token is already present in
    ``context.message.arguments`` by the time it executes. Calls with no
    token argument share one bucket. Those are stdio calls, which use the one
    DATAWRAPPER_ACCESS_TOKEN of the person running the server, and HTTP calls
    to tools that never reach Datawrapper.
    """

    def __init__(self, max_calls: int = 60, period: float = 60.0) -> None:
        """Set the rate limit.

        Args:
            max_calls: The most calls one caller may make in a period.
            period: The length of the period, in seconds.
        """
        self.max_calls = max_calls
        self.period = period
        self._timestamps: dict[str, list[float]] = {}

    @staticmethod
    def _rate_limit_key(context: MiddlewareContext) -> str:
        """Derive a rate-limit bucket from the call's access token, if any.

        Args:
            context: The incoming tool call.

        Returns:
            A bucket name built from a hash of the token, or the shared
            default bucket when the call carries no token.
        """
        arguments = context.message.arguments if context.message else None
        token = arguments.get("access_token") if arguments else None
        if not token:
            return DEFAULT_RATE_LIMIT_KEY
        # Hash rather than store the token itself, so a secret doesn't sit
        # around in memory any longer than the request needs it to.
        digest = hashlib.sha256(token.encode()).hexdigest()[:16]
        return f"token:{digest}"

    async def on_call_tool(
        self,
        context: MiddlewareContext,
        call_next: CallNext,
    ) -> ToolResult:
        """Reject the call if its caller has used up the rate limit.

        Args:
            context: The incoming tool call.
            call_next: Runs the rest of the middleware chain and the tool.

        Returns:
            The tool's result, or a "Rate limit exceeded" message in its place
            when the caller made too many calls in the current period.
        """
        key = self._rate_limit_key(context)
        now = time.monotonic()
        cutoff = now - self.period

        # Opportunistically sweep every bucket so keys for tokens that have
        # gone quiet don't accumulate in memory over a long-running process.
        for other_key in list(self._timestamps):
            pruned = [t for t in self._timestamps[other_key] if t > cutoff]
            if pruned:
                self._timestamps[other_key] = pruned
            else:
                del self._timestamps[other_key]

        timestamps = self._timestamps.get(key, [])
        if len(timestamps) >= self.max_calls:
            tool_name = context.message.name if context.message else "unknown"
            logger.warning(
                "Rate limit exceeded for tool '%s' (key=%s): %d calls in %.0fs",
                tool_name,
                key,
                self.max_calls,
                self.period,
            )
            return ToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=(
                            f"Rate limit exceeded: {self.max_calls} calls per "
                            f"{self.period:.0f}s. Please wait before retrying."
                        ),
                    )
                ],
            )

        timestamps.append(now)
        self._timestamps[key] = timestamps
        return cast("ToolResult", await call_next(context))


class TimingMiddleware(Middleware):
    """Log execution time for each tool call."""

    async def on_call_tool(
        self,
        context: MiddlewareContext,
        call_next: CallNext,
    ) -> ToolResult:
        """Run the tool and log how long it took.

        Args:
            context: The incoming tool call.
            call_next: Runs the rest of the middleware chain and the tool.

        Returns:
            The tool's result.
        """
        tool_name = context.message.name if context.message else "unknown"
        start = time.monotonic()
        try:
            return cast("ToolResult", await call_next(context))
        finally:
            elapsed = time.monotonic() - start
            logger.info("Tool '%s' completed in %.3fs", tool_name, elapsed)
