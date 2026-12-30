"""Tests for the search_charts tool."""

import json
from unittest.mock import patch

import pytest
import requests
from datawrapper import Folder

from datawrapper_mcp.handlers.search import search_charts

LISTING = {
    "total": 2,
    "list": [
        {
            "id": "abc12",
            "title": "Jobs",
            "type": "d3-bars",
            "folderId": 7,
            "createdAt": "2026-01-01T00:00:00Z",
            "lastModifiedAt": "2026-02-01T00:00:00Z",
            "publishedAt": "2026-02-01T00:00:00Z",
            "publicUrl": "https://datawrapper.dwcdn.net/abc12/1/",
        },
        {"id": "def34", "title": "Draft", "type": "mystery-type", "publishedAt": None},
    ],
}


def _patch_client(**kwargs):
    return patch("datawrapper_mcp.handlers.search.Datawrapper.get_charts", **kwargs)


async def test_search_describes_each_chart():
    """Results show friendly types, publish status and public URLs."""
    with _patch_client(return_value=LISTING):
        result = await search_charts({"search": "jobs", "access_token": "t"})

    data = json.loads(result[0].text)
    assert data["total"] == 2
    first, second = data["charts"]
    assert first["type"] == "bar"
    assert first["published"] is True
    assert first["public_url"].endswith("/abc12/1/")
    assert second["type"] == "mystery-type"
    assert second["published"] is False
    assert "public_url" not in second


async def test_search_asks_for_drafts_too_and_maps_the_options():
    """Drafts are not filtered out, and options become Datawrapper's names."""
    with _patch_client(return_value=LISTING) as get_charts:
        await search_charts(
            {"search": "jobs", "order_by": "title", "ascending": True, "limit": 500}
        )

    get_charts.assert_called_once_with(
        published=False,
        search="jobs",
        team_id="",
        order_by="title",
        order="ASC",
        limit=50,
    )


async def test_search_in_a_folder_path_uses_the_folder_id():
    """A folder path is turned into the ID Datawrapper wants."""
    tree = [Folder(folder_id=7, name="Newsroom")]
    with (
        patch("datawrapper_mcp.folders.Folder.list_all", return_value=tree),
        _patch_client(return_value=LISTING) as get_charts,
    ):
        await search_charts({"folder": "newsroom"})

    assert get_charts.call_args.kwargs["folder_id"] == 7


async def test_search_with_an_unknown_folder_lists_the_choices():
    """A folder that does not exist fails with the folders to pick from."""
    with (
        patch("datawrapper_mcp.folders.Folder.list_all", return_value=[]),
        pytest.raises(ValueError, match="No folder matches 'Sports'"),
    ):
        await search_charts({"folder": "Sports"})


async def test_slow_listing_gives_advice_in_plain_language():
    """A Datawrapper timeout tells the agent to narrow the search."""
    with (
        _patch_client(side_effect=requests.exceptions.ReadTimeout()),
        pytest.raises(ValueError, match="add a search word or a folder"),
    ):
        await search_charts({})
