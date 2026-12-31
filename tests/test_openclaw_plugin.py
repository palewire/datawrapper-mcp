"""Tests for the OpenClaw plugin, which is only settings and text."""

import json
import re
from pathlib import Path

from fastmcp import Client

from datawrapper_mcp.server import mcp

PLUGIN = Path(__file__).resolve().parents[1] / "openclaw-plugin"
MANIFEST = json.loads((PLUGIN / "openclaw.plugin.json").read_text())


def test_plugin_asks_to_load_at_startup():
    """Without this, OpenClaw leaves the plugin out and reports no error."""
    assert MANIFEST["activation"]["onStartup"] is True


def test_recommended_prompts_fit_the_limits():
    """OpenClaw ignores all of them if one breaks its rules."""
    prompts = MANIFEST["recommendedPrompts"]
    assert 1 <= len(prompts) <= 3
    assert all(0 < len(prompt) <= 128 for prompt in prompts)


async def test_skill_names_only_real_tools():
    """A renamed tool must be renamed in the skill too."""
    [skill] = [
        path
        for folder in MANIFEST["skills"]
        for path in PLUGIN.glob(f"{folder}/*/*.md")
    ]
    mentioned = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", skill.read_text()))
    async with Client(transport=mcp) as client:
        tools = {tool.name for tool in await client.list_tools()}
    assert "create_chart" in mentioned
    assert mentioned <= tools
