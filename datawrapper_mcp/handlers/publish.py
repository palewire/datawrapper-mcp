"""Handler for publishing Datawrapper charts."""

import asyncio
from typing import Any

from datawrapper import get_chart
from datawrapper.charts.base import BaseChart
from mcp.types import ImageContent

from datawrapper_mcp.types import PublishChartArgs

from .preview import try_export_preview


async def _publish(arguments: PublishChartArgs) -> BaseChart:
    """Fetch a chart and publish it.

    Both calls are synchronous and network-bound, so they run off the event loop
    (see export.py/preview.py).

    Args:
        arguments: The chart ID and an optional Datawrapper access token.

    Returns:
        The published chart.
    """
    token = arguments.get("access_token")
    chart = await asyncio.to_thread(
        get_chart, arguments["chart_id"], access_token=token
    )
    await asyncio.to_thread(chart.publish, access_token=token)
    return chart


async def publish_for_preview(arguments: PublishChartArgs) -> dict[str, str]:
    """Publish a chart for the preview's Publish button.

    Unlike ``publish_chart`` this skips the new preview image, since the person
    clicking is already looking at the chart.

    Args:
        arguments: The chart ID and an optional Datawrapper access token.

    Returns:
        The chart's ID and its public URL.
    """
    chart = await _publish(arguments)
    return {"chart_id": arguments["chart_id"], "public_url": chart.get_public_url()}


async def publish_chart(
    arguments: PublishChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Publish a chart and return metadata plus a PNG preview when available.

    Args:
        arguments: The chart ID and an optional Datawrapper access token.

    Returns:
        A tuple of (metadata_dict, preview_images).
    """
    token = arguments.get("access_token")
    chart = await _publish(arguments)

    metadata: dict[str, Any] = {
        "chart_id": chart.chart_id,
        "public_url": chart.get_public_url(),
        "title": chart.title,
        "edit_url": chart.get_editor_url(),
        "message": "Chart published successfully!",
    }

    images: list[ImageContent] = []
    preview = await try_export_preview(chart, access_token=token)
    if preview:
        images.append(preview)

    return metadata, images
