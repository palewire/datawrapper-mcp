"""Tests for the MCP Apps preview page."""

import base64
import re

from fastmcp import Client

from datawrapper_mcp.preview_app import (
    PREVIEW_DISPLAY_MODES,
    PREVIEW_RESOURCE_URI,
    PREVIEW_TITLE,
    preview_html,
    preview_icon,
)
from datawrapper_mcp.server import mcp

PREVIEW_TOOLS = {"create_chart", "update_chart", "publish_chart"}


def test_preview_icon_is_a_valid_svg_data_uri():
    """The icon must be an image data URI that decodes to an SVG."""
    icon = preview_icon()

    prefix = "data:image/svg+xml;base64,"
    assert icon.startswith(prefix)
    assert base64.b64decode(icon[len(prefix) :]).startswith(b"<svg")


def test_preview_html_sets_title_icon_and_display_modes():
    """The page carries our title, icon and display modes."""
    html = preview_html()

    assert f"<title>{PREVIEW_TITLE}</title>" in html
    assert '<link rel="icon" href="data:image/svg+xml;base64,' in html
    modes = re.search(r'name="prefab-display-modes" content="([^"]+)"', html)
    assert modes
    assert modes.group(1).split(",") == PREVIEW_DISPLAY_MODES


async def test_preview_tools_share_one_page_with_the_csp_on_the_page():
    """All three preview tools point at our page; the CSP lives on the page."""
    async with Client(transport=mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
        resources = {str(r.uri): r for r in await client.list_resources()}

    for name in PREVIEW_TOOLS:
        ui = (tools[name].meta or {})["ui"]
        assert ui["resourceUri"] == PREVIEW_RESOURCE_URI
        assert "csp" not in ui

    page = resources[PREVIEW_RESOURCE_URI]
    assert page.mimeType == "text/html;profile=mcp-app"
    assert (page.meta or {})["ui"]["csp"]["resourceDomains"]


async def test_preview_page_is_served_by_the_resource():
    """Reading the page resource returns the HTML with our settings."""
    async with Client(transport=mcp) as client:
        contents = await client.read_resource(PREVIEW_RESOURCE_URI)

    assert f"<title>{PREVIEW_TITLE}</title>" in contents[0].text
