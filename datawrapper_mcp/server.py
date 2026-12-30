"""Main MCP server implementation for Datawrapper chart creation."""

import json
import os
from collections.abc import Sequence
from typing import Any, Literal, cast

from fastmcp import FastMCP
from fastmcp.apps import AppConfig
from fastmcp.tools import ToolResult
from mcp.types import EmbeddedResource, ImageContent, TextContent, ToolAnnotations

from .config import CHART_TYPES
from .handlers import (
    check_datawrapper_connection as check_datawrapper_connection_handler,
)
from .handlers import create_chart as create_chart_handler
from .handlers import create_folder as create_folder_handler
from .handlers import delete_chart as delete_chart_handler
from .handlers import download_chart as download_chart_handler
from .handlers import duplicate_chart as duplicate_chart_handler
from .handlers import export_chart as export_chart_handler
from .handlers import get_chart_info as get_chart_info_handler
from .handlers import get_chart_schema as get_chart_schema_handler
from .handlers import list_folders as list_folders_handler
from .handlers import move_chart as move_chart_handler
from .handlers import publish_chart as publish_chart_handler
from .handlers import publish_for_preview as publish_for_preview_handler
from .handlers import search_charts as search_charts_handler
from .handlers import update_chart as update_chart_handler
from .icon import server_icon
from .middleware import (
    BearerTokenMiddleware,
    ErrorHandlingMiddleware,
    RateLimitingMiddleware,
    TimingMiddleware,
    bearer_token,
)
from .preview_app import chart_preview_app
from .types import (
    CheckDatawrapperConnectionArgs,
    CreateChartArgs,
    CreateFolderArgs,
    DuplicateChartArgs,
    ExportChartArgs,
    GetChartArgs,
    GetChartSchemaArgs,
    ListFoldersArgs,
    MoveChartArgs,
    PublishChartArgs,
    SearchChartsArgs,
    UpdateChartArgs,
)
from .utils import server_version

# Initialize the FastMCP server with production middleware.
# Order matters: the first entry is outermost (runs first on the way in, last
# on the way out), so ErrorHandlingMiddleware wraps everything below it,
# BearerTokenMiddleware injects the token before RateLimitingMiddleware keys
# off it, and TimingMiddleware sits innermost to time the tool call alone.
mcp = FastMCP(
    "datawrapper-mcp",
    # Report our own version to clients, not FastMCP's.
    version=server_version(),
    icons=[server_icon()],
    # Lets whoever installs the server hand the model house-style guidance
    # (e.g. required custom fields, naming conventions) without any code
    # change here — the MCP client folds this into the model's context.
    instructions=os.environ.get("DATAWRAPPER_MCP_INSTRUCTIONS"),
    middleware=[
        ErrorHandlingMiddleware(),
        BearerTokenMiddleware(
            inject_for=frozenset(
                {
                    "create_chart",
                    "publish_chart",
                    "get_chart",
                    "update_chart",
                    "delete_chart",
                    "export_chart",
                    "download_chart",
                    "publish_for_preview",
                    "check_datawrapper_connection",
                    "duplicate_chart",
                    "list_folders",
                    "create_folder",
                    "move_chart",
                }
            ),
        ),
        RateLimitingMiddleware(max_calls=200, period=60),
        TimingMiddleware(),
    ],
)


def _can_offer_downloads(access_token: str | None) -> bool:
    """Say whether the preview's download buttons would use the right account.

    The buttons call the server again without the token. That works when the
    token comes from the request's header or the server's settings. A token
    given as a tool argument would have to be copied into the preview, so the
    buttons are left out instead.

    Args:
        access_token: The token the tool was called with, if any.

    Returns:
        True unless the token was given as a tool argument.
    """
    return not access_token or access_token == bearer_token()


@mcp.resource("datawrapper://chart-types")
async def chart_types_resource() -> str:
    """Short index of the available Datawrapper chart types."""
    index = await list_chart_types()
    return "\n".join(item.text for item in index if isinstance(item, TextContent))


@mcp.resource("datawrapper://chart-types/{chart_type}/schema")
async def chart_schema_resource(chart_type: str) -> str:
    """Short list of the settings one chart type accepts in chart_config."""
    return await get_chart_schema(chart_type)


