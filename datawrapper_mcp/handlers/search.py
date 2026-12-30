"""Handler for searching the charts in a Datawrapper account."""

import asyncio
import json
import os
from typing import Any

import requests
from datawrapper import Datawrapper
from mcp.types import TextContent

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.folders import Folders
from datawrapper_mcp.types import SearchChartsArgs

# The words an agent uses, and the names Datawrapper's API expects.
ORDER_FIELDS = {"modified": "lastModifiedAt", "created": "createdAt", "title": "title"}

DEFAULT_LIMIT = 10
MAX_LIMIT = 50


def _describe(chart: dict[str, Any]) -> dict[str, Any]:
    """Boil a chart from Datawrapper's listing down to what an agent needs.

    Args:
        chart: One chart as the Datawrapper API lists it.

    Returns:
        The chart's ID, title, type, folder ID, dates and whether it is
        published. Published charts also carry their public URL.

    Examples:
        >>> _describe({"id": "abc12", "title": "Jobs", "type": "d3-bars"})["type"]
        'bar'
    """
    api_type = chart.get("type", "")
    chart_type = CHART_TYPES.from_api_id(api_type)
    result: dict[str, Any] = {
        "chart_id": chart.get("id"),
        "title": chart.get("title"),
        "type": chart_type.name if chart_type else api_type,
        "folder_id": chart.get("folderId"),
        "created_at": chart.get("createdAt"),
        "last_modified_at": chart.get("lastModifiedAt"),
        "published": bool(chart.get("publishedAt")),
    }
    if chart.get("publishedAt") and chart.get("publicUrl"):
        result["public_url"] = chart["publicUrl"]
    return result


def _list_charts(token: str | None, query: dict[str, Any]) -> dict[str, Any]:
    """Ask Datawrapper for a page of charts.

    Args:
        token: A Datawrapper access token, or None to use the environment.
        query: Keyword arguments for ``Datawrapper.get_charts``.

    Returns:
        Datawrapper's answer, with the charts under ``list`` and the number of
        matches under ``total``.

    Raises:
        ValueError: If Datawrapper takes too long to answer.
    """
    client = Datawrapper(
        access_token=token or os.environ.get("DATAWRAPPER_ACCESS_TOKEN")
    )
    try:
        answer = client.get_charts(published=False, **query)
    except requests.exceptions.ReadTimeout as error:
        raise ValueError(
            "Datawrapper took too long to list charts. Searching is fast but "
            "listing a large account is slow, so add a search word or a folder."
        ) from error
    return answer if isinstance(answer, dict) else {"list": answer or []}


async def search_charts(arguments: SearchChartsArgs) -> list[TextContent]:
    """Find charts in the account by words in the title, folder or team.

    Both published and unpublished charts come back.

    Args:
        arguments: Optional ``search`` words, ``folder`` path, ``team_id``,
            ``order_by`` ("modified", "created" or "title"), ``ascending`` flag,
            ``limit`` and Datawrapper access token.

    Returns:
        A one-item list holding the matching charts as JSON, with the total
        number of matches. An unknown folder or a slow answer from Datawrapper
        fails with a message saying how to fix the search.
    """
    token = arguments.get("access_token")
    limit = max(1, min(arguments.get("limit", DEFAULT_LIMIT), MAX_LIMIT))
    query: dict[str, Any] = {
        "search": arguments.get("search", ""),
        "team_id": arguments.get("team_id", ""),
        "order_by": ORDER_FIELDS[arguments.get("order_by", "modified")],
        "order": "ASC" if arguments.get("ascending") else "DESC",
        "limit": limit,
    }
    if "folder" in arguments:
        folders = await asyncio.to_thread(Folders.load, token)
        query["folder_id"] = folders.find(arguments["folder"]).folder_id
    answer = await asyncio.to_thread(_list_charts, token, query)
    charts = [_describe(chart) for chart in answer.get("list", [])]
    result = {"total": answer.get("total", len(charts)), "charts": charts}
    return [TextContent(type="text", text=json.dumps(result, indent=2))]
