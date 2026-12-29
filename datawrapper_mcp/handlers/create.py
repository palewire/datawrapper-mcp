"""Handler for creating Datawrapper charts."""

import asyncio
from typing import Any

from mcp.types import ImageContent

from datawrapper_mcp.config import resolve_chart_type
from datawrapper_mcp.types import CreateChartArgs
from datawrapper_mcp.utils import collect_warnings, json_to_dataframe

from .preview import try_export_preview


async def create_chart(
    arguments: CreateChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Create a chart with full Pydantic model configuration.

    Args:
        arguments: The chart data, chart type, chart configuration and an
            optional Datawrapper access token.

    Returns:
        A tuple of (metadata_dict, preview_images).

    Raises:
        ValueError: If the data cannot be read, the chart type is unknown, or
            the chart configuration is invalid.
    """
    chart_type = arguments["chart_type"]
    token = arguments.get("access_token") or None  # normalize "" → None

    # Convert data to DataFrame
    df = json_to_dataframe(arguments["data"])

    # Get chart class and validate config
    chart_class: type[Any] = resolve_chart_type(chart_type)

    # Validate and create chart using Pydantic model
    with collect_warnings() as library_warnings:
        try:
            chart = chart_class.model_validate(arguments["chart_config"])
        except Exception as e:
            raise ValueError(
                f"Invalid chart configuration: {e!s}\n\n"
                f"Use get_chart_schema with chart_type '{chart_type}' "
                f"to see the valid schema."
            ) from e

        # Set data on chart instance
        chart.data = df

    # Create chart using Pydantic instance method. Synchronous and
    # network-bound, so run it off the event loop (see export.py/preview.py).
    await asyncio.to_thread(chart.create, access_token=token)

    metadata: dict[str, Any] = {
        "chart_id": chart.chart_id,
        "chart_type": chart_type,
        "title": chart.title,
        "edit_url": chart.get_editor_url(),
        "warnings": library_warnings,
    }

    images: list[ImageContent] = []
    preview = await try_export_preview(chart, access_token=token)
    if preview:
        images.append(preview)

    return metadata, images
