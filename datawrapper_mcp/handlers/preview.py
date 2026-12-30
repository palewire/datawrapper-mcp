"""Shared preview helper for inline chart previews."""

import asyncio
import base64
import logging
import struct
from typing import Any

from datawrapper.charts.base import BaseChart
from mcp.types import ImageContent

from datawrapper_mcp.chart_data import ChartData

logger = logging.getLogger(__name__)

# Keep this shorter than export_chart's default: a preview is a
# best-effort addition to create/publish/update, not the primary request,
# so it shouldn't hold up that response for as long as an explicit export.
PREVIEW_EXPORT_TIMEOUT = 15

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


async def try_export_preview(
    chart: BaseChart, access_token: str | None = None, *, fit_height: bool = False
) -> ImageContent | None:
    """Export a PNG preview of a chart, returning None on failure.

    A chart made through the API has a 400px height, which cuts off a long bar
    chart and leaves a column chart with a long intro no room to plot. With
    ``fit_height`` the preview is drawn at the chart's natural height, and that
    height is saved on the chart with the library's ``update()``, the way the
    Datawrapper editor sizes a chart. If saving fails, the preview still comes
    back.

    Runs the (synchronous, network-bound) export in a thread so a slow
    Datawrapper render doesn't block the event loop - and therefore every
    other concurrent tool call on this server - while it waits.

    Args:
        chart: The chart to export.
        access_token: Optional Datawrapper access token.
        fit_height: Draw the preview at the chart's natural height and save
            that height on the chart.

    Returns:
        The PNG preview as an inline image, or None if the export failed.
    """
    options: dict[str, Any] = {
        "zoom": 1,
        "access_token": access_token,
        "timeout": PREVIEW_EXPORT_TIMEOUT,
    }
    if fit_height:
        options["height"] = "auto"
    try:
        png_bytes = await asyncio.to_thread(chart.export_png, **options)
        base64_data = base64.b64encode(png_bytes).decode("utf-8")
    except Exception:
        logger.warning("Failed to auto-export PNG preview", exc_info=True)
        return None

    if fit_height and png_bytes.startswith(PNG_SIGNATURE):
        # The first chunk of a PNG holds its width and height as 4-byte numbers.
        (height,) = struct.unpack(">I", png_bytes[20:24])
        try:
            await asyncio.to_thread(_save_height, chart, height, access_token)
        except Exception:
            logger.warning("Failed to save the chart's height", exc_info=True)

    return ImageContent(type="image", data=base64_data, mime_type="image/png")


def _save_height(chart: BaseChart, height: int, access_token: str | None) -> None:
    """Save a height as the chart's embed height, leaving its data alone.

    Args:
        chart: The chart to update.
        height: The height in pixels.
        access_token: Optional Datawrapper access token.
    """
    metadata: dict[str, Any] = dict(chart.raw_metadata)
    publish = metadata.get("publish")
    metadata["publish"] = {
        **(publish if isinstance(publish, dict) else {}),
        "embed-height": height,
    }
    chart.raw_metadata = metadata
    ChartData().apply_to(chart)
    chart.update(access_token=access_token)
