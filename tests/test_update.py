"""Tests for update_chart validation."""

import copy
from unittest.mock import MagicMock, patch

import pytest
from datawrapper import BarChart, Datawrapper, LineChart

from datawrapper_mcp.handlers.update import update_chart


async def test_update_with_high_level_fields(mock_api_token, mock_get_chart):
    """Test that high-level Pydantic fields are accepted."""
    from datawrapper_mcp.handlers.update import update_chart

    # Configure the mock chart that will be returned by get_chart
    mock_chart = mock_get_chart.return_value
    mock_chart.model_dump.return_value = {"title": "Original Title"}
    mock_chart.update = MagicMock()

    # Mock type() to return a chart class with model_validate
    with patch("datawrapper_mcp.handlers.update.type") as mock_type:
        mock_chart_class = MagicMock()
        mock_type.return_value = mock_chart_class

        # Mock model_validate to return a validated instance
        validated_chart = MagicMock()
        validated_chart.model_dump.return_value = {
            "title": "Updated Chart Title",
            "intro": "This is an updated introduction",
            "byline": "Updated Author",
            "source_name": "Updated Source",
            "source_url": "https://example.com/updated",
        }
        mock_chart_class.model_validate.return_value = validated_chart

        # Use high-level Pydantic fields
        arguments = {
            "chart_id": "test123",
            "chart_config": {
                "title": "Updated Chart Title",
                "intro": "This is an updated introduction",
                "byline": "Updated Author",
                "source_name": "Updated Source",
                "source_url": "https://example.com/updated",
            },
        }

        metadata, _images = await update_chart(arguments)

        # Verify update was called without access_token (library auto-retrieves from env)
        mock_chart.update.assert_called_once_with(access_token=None)

        # Verify result contains chart metadata
        assert "chart_id" in metadata
        assert "edit_url" in metadata


async def test_update_merges_with_existing_config(
    mock_api_token, mock_get_chart, mock_bar_chart_class
):
    """Test that new config is merged with existing config."""
    from datawrapper_mcp.handlers.update import update_chart

    # Set up existing chart config
    mock_chart = mock_get_chart.return_value
    mock_chart.model_dump.return_value = {
        "title": "Original Title",
        "intro": "Original intro",
        "byline": "Original Author",
        "source_name": "Original Source",
    }
    mock_chart.update = MagicMock()

    # Mock type() to return a chart class with model_validate
    with patch("datawrapper_mcp.handlers.update.type") as mock_type:
        mock_chart_class = MagicMock()
        mock_type.return_value = mock_chart_class

        # Mock model_validate to return a validated instance with merged config
        validated_chart = MagicMock()
        validated_chart.model_dump.return_value = {
            "title": "New Title",
            "intro": "New intro",
            "byline": "Original Author",
            "source_name": "Original Source",
        }
        mock_chart_class.model_validate.return_value = validated_chart

        # Update only title and intro
        arguments = {
            "chart_id": "test123",
            "chart_config": {
                "title": "New Title",
                "intro": "New intro",
            },
        }

        metadata, _images = await update_chart(arguments)

        # Verify update was called without access_token (library auto-retrieves from env)
        mock_chart.update.assert_called_once_with(access_token=None)

        # Verify result indicates success
        assert "chart_id" in metadata


async def test_update_validates_through_pydantic(mock_api_token, mock_get_chart):
    """Test that config is validated through Pydantic's validate_assignment."""
    from datawrapper_mcp.handlers.update import update_chart

    mock_chart = mock_get_chart.return_value
    mock_chart.update = MagicMock()

    arguments = {
        "chart_id": "test123",
        "chart_config": {"title": "Updated Title", "intro": "Test intro"},
    }

    metadata, _images = await update_chart(arguments)

    # Verify setattr was called for each config item
    # (Pydantic validates automatically due to validate_assignment=True)
    assert mock_chart.title == "Updated Title"
    assert mock_chart.intro == "Test intro"

    # Verify update was called without access_token (library auto-retrieves from env)
    mock_chart.update.assert_called_once_with(access_token=None)

    # Verify result indicates success
    assert "chart_id" in metadata


async def test_update_without_api_token(no_api_token):
    """Test that update fails gracefully without API token."""
    from datawrapper_mcp.handlers.update import update_chart

    # Mock get_chart to raise the error that datawrapper library raises without token
    with patch("datawrapper_mcp.handlers.update.get_chart") as mock_get_chart:
        from datawrapper.exceptions import FailedRequestError

        # Create a mock response object with status_code attribute
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = (
            "Unauthorized: DATAWRAPPER_ACCESS_TOKEN environment variable not set"
        )

        # Simulate the 401 error that datawrapper raises when token is missing
        mock_get_chart.side_effect = FailedRequestError(mock_response)

        arguments = {"chart_id": "test123", "chart_config": {"title": "New Title"}}

        # The library will raise FailedRequestError when no token is available
        try:
            _metadata, _images = await update_chart(arguments)
        except FailedRequestError as e:
            # This is expected - the library raises FailedRequestError when no token
            assert "401" in str(e) or "Unauthorized" in str(e)


