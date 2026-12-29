"""Tests for passing the library's warnings on to the agent."""

import threading
import warnings
from unittest.mock import MagicMock, patch

import pytest
from datawrapper import BarChart
from fastmcp import Client

from datawrapper_mcp.server import mcp
from datawrapper_mcp.utils import collect_warnings


class WarningChart(MagicMock):
    """A stand-in for a saved chart that warns when base_color is set."""

    def __setattr__(self, name, value):
        if name == "base_color":
            warnings.warn("base_color was ignored", UserWarning, stacklevel=2)
        super().__setattr__(name, value)


def fake_create(chart, access_token=None):
    """Give the chart an ID, as creating it on Datawrapper would."""
    chart.chart_id = "abc123"


@pytest.fixture
def no_network():
    """Stop create_chart from calling Datawrapper, but use the real BarChart."""
    with (
        patch.object(BarChart, "create", autospec=True, side_effect=fake_create),
        patch("datawrapper_mcp.handlers.create.try_export_preview", return_value=None),
    ):
        yield


async def create_bar_chart(config):
    """Create a bar chart through the full server and return the result."""
    async with Client(transport=mcp) as client:
        return await client.call_tool(
            "create_chart",
            {
                "data": [{"name": "a", "value": 1}],
                "chart_type": "bar",
                "chart_config": config,
            },
        )


async def test_create_reports_a_misspelled_setting(no_network):
    # Twice, because Python normally shows a repeated warning only once.
    for _ in range(2):
        result = await create_bar_chart({"title": "Test", "sort_bar": True})

        text = result.content[0].text
        assert text.startswith("Chart 'Test' created")
        assert text.count("unrecognized field(s): sort_bar") == 1
        assert "sort_bar" in str(result.structured_content["state"]["warnings"])


async def test_create_without_mistakes_has_no_warnings(no_network):
    result = await create_bar_chart({"title": "Test", "sort_bars": True})

    assert "Warnings" not in result.content[0].text
    assert result.structured_content["state"]["warnings"] == []


async def test_update_reports_warnings():
    chart = WarningChart()
    chart.chart_id = "abc123"
    chart.title = "Test"
    chart.model_fields = {}
    chart.get_editor_url.return_value = "https://example.com"

    with (
        patch("datawrapper_mcp.handlers.update.get_chart", return_value=chart),
        patch("datawrapper_mcp.handlers.update.try_export_preview", return_value=None),
    ):
        async with Client(transport=mcp) as client:
            result = await client.call_tool(
                "update_chart",
                {"chart_id": "abc123", "chart_config": {"base_color": "#ff0000"}},
            )

    assert "- base_color was ignored" in result.content[0].text
    assert result.structured_content["state"]["warnings"] == ["base_color was ignored"]


def test_collect_warnings_leaves_other_threads_and_kinds_alone(monkeypatch):
    """One person's result must not include warnings about another's chart."""
    shown = []
    with warnings.catch_warnings():
        # Python hides deprecation warnings by default, so ask for them.
        warnings.simplefilter("always")
        monkeypatch.setattr(
            warnings, "showwarning", lambda message, *_: shown.append(str(message))
        )
        with collect_warnings() as messages:
            other = threading.Thread(target=warnings.warn, args=("someone else's",))
            other.start()
            other.join()
            warnings.warn("old function", DeprecationWarning, stacklevel=1)
            warnings.warn("mine", stacklevel=1)
            warnings.warn("mine", stacklevel=1)  # A repeat is listed once.

    assert messages == ["mine"]
    assert shown == ["someone else's", "old function"]
