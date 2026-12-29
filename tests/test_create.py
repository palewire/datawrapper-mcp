"""Tests for the create_chart handler's own error handling."""

from unittest.mock import MagicMock, patch

import pytest

from datawrapper_mcp.config import CHART_TYPES, ChartType
from datawrapper_mcp.handlers.create import create_chart


async def test_invalid_chart_config_raises_helpful_value_error():
    """An invalid chart_config should surface a ValueError with guidance,
    not the raw Pydantic validation error."""
    mock_class = MagicMock()
    mock_class.model_validate.side_effect = ValueError("bad field: nope")

    with patch.object(
        CHART_TYPES, "get", return_value=ChartType("bar", mock_class, "Bars")
    ):
        with pytest.raises(ValueError, match="Invalid chart configuration") as exc_info:
            await create_chart(
                {
                    "data": [{"a": 1}],
                    "chart_type": "bar",
                    "chart_config": {"nope": True},
                }
            )

    assert "get_chart_schema" in str(exc_info.value)
    assert "bar" in str(exc_info.value)


@pytest.mark.parametrize(
    ("config", "line"),
    [
        ({"sort_bar": True}, "Did you mean 'sort_bars'"),
        ({"title": 5}, "\n- title: "),
    ],
)
async def test_bad_settings_are_named_with_the_next_call(config, line):
    """A bad setting is named on its own line, and the next call is spelled out."""
    with pytest.raises(ValueError, match="Invalid chart configuration") as exc_info:
        await create_chart(
            {"data": [{"a": 1}], "chart_type": "bar", "chart_config": config}
        )

    message = str(exc_info.value)
    assert line in message
    assert "get_chart_schema(chart_type='bar'" in message


async def test_next_call_names_only_settings_the_schema_lookup_accepts():
    """A typo inside a nested setting is not passed on as a setting to look up."""
    with pytest.raises(ValueError, match="Invalid chart configuration") as exc_info:
        await create_chart(
            {
                "data": [{"a": 1}],
                "chart_type": "line",
                "chart_config": {"lines": [{"column": "a", "wdth": "style1"}]},
            }
        )

    message = str(exc_info.value)
    assert "Did you mean 'width'" in message
    assert message.endswith("Next: call get_chart_schema(chart_type='line')")


async def test_an_alias_is_reported_by_its_python_name():
    """A value error under "sort-bars" is looked up as sort_bars."""
    with pytest.raises(ValueError, match="Invalid chart configuration") as exc_info:
        await create_chart(
            {
                "data": [{"a": 1}],
                "chart_type": "bar",
                "chart_config": {"sort-bars": "x"},
            }
        )

    assert "settings=['sort_bars']" in str(exc_info.value)
