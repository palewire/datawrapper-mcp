"""Tests for chart type conversion in get_chart_info handler."""

import json
from unittest.mock import MagicMock, patch

import pytest

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.handlers.retrieve import get_chart_info

NAMES = [chart_type.name for chart_type in CHART_TYPES]


@pytest.mark.parametrize(
    "simplified_name,api_type",
    [
        ("bar", "d3-bars"),
        ("stacked_bar", "d3-bars-stacked"),
        ("arrow", "d3-arrow-plot"),
        ("column", "column-chart"),
        ("multiple_column", "multiple-columns"),
        ("area", "d3-area"),
        ("line", "d3-lines"),
        ("scatter", "d3-scatter-plot"),
        ("bullet_bar", "d3-bars-bullet"),
        ("donut", "d3-donuts"),
        ("dot_plot", "d3-dot-plot"),
        ("dual_axis", "dual-axis"),
        ("election_donut", "election-donut-chart"),
        ("grouped_bar", "d3-bars-grouped"),
        ("grouped_column", "grouped-column-chart"),
        ("multiple_donut", "d3-multiple-donuts"),
        ("multiple_line", "multiple-lines"),
        ("multiple_pie", "d3-multiple-pies"),
        ("pie", "d3-pies"),
        ("range_plot", "d3-range-plot"),
        ("split_bar", "d3-bars-split"),
        ("stacked_column", "stacked-column-chart"),
        ("waterfall", "waterfall"),
        ("table", "tables"),
        ("choropleth_map", "d3-maps-choropleth"),
        ("symbol_map", "d3-maps-symbols"),
        ("locator_map", "locator-map"),
    ],
)
async def test_get_chart_info_returns_simplified_type(simplified_name, api_type):
    """Test that get_chart_info converts API types to simplified names."""
    # Get the chart class for this type
    chart_class = CHART_TYPES.get(simplified_name).chart_class

    # Create a mock chart instance
    mock_chart = MagicMock(spec=chart_class)
    mock_chart.chart_id = "test123"
    mock_chart.title = "Test Chart"
    mock_chart.chart_type = api_type  # This is the API type
    mock_chart.get_public_url.return_value = "https://datawrapper.dwcdn.net/test123/"
    mock_chart.get_editor_url.return_value = (
        "https://app.datawrapper.de/chart/test123/visualize"
    )

    # Mock model_dump to return a simple config
    mock_chart.model_dump.return_value = {
        "title": "Test Chart",
        "data": None,
    }

    # Mock get_chart to return our mock
    with patch("datawrapper_mcp.handlers.retrieve.get_chart", return_value=mock_chart):
        result = await get_chart_info({"chart_id": "test123"})

    # Parse the JSON response
    response_data = json.loads(result[0].text)

    # Verify the type field contains the simplified name, not the API type
    assert response_data["type"] == simplified_name
    if simplified_name != api_type:  # waterfall uses the same name for both
        assert response_data["type"] != api_type
    assert response_data["chart_id"] == "test123"
    assert response_data["title"] == "Test Chart"


async def test_get_chart_info_handles_unknown_type():
    """Test that get_chart_info handles unknown API types gracefully."""
    # Create a mock chart with an unknown type
    mock_chart = MagicMock()
    mock_chart.chart_id = "test123"
    mock_chart.title = "Test Chart"
    mock_chart.chart_type = "unknown-chart-type"  # Not in our mapping
    mock_chart.get_public_url.return_value = "https://datawrapper.dwcdn.net/test123/"
    mock_chart.get_editor_url.return_value = (
        "https://app.datawrapper.de/chart/test123/visualize"
    )
    mock_chart.model_dump.return_value = {
        "title": "Test Chart",
        "data": None,
    }

    with patch("datawrapper_mcp.handlers.retrieve.get_chart", return_value=mock_chart):
        result = await get_chart_info({"chart_id": "test123"})

    response_data = json.loads(result[0].text)

    # Should fall back to the original API type
    assert response_data["type"] == "unknown-chart-type"


def test_api_ids_are_unique():
    """Test that each Datawrapper type ID belongs to exactly one chart type."""
    api_ids = [chart_type.api_id for chart_type in CHART_TYPES]

    assert len(api_ids) == len(set(api_ids)), "Duplicate API types"


@pytest.mark.parametrize("simplified_name", NAMES)
def test_api_type_matches_chart_class(simplified_name):
    """Each chart class's own API type must map back to its simplified name."""
    api_type = CHART_TYPES.get(simplified_name).api_id

    assert CHART_TYPES.from_api_id(api_type).name == simplified_name


@pytest.mark.parametrize("simplified_name", NAMES)
def test_chart_class_validates_a_title_only_config(simplified_name):
    """Every registered chart class accepts a minimal config and has a schema."""
    chart_class = CHART_TYPES.get(simplified_name).chart_class

    chart = chart_class.model_validate({"title": "Test"})

    assert chart.title == "Test"
    assert chart_class.model_json_schema()["properties"]


@pytest.mark.parametrize("simplified_name", NAMES)
def test_every_chart_type_has_a_description_from_the_library(simplified_name):
    """Each type is described by its library docstring, never left blank."""
    description = CHART_TYPES.get(simplified_name).description

    assert description.endswith(".")
    assert len(description) > 20
