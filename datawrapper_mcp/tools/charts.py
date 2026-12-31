"""Tools for making, changing, publishing and exporting charts."""

import json
from collections.abc import Sequence
from typing import Any, Literal, cast

from fastmcp import FastMCP
from fastmcp.tools import ToolResult
from mcp.types import EmbeddedResource, ImageContent, TextContent

from datawrapper_mcp.types import (
    CreateChartArgs,
    DeleteChartArgs,
    DuplicateChartArgs,
    ExportChartArgs,
    GetChartArgs,
    PublishChartArgs,
    UpdateChartArgs,
)

from ._common import (
    annotations,
    can_offer_downloads,
    can_show_previews,
    warnings_text,
    with_token,
)


def preview_result(
    text: str,
    images: list[ImageContent],
    *,
    chart_id: str,
    title: str,
    done: str,
    state: dict[str, str],
    access_token: str | None,
    publish_button: bool = False,
) -> ToolResult:
    """Wrap a chart's result so apps show a preview and others get text and a picture.

    The preview travels as structured content, which some clients give the
    model in place of the text and picture. So only clients that say they can
    show previews are sent one, as the MCP Apps standard asks.

    Args:
        text: The message for clients that do not show the preview.
        images: The chart's PNG, if one could be made.
        chart_id: ID of the chart.
        title: The chart's title.
        done: What happened, such as "created", for when there is no picture.
        state: Links the preview's buttons use, such as ``edit_url``.
        access_token: The token the tool was called with, if any.
        publish_button: Whether to offer a Publish button in the preview.

    Returns:
        The result to send back.
    """
    image = images[0] if images else None
    fallback: list[TextContent | ImageContent] = [TextContent(type="text", text=text)]
    if image:
        fallback.append(image)
    if not can_show_previews():
        return ToolResult(content=fallback)

    from datawrapper_mcp.preview_app import chart_preview_app

    return ToolResult(
        content=fallback,
        structured_content=chart_preview_app(
            chart_id=chart_id,
            title=title,
            image=image,
            no_image_text=f"Chart {done} (preview too large or unavailable)",
            state=state,
            downloads=can_offer_downloads(access_token),
            publish=publish_button and can_offer_downloads(access_token),
        ),
    )


async def create_chart(
    data: str | list[Any] | dict[str, Any],
    chart_type: str,
    chart_config: dict[str, Any] | str,
    folder: str | None = None,
    access_token: str | None = None,
) -> ToolResult:
    """Create a Datawrapper chart. This server is the Datawrapper integration:
    do not install the datawrapper package or call its API directly.

    Start simple, and style only when asked. Look up setting names with
    get_chart_schema, since they differ by type. For example settings by type,
    notes and shading, read get_guide("styling") and get_guide("annotations").

    Args:
        data: The rows, as a list of records such as [{"year": 2020, "sales": 100}],
            a dict of arrays, or a JSON string of either. Do not send CSV text. Only
            for huge tables, and only when the server runs on your own computer, the
            path of a CSV or JSON file. Put the label column first and send numbers
            as numbers, not text. Layouts: get_guide("data").
        chart_type: Type of chart to create.
            Bars: bar, stacked_bar, grouped_bar, split_bar, bullet_bar
            Columns: column, stacked_column, grouped_column, multiple_column
            Lines and areas: line, multiple_line, area, dual_axis
            Shares of a whole: pie, donut, multiple_pie, multiple_donut
            Seats each party won in a parliament or council: election_donut, not donut
            Changes, gaps and ranges: waterfall, arrow, dot_plot, range_plot
            Other: scatter, table
            Maps: choropleth_map, symbol_map, locator_map
        chart_config: The chart's settings, such as {"title": "Monthly Sales"}.
            Percent formats such as "0%" do not multiply by 100, so send
            57.4, not 0.574.
        folder: Path of the folder to create the chart in, such as
            "Newsroom / Elections". Leave it out for the top level.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        Chart ID, editor URL and a PNG preview if one could be made. When the
        chart looks like it has mistakes, such as a column name that is not in
        the data, the reply also lists them. The chart is still saved. Fix them
        with update_chart.
    """
    from datawrapper_mcp.handlers.create import create_chart as handler

    # Claude may send this as a JSON string. ChartData reads data that is JSON text,
    # because it treats text and lists differently.
    parsed_config: dict[str, Any] = (
        json.loads(chart_config) if isinstance(chart_config, str) else chart_config
    )
    args: dict[str, Any] = {
        "data": data,
        "chart_type": chart_type,
        "chart_config": parsed_config,
    }
    if folder:
        args["folder"] = folder
    chart, images = await handler(
        cast("CreateChartArgs", with_token(args, access_token))
    )

    title = chart.get("title", "")
    return preview_result(
        f"Chart '{title}' created (ID: {chart['chart_id']}). Edit: {chart['edit_url']}"
        + warnings_text(chart),
        images,
        chart_id=chart["chart_id"],
        title=title,
        done="created",
        state={"edit_url": chart["edit_url"]},
        access_token=access_token,
        publish_button=True,
    )


