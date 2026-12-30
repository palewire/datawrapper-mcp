"""Likely mistakes found by chart.check() are reported, and never block a save."""

from unittest.mock import patch

from datawrapper import BarChart

from datawrapper_mcp.handlers.create import create_chart
from datawrapper_mcp.handlers.update import update_chart
from datawrapper_mcp.tools._common import warnings_text

DATA = [{"Year": "2024", "Bus": 5}, {"Year": "2025", "Bus": 6}]


async def _create(config):
    """Create a bar chart with the network and preview turned off."""
    with (
        patch.object(BarChart, "create"),
        patch.object(BarChart, "get_editor_url", return_value="url"),
        patch("datawrapper_mcp.handlers.create.try_export_preview", return_value=None),
    ):
        metadata, _ = await create_chart(
            {"data": DATA, "chart_type": "bar", "chart_config": config}
        )
    return metadata


async def test_create_reports_a_color_for_a_name_not_in_the_data():
    """A misspelled series name comes back as a warning, and the chart is saved."""
    metadata = await _create({"color_category": {"bus": "#c71e1d"}})

    assert len(metadata["warnings"]) == 1
    assert 'Did you mean "Bus"?' in metadata["warnings"][0]


async def test_create_has_no_warnings_key_when_all_is_well():
    """A clean chart adds nothing to the reply."""
    metadata = await _create({"color_category": {"Bus": "#c71e1d"}})

    assert "warnings" not in metadata


async def test_update_reports_a_mistake_and_still_saves(mock_chart):
    """The update goes ahead, with the warning in the reply."""
    mock_chart.check.return_value = ["color_category: oops"]
    with (
        patch("datawrapper_mcp.handlers.update.get_chart", return_value=mock_chart),
        patch("datawrapper_mcp.handlers.update.try_export_preview", return_value=None),
    ):
        metadata, _ = await update_chart(
            {"chart_id": "abc12", "chart_config": {"title": "New"}}
        )

    mock_chart.update.assert_called_once()
    assert metadata["warnings"] == ["color_category: oops"]


def test_warnings_text_lists_each_warning_and_says_the_chart_was_saved():
    """The reply tells the assistant what to do about the list."""
    text = warnings_text({"warnings": ["a: one", "b: two"]})

    assert "was saved" in text
    assert "update_chart" in text
    assert "- a: one\n- b: two" in text


def test_warnings_text_is_empty_without_warnings():
    """Nothing is added to a clean reply."""
    assert warnings_text({}) == ""
