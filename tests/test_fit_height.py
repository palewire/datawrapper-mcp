"""Charts that size their own height get a new one when they change."""

from unittest.mock import patch

import pytest

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.handlers.update import update_chart


@pytest.mark.parametrize(("name", "fit"), [("bar", True), ("column", False)])
async def test_update_refits_only_charts_that_size_their_own_height(
    mock_chart, name, fit
):
    """A bar chart is refit after an update; a column chart keeps its height."""
    mock_chart.sizes_own_height = CHART_TYPES.get(name).chart_class.sizes_own_height
    with (
        patch("datawrapper_mcp.handlers.update.get_chart", return_value=mock_chart),
        patch(
            "datawrapper_mcp.handlers.update.try_export_preview", return_value=None
        ) as mock_preview,
    ):
        await update_chart({"chart_id": "abc12", "chart_config": {"title": "New"}})

    assert mock_preview.call_args.kwargs["fit_height"] is fit
