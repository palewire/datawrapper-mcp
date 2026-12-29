"""Tests for the duplicate_chart handler."""

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from datawrapper import BarChart, Folder

from datawrapper_mcp.handlers.duplicate import duplicate_chart


@pytest.fixture
def library():
    """Patch the fetched chart, its copy, and the preview, keeping real classes."""
    source = MagicMock()
    source.theme = "cambio-colombia"
    copy = BarChart(title="Chart (Copy)", theme="datawrapper")
    copy.chart_id = "copy1"
    source.duplicate.return_value = copy
    with (
        patch(
            "datawrapper_mcp.handlers.duplicate.get_chart", return_value=source
        ) as mock_get,
        patch.object(BarChart, "update", autospec=True) as mock_update,
        patch.object(BarChart, "move", autospec=True) as mock_move,
        patch.object(BarChart, "get_editor_url", return_value="https://example.com"),
        patch(
            "datawrapper_mcp.handlers.duplicate.try_export_preview", return_value=None
        ),
    ):
        yield mock_get, source, copy, mock_update, mock_move


async def test_copy_uses_the_library_and_restores_the_theme(library):
    """A copy gets the original's theme back, through update()."""
    mock_get, source, copy, mock_update, mock_move = library

    metadata, images = await duplicate_chart({"chart_id": "orig1"})

    mock_get.assert_called_once_with("orig1", access_token=None)
    source.duplicate.assert_called_once_with(access_token=None)
    assert copy.theme == "cambio-colombia"
    mock_update.assert_called_once_with(copy, access_token=None)
    mock_move.assert_not_called()
    assert metadata == {
        "chart_id": "copy1",
        "copied_from": "orig1",
        "title": "Chart (Copy)",
        "edit_url": "https://example.com",
    }
    assert images == []


async def test_copy_sets_the_title_and_moves_it_to_the_folder(library):
    *_, copy, mock_update, mock_move = library

    with patch(
        "datawrapper_mcp.folders.Folder.list_all",
        return_value=[Folder(folder_id=9, name="Elections")],
    ):
        metadata, _ = await duplicate_chart(
            {
                "chart_id": "orig1",
                "title": "New",
                "folder": "elections",
                "access_token": "tok",
            }
        )

    assert metadata["title"] == "New"
    mock_update.assert_called_once_with(copy, access_token="tok")
    mock_move.assert_called_once_with(copy, 9, access_token="tok")


async def test_copy_does_not_upload_the_data_again(library):
    """Saving the copy must not rewrite its data, as pandas parsed it."""
    *_, copy, _, _ = library
    copy.data = pd.DataFrame({"a": [1]})  # a fetched chart holds its data
    assert copy.serialize_data() is not None

    await duplicate_chart({"chart_id": "orig1"})

    assert copy.serialize_data() is None


async def test_copy_with_a_bad_folder_fails_before_copying(library):
    """A folder path that matches nothing must not leave a stray copy behind."""
    source, *_ = library

    with (
        patch("datawrapper_mcp.folders.Folder.list_all", return_value=[]),
        pytest.raises(ValueError, match="No folder matches 'Sports'"),
    ):
        await duplicate_chart({"chart_id": "orig1", "folder": "Sports"})

    source.duplicate.assert_not_called()