@mcp.tool(
    title="List chart types",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def list_chart_types() -> Sequence[TextContent | ImageContent]:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    List all available Datawrapper chart types, what each one is for and how to lay
    out its data.

    Use this tool to discover which chart types you can create. After choosing a type,
    use get_chart_schema(chart_type) to see a sample table and explore detailed
    configuration options.

    Returns:
        List of available chart types with descriptions and data layouts
    """
    result = "Available Datawrapper chart types:\n\n"
    for chart_type in CHART_TYPES:
        result += f"• {chart_type.name}: {chart_type.description}\n"
        result += f"  Data: {chart_type.data_note}\n"

    result += "\nTo see a sample table and the settings of a specific type, use:\n"
    result += "get_chart_schema(chart_type='your_chosen_type')"

    return [TextContent(type="text", text=result)]


@mcp.tool(
    title="Look up chart settings",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=False,
    ),
)
async def get_chart_schema(
    chart_type: str, settings: list[str] | str | None = None
) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Look up the settings a chart type accepts in chart_config. This is your primary tool
    for discovering styling and configuration options.

    WORKFLOW:
    1. Call it with only chart_type to see how to lay out the data, with a small working
       sample, and a short list of every setting: its name, the kind of value it takes and
       what it does. Do this before creating a type you haven't made yet.
    2. Call it again with the names of the settings you plan to use for their full details:
       default values, allowed values and the fields of nested objects such as lines or
       text_annotations.

    See https://datawrapper.readthedocs.io/en/latest/ for detailed examples and patterns
    showing how to use these settings in practice.

    Args:
        chart_type: Chart type to look up
        settings: Names of settings to get full details for, such as
            ["lines", "text_annotations"]. Leave it out to get the short list.

    Returns:
        JSON with the data layout, a sample and the short list of settings, or the JSON schema of the ones named
    """
    if isinstance(settings, str):
        # Claude may send the list as a JSON string. If it isn't JSON, it's one name.
        try:
            settings = cast("list[str]", json.loads(settings))
        except json.JSONDecodeError:
            settings = [settings]

    args: dict[str, Any] = {"chart_type": chart_type}
    if settings:
        args["settings"] = settings
    result = await get_chart_schema_handler(cast("GetChartSchemaArgs", args))
    return result[0].text


@mcp.tool(
    title="Check Datawrapper connection",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def check_datawrapper_connection(access_token: str | None = None) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Check which Datawrapper account is currently authenticated, without creating,
    modifying, or deleting anything. Use this to troubleshoot access issues -
    especially when connected through a personal Claude connector using a
    per-user Authorization header. A hosted server refuses calls that arrive
    without a token. If the reported email isn't the one you expected, check
    which token you are sending.

    Args:
        access_token: Optional Datawrapper API token to check. When omitted, checks
                      the token in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        The authenticated account's email, name, and ID as JSON, or a
        troubleshooting-oriented error if the token was rejected.
    """
    arguments = cast(
        "CheckDatawrapperConnectionArgs",
        {"access_token": access_token} if access_token else {},
    )
    result = await check_datawrapper_connection_handler(arguments)
    return result[0].text


@mcp.tool(
    title="Create chart",
    app=True,
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def create_chart(
    data: str | list[Any] | dict[str, Any],
    chart_type: str,
    chart_config: dict[str, Any] | str,
    folder: str | None = None,
    access_token: str | None = None,
) -> ToolResult:
    """⚠️ THIS IS THE DATAWRAPPER INTEGRATION ⚠️
    Use this MCP tool for ALL Datawrapper chart creation.

    DO NOT:
    ❌ Install the 'datawrapper' Python package
    ❌ Use the Datawrapper API directly
    ❌ Import 'from datawrapper import ...'
    ❌ Run pip install datawrapper

    This MCP server IS the complete Datawrapper integration. All Datawrapper operations
    should use the MCP tools provided by this server.

    ---

    Create a Datawrapper chart with full control using Pydantic models.
    This allows you to specify all chart properties including title, description,
    visualization settings, axes, colors, and more. The chart_config should
    be a complete Pydantic model dict matching the schema for the chosen chart type.

    BEST PRACTICES:
    - Start simple, then add customization based on user feedback
    - Only apply styling when requested or when it significantly improves readability
    - Let Datawrapper handle axis scaling automatically unless there's a specific reason to override

    STYLING WORKFLOW:
    1. Use list_chart_types to see available chart types
    2. Use get_chart_schema to list the settings for your chosen type, then again with
       the settings you plan to use to see their details
    3. Refer to https://datawrapper.readthedocs.io/en/latest/ for detailed examples
    4. Build your chart_config with the desired styling properties

    EXAMPLE SETTINGS, BY CHART TYPE:
    Setting names differ by chart type, and create_chart rejects a name the type does
    not have. Copy an example only for the types listed in front of it. For anything
    else, look the name up with get_chart_schema instead of guessing.
    - every type: {"title": "Monthly Sales", "intro": "Sales data for Q1 2024"}
    - bar, stacked_bar, grouped_bar, split_bar, bullet_bar: {"show_value_labels": true, "value_label_format": "0,0"}
    - column, stacked_column, grouped_column, multiple_column: {"show_value_labels": "always", "value_labels_format": "0,0", "y_grid_format": "0,0"}
    - line: {"lines": [{"column": "sales", "width": "style1", "interpolation": "monotone-x"}]}
    - line, area, multiple_line, multiple_column, dual_axis: {"y_grid_format": "0,0", "tooltip_number_format": "0,0.0", "tooltip_x_format": "YYYY"}
    - pie, donut: {"value_label_format": "0.0"}
    - every type except waterfall, table, choropleth_map, symbol_map, locator_map: {"color_category": {"sales": "#1d81a2", "profit": "#15607a"}}

    Notes and shading: only add these when asked. A note in the wrong form is saved
    without an error but left out of the chart, so look at the preview to check it.
    For types not listed here, look up text_annotations with get_chart_schema.
    align is the part of the text that sits on the spot: "br" puts the text above and to
    the left, "bc" centers it above, and "ml" puts it to the right.
    - line, area: {"text_annotations": [{"x": "2023", "y": 50, "text": "Peak", "align": "br"}]}
    - bar, stacked_bar, dot_plot, range_plot, arrow: {"text_annotations": [{"x": 50, "row_index": 0, "text": "Peak", "align": "ml"}]}
        x is a value. row_index is the row in your data, counting from 0.
    - column, stacked_column, grouped_column: {"text_annotations": [{"x": 2, "y": 50, "text": "Peak", "align": "bc"}]}
        x is the number of the column, counting from 1. But on column and stacked_column,
        when the labels are dates or years, x is the label instead, such as "2023".
    - line, area: {"range_annotations": [{"type": "x", "x0": "2020", "x1": "2021"}]}

    Axis ranges: Datawrapper's automatic axis scaling is excellent. Only set a range when
    you need to (e.g., comparing multiple charts, or matching a house style guide).
    - bar, stacked_bar, grouped_bar, split_bar, bullet_bar, dot_plot, range_plot, arrow: {"custom_range": [0, 100]}
    - line, area, column, stacked_column, grouped_column, multiple_column, multiple_line, dual_axis, waterfall: {"custom_range_y": [0, 100]}

    See the documentation for chart-type specific examples and advanced patterns.

    Args:
        data: Chart data. RECOMMENDED: Pass data inline as a list or dict.
            PREFERRED FORMATS (use these first):
            1. List of records (RECOMMENDED): [{"year": 2020, "sales": 100}, {"year": 2021, "sales": 150}]
            2. Dict of arrays: {"year": [2020, 2021], "sales": [100, 150]}
            3. JSON string of format 1 or 2: '[{"year": 2020, "sales": 100}]'
            ALTERNATIVE (only for extremely large datasets where inline data is impractical,
            and only when the server runs on your own computer):
            4. File path to CSV or JSON: "/path/to/data.csv" or "/path/to/data.json"
            For chart_type locator_map, each row is one pin: give "longitude" and "latitude"
            columns (degrees) and an optional "title" column.
        chart_type: Type of chart to create. Use list_chart_types to see what each one is for.
            Bars: bar, stacked_bar, grouped_bar, split_bar, bullet_bar
            Columns: column, stacked_column, grouped_column, multiple_column
            Lines and areas: line, multiple_line, area, dual_axis
            Shares of a whole: pie, donut, multiple_pie, multiple_donut
            Seats each party won in a parliament or council: election_donut, not donut
            Changes, gaps and ranges: waterfall, arrow, dot_plot, range_plot
            Other: scatter, table
            Maps: choropleth_map, symbol_map, locator_map
        chart_config: Complete chart configuration as a Pydantic model dict
        folder: Optional folder to create the chart in, as a path such as
                "Newsroom / Elections". Use list_folders to see the choices.
                When omitted, the chart goes in the account's top level.
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        Chart ID, editor URL, and an inline
        PNG preview image (if export succeeds)
    """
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
    if access_token:
        args["access_token"] = access_token
    arguments = cast("CreateChartArgs", args)
    chart_data, images = await create_chart_handler(arguments)

    chart_id = chart_data["chart_id"]
    edit_url = chart_data["edit_url"]
    title = chart_data.get("title", "")
    image_item = images[0] if images else None

    # Build non-Apps fallback content (TextContent + optional ImageContent)
    fallback: list[TextContent | ImageContent] = [
        TextContent(
            type="text",
            text=f"Chart '{title}' created (ID: {chart_id}). Edit: {edit_url}",
        )
    ]
    if image_item:
        fallback.append(image_item)

    return ToolResult(
        content=fallback,
        structured_content=chart_preview_app(
            chart_id=chart_id,
            title=title,
            image=image_item,
            no_image_text="Chart created (preview too large or unavailable)",
            state={"edit_url": edit_url},
            downloads=_can_offer_downloads(access_token),
            publish=_can_offer_downloads(access_token),
        ),
    )


@mcp.tool(
    title="Publish chart",
    app=True,
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def publish_chart(chart_id: str, access_token: str | None = None) -> ToolResult:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Publish a Datawrapper chart to make it publicly accessible and render a preview in chat.
    IMPORTANT: Only use this tool when the user explicitly requests to publish the chart.
    Do not automatically publish charts after creation unless specifically asked.

    Args:
        chart_id: ID of the chart to publish
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        Public URL plus an inline preview when available
    """
    arguments = cast(
        "PublishChartArgs",
        {
            "chart_id": chart_id,
            **({"access_token": access_token} if access_token else {}),
        },
    )
    chart_data, images = await publish_chart_handler(arguments)

    public_url = chart_data.get("public_url", "")
    chart_id = chart_data.get("chart_id", chart_id)
    title = chart_data.get("title", "")
    edit_url = chart_data.get("edit_url", "")

    image_item = images[0] if images else None

    # Build non-Apps fallback content (TextContent + optional ImageContent)
    fallback: list[TextContent | ImageContent] = [
        TextContent(
            type="text",
            text=(
                f"Chart '{title}' published (ID: {chart_id}). Public URL: {public_url}"
            ),
        )
    ]
    if image_item:
        fallback.append(image_item)

    return ToolResult(
        content=fallback,
        structured_content=chart_preview_app(
            chart_id=chart_id,
            title=title or f"Chart {chart_id}",
            image=image_item,
            no_image_text="Chart published (preview too large or unavailable)",
            state={"public_url": public_url, "edit_url": edit_url},
            downloads=_can_offer_downloads(access_token),
        ),
    )


@mcp.tool(
    title="Get chart",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def get_chart(
    chart_id: str,
    include_data: bool = True,
    access_token: str | None = None,
) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Get information about an existing Datawrapper chart,
    including its data, complete configuration, metadata, and URLs.

    The result can be used to:
    - Read the chart's data, for any chart the account can open
    - Change the data: edit the rows, then send all of them to update_chart,
      which replaces the old data
    - Understand how a chart is styled and configured
    - Adapt the configuration to a new dataset
    - Clone a chart's styling to create similar visualizations

    Returns:
    - chart_id: The chart's unique identifier
    - title: Chart title
    - type: Simplified chart type name (bar, line, stacked_bar, etc.) - same format
            as used in list_chart_types and create_chart
    - config: Complete Pydantic model configuration including all styling,
              colors, axes, tooltips, annotations, and other properties.
              The chart's rows are in config.data
    - public_url: Public URL if published
    - edit_url: Editor URL

    Args:
        chart_id: ID of the chart to retrieve
        include_data: Whether to include the chart's rows. Set this to false when you
                      only need the settings, because some charts have thousands of rows.
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        Chart information including its data, complete configuration and URLs
    """
    arguments = cast(
        "GetChartArgs",
        {
            "chart_id": chart_id,
            "include_data": include_data,
            **({"access_token": access_token} if access_token else {}),
        },
    )
    result = await get_chart_info_handler(arguments)
    return result[0].text


@mcp.tool(
    title="Update chart",
    app=True,
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def update_chart(
    chart_id: str,
    data: str | list[Any] | dict[str, Any] | None = None,
    chart_config: dict[str, Any] | str | None = None,
    access_token: str | None = None,
) -> ToolResult:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Update an existing Datawrapper chart's data or configuration using Pydantic models.

    ⚠️ IMPORTANT LIMITATION: You CANNOT change the chart type with this tool.
    Chart types are immutable once created. To change from one chart type to another
    (e.g., column → stacked_bar, or line → area), you must create a new chart instead.

    WHAT YOU CAN UPDATE:
    • Chart data (add/modify/replace data points)
    • Title, intro, byline, source information
    • Colors, styling, axes configuration
    • Tooltips, annotations, labels
    • Any other configuration options for the existing chart type

    WHAT YOU CANNOT UPDATE:
    ✗ Chart type (bar, line, column, etc.) - this is permanent

    The chart_config must use high-level Pydantic fields only (title, intro,
    byline, source_name, source_url, etc.). Do NOT use low-level serialized structures
    like 'metadata', 'visualize', or other internal API fields.

    STYLING UPDATES:
    Setting names differ by chart type, so use get_chart_schema to see the ones this
    chart has. Copy an example only for the types listed in front of it:
    - every type except waterfall, table, choropleth_map, symbol_map, locator_map: {"color_category": {"sales": "#ff0000"}}
    - bar, stacked_bar, grouped_bar, split_bar, bullet_bar: {"show_value_labels": true, "value_label_format": "0,0"}
    - column, stacked_column, grouped_column, multiple_column: {"show_value_labels": "always", "value_labels_format": "0,0"}
    - line: {"lines": [{"column": "sales", "width": "style2"}]}
    - line, area, multiple_line, multiple_column, dual_axis: {"custom_range_y": [0, 200], "tooltip_number_format": "0.0"}

    See https://datawrapper.readthedocs.io/en/latest/ for detailed examples.
    The provided config will be validated through Pydantic and merged with the existing
    chart configuration.

    Args:
        chart_id: ID of the chart to update
        data: New chart data (optional). Same formats as create_chart.
        chart_config: Updated chart configuration using high-level Pydantic fields (optional)
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        Confirmation message, editor URL, any warnings about settings that were ignored, and
        an inline PNG preview image (if export succeeds)
    """
    # Claude may send this as a JSON string. ChartData reads data that is JSON text,
    # because it treats text and lists differently.
    parsed_config: dict[str, Any] | None = (
        json.loads(chart_config) if isinstance(chart_config, str) else chart_config
    )

    arguments: dict[str, Any] = {"chart_id": chart_id}
    # Some assistants send the text "null" to mean no new data.
    if data is not None and data != "null":
        arguments["data"] = data
    if parsed_config is not None:
        arguments["chart_config"] = parsed_config
    if access_token:
        arguments["access_token"] = access_token

    chart_data, images = await update_chart_handler(cast("UpdateChartArgs", arguments))

    edit_url = chart_data.get("edit_url", "")
    title = chart_data.get("title", "")
    image_item = images[0] if images else None

    # Build non-Apps fallback content (TextContent + optional ImageContent)
    fallback: list[TextContent | ImageContent] = [
        TextContent(
            type="text",
            text=f"Chart '{title}' updated (ID: {chart_id}). Edit: {edit_url}",
        )
    ]
    if image_item:
        fallback.append(image_item)

    return ToolResult(
        content=fallback,
        structured_content=chart_preview_app(
            chart_id=chart_id,
            title=title,
            image=image_item,
            no_image_text="Chart updated (preview too large or unavailable)",
            state={"edit_url": edit_url},
            downloads=_can_offer_downloads(access_token),
            publish=_can_offer_downloads(access_token),
        ),
    )


@mcp.tool(
    title="Delete chart",
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=True,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def delete_chart(chart_id: str, access_token: str | None = None) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Delete a Datawrapper chart permanently.

    Args:
        chart_id: ID of the chart to delete
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        Confirmation message
    """
    result = await delete_chart_handler(
        {
            "chart_id": chart_id,
            **({"access_token": access_token} if access_token else {}),
        }
    )
    return result[0].text


@mcp.tool(
    title="Export chart",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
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
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Export a Datawrapper chart as a PNG, SVG or PDF.
    A PNG is displayed inline. An SVG or PDF is returned as a file.
    The chart must be created first using create_chart.
    IMPORTANT: Only use this tool when the user explicitly requests to see the chart image
    or export it. Do not automatically export charts after creation unless specifically asked.

    Args:
        chart_id: ID of the chart to export
        format: "png" to show the chart as an image, "svg" for a file that can be
                edited in design software, or "pdf" for print
        width: Width of the chart in pixels (optional)
        height: Height of the chart in pixels (optional)
        plain: If true, exports only the visualization without header/footer
        zoom: PNG only. Scale multiplier for resolution, e.g., 3 = 3x resolution
              (optional). Defaults to 2.
        transparent: If true, exports with transparent background
        border_width: Margin around visualization in pixels
        border_color: Color of the border, e.g., '#FFFFFF' (optional)
        mode: Color mode. "cmyk" is for print and works with PDF only.
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.
        timeout: Seconds to wait for the export before giving up (optional).
                 Defaults to 30s. Large or complex charts (e.g. high zoom values)
                 may need a longer timeout to finish rendering server-side.

    Returns:
        The PNG image, or a short note and the SVG or PDF file
    """
    args: dict[str, Any] = {
        "chart_id": chart_id,
        "format": format,
        "plain": plain,
        "transparent": transparent,
        "border_width": border_width,
        "mode": mode,
    }
    if width is not None:
        args["width"] = width
    if height is not None:
        args["height"] = height
    if zoom is not None:
        args["zoom"] = zoom
    if border_color is not None:
        args["border_color"] = border_color
    if access_token:
        args["access_token"] = access_token
    if timeout is not None:
        args["timeout"] = timeout

    return await export_chart_handler(cast("ExportChartArgs", args))


@mcp.tool(
    title="Download chart from the preview",
    # Only for the preview's buttons. Apps such as Claude hide it from the model.
    app=AppConfig(visibility=["app"]),
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def download_chart(
    chart_id: str,
    format: Literal["png", "svg", "pdf"],
    access_token: str | None = None,
) -> dict[str, str]:
    """Used by the download buttons in the chart preview. Do not call this tool.
    To export a chart, use export_chart instead.

    Args:
        chart_id: ID of the chart to download
        format: File type, "png", "svg" or "pdf"
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        The file's name, type and base64 contents
    """
    args: dict[str, Any] = {"chart_id": chart_id, "format": format}
    if access_token:
        args["access_token"] = access_token
    return await download_chart_handler(cast("ExportChartArgs", args))


@mcp.tool(
    title="Publish chart from the preview",
    # Only for the preview's Publish button. Apps such as Claude hide it from
    # the model, which has publish_chart.
    app=AppConfig(visibility=["app"]),
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def publish_for_preview(
    chart_id: str, access_token: str | None = None
) -> dict[str, str]:
    """Used by the Publish button in the chart preview. Do not call this tool.
    To publish a chart, use publish_chart instead.

    Args:
        chart_id: ID of the chart to publish
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        The chart's ID and its public URL
    """
    args: dict[str, Any] = {"chart_id": chart_id}
    if access_token:
        args["access_token"] = access_token
    return await publish_for_preview_handler(cast("PublishChartArgs", args))


@mcp.tool(
    title="Duplicate chart",
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def duplicate_chart(
    chart_id: str,
    title: str | None = None,
    folder: str | None = None,
    access_token: str | None = None,
) -> Sequence[TextContent | ImageContent]:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Duplicate a Datawrapper chart, as the editor's "Duplicate" button does. The
    duplicate keeps everything: data (including cells edited in the editor),
    styling, number formats, annotations, theme and size. Use it to start a new chart from one
    already made, then change it with update_chart. To make a chart of the same
    kind with different data from scratch, use create_chart instead.

    Args:
        chart_id: ID of the chart to copy
        title: Title for the copy (optional; Datawrapper adds "(Copy)" to the
               original's title otherwise)
        folder: Path of the folder to put the copy in, such as
                "Newsroom / Elections" (optional; it stays next to the
                original otherwise). Use list_folders to see the choices.
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        The copy's chart_id, the ID it was copied from, its title and editor URL
        as JSON, and an inline PNG preview image (if export succeeds)
    """
    args: dict[str, Any] = {"chart_id": chart_id}
    if title is not None:
        args["title"] = title
    if folder:
        args["folder"] = folder
    if access_token:
        args["access_token"] = access_token
    metadata, images = await duplicate_chart_handler(cast("DuplicateChartArgs", args))
    return [TextContent(type="text", text=json.dumps(metadata, indent=2)), *images]


@mcp.tool(
    title="List folders",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def list_folders(access_token: str | None = None) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    List the folders in the Datawrapper account: personal folders and the
    folders of every team the account belongs to.

    Use the path of a folder, such as "Newsroom / Elections", as the folder
    argument of create_chart, move_chart or create_folder.

    Args:
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        JSON list of folders, each with its path, ID, name, parent ID and team ID
    """
    arguments = cast(
        "ListFoldersArgs", {"access_token": access_token} if access_token else {}
    )
    result = await list_folders_handler(arguments)
    return result[0].text


@mcp.tool(
    title="Create folder",
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=False,
        open_world_hint=True,
    ),
)
async def create_folder(
    name: str,
    parent: str | None = None,
    team_id: str | None = None,
    access_token: str | None = None,
) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Create a folder. Call list_folders first to check that a suitable folder
    does not already exist.

    Args:
        name: Name of the new folder
        parent: Optional path of the folder to create it inside, such as
                "Newsroom". When omitted, it is created at the top level.
        team_id: Optional team that owns the folder. A folder made inside a
                 team's folder belongs to that team already.
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        The new folder's path, ID, name, parent ID and team ID as JSON
    """
    args: dict[str, Any] = {"name": name}
    if parent:
        args["parent"] = parent
    if team_id:
        args["team_id"] = team_id
    if access_token:
        args["access_token"] = access_token
    result = await create_folder_handler(cast("CreateFolderArgs", args))
    return result[0].text


@mcp.tool(
    title="Move chart to folder",
    annotations=ToolAnnotations(
        read_only_hint=False,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def move_chart(
    chart_id: str, folder: str, access_token: str | None = None
) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Move a chart into a folder. Moving into a team's folder also moves the chart
    into that team.

    Args:
        chart_id: ID of the chart to move
        folder: Path of the destination folder, such as "Newsroom / Elections".
                Use list_folders to see the choices.
        access_token: Optional Datawrapper API token. When omitted, uses the token
                      in the request's Authorization header, or
                      DATAWRAPPER_ACCESS_TOKEN when the server runs on your own
                      computer.

    Returns:
        The chart ID and its new folder as JSON
    """
    args: dict[str, Any] = {"chart_id": chart_id, "folder": folder}
    if access_token:
        args["access_token"] = access_token
    result = await move_chart_handler(cast("MoveChartArgs", args))
    return result[0].text


@mcp.tool(
    title="Search charts",
    annotations=ToolAnnotations(
        read_only_hint=True,
        destructive_hint=False,
        idempotent_hint=True,
        open_world_hint=True,
    ),
)
async def search_charts(
    search: str | None = None,
    folder: str | None = None,
    team_id: str | None = None,
    order_by: Literal["modified", "created", "title"] = "modified",
    ascending: bool = False,
    limit: int = 10,
    access_token: str | None = None,
) -> str:
    """⚠️ DATAWRAPPER MCP TOOL ⚠️
    This is part of the Datawrapper MCP server integration.

    ---

    Find existing charts when you do not have a chart ID. Published and
    unpublished charts both come back. Use the chart_id of a result with
    get_chart, update_chart, duplicate_chart or move_chart.

    Only the title is searched, not the data or notes. Give a search word or a
    folder: listing a large account with neither can be slow and may time out.
    This cannot filter by chart type; each result shows its type, so check it.

    Args:
        search: Words to look for in chart titles
        folder: Path of a folder to look in, such as "Newsroom / Elections".
                Use list_folders to see the choices.
        team_id: Only charts that belong to this team
        order_by: "modified" (default), "created" or "title"
        ascending: Oldest or A-to-Z first. By default the newest come first.
        limit: How many charts to return, from 1 to 50. Default 10.
        access_token: Optional Datawrapper API token. When provided, uses the
                      caller's account. When omitted, falls back to the server's
                      DATAWRAPPER_ACCESS_TOKEN env var.

    Returns:
        JSON with "total" (all matches) and "charts", each with its chart_id,
        title, type, folder_id, dates and whether it is published
    """
    args: dict[str, Any] = {
        "order_by": order_by,
        "ascending": ascending,
        "limit": limit,
    }
    if search:
        args["search"] = search
    if folder:
        args["folder"] = folder
    if team_id:
        args["team_id"] = team_id
    if access_token:
        args["access_token"] = access_token
    result = await search_charts_handler(cast("SearchChartsArgs", args))
    return result[0].text


def main() -> None:  # pragma: no cover - trivial stdio entry point
    """Run the MCP server with stdio transport."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
