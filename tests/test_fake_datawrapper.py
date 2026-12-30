"""The fake Datawrapper used by the browser test and model check keeps charts.

A model that reads its chart back must see its own chart, or it wastes effort
trying to fix one it never made.
"""

import json

import pytest
import requests
from fastmcp import Client

from datawrapper_mcp.server import mcp
from tests.browser import fake_datawrapper_server as fake


@pytest.fixture(autouse=True)
def fake_datawrapper(monkeypatch):
    monkeypatch.setenv("DATAWRAPPER_ACCESS_TOKEN", "fake-token")
    monkeypatch.setattr(requests.sessions.Session, "request", fake.fake_request)
    monkeypatch.setattr(fake, "CHARTS", {})
    monkeypatch.setattr(fake, "DATA", {})


async def test_charts_read_back_as_they_were_made():
    async with Client(transport=mcp) as client:
        for chart_type, title in (("bar", "Pears"), ("line", "Plums")):
            await client.call_tool(
                "create_chart",
                {
                    "chart_type": chart_type,
                    "data": [{"label": title, "tons": 5}],
                    "chart_config": {"title": title},
                },
            )
        await client.call_tool(
            "update_chart",
            {"chart_id": "fake1", "chart_config": {"title": "More pears"}},
        )
        first, second = [
            json.dumps(
                (await client.call_tool("get_chart", {"chart_id": chart_id})).content,
                default=str,
            )
            for chart_id in ("fake1", "fake2")
        ]

    assert "More pears" in first
    assert "Plums" in second
    assert fake.DATA["fake1"].decode().split() == ["label,tons", "Pears,5"]
