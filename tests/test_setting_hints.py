"""Tests for the suggestions given when a setting does not exist."""

import pytest

from datawrapper_mcp.errors import ConfigError
from datawrapper_mcp.handlers.create import create_chart
from datawrapper_mcp.handlers.schema import ChartSettings

CASES = [
    ("bar", "source", "Did you mean 'source_name'?"),
    ("bar", "subtitle", "Did you mean 'intro'?"),
    ("column", "description", "Did you mean 'intro'?"),
    ("line", "axes", "no setting for axis titles"),
    ("column", "value-label-format", "Did you mean 'value_labels_format'?"),
    ("column", "axis-label-format", "Did you mean 'y_grid_format'?"),
    ("scatter", "axis-label-format", "Did you mean 'y_format'?"),
]


@pytest.mark.parametrize(("chart_type", "name", "hint"), CASES)
async def test_create_chart_suggests_the_right_setting(chart_type, name, hint):
    """An unknown setting is answered with what was most likely meant."""
    with pytest.raises(ConfigError) as exc_info:
        await create_chart(
            {
                "data": [{"a": 1}],
                "chart_type": chart_type,
                "chart_config": {name: "x"},
            }
        )

    error = exc_info.value
    assert f"has no setting '{name}'. " in str(error)
    assert hint in str(error)
    assert "source_url" not in str(error)


async def test_the_next_call_names_the_better_setting():
    """The settings to look up follow the better suggestion."""
    with pytest.raises(ConfigError) as exc_info:
        await create_chart(
            {
                "data": [{"a": 1}],
                "chart_type": "bar",
                "chart_config": {"source": "x", "subtitle": "y"},
            }
        )

    assert exc_info.value.settings == ["source_name", "intro"]


def test_hints_are_fixed_when_the_chart_type_is_not_known():
    """update_chart does not say the chart type; the class name is enough."""
    error = ConfigError(
        ValueError("BarChart has no setting 'subtitle'. Did you mean 'title'?")
    )

    assert error.problems == [
        "BarChart has no setting 'subtitle'. Did you mean 'intro'?"
    ]


@pytest.mark.parametrize(("chart_type", "name", "hint"), CASES)
def test_schema_lookup_suggests_the_right_setting(chart_type, name, hint):
    """get_chart_schema gives the same suggestions as create_chart."""
    with pytest.raises(ValueError, match="Unknown settings") as exc_info:
        ChartSettings(chart_type).details([name])

    assert hint.removeprefix("Did you mean ").rstrip("?.") in str(exc_info.value)
