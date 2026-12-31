"""Tests for what the server reports about itself and the order of its tools."""

import base64
import struct
from importlib.metadata import PackageNotFoundError
from unittest.mock import patch

import pytest
from fastmcp import Client

from datawrapper_mcp.server import mcp
from datawrapper_mcp.utils import UNKNOWN_VERSION, server_version

# The order models see. The spec asks servers to list tools in a stable order
# so clients can cache; change this list on purpose, not by accident.
EXPECTED_TOOL_ORDER = [
    "list_chart_types",
    "get_chart_schema",
    "get_guide",
    "check_datawrapper_connection",
    "create_chart",
    "publish_chart",
    "get_chart",
    "update_chart",
    "delete_chart",
    "export_chart",
    "duplicate_chart",
    "download_chart",
    "publish_for_preview",
    "list_folders",
    "create_folder",
    "move_chart",
    "search_charts",
]


async def test_tools_are_listed_in_a_stable_order():
    """Two listings return the same names in the pinned order."""
    async with Client(transport=mcp) as client:
        first = [tool.name for tool in await client.list_tools()]
        second = [tool.name for tool in await client.list_tools()]

    assert first == second
    assert first == EXPECTED_TOOL_ORDER


def test_server_version_reads_the_installed_package():
    """The version comes from the installed package metadata."""
    with patch("datawrapper_mcp.utils.version", return_value="1.2.3"):
        assert server_version() == "1.2.3"


def test_server_version_in_a_released_docker_image(monkeypatch):
    """The Docker image is told its version when it is built."""
    monkeypatch.setenv("DATAWRAPPER_MCP_VERSION", "1.2.3")
    with patch("datawrapper_mcp.utils.version", side_effect=PackageNotFoundError):
        assert server_version() == "1.2.3"


@pytest.mark.parametrize("value", [None, ""])
def test_server_version_falls_back_when_unknown(monkeypatch, value):
    """An image built outside a release has an empty version."""
    monkeypatch.delenv("DATAWRAPPER_MCP_VERSION", raising=False)
    if value is not None:
        monkeypatch.setenv("DATAWRAPPER_MCP_VERSION", value)
    with patch("datawrapper_mcp.utils.version", side_effect=PackageNotFoundError):
        assert server_version() == UNKNOWN_VERSION


def test_server_reports_our_version_not_fastmcps():
    """The server's version is ours, not the FastMCP library's."""
    import fastmcp

    assert mcp.version != fastmcp.__version__
    assert mcp.version == server_version()


@pytest.mark.parametrize("mode", ["legacy", "auto"])
async def test_server_icon_follows_claudes_rules(mode):
    """Old and new clients receive one icon that meets the limits Claude publishes.

    Claude shows no error when an icon breaks a rule; it just leaves it out.
    https://claude.com/docs/connectors/building/mcp-apps/design-guidelines
    """
    async with Client(transport=mcp, mode=mode) as client:
        info = client.server_info

    assert info is not None
    assert info.icons is not None
    assert len(info.icons) == 1
    icon = info.icons[0]
    prefix = "data:image/png;base64,"
    assert icon.mime_type == "image/png"
    assert icon.src.startswith(prefix)

    png = base64.b64decode(icon.src.removeprefix(prefix), validate=True)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png) < 10_000
    # A PNG stores its width and height right after its opening bytes.
    width, height = struct.unpack(">II", png[16:24])
    assert width == height
    assert 64 <= width <= 128
    assert icon.sizes == [f"{width}x{height}"]
    # Past about 16,000 characters, Claude drops everything the server says
    # about itself.
    assert len(info.model_dump_json(by_alias=True, exclude_none=True)) < 16_000
