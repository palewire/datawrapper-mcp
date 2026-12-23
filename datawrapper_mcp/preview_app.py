"""The MCP Apps page that shows chart previews.

The three preview tools (``create_chart``, ``update_chart`` and
``publish_chart``) all draw into one small page. FastMCP can generate that page
for us, but its version has no title, no icon and no display modes. This module
builds the page ourselves so we can set them.
"""

import base64
from typing import Literal

from fastmcp.apps.config import AppConfig, PrefabAppConfig, ResourceCSP
from prefab_ui.renderer import get_renderer_html

PREVIEW_RESOURCE_URI = "ui://datawrapper/preview.html"
"""Where hosts fetch the preview page from."""

PREVIEW_TITLE = "Datawrapper chart"
"""Label some hosts show above or beside the preview."""

PREVIEW_DISPLAY_MODES: list[Literal["inline", "fullscreen", "pip"]] = [
    "inline",
    "fullscreen",
]
"""Display modes the page offers. The host decides which ones to use."""

_ICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="6" fill="#1d81a2"/>'
    '<rect x="6" y="16" width="5" height="10" fill="#fff"/>'
    '<rect x="13.5" y="9" width="5" height="17" fill="#fff"/>'
    '<rect x="21" y="13" width="5" height="13" fill="#fff"/>'
    "</svg>"
)

PREVIEW_APP = AppConfig(resource_uri=PREVIEW_RESOURCE_URI)
"""Tool setting that points a tool at the preview page."""

PREVIEW_CSP: ResourceCSP | None = PrefabAppConfig().csp
"""Security rules for the page. They belong on the page, not on each tool."""


def preview_icon() -> str:
    """Build the preview icon as an image data URI.

    Returns:
        A ``data:image/svg+xml;base64,...`` string, the only icon form the
        renderer accepts.

    Examples:
        >>> preview_icon().startswith("data:image/svg+xml;base64,")
        True
    """
    encoded = base64.b64encode(_ICON_SVG.encode()).decode()
    return f"data:image/svg+xml;base64,{encoded}"


def preview_html() -> str:
    """Build the HTML for the preview page.

    Returns:
        The Prefab renderer page with our title, icon and display modes set.

    Examples:
        >>> "<title>Datawrapper chart</title>" in preview_html()
        True
    """
    return get_renderer_html(
        display_modes=list(PREVIEW_DISPLAY_MODES),
        title=PREVIEW_TITLE,
        icon=preview_icon(),
    )
