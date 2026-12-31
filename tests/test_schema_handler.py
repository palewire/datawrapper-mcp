"""Tests for the get_chart_schema handler function."""

import json
from typing import Any, get_args

import pytest
from pydantic import BaseModel

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.handlers.schema import ChartSettings, get_chart_schema
from datawrapper_mcp.samples import SAMPLES

NAMES = [chart_type.name for chart_type in CHART_TYPES]


async def test_get_chart_schema_returns_text_content():
    """Test that get_chart_schema returns a list with one TextContent."""
    result = await get_chart_schema({"chart_type": "bar"})

    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0].type == "text"
    assert isinstance(result[0].text, str)


async def test_get_chart_schema_returns_valid_json():
    """Test that get_chart_schema returns valid JSON."""
    result = await get_chart_schema({"chart_type": "bar"})

    # Should be parseable as JSON
    data = json.loads(result[0].text)
    assert isinstance(data, dict)


async def test_get_chart_schema_response_structure():
    """Test that response has expected structure."""
    result = await get_chart_schema({"chart_type": "column"})
    data = json.loads(result[0].text)

    # Check all expected keys are present
    assert "chart_type" in data
    assert "class_name" in data
    assert "settings" in data
    assert "usage" in data

    # Check values
    assert data["chart_type"] == "column"
    assert data["class_name"] == "ColumnChart"
    assert isinstance(data["settings"], dict)
    assert isinstance(data["usage"], str)
    assert "create_chart" in data["usage"].lower()


async def test_get_chart_schema_json_serializable():
    """Test that the entire result is JSON serializable (no DataFrame errors)."""
    result = await get_chart_schema({"chart_type": "line"})

    # This should not raise "Object of type DataFrame is not JSON serializable"
    json_str = result[0].text
    data = json.loads(json_str)

    # Re-serialize to ensure everything is serializable
    json.dumps(data)  # Should not raise


@pytest.mark.parametrize(
    "chart_type,expected_class",
    [
        ("bar", "BarChart"),
        ("line", "LineChart"),
        ("area", "AreaChart"),
        ("arrow", "ArrowChart"),
        ("column", "ColumnChart"),
        ("multiple_column", "MultipleColumnChart"),
        ("scatter", "ScatterPlot"),
        ("stacked_bar", "StackedBarChart"),
    ],
)
async def test_get_chart_schema_all_chart_types(chart_type, expected_class):
    """Test that get_chart_schema works for all supported chart types."""
    result = await get_chart_schema({"chart_type": chart_type})
    data = json.loads(result[0].text)

    assert data["chart_type"] == chart_type
    assert data["class_name"] == expected_class
    assert data["settings"]["title"].startswith("string. ")


async def test_get_chart_schema_invalid_chart_type():
    """An unknown chart type raises a helpful ValueError, not a raw KeyError."""
    with pytest.raises(ValueError, match="Unknown chart_type") as exc_info:
        await get_chart_schema({"chart_type": "invalid_type"})

    assert "Valid chart types" in str(exc_info.value)


async def test_get_chart_schema_invalid_chart_type_suggests_close_match():
    """A near-miss chart type gets a "did you mean" suggestion."""
    with pytest.raises(ValueError, match="Did you mean: stacked_bar") as exc_info:
        await get_chart_schema({"chart_type": "stackedbar"})

    assert "stacked_bar" in str(exc_info.value)


async def test_get_chart_schema_missing_chart_type():
    """Test that missing chart_type argument raises KeyError."""
    with pytest.raises(KeyError):
        await get_chart_schema({})


async def test_short_list_covers_every_setting_by_python_name():
    """The short list has every setting, under the name used in Python."""
    result = await get_chart_schema({"chart_type": "bar"})
    settings = json.loads(result[0].text)["settings"]

    assert set(settings) == set(CHART_TYPES.get("bar").chart_class.model_fields)
    assert "sort_bars" in settings
    assert "sort-bars" not in settings


async def test_short_list_describes_kinds_of_values():
    """The short list spells out small choices and names nested objects."""
    line = ChartSettings("line").summary()
    bar = ChartSettings("bar").summary()

    assert line["lines"].startswith("list of Line. ")
    assert line["scale_y"].startswith('"linear" | "log". ')
    assert line["x_grid_format"].startswith("DateFormat | NumberFormat | string. ")
    assert bar["label_alignment"].startswith('"left" | "right". ')


@pytest.mark.parametrize("chart_type", NAMES)
async def test_short_list_stays_short(chart_type):
    """The first answer an agent gets should not fill up its context."""
    result = await get_chart_schema({"chart_type": chart_type})

    assert len(result[0].text) < 15_000


