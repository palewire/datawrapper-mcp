"""Pieces shared by the tool modules."""

from typing import Any

from fastmcp.apps.config import UI_EXTENSION_ID, UI_MIME_TYPE
from fastmcp.server.dependencies import get_context
from mcp.types import ToolAnnotations

from datawrapper_mcp.middleware import bearer_token


def annotations(
    *,
    read_only: bool,
    idempotent: bool = True,
    destructive: bool = False,
    open_world: bool = True,
) -> ToolAnnotations:
    """Describe a tool's side effects, so clients know how careful to be.

    Args:
        read_only: True if the tool changes nothing.
        idempotent: True if calling it twice has the same effect as once.
        destructive: True if it deletes something.
        open_world: True if it talks to Datawrapper, rather than only to us.

    Returns:
        The annotations to pass to ``mcp.tool``.

    Examples:
        >>> annotations(read_only=True).read_only_hint
        True
    """
    return ToolAnnotations(
        read_only_hint=read_only,
        destructive_hint=destructive,
        idempotent_hint=idempotent,
        open_world_hint=open_world,
    )


def with_token(args: dict[str, Any], access_token: str | None) -> dict[str, Any]:
    """Add the token to a handler's arguments, if the caller gave one.

    Args:
        args: The arguments built so far.
        access_token: The token the tool was called with, if any.

    Returns:
        The same dictionary, so calls can be chained.

    Examples:
        >>> with_token({"chart_id": "abc"}, "secret")
        {'chart_id': 'abc', 'access_token': 'secret'}
        >>> with_token({"chart_id": "abc"}, None)
        {'chart_id': 'abc'}
    """
    if access_token:
        args["access_token"] = access_token
    return args


def can_offer_downloads(access_token: str | None) -> bool:
    """Say whether the preview's download buttons would use the right account.

    The buttons call the server again without the token. That works when the
    token comes from the request's header or the server's settings. A token
    given as a tool argument would have to be copied into the preview, so the
    buttons are left out instead.

    Args:
        access_token: The token the tool was called with, if any.

    Returns:
        True unless the token was given as a tool argument.

    Examples:
        >>> can_offer_downloads(None)
        True
    """
    return not access_token or access_token == bearer_token()


def can_show_previews() -> bool:
    """Say whether the client calling this tool can show the chart preview.

    An app says so by naming the MCP Apps extension, and the preview's file
    type, among the things it supports. Only call this while a tool is running.

    Returns:
        True if the client says it can show app previews.

    Examples:
        Inside a tool::

            if can_show_previews():
                ...
    """
    capabilities = get_context().session.client_capabilities
    extensions = (capabilities.extensions if capabilities else None) or {}
    return UI_MIME_TYPE in extensions.get(UI_EXTENSION_ID, {}).get("mimeTypes", [])


def warnings_text(chart_data: dict[str, Any]) -> str:
    """Write a chart's likely mistakes as text to add to a reply.

    Args:
        chart_data: The metadata a create or update handler returned.

    Returns:
        An empty string when there are no warnings. Otherwise a note that the
        chart was saved, followed by one line for each warning.

    Examples:
        >>> warnings_text({})
        ''
        >>> "- a: one" in warnings_text({"warnings": ["a: one"]})
        True
    """
    warnings = chart_data.get("warnings")
    if not warnings:
        return ""
    lines = "\n".join(f"- {w}" for w in warnings)
    return (
        "\n\nThe chart was saved, but these look like mistakes. "
        "Fix them with update_chart, unless they are on purpose:\n" + lines
    )
