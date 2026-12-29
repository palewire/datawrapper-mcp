"""Tests for what the server reports about itself and the order of its tools."""

from importlib.metadata import PackageNotFoundError
from unittest.mock import patch

from fastmcp import Client

from datawrapper_mcp.server import mcp
from datawrapper_mcp.utils import UNKNOWN_VERSION, server_version

# The order models see. The spec asks servers to list tools in a stable order
# so clients can cache; change this list on purpose, not by accident.
EXPECTED_TOOL_ORDER = [
    "list_chart_types",
    "get_chart_schema",
    "check_datawrapper_connection",
    "create_chart",
    "publish_chart",
    "get_chart",
    "update_chart",
    "delete_chart",
    "export_chart_png",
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


def test_server_version_falls_back_when_not_installed():
    """Without package metadata, as in the Docker image, use the fallback."""
    with patch("datawrapper_mcp.utils.version", side_effect=PackageNotFoundError):
        assert server_version() == UNKNOWN_VERSION


def test_server_reports_our_version_not_fastmcps():
    """The server's version is ours, not the FastMCP library's."""
    import fastmcp

    assert mcp.version != fastmcp.__version__
    assert mcp.version == server_version()