async def test_update_with_invalid_chart_id(mock_api_token):
    """Test that update handles invalid chart ID gracefully."""
    from datawrapper_mcp.handlers.update import update_chart

    # Mock get_chart to raise an exception
    with patch(
        "datawrapper_mcp.handlers.update.get_chart",
        side_effect=Exception("Chart not found"),
    ):
        arguments = {"chart_id": "invalid123", "chart_config": {"title": "New Title"}}

        # The call_tool wrapper catches exceptions, but we're calling directly
        # so we expect the exception to propagate
        try:
            _metadata, _images = await update_chart(arguments)
        except Exception as e:
            # This is expected - the function raises when chart not found
            assert "Chart not found" in str(e)


async def test_update_preserves_chart_type(
    mock_api_token, mock_get_chart, mock_bar_chart_class
):
    """Test that update preserves the chart type."""
    from datawrapper_mcp.handlers.update import update_chart

    mock_chart = mock_get_chart.return_value
    mock_chart.chart_type = "d3-bars"
    mock_chart.model_dump.return_value = {"title": "Test"}
    mock_chart.update = MagicMock()

    # Mock type() to return a chart class with model_validate
    with patch("datawrapper_mcp.handlers.update.type") as mock_type:
        mock_chart_class = MagicMock()
        mock_type.return_value = mock_chart_class

        # Mock model_validate to return a validated instance
        validated_chart = MagicMock()
        validated_chart.model_dump.return_value = {"title": "New Title"}
        mock_chart_class.model_validate.return_value = validated_chart

        arguments = {"chart_id": "test123", "chart_config": {"title": "New Title"}}

        _result = await update_chart(arguments)

        # Verify chart type wasn't changed
        assert mock_chart.chart_type == "d3-bars"

        # Verify update was successful
        mock_chart.update.assert_called_once()


async def test_update_uses_direct_attribute_assignment(mock_api_token, mock_get_chart):
    """Test that update uses direct attribute assignment with setattr."""
    from datawrapper_mcp.handlers.update import update_chart

    mock_chart = mock_get_chart.return_value
    mock_chart.update = MagicMock()

    arguments = {"chart_id": "test123", "chart_config": {"title": "New Title"}}

    metadata, _images = await update_chart(arguments)

    # Verify attribute was set directly (no type() or model_validate calls)
    assert mock_chart.title == "New Title"

    # Verify update was called without access_token (library auto-retrieves from env)
    mock_chart.update.assert_called_once_with(access_token=None)

    # Verify result indicates success
    assert "chart_id" in metadata


async def test_update_invalid_config_raises_helpful_value_error(
    mock_api_token, mock_get_chart
):
    """An error while applying chart_config should surface a ValueError with
    guidance, not the raw underlying exception."""
    from datawrapper_mcp.handlers.update import update_chart

    mock_chart = mock_get_chart.return_value
    broken_fields = MagicMock()
    broken_fields.items.side_effect = RuntimeError("boom")
    mock_chart.__class__ = type("BrokenChart", (), {"model_fields": broken_fields})

    arguments = {"chart_id": "test123", "chart_config": {"title": "New Title"}}

    with pytest.raises(ValueError, match="Invalid chart configuration") as exc_info:
        await update_chart(arguments)

    assert "get_chart_schema" in str(exc_info.value)


@pytest.mark.parametrize(
    ("chart", "config", "path"),
    [
        (
            BarChart(title="t", color_category={"a": "#111111", "b": "#222222"}),
            {"color_category": {"a": "#999999"}},
            ("color-category", "map"),
        ),
        (
            LineChart(title="t", lines=[{"column": "a"}, {"column": "b"}]),
            {"lines": [{"column": "a", "width": "style2"}]},
            ("lines",),
        ),
    ],
    ids=["color_category", "lines"],
)
async def test_partial_update_does_not_delete_saved_settings(chart, config, path):
    """Entries left out of an update must not be sent to Datawrapper as null."""
    saved = {"id": "abc12", **chart.serialize_model()}

    def fake_get(self, url, *args, **kwargs):
        return "x,a,b\n1,2,3\n" if url.endswith("/data") else copy.deepcopy(saved)

    with (
        patch.object(Datawrapper, "get", fake_get),
        patch.object(Datawrapper, "patch", return_value=saved) as mock_patch,
        patch.object(Datawrapper, "put", return_value=True),
        patch("datawrapper_mcp.handlers.update.try_export_preview", return_value=None),
    ):
        await update_chart(
            {"chart_id": "abc12", "chart_config": config, "access_token": "fake"}
        )

    sent = mock_patch.call_args.kwargs["data"]["metadata"]["visualize"]
    for key in path:
        sent = sent[key]
    assert "a" in sent
    assert "b" not in sent
