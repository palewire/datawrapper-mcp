"""Handler for publishing Datawrapper charts."""

import asyncio
from typing import Any

from datawrapper import get_chart
from mcp.types import ImageContent

from datawrapper_mcp.types import PublishChartArgs

from .preview import try_export_preview


async def publish_chart(
    arguments: PublishChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Publish a chart and return metadata plus a PNG preview when available.

    Args:
        arguments: The chart ID and an optional Datawrapper access token.

    Returns:
        A tuple of (metadata_dict, preview_images).
    """
    chart_id = arguments["chart_id"]
    token = arguments.get("access_token")

    # Get chart and publish using Pydantic instance method. Both are
    # synchronous and network-bound, so run them off the event loop
    # (see export.py/preview.py).
    chart = await asyncio.to_thread(get_chart, chart_id, access_token=token)
    await asyncio.to_thread(chart.publish, access_token=token)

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
