"""Create, read back, preview and delete one small chart of every type.

These tests use a real Datawrapper account and are skipped unless a token is
set. They are left out of the normal test run. Run them with:

    make live-test

Each chart is deleted afterwards, even when a step fails. The data is
the sample that get_chart_schema shows agents for that type.
"""

import os

import pytest
from datawrapper import get_chart
from fastmcp import Client

from datawrapper_mcp.config import CHART_TYPES, ChartType
from datawrapper_mcp.server import mcp

pytestmark = [
    pytest.mark.live,
    pytest.mark.timeout(180),
    pytest.mark.skipif(
        not os.environ.get("DATAWRAPPER_ACCESS_TOKEN"),
        reason="Set DATAWRAPPER_ACCESS_TOKEN, or use make live-test",
    ),
]


@pytest.mark.parametrize(
    "chart_type", list(CHART_TYPES), ids=lambda chart_type: chart_type.name
)
async def test_chart_type_works_against_datawrapper(chart_type: ChartType) -> None:
    """Create a chart, read it back, check it has a preview, and delete it."""
    name, sample = chart_type.name, chart_type.sample
    title = f"Live test: {name}"
    async with Client(transport=mcp) as client:
        created = await client.call_tool(
            "create_chart",
            {
                "data": sample.data,
                "chart_type": name,
                "chart_config": {"title": title} | sample.chart_config,
            },
        )
        chart_id = created.content[0].text.partition("(ID: ")[2].partition(")")[0]
        try:
            read = await client.call_tool("get_chart", {"chart_id": chart_id})
            assert f'"type": "{name}"' in read.content[0].text
            assert title in read.content[0].text
            assert any(item.type == "image" for item in created.content), (
                "Datawrapper made the chart but no PNG preview came back"
            )
            if name == "choropleth_map":
                # Datawrapper accepts a map whose regions match nothing, so ask.
                report = get_chart(chart_id).check_regions()
                assert report.unmatched_rows == []
                assert report.repeated_keys == []
        finally:
            await client.call_tool("delete_chart", {"chart_id": chart_id})
