"""Tests for the fixes to years Datawrapper would draw wrong."""

from unittest.mock import AsyncMock

import pandas as pd
import pytest
from datawrapper import BarChart, DotPlot, LineChart, ScatterPlot

from datawrapper_mcp.handlers.update import update_chart
from datawrapper_mcp.label_fixes import LabelFixer

YEARS = pd.DataFrame({"Year": [1990, 2024], "value": [10, 44]})
FIRSTS = pd.DataFrame({"Country": ["Spain", "Italy"], "First": [1970, 2013]})


def types(chart):
    """Read the column types a chart was given."""
    return {f.column: f.type for f in chart.transformations.column_format.formats}


def test_a_number_column_that_comes_first_is_left_alone():
    """Marked as text, it would leave a bar chart with no bars."""
    chart = BarChart(data=pd.DataFrame({"count": [5], "fruit": ["apples"]}))

    LabelFixer(chart).fix()

    assert types(chart) == {}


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
