"""Handler for exporting Datawrapper charts."""

import asyncio
import base64
from collections.abc import Mapping
from typing import Any

from datawrapper import get_chart
from mcp.types import (
    BlobResourceContents,
    EmbeddedResource,
    ImageContent,
    TextContent,
    TextResourceContents,
)

from datawrapper_mcp.types import ExportChartFileArgs, ExportChartPngArgs

# Settings passed to the library unchanged, whatever the file format.
EXPORT_SETTINGS = (
    "width",
    "height",
    "plain",
    "zoom",
    "transparent",
    "border_width",
    "border_color",
    "timeout",
)


def _export_settings(arguments: Mapping[str, object]) -> dict[str, Any]:
    """Pick out the export settings that the caller provided.

    Args:
        arguments: The arguments given to an export handler.

    Returns:
        Only the export settings present in ``arguments``.

    Example:
        >>> _export_settings({"chart_id": "abc123", "width": 800})
        {'width': 800}
    """
    return {key: arguments[key] for key in EXPORT_SETTINGS if key in arguments}


async def export_chart_png(arguments: ExportChartPngArgs) -> list[ImageContent]:
    """Export a chart as PNG and return it as inline image.

    Args:
        arguments: The chart ID, optional export settings such as width,
            height and zoom, and an optional Datawrapper access token.

    Returns:
        A one-item list holding the PNG as an inline image.
    """
    chart_id = arguments["chart_id"]
    token = arguments.get("access_token")

    export_params = _export_settings(arguments)

    # Get chart using factory function. Both this and export_png below are
    # synchronous, network-bound calls into the Datawrapper API - run them in
    # a thread so a slow request doesn't block the event loop, and therefore
    # every other concurrent tool call on this server, while it waits.
    chart = await asyncio.to_thread(get_chart, chart_id, access_token=token)

    # Export PNG using Pydantic instance method
    png_bytes = await asyncio.to_thread(
        chart.export_png,
        **export_params,
        access_token=token,
    )

    # Encode to base64
    base64_data = base64.b64encode(png_bytes).decode("utf-8")

    return [
        ImageContent(
            type="image",
            data=base64_data,
            mime_type="image/png",
        )
    ]


async def export_chart_file(
    arguments: ExportChartFileArgs,
) -> list[TextContent | EmbeddedResource]:
    """Export a chart as SVG or PDF and return the file inside the response.

    Nothing is written to the server's disk. Errors from Datawrapper are
    passed on to the caller unchanged.

    Args:
        arguments: The chart ID, the file format, optional export settings
            such as width, height and color mode, and an optional Datawrapper
            access token.

    Returns:
        A short note naming the file and its size, followed by the file itself:
        SVG as text, PDF as base64.

    Raises:
        ValueError: If CMYK color is asked for with SVG.

    Example:
        >>> note, file = await export_chart_file(
        ...     {"chart_id": "abc123", "format": "pdf", "mode": "cmyk"}
        ... )  # doctest: +SKIP
    """
    chart_id = arguments["chart_id"]
    file_format = arguments["format"]
    token = arguments.get("access_token")
    mode = arguments.get("mode", "rgb")

    if file_format == "svg" and mode == "cmyk":
        raise ValueError('CMYK color is only available for PDF. Use format="pdf".')

    export_params = _export_settings(arguments)
    if file_format == "pdf":
        export_params["mode"] = mode

    # Both calls wait on the network, so run them in a thread.
    chart = await asyncio.to_thread(get_chart, chart_id, access_token=token)
    export = chart.export_svg if file_format == "svg" else chart.export_pdf
    data = await asyncio.to_thread(export, **export_params, access_token=token)

    file_name = f"datawrapper-{chart_id}.{file_format}"
    uri = f"file:///{file_name}"
    resource: TextResourceContents | BlobResourceContents
    if file_format == "svg":
        resource = TextResourceContents(
            uri=uri, mime_type="image/svg+xml", text=data.decode("utf-8")
        )
    else:
        resource = BlobResourceContents(
            uri=uri,
            mime_type="application/pdf",
            blob=base64.b64encode(data).decode("ascii"),
        )

    return [
        TextContent(
            type="text",
            text=(
                f"Exported chart {chart_id} as {file_format.upper()}: "
                f"{file_name} ({len(data):,} bytes)."
            ),
        ),
        EmbeddedResource(type="resource", resource=resource),
    ]
