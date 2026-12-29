"""Handler for retrieving chart information."""

import asyncio
import json

from datawrapper import get_chart
from mcp.types import TextContent

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.types import GetChartArgs


async def get_chart_info(arguments: GetChartArgs) -> list[TextContent]:
    """Get information about an existing chart including complete configuration.

    Args:
        arguments: The chart ID and an optional Datawrapper access token.

    Returns:
        A one-item list holding JSON text with the chart's details.
    """
    chart_id = arguments["chart_id"]
    token = arguments.get("access_token")

    # Get chart using factory function. Synchronous and network-bound, so
    # run it off the event loop (see export.py/preview.py).
    chart = await asyncio.to_thread(get_chart, chart_id, access_token=token)

    # Get the complete config
    config = chart.model_dump()

    # Convert DataFrame to list of records if data exists
    if config.get("data") is not None and hasattr(config["data"], "to_dict"):
        config["data"] = config["data"].to_dict(orient="records")

    # Convert API type to simplified name for consistency with list_chart_types
    known = CHART_TYPES.from_api_id(chart.chart_type)
    simplified_type = known.name if known else chart.chart_type

    result = {
        "chart_id": chart.chart_id,
        "title": chart.title,
        "type": simplified_type,
        "config": config,
        "public_url": chart.get_public_url(),
        "edit_url": chart.get_editor_url(),
    }

    return [TextContent(type="text", text=json.dumps(result, indent=2))]
