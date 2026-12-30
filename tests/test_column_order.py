"""Tests that label columns come first when a client moved the year columns.

JavaScript lists whole-number names first, so Claude's app turns
``{"Country": "Norway", "2015": 30}`` into ``{"2015": 30, "Country": "Norway"}``
before the server sees it.
"""

import json
from unittest.mock import patch

import pandas as pd
import pytest
from datawrapper import DotPlot
from fastmcp import Client

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.server import mcp

ROWS = [
    {"2015": 30, "2020": 36, "Country": "Norway", "Region": "North"},
    {"2015": 45, "2020": 41, "Country": "Spain", "Region": "South"},
]
ARRAYS = {name: [row[name] for row in ROWS] for name in ROWS[0]}
AS_SENT = ["2015", "2020", "Country", "Region"]
LABELS_FIRST = ["Country", "Region", "2015", "2020"]


@pytest.mark.parametrize("data", [ROWS, ARRAYS], ids=["rows", "arrays"])
def test_labels_go_back_to_the_front(data):
    table = ChartData(data).table

    assert list(table.columns) == LABELS_FIRST
    # The values move along with their column names.
    assert table.to_dict("records") == ROWS


def test_rows_with_missing_years():
    """A year missing from the first row still ends up after the labels."""
    rows = [{"2015": 30, "Country": "Norway"}, {"2020": 41, "Country": "Spain"}]

    assert list(ChartData(rows).table.columns) == ["Country", "2015", "2020"]


@pytest.mark.parametrize("data", [ROWS, ARRAYS], ids=["rows", "arrays"])
def test_json_text_keeps_its_order(data):
    assert list(ChartData(json.dumps(data)).table.columns) == AS_SENT


@pytest.mark.parametrize("suffix", ["csv", "json"])
def test_files_keep_their_order(tmp_path, suffix):
    path = tmp_path / f"data.{suffix}"
    if suffix == "csv":
        pd.DataFrame(ROWS).to_csv(path, index=False)
    else:
        path.write_text(json.dumps(ROWS))

    assert list(ChartData(str(path)).table.columns) == AS_SENT


@pytest.mark.parametrize(
    "columns",
    [
        ["2015", "2020"],
        ["Country", "2020", "2015"],
        ["Country", "2015", "Region"],
        ["007", "Country"],
        ["1.5", "Country"],
        ["-1", "Country"],
        ["2015-16", "Country"],
    ],
    ids=lambda columns: ", ".join(columns),
)
def test_other_tables_keep_their_order(columns):
    """JavaScript would not have produced these by moving a label column."""
    data = {name: [1, 2] for name in columns}

    assert list(ChartData(data).table.columns) == columns


@pytest.mark.parametrize("tool", ["create_chart", "update_chart"])
@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (ROWS, LABELS_FIRST),
        (ARRAYS, LABELS_FIRST),
        (json.dumps(ROWS), AS_SENT),
        (json.dumps(json.dumps(ROWS)), AS_SENT),
    ],
    ids=["rows", "arrays", "json text", "json text made twice"],
)
async def test_column_order_through_the_tools(tool, data, expected):
    """The server hands data over as it came, so JSON text is still told apart."""
    chart = DotPlot(title="Test")
    chart.chart_id = "abc12"
    saved = []

    def save(self, **_):
        self.chart_id = "abc12"
        saved.append(list(self.data.columns))

    arguments = {"data": data, "chart_config": {"title": "Test"}}
    arguments |= (
        {"chart_type": "dot_plot"} if tool == "create_chart" else {"chart_id": "abc12"}
    )
    handlers = "datawrapper_mcp.handlers"
    with (
        patch.object(DotPlot, "create", save),
        patch.object(DotPlot, "update", save),
        patch(f"{handlers}.update.get_chart", return_value=chart),
        patch(f"{handlers}.create.try_export_preview", return_value=None),
        patch(f"{handlers}.update.try_export_preview", return_value=None),
    ):
        async with Client(transport=mcp) as client:
            await client.call_tool(tool, arguments)

    assert saved == [expected]


async def test_null_text_means_no_new_data():
    """update_chart leaves the chart's data alone when data is the text "null"."""
    with patch("datawrapper_mcp.handlers.update.update_chart") as handler:
        handler.return_value = ({"chart_id": "abc12"}, [])
        async with Client(transport=mcp) as client:
            await client.call_tool(
                "update_chart", {"chart_id": "abc12", "data": "null"}
            )

    assert "data" not in handler.call_args.args[0]
