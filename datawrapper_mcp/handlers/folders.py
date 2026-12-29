"""Handlers for listing and creating Datawrapper folders and moving charts."""

import asyncio
import json

from datawrapper import Folder, get_chart
from mcp.types import TextContent

from datawrapper_mcp.folders import Folders
from datawrapper_mcp.types import CreateFolderArgs, ListFoldersArgs, MoveChartArgs


def _describe(folder: Folder, folders: Folders) -> dict[str, object]:
    """Describe a folder for an agent.

    Args:
        folder: The folder to describe.
        folders: The collection it came from, used to spell out its path.

    Returns:
        The folder's path, name, ID, parent ID and team ID.
    """
    return {
        "path": folders.path_of(folder),
        "folder_id": folder.folder_id,
        "name": folder.name,
        "parent_id": folder.parent_id,
        "team_id": folder.team_id,
    }


async def list_folders(arguments: ListFoldersArgs) -> list[TextContent]:
    """List every folder the account can see, personal and team.

    Args:
        arguments: An optional Datawrapper access token.

    Returns:
        A one-item list holding the folders as JSON.
    """
    folders = await asyncio.to_thread(Folders.load, arguments.get("access_token"))
    result = [_describe(folder, folders) for folder in folders.folders]
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def create_folder(arguments: CreateFolderArgs) -> list[TextContent]:
    """Create a folder, optionally inside another folder or a team.

    Args:
        arguments: The new folder's name, an optional parent folder path, an
            optional team ID and an optional Datawrapper access token.

    Returns:
        A one-item list holding the new folder as JSON.
    """
    token = arguments.get("access_token")
    folders = await asyncio.to_thread(Folders.load, token)
    parent = folders.find(arguments["parent"]) if "parent" in arguments else None
    team_id = arguments.get("team_id") or (parent.team_id if parent else None)
    folder = await asyncio.to_thread(
        Folder.create,
        arguments["name"],
        parent_id=parent.folder_id if parent else None,
        team_id=team_id,
        access_token=token,
    )
    folders.folders.append(folder)
    folders = Folders(folders.folders)
    return [
        TextContent(type="text", text=json.dumps(_describe(folder, folders), indent=2))
    ]


async def move_chart(arguments: MoveChartArgs) -> list[TextContent]:
    """Move a chart into a folder.

    Datawrapper moves the chart into the folder's team on its own.

    Args:
        arguments: The chart ID, the destination folder path and an optional
            Datawrapper access token.

    Returns:
        A one-item list holding the chart ID and its new folder as JSON.
    """
    token = arguments.get("access_token")
    folders = await asyncio.to_thread(Folders.load, token)
    folder = folders.find(arguments["folder"])
    chart = await asyncio.to_thread(
        get_chart, arguments["chart_id"], access_token=token
    )
    await asyncio.to_thread(chart.move, folder.folder_id, access_token=token)
    result = {
        "chart_id": arguments["chart_id"],
        "folder": folders.path_of(folder),
        "folder_id": folder.folder_id,
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]