async def test_details_include_only_what_was_asked_for():
    """Named settings come with the nested objects they use and no others."""
    result = await get_chart_schema({"chart_type": "line", "settings": ["lines"]})
    schema = json.loads(result[0].text)["schema"]

    assert list(schema["properties"]) == ["lines"]
    assert "column" in schema["$defs"]["Line"]["properties"]
    # Line refers to LineWidth, so it is needed too.
    assert "style2" in schema["$defs"]["LineWidth"]["enum"]
    assert "Transform" not in schema["$defs"]


async def test_details_of_a_simple_setting_have_no_definitions():
    """A plain setting comes with its default and nothing else."""
    result = await get_chart_schema({"chart_type": "bar", "settings": ["hide_title"]})
    schema = json.loads(result[0].text)["schema"]

    assert "$defs" not in schema
    assert schema["properties"]["hide_title"]["default"] is False


async def test_details_drop_made_up_titles_but_keep_title_settings():
    """Settings called "title" stay. Titles that repeat the name go."""
    result = await get_chart_schema(
        {"chart_type": "line", "settings": ["title", "lines"]}
    )
    schema = json.loads(result[0].text)["schema"]

    assert "title" not in schema["properties"]["title"]
    assert schema["properties"]["title"]["type"] == "string"
    assert "title" in schema["$defs"]["Line"]["properties"]
    assert "title" not in schema["$defs"]["Line"]


@pytest.mark.parametrize("chart_type", NAMES)
async def test_details_of_every_setting(chart_type):
    """Every setting of every chart type can be looked up."""
    names = list(CHART_TYPES.get(chart_type).chart_class.model_fields)
    result = await get_chart_schema({"chart_type": chart_type, "settings": names})
    text = result[0].text

    assert list(json.loads(text)["schema"]["properties"]) == names
    assert "\n" not in text


async def test_unknown_setting_suggests_the_right_name():
    """A misspelled setting gets a suggestion."""
    with pytest.raises(ValueError, match="did you mean 'sort_bars'") as exc_info:
        await get_chart_schema(
            {"chart_type": "bar", "settings": ["sort-bars", "zzzzzz"]}
        )

    assert "'zzzzzz'." in str(exc_info.value)


def _models_in(annotation: Any, found: set[type[BaseModel]]) -> set[type[BaseModel]]:
    """Collect a model and every model nested inside its fields."""
    is_model = isinstance(annotation, type) and issubclass(annotation, BaseModel)
    if is_model and annotation not in found:
        found.add(annotation)
        for field in annotation.model_fields.values():
            _models_in(field.annotation, found)
    for part in get_args(annotation):
        _models_in(part, found)
    return found


@pytest.mark.parametrize("chart_type", NAMES)
def test_library_accepts_the_python_names_we_show(chart_type):
    """Every chart class and nested object takes Python names, not only
    Datawrapper's own names, which is what makes our short list correct."""
    for model in _models_in(CHART_TYPES.get(chart_type).chart_class, set()):
        has_other_names = any(
            field.alias and field.alias != name
            for name, field in model.model_fields.items()
        )
        assert not has_other_names or model.model_config.get("populate_by_name"), (
            f"{model.__name__} only accepts Datawrapper's own names"
        )


def test_every_chart_type_has_a_sample():
    """A chart type added to the server needs a sample, and no sample is left over."""
    assert set(SAMPLES) == set(NAMES)


@pytest.mark.parametrize("chart_type", CHART_TYPES, ids=lambda item: item.name)
async def test_short_list_shows_the_data_layout_and_a_sample(chart_type):
    """The first answer says how to lay out the data and gives a working table."""
    result = await get_chart_schema({"chart_type": chart_type.name})
    answer = json.loads(result[0].text)

    assert answer["data"], "The library's description has no Data: paragraph"
    assert answer["data"] == chart_type.data_note
    assert answer["sample"]["data"] == chart_type.sample.data
    assert answer["sample"].get("chart_config", {}) == chart_type.sample.chart_config


@pytest.mark.parametrize("chart_type", CHART_TYPES, ids=lambda item: item.name)
def test_sample_makes_a_valid_chart(chart_type):
    """Each sample is accepted, and its settings name columns that it has."""
    sample = chart_type.sample
    chart = chart_type.chart_class.model_validate(
        {"title": "Sample"} | sample.chart_config
    )
    ChartData(sample.data).apply_to(chart)
    chart.serialize_model()

    for setting, value in sample.chart_config.items():
        if setting.endswith(("_column", "_columns")):
            names = value if isinstance(value, list) else [value]
            assert set(names) <= set(sample.data)


@pytest.mark.parametrize(("name", "tipped"), [("bar", True), ("line", False)])
def test_the_number_label_tip_is_only_for_charts_with_row_labels(name, tipped):
    """A line chart's first column is an axis, not a set of labels."""
    assert ('get_guide("data")' in CHART_TYPES.get(name).data_tip) is tipped
