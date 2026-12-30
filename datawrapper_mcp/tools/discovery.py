"""Tools for finding out what can be built: chart types, settings and guides."""

import json
from collections.abc import Sequence
from typing import Any, cast

from fastmcp import FastMCP
from mcp.types import ImageContent, TextContent

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.guides import Guides
from datawrapper_mcp.types import GetChartSchemaArgs

from ._common import annotations


async def list_chart_types() -> Sequence[TextContent | ImageContent]:
    """List the chart types, what each is for and how to lay out its data.

    After choosing a type, use get_chart_schema(chart_type) to see a sample
    table and its settings.

    Returns:
        The chart types with descriptions and data layouts.
    """
    result = "Available Datawrapper chart types:\n\n"
    for chart_type in CHART_TYPES:
        result += f"• {chart_type.name}: {chart_type.description}\n"
        result += f"  Data: {chart_type.data_note}\n"

    result += "\nTo see a sample table and the settings of a specific type, use:\n"
    result += "get_chart_schema(chart_type='your_chosen_type')"

    return [TextContent(type="text", text=result)]


async def get_chart_schema(
    chart_type: str, settings: list[str] | str | None = None
) -> str:
    """Look up the settings a chart type accepts in chart_config.

    Call it first with only chart_type, before making a type you haven't made
    yet. It returns how to lay out the data, a small working sample, and a short
    list of every setting with its name, kind of value and purpose. Then call it
    again with the names of the settings you plan to use, for their defaults,
    allowed values and the fields of nested objects such as lines.

    Args:
        chart_type: Chart type to look up.
        settings: Names of settings to get full details for, such as
            ["lines", "text_annotations"]. Leave it out for the short list.

    Returns:
        JSON with the data layout, a sample and the short list of settings, or
        the JSON schema of the ones named.
    """
    from datawrapper_mcp.handlers.schema import get_chart_schema as handler

    if isinstance(settings, str):
        # Claude may send the list as a JSON string. If it isn't JSON, it's one name.
        try:
            settings = cast("list[str]", json.loads(settings))
        except json.JSONDecodeError:
            settings = [settings]

    args: dict[str, Any] = {"chart_type": chart_type}
    if settings:
        args["settings"] = settings
    result = await handler(cast("GetChartSchemaArgs", args))
    return result[0].text


async def get_guide(topic: str | None = None) -> str:
    """Read a short how-to guide. Leave out the topic to list the guides.

    Guides cover example settings by chart type, notes and shading, data
    formats and folders. Read one before doing that kind of work.

    Args:
        topic: The guide to read, such as "styling".

    Returns:
        The guide, or the list of guides when no topic is given.
    """
    guides = Guides()
    return guides.read(topic) if topic else guides.index()


async def chart_types_resource() -> str:
    """Short index of the available Datawrapper chart types."""
    index = await list_chart_types()
    return "\n".join(item.text for item in index if isinstance(item, TextContent))


async def chart_schema_resource(chart_type: str) -> str:
    """Short list of the settings one chart type accepts in chart_config."""
    return await get_chart_schema(chart_type)


async def guide_resource(topic: str) -> str:
    """A short how-to guide, such as styling or data."""
    return await get_guide(topic)


def register(mcp: FastMCP) -> None:
    """Add these tools and resources to the server.

    Args:
        mcp: The server to add them to.
    """
    read_only = annotations(read_only=True, open_world=False)
    mcp.tool(title="List chart types", annotations=read_only)(list_chart_types)
    mcp.tool(title="Look up chart settings", annotations=read_only)(get_chart_schema)
    mcp.tool(title="Read a how-to guide", annotations=read_only)(get_guide)
    mcp.resource("datawrapper://chart-types")(chart_types_resource)
    mcp.resource("datawrapper://chart-types/{chart_type}/schema")(chart_schema_resource)
    mcp.resource("datawrapper://guides/{topic}")(guide_resource)
