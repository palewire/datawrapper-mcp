"""Tests for the table and map chart types, without calling Datawrapper."""

from unittest.mock import patch

import pandas as pd
import pytest
from datawrapper import ChoroplethMap, LocatorMap, SymbolMap, TableChart
from fastmcp import Client
from fastmcp.exceptions import ToolError

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.server import mcp

created = []


def fake_create(chart, access_token=None):
    """Give the chart an ID, as creating it on Datawrapper would."""
    chart.chart_id = "abc123"
    created.append(chart)


@pytest.fixture
def no_network():
    """Stop create_chart from calling Datawrapper, but use the real classes."""
    created.clear()
    with (
        patch.object(TableChart, "create", autospec=True, side_effect=fake_create),
        patch.object(ChoroplethMap, "create", autospec=True, side_effect=fake_create),
        patch.object(SymbolMap, "create", autospec=True, side_effect=fake_create),
        patch.object(LocatorMap, "create", autospec=True, side_effect=fake_create),
        patch("datawrapper_mcp.handlers.create.try_export_preview", return_value=None),
    ):
        yield


async def create(chart_type, data, config):
    """Create a chart through the full server and return the result."""
    async with Client(transport=mcp) as client:
        return await client.call_tool(
            "create_chart",
            {"data": data, "chart_type": chart_type, "chart_config": config},
        )


@pytest.mark.parametrize(
    ("chart_type", "config"),
    [
        ("table", {"title": "Sales"}),
        ("choropleth_map", {"title": "Turnout", "basemap": "usa-states"}),
        ("symbol_map", {"title": "Cities", "basemap": "world-2023"}),
    ],
)
async def test_table_and_data_maps_are_created(no_network, chart_type, config):
    result = await create(chart_type, [{"name": "a", "value": 1}], config)

    assert "created (ID: abc123)" in result.content[0].text


async def test_locator_map_turns_each_row_into_a_pin(no_network):
    data = [
        {"title": "Oslo", "longitude": 10.75, "latitude": 59.91},
        {"title": "Bergen", "longitude": 5.32, "latitude": 60.39},
    ]
    await create("locator_map", data, {"title": "Cities"})

    assert [marker.title for marker in created[0].markers] == ["Oslo", "Bergen"]


async def test_locator_map_without_place_columns_says_what_is_needed(no_network):
    with pytest.raises(ToolError, match="'longitude' and 'latitude'"):
        await create("locator_map", [{"name": "a", "value": 1}], {"title": "Cities"})


def test_updating_a_locator_map_replaces_its_pins():
    """Update rows replace the pins a chart already has; create keeps config pins."""
    pins = pd.DataFrame({"title": ["Oslo"], "longitude": [10.75], "latitude": [59.91]})
    rows = pd.DataFrame({"title": ["Bergen"], "longitude": [5.32], "latitude": [60.39]})

    chart = LocatorMap()
    ChartData(pins.to_dict("records")).apply_to(chart)
    ChartData(rows.to_dict("records")).apply_to(chart)
    assert [marker.title for marker in chart.markers] == ["Oslo"]

    ChartData(rows.to_dict("records")).apply_to(chart, replace=True)
    assert [marker.title for marker in chart.markers] == ["Bergen"]
