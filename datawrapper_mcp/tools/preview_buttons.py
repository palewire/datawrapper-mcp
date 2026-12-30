"""Tools that only the chart preview's buttons call, hidden from the model."""

from typing import Any, Literal, cast

from fastmcp import FastMCP
from fastmcp.apps import AppConfig

from datawrapper_mcp.types import ExportChartArgs, PublishChartArgs

from ._common import annotations, with_token


async def download_chart(
    chart_id: str,
    format: Literal["png", "svg", "pdf"],
    access_token: str | None = None,
) -> dict[str, str]:
    """Used by the download buttons in the chart preview. Do not call this tool.
    To export a chart, use export_chart instead.

    Args:
        chart_id: ID of the chart to download.
        format: File type, "png", "svg" or "pdf".
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The file's name, type and base64 contents.
    """
    from datawrapper_mcp.handlers.export import download_chart as handler

    args: dict[str, Any] = {"chart_id": chart_id, "format": format}
    return await handler(cast("ExportChartArgs", with_token(args, access_token)))


async def publish_for_preview(
    chart_id: str, access_token: str | None = None
) -> dict[str, str]:
    """Used by the Publish button in the chart preview. Do not call this tool.
    To publish a chart, use publish_chart instead.

    Args:
        chart_id: ID of the chart to publish.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The chart's ID and its public URL.
    """
    from datawrapper_mcp.handlers.publish import publish_for_preview as handler

    args = {"chart_id": chart_id}
    return await handler(cast("PublishChartArgs", with_token(args, access_token)))


def register(mcp: FastMCP) -> None:
    """Add these tools to the server.

    Args:
        mcp: The server to add them to.
    """
    # Apps such as Claude hide these from the model, which has export_chart and
    # publish_chart.
    only_the_app = AppConfig(visibility=["app"])
    mcp.tool(
        title="Download chart from the preview",
        app=only_the_app,
        annotations=annotations(read_only=True),
    )(download_chart)
    mcp.tool(
        title="Publish chart from the preview",
        app=only_the_app,
        annotations=annotations(read_only=False),
    )(publish_for_preview)
