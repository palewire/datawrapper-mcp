"""Tests for finding folders by path and the folder tools."""

from unittest.mock import MagicMock, patch

import pytest
from datawrapper import Folder

from datawrapper_mcp.folders import Folders
from datawrapper_mcp.handlers.folders import create_folder, list_folders, move_chart

TREE = [
    Folder(folder_id=1, name="Newsroom"),
    Folder(folder_id=2, name="Elections", parent_id=1),
    Folder(folder_id=3, name="Elections", parent_id=4, team_id="team1"),
    Folder(folder_id=4, name="Desk", team_id="team1"),
    Folder(folder_id=5, name="Desk", team_id="team2"),
]


def test_path_of_names_every_folder_from_the_top():
    """A nested folder's path starts at the outermost folder."""
    assert Folders(TREE).path_of(TREE[1]) == "Newsroom / Elections"


def test_find_ignores_case_and_spacing():
    """Capital letters and spaces around slashes do not matter."""
    assert Folders(TREE).find(" newsroom/ELECTIONS ").folder_id == 2


def test_find_accepts_a_folder_id():
    """A folder ID from list_folders works as an exact override."""
    assert Folders(TREE).find("4").folder_id == 4


def test_find_with_no_match_lists_the_choices():
    """A path that names nothing lists the folders to choose from."""
    with pytest.raises(ValueError, match="No folder matches 'Sports'") as error:
        Folders(TREE).find("Sports")
    assert "Newsroom / Elections (ID 2)" in str(error.value)


def test_find_with_two_matches_lists_both():
    """Two teams with the same folder name make the path ambiguous."""
    with pytest.raises(ValueError, match="More than one folder") as error:
        Folders(TREE).find("Desk")
    assert "team1" in str(error.value)
    assert "team2" in str(error.value)


async def test_list_folders_returns_paths():
    """The listing includes each folder's path and IDs."""
    with patch("datawrapper_mcp.folders.Folder.list_all", return_value=TREE):
        result = await list_folders({})
    assert '"path": "Newsroom / Elections"' in result[0].text
    assert '"team_id": "team1"' in result[0].text


async def test_create_folder_inside_a_parent_uses_the_parents_team():
    """A folder made in a team's folder is created for that team."""
    made = Folder(folder_id=9, name="Senate", parent_id=4, team_id="team1")
    with (
        patch("datawrapper_mcp.folders.Folder.list_all", return_value=TREE),
        patch(
            "datawrapper_mcp.handlers.folders.Folder.create", return_value=made
        ) as create,
    ):
        result = await create_folder({"name": "Senate", "parent": "4"})
    create.assert_called_once_with(
        "Senate", parent_id=4, team_id="team1", access_token=None
    )
    assert '"path": "Desk / Senate"' in result[0].text


async def test_move_chart_moves_to_the_folder_found_by_path():
    """The chart moves to the folder the path names."""
    chart = MagicMock()
    with (
        patch("datawrapper_mcp.folders.Folder.list_all", return_value=TREE),
        patch("datawrapper_mcp.handlers.folders.get_chart", return_value=chart),
    ):
        result = await move_chart({"chart_id": "abc12", "folder": "Newsroom"})
    chart.move.assert_called_once_with(1, access_token=None)
    assert '"folder": "Newsroom"' in result[0].text
