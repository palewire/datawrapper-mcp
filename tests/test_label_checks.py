"""Tests for the extra checks on labels."""

import pandas as pd
import pytest
from datawrapper import BarChart, LineChart, PieChart, ScatterPlot

from datawrapper_mcp.label_checks import LabelChecker

SHARES = pd.DataFrame({"Country": ["UK", "Spain"], "Share": [0.57, 1], "Links": [9, 4]})


@pytest.mark.parametrize("bar_column", [None, "Share"])
def test_a_count_column_does_not_hide_shares(bar_column):
    """A bar chart draws one column, so the others do not matter."""
    config = {"value_label_format": "0%"}
    if bar_column:
        config["bar_column"] = bar_column
    chart = BarChart.model_validate(config)
    chart.data = SHARES

    (warning,) = LabelChecker(chart).warnings()

    assert warning.startswith("value_label_format:")
    assert '"Share"' in warning


def test_no_warning_when_the_drawn_column_is_a_count():
    """Shares the chart does not draw are not formatted."""
    chart = BarChart(data=SHARES, bar_column="Links", value_label_format="0%")

    assert LabelChecker(chart).warnings() == []


def test_line_chart_grid_format():
    """Every series of a line chart is checked."""
    data = pd.DataFrame({"Year": [2020, 2021], "Count": [5, 6], "Share": [0.2, 0.3]})
    chart = LineChart(data=data, y_grid_format="0.0%")

    assert LabelChecker(chart).warnings()[0].startswith("y_grid_format:")


def test_scatter_axes_use_their_own_column():
    """Only the axis that holds shares is reported."""
    data = pd.DataFrame({"a": [0.5, 0.25], "b": [40, 50]})
    chart = ScatterPlot(
        data=data, x_column="a", y_column="b", x_format="0%", y_format="0%"
    )

    (warning,) = LabelChecker(chart).warnings()

    assert warning.startswith("x_format:")


def test_percentages_and_pies_are_left_alone():
    """Numbers already in percent, and charts that work out shares, are fine."""
    percentages = pd.DataFrame({"City": ["Rome"], "Share": [57.4]})
    shares = pd.DataFrame({"City": ["Rome"], "Share": [0.574]})

    assert not LabelChecker(
        BarChart(data=percentages, value_label_format="0%")
    ).warnings()
    assert not LabelChecker(PieChart(data=shares, value_label_format="0%")).warnings()


def test_a_setting_already_reported_is_not_repeated():
    """The library's own warning is enough."""
    chart = BarChart(data=SHARES, value_label_format="0%")

    assert not LabelChecker(chart).warnings(['value_label_format: "0%" ...'])
