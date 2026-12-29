"""Handler for copying Datawrapper charts."""

import asyncio
from typing import Any

from datawrapper import get_chart
from mcp.types import ImageContent

from datawrapper_mcp.types import CopyChartArgs
from datawrapper_mcp.utils import leave_chart_data_alone

from .preview import try_export_preview


async def copy_chart(
    arguments: CopyChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Copy a chart with the library's ``duplicate()``, then adjust the copy.

    Datawrapper gives a copy of a chart in a personal folder the user's default
    theme instead of the chart's own, so the original's theme is set back. A new
    title and a folder, when given, are set with the library's ``update()`` and
    ``move()``.

    Args:
        arguments: The ID of the chart to copy, an optional new title, an
            optional folder ID and an optional Datawrapper access token.

    Returns:
        A tuple of (metadata_dict, preview_images). Errors from Datawrapper, such
        as a chart or folder that does not exist, pass through unchanged.
    """
    token = arguments.get("access_token") or None

    source = await asyncio.to_thread(
        get_chart, arguments["chart_id"], access_token=token
    )
    copy = await asyncio.to_thread(source.duplicate, access_token=token)

    copy.theme = source.theme
    if "title" in arguments:
        copy.title = arguments["title"]
    leave_chart_data_alone(copy)
    await asyncio.to_thread(copy.update, access_token=token)
    if "folder_id" in arguments:
        await asyncio.to_thread(copy.move, arguments["folder_id"], access_token=token)

    metadata: dict[str, Any] = {
        "chart_id": copy.chart_id,
        "copied_from": arguments["chart_id"],
        "title": copy.title,
        "edit_url": copy.get_editor_url(),
    }
    images: list[ImageContent] = []
    preview = await try_export_preview(copy, access_token=token)
    if preview:
        images.append(preview)
    return metadata, images
