"""Tools for working with folders."""

from typing import Any, Literal, cast

from fastmcp import FastMCP

from datawrapper_mcp.types import (
    CreateFolderArgs,
    ListFoldersArgs,
    MoveChartArgs,
    SearchChartsArgs,
)

from ._common import annotations, with_token


async def list_folders(access_token: str | None = None) -> str:
    """List the account's folders: personal ones and those of every team.

    Use a folder's path, such as "Newsroom / Elections", wherever a tool takes a
    folder. Read get_guide("folders") for more.

    Args:
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        JSON list of folders, each with its path, ID, name, parent ID and team ID.
    """
    from datawrapper_mcp.handlers.folders import list_folders as handler

    result = await handler(cast("ListFoldersArgs", with_token({}, access_token)))
    return result[0].text


async def create_folder(
    name: str,
    parent: str | None = None,
    team_id: str | None = None,
    access_token: str | None = None,
) -> str:
    """Create a folder. Call list_folders first to see if one already fits.

    Args:
        name: Name of the new folder.
        parent: Path of the folder to create it inside, such as "Newsroom".
            Leave it out for the top level.
        team_id: Team that owns the folder. Not needed inside a team's folder.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The new folder's path, ID, name, parent ID and team ID as JSON.
    """
    from datawrapper_mcp.handlers.folders import create_folder as handler

    args: dict[str, Any] = {"name": name}
    if parent:
        args["parent"] = parent
    if team_id:
        args["team_id"] = team_id
    result = await handler(cast("CreateFolderArgs", with_token(args, access_token)))
    return result[0].text


async def move_chart(
    chart_id: str, folder: str, access_token: str | None = None
) -> str:
    """Move a chart into a folder. A team's folder also moves it into the team.

    Args:
        chart_id: ID of the chart to move.
        folder: Path of the destination folder, such as "Newsroom / Elections".
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        The chart ID and its new folder as JSON.
    """
    from datawrapper_mcp.handlers.folders import move_chart as handler

    args = {"chart_id": chart_id, "folder": folder}
    result = await handler(cast("MoveChartArgs", with_token(args, access_token)))
    return result[0].text


async def search_charts(
    search: str | None = None,
    folder: str | None = None,
    team_id: str | None = None,
    order_by: Literal["modified", "created", "title"] = "modified",
    ascending: bool = False,
    limit: int = 10,
    access_token: str | None = None,
) -> str:
    """Find existing charts when you do not have a chart ID.

    Published and unpublished charts both come back. Use a result's chart_id
    with get_chart, update_chart, duplicate_chart or move_chart. Only the title
    is searched, not the data or notes. Give a search word or a folder: listing
    a large account with neither can be slow and may time out. It cannot filter
    by chart type; each result shows its type, so check it.

    Args:
        search: Words to look for in chart titles.
        folder: Path of a folder to look in, such as "Newsroom / Elections".
        team_id: Only charts that belong to this team.
        order_by: "modified" (default), "created" or "title".
        ascending: Oldest or A-to-Z first. By default the newest come first.
        limit: How many charts to return, from 1 to 50. Default 10.
        access_token: Optional Datawrapper API token. Defaults to the token in the request's Authorization header, or to DATAWRAPPER_ACCESS_TOKEN when the server runs on your own computer.

    Returns:
        JSON with "total" (all matches) and "charts", each with its chart_id,
        title, type, folder_id, dates and whether it is published.
    """
    from datawrapper_mcp.handlers.search import search_charts as handler

    args: dict[str, Any] = {
        "order_by": order_by,
        "ascending": ascending,
        "limit": limit,
    }
    optional = {"search": search, "folder": folder, "team_id": team_id}
    args.update({key: value for key, value in optional.items() if value})
    result = await handler(cast("SearchChartsArgs", with_token(args, access_token)))
    return result[0].text


def register(mcp: FastMCP) -> None:
    """Add these tools to the server.

    Args:
        mcp: The server to add them to.
    """
    mcp.tool(title="List folders", annotations=annotations(read_only=True))(
        list_folders
    )
    mcp.tool(
        title="Create folder",
        annotations=annotations(read_only=False, idempotent=False),
    )(create_folder)
    mcp.tool(title="Move chart to folder", annotations=annotations(read_only=False))(
        move_chart
    )
    mcp.tool(title="Search charts", annotations=annotations(read_only=True))(
        search_charts
    )
