"""Create, read back, preview and delete one small chart of every type.

These tests use a real Datawrapper account and are skipped unless a token is
set. They are left out of the normal test run. Run them with:

    make live-test

Each chart is deleted afterwards, even when a step fails. The tables follow the
layouts in each chart class's description and the datawrapper docs gallery.
"""

import os
from typing import Any

import pytest
from datawrapper import get_chart
from fastmcp import Client

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.server import mcp

pytestmark = [
    pytest.mark.live,
    pytest.mark.timeout(180),
    pytest.mark.skipif(
        not os.environ.get("DATAWRAPPER_ACCESS_TOKEN"),
        reason="Set DATAWRAPPER_ACCESS_TOKEN, or use make live-test",
    ),
]

YEARS = [{"Year": str(year)} for year in (2022, 2023, 2024)]


def rows(label: str, names: list[str], **series: list[Any]) -> list[dict[str, Any]]:
    """Build rows from a label column and one list of numbers per series.

    Args:
        label: Name of the first column.
        names: The label of each row.
        **series: One list of numbers for each further column.

    Returns:
        A list of records.

    Examples:
        >>> rows("Item", ["a", "b"], Count=[1, 2])
        [{'Item': 'a', 'Count': 1}, {'Item': 'b', 'Count': 2}]
    """
    return [
        {label: name, **{column: values[i] for column, values in series.items()}}
        for i, name in enumerate(names)
    ]


MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04"]
PLACES = ["Norway", "Sweden", "Denmark"]
PARTS = ["Food", "Rent", "Travel"]
OVER_TIME = rows("Month", MONTHS, Iowa=[3.4, 3.4, 3.3, 3.5], US=[4.3, 4.4, 4.3, 4.2])
THREE_SERIES = rows("Month", MONTHS, A=[1, 2, 3, 4], B=[2, 3, 2, 3], C=[3, 1, 2, 5])
BY_PLACE = rows("Country", PLACES, Score=[7.7, 7.4, 7.6])
TWO_BY_PLACE = rows("Country", PLACES, Men=[4, 5, 6], Women=[5, 6, 7])
SHARES = rows("Part", PARTS, Share=[50, 30, 20])
# A stacked or grouped column chart has one row per layer and one column per column.
LAYERS = rows("Layer", ["Cats", "Dogs"], **{"2023": [3, 4], "2024": [5, 2]})

# What each type is given. A type missing here fails the coverage test below.
SAMPLES: dict[str, tuple[Any, dict[str, Any]]] = {
    "bar": (BY_PLACE, {}),
    "line": (OVER_TIME, {}),
    "area": (OVER_TIME, {}),
    "arrow": (rows("Country", PLACES, Before=[3, 4, 5], After=[4, 3, 7]), {}),
    "column": (rows("Year", ["2022", "2023", "2024"], Visitors=[120, 180, 150]), {}),
    "multiple_column": (THREE_SERIES, {}),
    "scatter": (rows("Country", PLACES, X=[1, 2, 3], Y=[3, 1, 2]), {}),
    "stacked_bar": (rows("Country", PLACES, A=[1, 2, 3], B=[3, 2, 1]), {}),
    "stacked_column": (LAYERS, {}),
    "grouped_bar": (TWO_BY_PLACE, {}),
    "grouped_column": (LAYERS, {}),
    "bullet_bar": (rows("Project", PLACES, Actual=[5, 8, 6], Budget=[4, 9, 6]), {}),
    "split_bar": (TWO_BY_PLACE, {}),
    "pie": (SHARES, {}),
    "donut": (SHARES, {}),
    "multiple_pie": (rows("Part", PARTS, Home=[50, 30, 20], Work=[20, 30, 50]), {}),
    "multiple_donut": (rows("Part", PARTS, Home=[50, 30, 20], Work=[20, 30, 50]), {}),
    "election_donut": (rows("Party", ["Red", "Blue", "Green"], Seats=[60, 55, 15]), {}),
    "multiple_line": (THREE_SERIES, {}),
    "dual_axis": (
        rows("Month", MONTHS, Sales=[10, 20, 15, 25], Rate=[1.5, 2.5, 2.0, 3.0]),
        {"y_columns": ["Sales"], "y2_columns": ["Rate"]},
    ),
    "waterfall": (rows("Step", ["Start", "Sales", "Costs"], Amount=[100, 40, -30]), {}),
    "dot_plot": (TWO_BY_PLACE, {}),
    "range_plot": (
        rows("Degree", ["BA", "MA", "PhD"], Women=[60, 70, 80], Men=[80, 90, 95]),
        {"start_column": "Women", "end_column": "Men"},
    ),
    "table": (rows("Country", PLACES, Score=[7.7, 7.4, 7.6]), {}),
    "choropleth_map": (
        rows("State", ["Ohio", "Texas", "Iowa"], Visits=[1, 2, 3]),
        {
            "basemap": "us-states",
            "basemap_key": "NAME",
            "key_column": "State",
            "value_column": "Visits",
        },
    ),
    "symbol_map": (
        [
            {"City": "Des Moines", "Population": 213096, "lat": 41.573, "lon": -93.610},
            {
                "City": "Cedar Rapids",
                "Population": 137904,
                "lat": 41.964,
                "lon": -91.679,
            },
        ],
        {
            "basemap": "iowa-counties",
            "latitude_column": "lat",
            "longitude_column": "lon",
            "size_column": "Population",
        },
    ),
    "locator_map": (
        [
            {"title": "Oslo", "longitude": 10.75, "latitude": 59.91},
            {"title": "Bergen", "longitude": 5.32, "latitude": 60.39},
        ],
        {},
    ),
}


def test_every_chart_type_has_a_sample():
    """A chart type added to the server needs a sample here too."""
    assert set(SAMPLES) == {chart_type.name for chart_type in CHART_TYPES}


@pytest.mark.parametrize("name", list(SAMPLES))
async def test_chart_type_works_against_datawrapper(name: str) -> None:
    """Create a chart, read it back, check it has a preview, and delete it."""
    data, config = SAMPLES[name]
    title = f"Live test: {name}"
    async with Client(transport=mcp) as client:
        created = await client.call_tool(
            "create_chart",
            {
                "data": data,
                "chart_type": name,
                "chart_config": {"title": title} | config,
            },
        )
        chart_id = created.structured_content["state"]["chart_id"]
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
