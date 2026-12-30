"""Tool for checking which Datawrapper account the server is using."""

from typing import cast

from fastmcp import FastMCP

from datawrapper_mcp.types import CheckDatawrapperConnectionArgs

from ._common import annotations, with_token


async def check_datawrapper_connection(access_token: str | None = None) -> str:
    """Check which Datawrapper account is in use, changing nothing.

    Use it to troubleshoot access, especially behind a connector with a
    per-user Authorization header. A hosted server refuses calls that arrive
    without a token. If the email isn't the one you expected, check which token
    you are sending.

    Args:
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The account's email, name and ID as JSON, or a troubleshooting error if
        the token was rejected.
    """
    from datawrapper_mcp.handlers.whoami import check_datawrapper_connection as handler

    arguments = cast("CheckDatawrapperConnectionArgs", with_token({}, access_token))
    result = await handler(arguments)
    return result[0].text


def register(mcp: FastMCP) -> None:
    """Add this tool to the server.

    Args:
        mcp: The server to add it to.
    """
    mcp.tool(
        title="Check Datawrapper connection", annotations=annotations(read_only=True)
    )(check_datawrapper_connection)
