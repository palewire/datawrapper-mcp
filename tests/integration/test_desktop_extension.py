"""Build the Claude Desktop extension and start it the way its manifest says to.

This needs Node.js and an internet connection, but no Datawrapper token. Only
Claude Desktop itself can show whether it installs and asks for the token.
"""

import json
import os
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from datawrapper_mcp.server import mcp

pytestmark = [pytest.mark.timeout(300), pytest.mark.integration]

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def extension(tmp_path_factory):
    """Build the extension and unpack it somewhere new, as Claude Desktop would."""
    script = ROOT / "scripts/build_desktop_extension.sh"
    # A folder of its own, so test workers running at once can't disturb each other.
    output = tmp_path_factory.mktemp("build")
    built = subprocess.run([script, output], capture_output=True, text=True)
    assert built.returncode == 0, built.stdout + built.stderr
    folder = tmp_path_factory.mktemp("extension")
    with zipfile.ZipFile(output / "datawrapper-mcp.mcpb") as bundle:
        bundle.extractall(folder)
    return folder


async def test_extension_starts_with_every_tool(extension):
    manifest = json.loads((extension / "manifest.json").read_text())
    config = manifest["server"]["mcp_config"]
    env = {
        name: value.replace("${user_config.access_token}", "made-up-token")
        for name, value in config["env"].items()
    }
    assert env == {"DATAWRAPPER_ACCESS_TOKEN": "made-up-token"}
    transport = StdioTransport(
        command=config["command"],
        args=[arg.replace("${__dirname}", str(extension)) for arg in config["args"]],
        env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], **env},
        keep_alive=False,
    )

    async with Client(transport, init_timeout=240) as client:
        tools = {tool.name for tool in await client.list_tools()}
    async with Client(mcp) as client:
        assert tools == {tool.name for tool in await client.list_tools()}


def test_token_is_required_and_hidden(extension):
    """Claude Desktop only hides and protects the token if it is marked sensitive."""
    manifest = json.loads((extension / "manifest.json").read_text())
    token = manifest["user_config"]["access_token"]
    assert token["sensitive"] is True
    assert token["required"] is True