async def publish_chart(chart_id: str, access_token: str | None = None) -> ToolResult:
    """Publish a chart so anyone can see it, and show a preview.

    Only use this when the user asks to publish. Never publish after creating a
    chart on your own.

    Args:
        chart_id: ID of the chart to publish.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The public URL and a preview when available.
    """
    from datawrapper_mcp.handlers.publish import publish_chart as handler

    args = {"chart_id": chart_id}
    chart, images = await handler(
        cast("PublishChartArgs", with_token(args, access_token))
    )

    public_url = chart.get("public_url", "")
    chart_id = chart.get("chart_id", chart_id)
    title = chart.get("title", "")
    return preview_result(
        f"Chart '{title}' published (ID: {chart_id}). Public URL: {public_url}",
        images,
        chart_id=chart_id,
        title=title or f"Chart {chart_id}",
        done="published",
        state={"public_url": public_url, "edit_url": chart.get("edit_url", "")},
        access_token=access_token,
    )


async def get_chart(
    chart_id: str,
    include_data: bool = True,
    access_token: str | None = None,
) -> str:
    """Get an existing chart: its data, full settings, type and URLs.

    Use it to read the chart's data, to change the data (edit the rows, then
    send all of them to update_chart), or to copy its styling to a new chart.
    The type uses the same names as create_chart. The rows are in config.data.

    Args:
        chart_id: ID of the chart to retrieve.
        include_data: Set this to false when you only need the settings, because
            some charts have thousands of rows.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        chart_id, title, type, config, public_url (if published) and edit_url.
    """
    from datawrapper_mcp.handlers.retrieve import get_chart_info as handler

    args = {"chart_id": chart_id, "include_data": include_data}
    result = await handler(cast("GetChartArgs", with_token(args, access_token)))
    return result[0].text


async def update_chart(
    chart_id: str,
    data: str | list[Any] | dict[str, Any] | None = None,
    chart_config: dict[str, Any] | str | None = None,
    access_token: str | None = None,
) -> ToolResult:
    """Update a chart's data or settings. It cannot change the chart's type.

    To change the type, create a new chart. Use the same high-level settings as
    create_chart, never `metadata` or `visualize`. They are checked, then merged
    into the chart's existing settings. For example settings, read
    get_guide("styling").

    Args:
        chart_id: ID of the chart to update.
        data: New rows, in the formats create_chart takes. They replace the old rows.
        chart_config: Settings to change.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        A confirmation, the editor URL, a warning for each likely mistake (the
        chart is still saved), and a PNG preview if one could be made.
    """
    from datawrapper_mcp.handlers.update import update_chart as handler

    # Claude may send this as a JSON string. ChartData reads data that is JSON text,
    # because it treats text and lists differently.
    parsed_config: dict[str, Any] | None = (
        json.loads(chart_config) if isinstance(chart_config, str) else chart_config
    )
    args: dict[str, Any] = {"chart_id": chart_id}
    # Some assistants send the text "null" to mean no new data.
    if data is not None and data != "null":
        args["data"] = data
    if parsed_config is not None:
        args["chart_config"] = parsed_config
    chart, images = await handler(
        cast("UpdateChartArgs", with_token(args, access_token))
    )

    edit_url = chart.get("edit_url", "")
    title = chart.get("title", "")
    return preview_result(
        f"Chart '{title}' updated (ID: {chart_id}). Edit: {edit_url}"
        + warnings_text(chart),
        images,
        chart_id=chart_id,
        title=title,
        done="updated",
        state={"edit_url": edit_url},
        access_token=access_token,
        publish_button=True,
    )


