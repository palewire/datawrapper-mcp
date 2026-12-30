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

from datawrapper_mcp.types import ExportChartArgs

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


MIME_TYPES = {
    "png": "image/png",
    "svg": "image/svg+xml",
    "pdf": "application/pdf",
}


def _file_name(chart_id: str, file_format: str) -> str:
    """Name an exported file.

    Args:
        chart_id: ID of the chart.
        file_format: File type, used as the extension.

    Returns:
        The file name.

    Example:
        >>> _file_name("abc123", "pdf")
        'datawrapper-abc123.pdf'
    """
    return f"datawrapper-{chart_id}.{file_format}"


def _export_settings(arguments: Mapping[str, object]) -> dict[str, Any]:
    """Pick out the export settings that the caller provided.

    Args:
        arguments: The arguments given to the export handler.

    Returns:
        Only the export settings present in ``arguments``.

    Example:
        >>> _export_settings({"chart_id": "abc123", "width": 800})
        {'width': 800}
    """
    return {key: arguments[key] for key in EXPORT_SETTINGS if key in arguments}


async def _export(arguments: ExportChartArgs) -> bytes:
    """Ask Datawrapper for the exported chart.

    Args:
        arguments: The same arguments as ``export_chart``.

    Returns:
        The PNG, SVG or PDF file.
    """
    file_format = arguments.get("format", "png")
    token = arguments.get("access_token")
    export_params = _export_settings(arguments)
    if file_format == "pdf":
        export_params["mode"] = arguments.get("mode", "rgb")

    # Both calls wait on the network. Run them in a thread so a slow request
    # doesn't hold up every other tool call on this server.
    chart = await asyncio.to_thread(
        get_chart, arguments["chart_id"], access_token=token
    )
    export = {
        "png": chart.export_png,
        "svg": chart.export_svg,
        "pdf": chart.export_pdf,
    }[file_format]
    return await asyncio.to_thread(export, **export_params, access_token=token)


async def download_chart(arguments: ExportChartArgs) -> dict[str, str]:
    """Export a chart in the form the preview's download buttons need.

    Args:
        arguments: The chart ID, the file format (PNG if not given), and an
            optional Datawrapper access token.

    Returns:
        The file's ``filename``, its ``mime_type``, and its contents as base64
        under ``data``.

    Example:
        >>> file = await download_chart(
        ...     {"chart_id": "abc123", "format": "pdf"}
        ... )  # doctest: +SKIP
        >>> file["filename"]  # doctest: +SKIP
        'datawrapper-abc123.pdf'
    """
    file_format = arguments.get("format", "png")
    data = await _export({**arguments, "format": file_format})
    return {
        "filename": _file_name(arguments["chart_id"], file_format),
        "mime_type": MIME_TYPES[file_format],
        "data": base64.b64encode(data).decode("ascii"),
    }


async def export_chart(
    arguments: ExportChartArgs,
) -> list[TextContent | ImageContent | EmbeddedResource]:
    """Export a chart as PNG, SVG or PDF and return it inside the response.

    Nothing is written to the server's disk. Errors from Datawrapper are
    passed on to the caller unchanged.

    Args:
        arguments: The chart ID, the file format (PNG if not given), optional
            export settings such as width, height, zoom and color mode, and an
            optional Datawrapper access token.

    Returns:
        For PNG, the image on its own. For SVG and PDF, a short note naming the
        file and its size, followed by the file: SVG as text, PDF as base64.

    Raises:
        ValueError: If a setting is given that the format doesn't support:
            zoom without PNG, or CMYK color without PDF.

    Example:
        >>> [image] = await export_chart(
        ...     {"chart_id": "abc123", "zoom": 3}
        ... )  # doctest: +SKIP
        >>> note, file = await export_chart(
        ...     {"chart_id": "abc123", "format": "pdf", "mode": "cmyk"}
        ... )  # doctest: +SKIP
    """
    chart_id = arguments["chart_id"]
    file_format = arguments.get("format", "png")
    mode = arguments.get("mode", "rgb")

    if file_format != "pdf" and mode == "cmyk":
        raise ValueError('CMYK color is only available for PDF. Use format="pdf".')
    if file_format != "png" and "zoom" in arguments:
        raise ValueError(
            "zoom is only available for PNG. Use width and height to change the "
            "size of an SVG or PDF."
        )

    data = await _export(arguments)
    if file_format == "png":
        return [
            ImageContent(
                type="image",
                data=base64.b64encode(data).decode("ascii"),
                mime_type=MIME_TYPES["png"],
            )
        ]

    file_name = _file_name(chart_id, file_format)
    uri = f"file:///{file_name}"
    resource: TextResourceContents | BlobResourceContents
    if file_format == "svg":
        resource = TextResourceContents(
            uri=uri, mime_type=MIME_TYPES["svg"], text=data.decode("utf-8")
        )
    else:
        resource = BlobResourceContents(
            uri=uri,
            mime_type=MIME_TYPES["pdf"],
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
