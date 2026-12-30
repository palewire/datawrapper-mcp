"""Handler for creating Datawrapper charts."""

import asyncio
from typing import Any

from mcp.types import ImageContent

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.errors import ConfigError
from datawrapper_mcp.folders import Folders
from datawrapper_mcp.label_checks import LabelChecker
from datawrapper_mcp.label_fixes import LabelFixer
from datawrapper_mcp.types import CreateChartArgs

from .preview import try_export_preview


async def create_chart(
    arguments: CreateChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Create a chart with full Pydantic model configuration.

    Args:
        arguments: The chart data, chart type, chart configuration, an optional
            folder path and an optional Datawrapper access token. A folder path
            that matches no folder, or several, raises a ValueError that lists
            the choices.

    Returns:
        A tuple of (metadata_dict, preview_images). The metadata has a
        "warnings" list when `chart.check()` finds likely mistakes.

    Raises:
        ConfigError: If the chart configuration is invalid.
    """
    chart_type = arguments["chart_type"]
    token = arguments.get("access_token") or None  # normalize "" → None

    # Read the data an agent sent
    data = ChartData(arguments["data"])

    # Get chart class and validate config
    chart_class: type[Any] = CHART_TYPES.get(chart_type).chart_class

    # Validate and create chart using Pydantic model
    try:
        chart = chart_class.model_validate(arguments["chart_config"])
    except Exception as e:
        raise ConfigError(e, chart_type) from e

    # Set data on chart instance
    data.apply_to(chart)

    # Stop number labels and years being drawn as something else.
    LabelFixer(chart).fix()

    # Look for likely mistakes. This never blocks the save: some charts do these
    # things on purpose, so the assistant sees the list and decides.
    warnings = [str(problem) for problem in chart.check()]
    warnings += LabelChecker(chart).warnings(warnings)

    # Find the folder before creating anything, so a bad path fails first.
    where: dict[str, int] = {}
    if arguments.get("folder"):
        folders = await asyncio.to_thread(Folders.load, token)
        where["folder_id"] = folders.find(arguments["folder"]).folder_id

    # Create chart using Pydantic instance method. Synchronous and
    # network-bound, so run it off the event loop (see export.py/preview.py).
    await asyncio.to_thread(chart.create, access_token=token, **where)

    metadata: dict[str, Any] = {
        "chart_id": chart.chart_id,
        "chart_type": chart_type,
        "title": chart.title,
        "edit_url": chart.get_editor_url(),
    }
    if warnings:
        metadata["warnings"] = warnings

    images: list[ImageContent] = []
    # When Datawrapper picks the height of a locator map, it forgets the zoom and
    # draws the whole world. So that type keeps the height it starts with.
    preview = await try_export_preview(
        chart, access_token=token, fit_height=chart_type != "locator_map"
    )
    if preview:
        images.append(preview)

    return metadata, images