async def delete_chart(chart_id: str, access_token: str | None = None) -> str:
    """Delete a chart permanently.

    Args:
        chart_id: ID of the chart to delete.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        A confirmation message.
    """
    from datawrapper_mcp.handlers.delete import delete_chart as handler

    result = await handler(
        cast("DeleteChartArgs", with_token({"chart_id": chart_id}, access_token))
    )
    return result[0].text


async def export_chart(
    chart_id: str,
    format: Literal["png", "svg", "pdf"] = "png",
    width: int | None = None,
    height: int | None = None,
    plain: bool = False,
    zoom: int | None = None,
    transparent: bool = False,
    border_width: int = 0,
    border_color: str | None = None,
    mode: Literal["rgb", "cmyk"] = "rgb",
    access_token: str | None = None,
    timeout: int | None = None,
) -> Sequence[TextContent | ImageContent | EmbeddedResource]:
    """Export a chart as a PNG (shown inline), or an SVG or PDF (as a file).

    Only use this when the user asks to see the chart image or export it.

    Args:
        chart_id: ID of the chart to export.
        format: "png" to show the image, "svg" for a file to edit in design
            software, or "pdf" for print.
        width: Width in pixels.
        height: Height in pixels.
        plain: If true, export only the chart, without header and footer.
        zoom: PNG only. Resolution multiplier, such as 3 for 3x. Defaults to 2.
        transparent: If true, use a transparent background.
        border_width: Margin around the chart in pixels.
        border_color: Color of the border, such as "#FFFFFF".
        mode: Color mode. "cmyk" is for print and works with PDF only.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.
        timeout: Seconds to wait before giving up. Defaults to 30. Large charts
            or high zoom may need longer.

    Returns:
        The PNG image, or a short note and the SVG or PDF file.
    """
    from datawrapper_mcp.handlers.export import export_chart as handler

    args: dict[str, Any] = {
        "chart_id": chart_id,
        "format": format,
        "plain": plain,
        "transparent": transparent,
        "border_width": border_width,
        "mode": mode,
    }
    optional = {
        "width": width,
        "height": height,
        "zoom": zoom,
        "border_color": border_color,
        "timeout": timeout,
    }
    args.update({key: value for key, value in optional.items() if value is not None})
    return await handler(cast("ExportChartArgs", with_token(args, access_token)))


async def duplicate_chart(
    chart_id: str,
    title: str | None = None,
    folder: str | None = None,
    access_token: str | None = None,
) -> Sequence[TextContent | ImageContent]:
    """Duplicate a chart with everything it has: data, styling, notes, theme and size.

    Use it to start from a chart already made, then change the copy with
    update_chart. For the same kind of chart with different data from scratch,
    use create_chart.

    Args:
        chart_id: ID of the chart to copy.
        title: Title for the copy. Datawrapper adds "(Copy)" to the original's otherwise.
        folder: Path of the folder for the copy, such as "Newsroom / Elections".
            It stays next to the original otherwise.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The copy's chart_id, the ID it came from, its title and editor URL as
        JSON, and a PNG preview if one could be made.
    """
    from datawrapper_mcp.handlers.duplicate import duplicate_chart as handler

    args: dict[str, Any] = {"chart_id": chart_id}
    if title is not None:
        args["title"] = title
    if folder:
        args["folder"] = folder
    metadata, images = await handler(
        cast("DuplicateChartArgs", with_token(args, access_token))
    )
    return [TextContent(type="text", text=json.dumps(metadata, indent=2)), *images]


def register(mcp: FastMCP) -> None:
    """Add these tools to the server.

    Args:
        mcp: The server to add them to.
    """
    mcp.tool(
        title="Create chart",
        app=True,
        annotations=annotations(read_only=False, idempotent=False),
    )(create_chart)
    mcp.tool(title="Publish chart", app=True, annotations=annotations(read_only=False))(
        publish_chart
    )
    mcp.tool(title="Get chart", annotations=annotations(read_only=True))(get_chart)
    mcp.tool(title="Update chart", app=True, annotations=annotations(read_only=False))(
        update_chart
    )
    mcp.tool(
        title="Delete chart",
        annotations=annotations(read_only=False, destructive=True),
    )(delete_chart)
    mcp.tool(title="Export chart", annotations=annotations(read_only=True))(
        export_chart
    )
    mcp.tool(
        title="Duplicate chart",
        annotations=annotations(read_only=False, idempotent=False),
    )(duplicate_chart)
