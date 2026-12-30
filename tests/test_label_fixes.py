"""Tests for the fixes to labels Datawrapper would draw wrong."""

from unittest.mock import AsyncMock

import pandas as pd
import pytest
from datawrapper import (
    BarChart,
    ColumnChart,
    DotPlot,
    LineChart,
    ScatterPlot,
    TableChart,
)

from datawrapper_mcp.handlers.update import update_chart
from datawrapper_mcp.label_fixes import LabelFixer

DIGITS = pd.DataFrame({"Digit": ["0", "1"], "Difference": [-41, 26]})
YEARS = pd.DataFrame({"Year": [1990, 2024], "value": [10, 44]})
FIRSTS = pd.DataFrame({"Country": ["Spain", "Italy"], "First": [1970, 2013]})


def types(chart):
    """Read the column types a chart was given."""
    return {f.column: f.type for f in chart.transformations.column_format.formats}


@pytest.mark.parametrize("chart_class", [BarChart, ColumnChart])
def test_number_labels_are_marked_as_text(chart_class):
    """Otherwise the rows are labeled A, B, C."""
    chart = chart_class(data=DIGITS)

    LabelFixer(chart).fix()

    assert types(chart) == {"Digit": "text"}
    sent = chart.serialize_model()["metadata"]["data"]["column-format"]
    assert sent["Digit"]["type"] == "text"


@pytest.mark.parametrize("chart_class", [TableChart, LineChart])
def test_tables_and_number_axes_keep_their_numbers(chart_class):
    """Their first column is not a set of row labels."""
    chart = chart_class(data=DIGITS)

    LabelFixer(chart).fix()

    assert types(chart) == {}


def test_year_labels_and_a_chosen_type_are_left_alone():
    """Years draw correctly, and what the caller chose wins."""
    years = BarChart(data=YEARS)
    chosen = BarChart(
        data=DIGITS,
        transformations={"column_format": [{"column": "Digit", "type": "number"}]},
    )

    LabelFixer(years).fix()
    LabelFixer(chosen).fix()

    assert types(years) == {}
    assert types(chosen) == {"Digit": "number"}


@pytest.mark.parametrize("number_format", ["0", "0,0.00"])
def test_number_format_on_a_year_axis_becomes_a_year_format(number_format):
    """A number format would be drawn as its own text."""
    chart = LineChart(data=YEARS, x_grid_format=number_format)

    LabelFixer(chart).fix()

    assert chart.x_grid_format == "YYYY"


def test_year_axis_formats_that_work_are_kept():
    """Date formats and axes that are not years are untouched."""
    dated = LineChart(data=YEARS, x_grid_format="YY")
    counts = ScatterPlot(
        data=pd.DataFrame({"a": [5, 9], "b": [1, 2]}),
        x_column="a",
        y_column="b",
        x_format="0",
    )

    LabelFixer(dated).fix()
    LabelFixer(counts).fix()

    assert dated.x_grid_format == "YY"
    assert counts.x_format == "0"


@pytest.mark.parametrize("config", [{}, {"axis_label_format": "0"}])
def test_years_on_a_dot_plot_are_read_as_numbers(config):
    """Otherwise the axis reads "0,0.00"."""
    chart = DotPlot.model_validate(config)
    chart.data = FIRSTS

    LabelFixer(chart).fix()

    assert types(chart) == {"First": "number"}
    assert chart.axis_label_format == "0"
    assert chart.value_label_format == "0"


def test_a_year_format_on_a_dot_plot_is_kept():
    """The caller asked for dates."""
    chart = DotPlot(data=FIRSTS, axis_label_format="YYYY")

    LabelFixer(chart).fix()

    assert types(chart) == {}


async def test_an_update_of_settings_alone_is_fixed_too(monkeypatch):
    """The rows the chart already has are enough to see the years."""
    chart = LineChart(data=YEARS.copy())
    object.__setattr__(chart, "chart_id", "abc12")
    monkeypatch.setattr(
        "datawrapper_mcp.handlers.update.get_chart", lambda *a, **k: chart
    )
    monkeypatch.setattr(LineChart, "update", lambda *a, **k: None)
    monkeypatch.setattr(
        "datawrapper_mcp.handlers.update.try_export_preview", AsyncMock()
    )

    await update_chart({"chart_id": "abc12", "chart_config": {"x_grid_format": "0"}})

    assert chart.x_grid_format == "YYYY"
