"""In-memory MCP client tests exercising the full protocol stack.

These tests use FastMCP's Client with the server instance as transport,
so every call goes through tool registration, parameter validation,
middleware (error handling, rate limiting, timing), and content serialization.
"""

import base64
import json
from typing import ClassVar
from unittest.mock import MagicMock, patch

import pytest
from datawrapper import BarChart, Folder
from datawrapper.exceptions import FailedRequestError
from fastmcp import Client
from fastmcp.apps.config import UI_EXTENSION_ID
from mcp.client.extension import advertise

from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.server import mcp


@pytest.fixture
async def client():
    """A client that can show app previews, as Claude does."""
    apps = advertise(UI_EXTENSION_ID, {"mimeTypes": ["text/html;profile=mcp-app"]})
    async with Client(transport=mcp, extensions=[apps]) as c:
        yield c


@pytest.fixture
async def text_client():
    """A client that does not say it can show app previews."""
    async with Client(transport=mcp) as c:
        yield c


# ---------------------------------------------------------------------------
# Pure local tools (no API mocking needed)
# ---------------------------------------------------------------------------


class TestListChartTypes:
    """list_chart_types is a pure local lookup."""

    async def test_returns_chart_types(self, client):
        result = await client.call_tool("list_chart_types", {})

        assert not result.is_error
        text = result.content[0].text
        assert "bar" in text
        assert "line" in text
        assert "scatter" in text

    async def test_includes_usage_hint(self, client):
        result = await client.call_tool("list_chart_types", {})

        text = result.content[0].text
        assert "get_chart_schema" in text

    async def test_says_how_to_lay_out_the_data(self, client):
        result = await client.call_tool("list_chart_types", {})

        text = result.content[0].text
        assert "Data: One row per step." in text
        assert text.count("\n  Data: ") == len(CHART_TYPES)


class TestGetChartSchema:
    """get_chart_schema is a pure local lookup."""

    async def test_returns_json_schema(self, client):
        result = await client.call_tool("get_chart_schema", {"chart_type": "bar"})

        assert not result.is_error
        data = json.loads(result.content[0].text)
        assert data["chart_type"] == "bar"
        assert data["class_name"] == "BarChart"
        assert "sort_bars" in data["settings"]

    @pytest.mark.parametrize("settings", [["lines"], '["lines"]', "lines"])
    async def test_returns_details_of_named_settings(self, client, settings):
        """The names can be a list, a JSON string of a list, or one name."""
        result = await client.call_tool(
            "get_chart_schema", {"chart_type": "line", "settings": settings}
        )

        data = json.loads(result.content[0].text)
        assert list(data["schema"]["properties"]) == ["lines"]

    async def test_invalid_chart_type_raises_error(self, client):
        from fastmcp.exceptions import ToolError

        with pytest.raises(ToolError, match="nonexistent"):
            await client.call_tool(
                "get_chart_schema",
                {"chart_type": "nonexistent"},
            )


# ---------------------------------------------------------------------------
# API-dependent tools (mocked at the datawrapper library boundary)
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_chart_instance():
    """Create a mock chart that behaves like a real BarChart instance."""
    chart = MagicMock(spec=BarChart)
    chart.chart_id = "abc123"
    chart.title = "Test Chart"
    chart.chart_type = "d3-bars"
    chart.model_dump.return_value = {"title": "Test Chart"}
    chart.get_editor_url.return_value = "https://app.datawrapper.de/chart/abc123/edit"
    chart.get_public_url.return_value = "https://datawrapper.dwcdn.net/abc123/"
    chart.export_png.return_value = b"PNG_FAKE_DATA"
    return chart


@pytest.fixture
def mock_create_flow(mock_chart_instance):
    """Mock the datawrapper library calls used by create_chart handler."""
    with (
        patch(
            "datawrapper.BarChart.model_validate",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.create.try_export_preview",
            return_value=None,
        ),
    ):
        yield mock_chart_instance


@pytest.fixture
def mock_existing_chart_flow(mock_chart_instance):
    """Mock the datawrapper library calls used by get/update/publish/delete handlers."""
    with (
        patch(
            "datawrapper_mcp.handlers.publish.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.retrieve.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.update.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.delete.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.export.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.create.try_export_preview",
            return_value=None,
        ),
        patch(
            "datawrapper_mcp.handlers.publish.try_export_preview",
            return_value=None,
        ),
        patch(
            "datawrapper_mcp.handlers.update.try_export_preview",
            return_value=None,
        ),
        patch(
            "datawrapper.BarChart.model_validate",
            return_value=mock_chart_instance,
        ),
    ):
        yield mock_chart_instance


@pytest.fixture
def mock_create_flow_with_preview(mock_chart_instance):
    """Like mock_create_flow, but lets try_export_preview run for real.

    ``mock_chart_instance.export_png`` returns fake PNG bytes, so the real
    ``try_export_preview`` helper produces an actual ``ImageContent`` instead
    of the ``None`` the other fixtures force.
    """
    with patch(
        "datawrapper.BarChart.model_validate",
        return_value=mock_chart_instance,
    ):
        yield mock_chart_instance


@pytest.fixture
def mock_existing_chart_flow_with_preview(mock_chart_instance):
    """Like mock_existing_chart_flow, but lets try_export_preview run for real."""
    with (
        patch(
            "datawrapper_mcp.handlers.publish.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper_mcp.handlers.update.get_chart",
            return_value=mock_chart_instance,
        ),
        patch(
            "datawrapper.BarChart.model_validate",
            return_value=mock_chart_instance,
        ),
    ):
        yield mock_chart_instance


class TestCreateChart:
    """create_chart through the full MCP stack."""

    async def test_creates_chart_and_returns_metadata(
        self, client, mock_api_token, mock_create_flow
    ):
        result = await client.call_tool(
            "create_chart",
            {
                "data": [{"year": 2020, "value": 100}],
                "chart_type": "bar",
                "chart_config": {"title": "Test Chart"},
            },
        )

        assert not result.is_error
        text = result.content[0].text
        assert "abc123" in text
        assert "Test Chart" in text

    async def test_returns_structured_content(
        self, client, mock_api_token, mock_create_flow
    ):
        result = await client.call_tool(
            "create_chart",
            {
                "data": [{"year": 2020, "value": 100}],
                "chart_type": "bar",
                "chart_config": {"title": "Test Chart"},
            },
        )

        assert not result.is_error
        # Apps-capable clients receive structured_content
        assert result.structured_content is not None

    @pytest.mark.parametrize(
        ("tool", "arguments"),
        [
            (
                "create_chart",
                {
                    "data": [{"year": 2020, "value": 100}],
                    "chart_type": "bar",
                    "chart_config": {"title": "Test Chart"},
                },
            ),
            (
                "update_chart",
                {"chart_id": "abc123", "chart_config": {"title": "New"}},
            ),
            ("publish_chart", {"chart_id": "abc123"}),
        ],
    )
    async def test_other_clients_get_only_text_and_picture(
        self,
        text_client,
        mock_api_token,
        mock_existing_chart_flow_with_preview,
        tool,
        arguments,
    ):
        """Structured content would be given to the model in place of the picture."""
        result = await text_client.call_tool(tool, arguments)

        assert result.structured_content is None
        assert [item.type for item in result.content] == ["text", "image"]
        assert "abc123" in result.content[0].text

    async def test_an_app_that_cannot_read_the_preview_gets_no_preview(
        self, mock_api_token, mock_existing_chart_flow_with_preview
    ):
        """Naming the extension is not enough without the preview's file type."""
        apps = advertise(UI_EXTENSION_ID, {"mimeTypes": ["text/plain"]})
        async with Client(transport=mcp, extensions=[apps]) as other:
            result = await other.call_tool("publish_chart", {"chart_id": "abc123"})

        assert result.structured_content is None

    async def test_accepts_data_as_json_string(
        self, client, mock_api_token, mock_create_flow
    ):
        """FastMCP's strict validation means Claude may send `data` as a JSON string."""
        result = await client.call_tool(
            "create_chart",
            {
                "data": json.dumps([{"year": 2020, "value": 100}]),
                "chart_type": "bar",
                "chart_config": {"title": "Test Chart"},
            },
        )

        assert not result.is_error
        assert "abc123" in result.content[0].text

    async def test_forwards_explicit_access_token(self, client, mock_create_flow):
        """An explicit access_token argument should be forwarded, not just the env var."""
        result = await client.call_tool(
            "create_chart",
            {
                "data": [{"year": 2020, "value": 100}],
                "chart_type": "bar",
                "chart_config": {"title": "Test Chart"},
                "access_token": "explicit_token_xyz",
            },
        )

        assert not result.is_error
        assert "abc123" in result.content[0].text

    async def test_creates_chart_in_folder(
        self, client, mock_api_token, mock_create_flow
    ):
        with patch(
            "datawrapper_mcp.folders.Folder.list_all",
            return_value=[Folder(folder_id=201, name="Elections")],
        ):
            result = await client.call_tool(
                "create_chart",
                {
                    "data": [{"year": 2020, "value": 100}],
                    "chart_type": "bar",
                    "chart_config": {"title": "Test Chart"},
                    "folder": "elections",
                },
            )

        assert not result.is_error
        mock_create_flow.create.assert_called_once_with(
            access_token=None, folder_id=201
        )

    async def test_includes_inline_preview_when_available(
        self, client, mock_api_token, mock_create_flow_with_preview
    ):
        """When a PNG preview export succeeds, it should appear in both the
        fallback content and the Apps view."""
        result = await client.call_tool(
            "create_chart",
            {
                "data": [{"year": 2020, "value": 100}],
                "chart_type": "bar",
                "chart_config": {"title": "Test Chart"},
            },
        )

        assert not result.is_error
        image_items = [item for item in result.content if item.type == "image"]
        assert len(image_items) == 1
        assert image_items[0].mime_type == "image/png"

    async def test_invalid_chart_type_suggests_close_match(self, client):
        from fastmcp.exceptions import ToolError

        with pytest.raises(ToolError, match="Did you mean: stacked_bar"):
            await client.call_tool(
                "create_chart",
                {
                    "data": [{"year": 2020, "value": 100}],
                    "chart_type": "stackedbar",
                    "chart_config": {"title": "Test Chart"},
                },
            )


class TestPublishChart:
    """publish_chart through the full MCP stack."""

    async def test_publishes_and_returns_url(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        mock_existing_chart_flow.publish.return_value = None

        result = await client.call_tool("publish_chart", {"chart_id": "abc123"})

        assert not result.is_error
        text = result.content[0].text
        assert "abc123" in text

    async def test_returns_structured_content(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        mock_existing_chart_flow.publish.return_value = None

        result = await client.call_tool("publish_chart", {"chart_id": "abc123"})

        assert not result.is_error
        assert result.structured_content is not None

    async def test_includes_inline_preview_when_available(
        self, client, mock_api_token, mock_existing_chart_flow_with_preview
    ):
        mock_existing_chart_flow_with_preview.publish.return_value = None

        result = await client.call_tool("publish_chart", {"chart_id": "abc123"})

        assert not result.is_error
        image_items = [item for item in result.content if item.type == "image"]
        assert len(image_items) == 1


class TestUpdateChart:
    """update_chart through the full MCP stack."""

    async def test_updates_chart(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        result = await client.call_tool(
            "update_chart",
            {
                "chart_id": "abc123",
                "chart_config": {"title": "Updated Title"},
            },
        )

        assert not result.is_error
        text = result.content[0].text
        assert "abc123" in text

    async def test_returns_structured_content(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        result = await client.call_tool(
            "update_chart",
            {
                "chart_id": "abc123",
                "chart_config": {"title": "Updated Title"},
            },
        )

        assert not result.is_error
        assert result.structured_content is not None

    async def test_accepts_data_and_json_string_config(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        """Exercises the `data` argument and a chart_config sent as a JSON string."""
        result = await client.call_tool(
            "update_chart",
            {
                "chart_id": "abc123",
                "data": json.dumps([{"year": 2020, "value": 100}]),
                "chart_config": json.dumps({"title": "Updated Title"}),
            },
        )

        assert not result.is_error
        assert "abc123" in result.content[0].text

    async def test_accepts_data_without_chart_config(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        """chart_config is optional when only updating the underlying data."""
        result = await client.call_tool(
            "update_chart",
            {
                "chart_id": "abc123",
                "data": [{"year": 2020, "value": 100}],
            },
        )

        assert not result.is_error
        assert "abc123" in result.content[0].text

    async def test_forwards_explicit_access_token(
        self, client, mock_existing_chart_flow
    ):
        result = await client.call_tool(
            "update_chart",
            {
                "chart_id": "abc123",
                "chart_config": {"title": "Updated Title"},
                "access_token": "explicit_token_xyz",
            },
        )

        assert not result.is_error
        assert "abc123" in result.content[0].text

    async def test_includes_inline_preview_when_available(
        self, client, mock_api_token, mock_existing_chart_flow_with_preview
    ):
        result = await client.call_tool(
            "update_chart",
            {
                "chart_id": "abc123",
                "chart_config": {"title": "Updated Title"},
            },
        )

        assert not result.is_error
        image_items = [item for item in result.content if item.type == "image"]
        assert len(image_items) == 1


class TestGetChart:
    """get_chart through the full MCP stack."""

    async def test_retrieves_chart_info(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        result = await client.call_tool("get_chart", {"chart_id": "abc123"})

        assert not result.is_error
        text = result.content[0].text
        assert "abc123" in text


class TestDeleteChart:
    """delete_chart through the full MCP stack."""

    async def test_deletes_chart(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        mock_existing_chart_flow.delete.return_value = None

        result = await client.call_tool("delete_chart", {"chart_id": "abc123"})

        assert not result.is_error
        text = result.content[0].text
        assert "abc123" in text


class TestCheckDatawrapperConnection:
    """check_datawrapper_connection through the full MCP stack."""

    async def test_reports_authenticated_account(self, client, mock_api_token):
        mock_account = MagicMock()
        mock_account.get_my_account.return_value = {
            "id": 7,
            "email": "ben@example.com",
            "name": "Ben",
        }

        with patch(
            "datawrapper_mcp.handlers.whoami.Datawrapper", return_value=mock_account
        ):
            result = await client.call_tool("check_datawrapper_connection", {})

        assert not result.is_error
        data = json.loads(result.content[0].text)
        assert data["email"] == "ben@example.com"
        assert data["connected"] is True

    async def test_uses_explicit_access_token_over_header(self, client):
        """An explicit access_token argument should be forwarded, like other tools."""
        mock_account = MagicMock()
        mock_account.get_my_account.return_value = {"id": 1, "email": "x@example.com"}

        with patch(
            "datawrapper_mcp.handlers.whoami.Datawrapper", return_value=mock_account
        ) as mock_class:
            result = await client.call_tool(
                "check_datawrapper_connection",
                {"access_token": "explicit_token_xyz"},
            )

        assert not result.is_error
        mock_class.assert_called_once_with(access_token="explicit_token_xyz")

    async def test_rejected_token_raises_troubleshooting_error(self, client):
        from fastmcp.exceptions import ToolError

        mock_account = MagicMock()
        mock_account.get_my_account.side_effect = Exception(
            "Request failed with status code 401. Response content: b''"
        )

        with patch(
            "datawrapper_mcp.handlers.whoami.Datawrapper", return_value=mock_account
        ):
            with pytest.raises(ToolError, match="rejected this token"):
                await client.call_tool(
                    "check_datawrapper_connection", {"access_token": "bad"}
                )


class TestFolders:
    """list_folders, create_folder and move_chart through the full MCP stack."""

    TREE: ClassVar[list[Folder]] = [
        Folder(folder_id=1, name="Newsroom", team_id="team1"),
        Folder(folder_id=7, name="Budget", parent_id=1, team_id="team1"),
    ]

    @pytest.fixture
    def folders(self):
        with patch("datawrapper_mcp.folders.Folder.list_all", return_value=self.TREE):
            yield

    async def test_list_folders(self, client, mock_api_token, folders):
        result = await client.call_tool("list_folders", {})

        assert not result.is_error
        data = json.loads(result.content[0].text)
        assert data[1]["path"] == "Newsroom / Budget"

    async def test_create_folder(self, client, mock_api_token, folders):
        made = Folder(folder_id=8, name="New", parent_id=1, team_id="team1")
        with patch(
            "datawrapper_mcp.handlers.folders.Folder.create", return_value=made
        ) as create:
            result = await client.call_tool(
                "create_folder", {"name": "New", "parent": "Newsroom"}
            )

        assert not result.is_error
        create.assert_called_once_with(
            "New", parent_id=1, team_id="team1", access_token=None
        )
        assert json.loads(result.content[0].text)["path"] == "Newsroom / New"

    async def test_move_chart_forwards_explicit_token(self, client, folders):
        chart = MagicMock()
        with (
            patch("datawrapper_mcp.handlers.folders.get_chart", return_value=chart),
            patch(
                "datawrapper_mcp.folders.Folder.list_all", return_value=self.TREE
            ) as list_all,
        ):
            result = await client.call_tool(
                "move_chart",
                {
                    "chart_id": "abc123",
                    "folder": "Newsroom / Budget",
                    "access_token": "explicit_xyz",
                },
            )

        assert not result.is_error
        chart.move.assert_called_once_with(7, access_token="explicit_xyz")
        list_all.assert_called_once_with(access_token="explicit_xyz")

    async def test_unknown_folder_lists_the_choices(
        self, client, mock_api_token, folders
    ):
        from fastmcp.exceptions import ToolError

        with pytest.raises(ToolError, match="Newsroom / Budget"):
            await client.call_tool(
                "move_chart", {"chart_id": "abc123", "folder": "Sports"}
            )


class TestExportChartAsImage:
    """export_chart with PNG, the default, through the full MCP stack."""

    async def test_exports_with_only_required_args(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        result = await client.call_tool("export_chart", {"chart_id": "abc123"})

        assert not result.is_error
        image_items = [item for item in result.content if item.type == "image"]
        assert len(image_items) == 1
        assert image_items[0].mime_type == "image/png"

    async def test_exports_with_all_optional_args(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        result = await client.call_tool(
            "export_chart",
            {
                "chart_id": "abc123",
                "width": 800,
                "height": 600,
                "plain": True,
                "zoom": 2,
                "transparent": True,
                "border_width": 5,
                "border_color": "#FFFFFF",
                "access_token": "explicit_token_xyz",
                "timeout": 90,
            },
        )

        assert not result.is_error
        image_items = [item for item in result.content if item.type == "image"]
        assert len(image_items) == 1


class TestExportChartAsFile:
    """export_chart with SVG and PDF through the full MCP stack."""

    @pytest.mark.parametrize(
        ("file_format", "mime_type"),
        [("svg", "image/svg+xml"), ("pdf", "application/pdf")],
    )
    async def test_exports_each_format(
        self,
        client,
        mock_api_token,
        mock_existing_chart_flow,
        file_format,
        mime_type,
    ):
        export = getattr(mock_existing_chart_flow, f"export_{file_format}")
        export.return_value = b"<svg/>"

        result = await client.call_tool(
            "export_chart", {"chart_id": "abc123", "format": file_format}
        )

        assert not result.is_error
        assert result.structured_content is None
        assert [item.type for item in result.content] == ["text", "resource"]
        assert result.content[1].resource.mime_type == mime_type
        assert str(result.content[1].resource.uri) == (
            f"file:///datawrapper-abc123.{file_format}"
        )

    async def test_bearer_header_reaches_the_library(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        """A hosted caller's header token is used for their export."""
        mock_existing_chart_flow.export_svg.return_value = b"<svg/>"

        with (
            patch("datawrapper_mcp.middleware.is_hosted", return_value=True),
            patch(
                "datawrapper_mcp.middleware.get_http_headers",
                return_value={"authorization": "Bearer header_token"},
            ),
        ):
            await client.call_tool(
                "export_chart", {"chart_id": "abc123", "format": "svg"}
            )

        export = mock_existing_chart_flow.export_svg
        assert export.call_args.kwargs["access_token"] == "header_token"

    async def test_rejects_unknown_format(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        from fastmcp.exceptions import ToolError

        with pytest.raises(ToolError, match="format"):
            await client.call_tool(
                "export_chart", {"chart_id": "abc123", "format": "gif"}
            )

        mock_existing_chart_flow.export_png.assert_not_called()
        mock_existing_chart_flow.export_svg.assert_not_called()
        mock_existing_chart_flow.export_pdf.assert_not_called()

    async def test_explains_zoom_with_a_file_format(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        from fastmcp.exceptions import ToolError

        with pytest.raises(ToolError, match="zoom is only available for PNG"):
            await client.call_tool(
                "export_chart", {"chart_id": "abc123", "format": "pdf", "zoom": 3}
            )

    @pytest.mark.parametrize(
        ("method", "arguments"),
        [
            ("export_png", {}),
            ("export_svg", {"format": "svg"}),
            ("export_pdf", {"format": "pdf"}),
        ],
    )
    async def test_reports_datawrapper_failure(
        self, client, mock_api_token, mock_existing_chart_flow, method, arguments
    ):
        from fastmcp.exceptions import ToolError

        response = MagicMock(status_code=500, content=b"Server broke")
        failure = FailedRequestError(response)
        getattr(mock_existing_chart_flow, method).side_effect = failure

        with pytest.raises(ToolError) as error:
            await client.call_tool("export_chart", {"chart_id": "abc123", **arguments})

        assert str(error.value) == (
            f"Error in export_chart: Error calling tool 'export_chart': {failure}"
        )


class TestChartTypesResource:
    """The datawrapper://chart-types resource."""

    async def test_is_a_short_index_of_every_type(self, client):
        result = await client.read_resource("datawrapper://chart-types")

        assert len(result) == 1
        text = result[0].text
        for chart_type in CHART_TYPES:
            assert f"• {chart_type.name}: " in text
        assert "get_chart_schema" in text
        assert len(text) < 7_000


class TestChartSchemaResource:
    """The datawrapper://chart-types/{chart_type}/schema resource."""

    async def test_lists_the_settings_of_a_chart_type(self, client):
        result = await client.read_resource("datawrapper://chart-types/bar/schema")

        assert len(result) == 1
        assert "sort_bars" in result[0].text


class TestDownloadButtons:
    """The preview's download buttons, and the tool they call."""

    CREATE: ClassVar[dict] = {
        "data": [{"year": 2020, "value": 100}],
        "chart_type": "bar",
        "chart_config": {"title": "Test Chart"},
    }

    @pytest.mark.parametrize(
        ("file_format", "mime_type"),
        [("png", "image/png"), ("svg", "image/svg+xml"), ("pdf", "application/pdf")],
    )
    async def test_tool_returns_the_file(
        self, client, mock_api_token, mock_existing_chart_flow, file_format, mime_type
    ):
        export = getattr(mock_existing_chart_flow, f"export_{file_format}")
        export.return_value = b"\x00\xff file"

        result = await client.call_tool(
            "download_chart", {"chart_id": "abc123", "format": file_format}
        )

        assert result.structured_content == {
            "filename": f"datawrapper-abc123.{file_format}",
            "mime_type": mime_type,
            "data": base64.b64encode(b"\x00\xff file").decode(),
        }

    async def test_tool_is_marked_as_only_for_the_preview(self, client):
        tools = {tool.name: tool for tool in await client.list_tools()}

        assert tools["download_chart"].meta["ui"]["visibility"] == ["app"]

    async def test_tool_uses_the_header_token(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        mock_existing_chart_flow.export_svg.return_value = b"<svg/>"

        with (
            patch("datawrapper_mcp.middleware.is_hosted", return_value=True),
            patch(
                "datawrapper_mcp.middleware.get_http_headers",
                return_value={"authorization": "Bearer header_token"},
            ),
        ):
            await client.call_tool(
                "download_chart", {"chart_id": "abc123", "format": "svg"}
            )

        export = mock_existing_chart_flow.export_svg
        assert export.call_args.kwargs["access_token"] == "header_token"

    @pytest.mark.parametrize(
        ("tool", "arguments"),
        [
            ("create_chart", CREATE),
            ("update_chart", {"chart_id": "abc123", "chart_config": {"title": "New"}}),
            ("publish_chart", {"chart_id": "abc123"}),
        ],
    )
    @pytest.mark.parametrize(
        ("header", "argument", "offered"),
        [(None, None, True), ("mine", None, True), (None, "mine", False)],
    )
    async def test_buttons_are_left_out_for_a_token_argument(
        self,
        client,
        mock_api_token,
        mock_existing_chart_flow,
        tool,
        arguments,
        header,
        argument,
        offered,
    ):
        """The buttons can't pass on a token that was given as an argument."""
        headers = {"authorization": f"Bearer {header}"} if header else {}
        if argument:
            arguments = arguments | {"access_token": argument}

        with (
            patch("datawrapper_mcp.middleware.is_hosted", return_value=bool(header)),
            patch("datawrapper_mcp.middleware.get_http_headers", return_value=headers),
        ):
            result = await client.call_tool(tool, arguments)

        preview = json.dumps(result.structured_content)
        assert ("download_chart" in preview) is offered
        assert "mine" not in preview


class TestPublishButton:
    """The preview's Publish button, and the tool it calls."""

    CREATE: ClassVar[dict] = {
        "data": [{"year": 2020, "value": 100}],
        "chart_type": "bar",
        "chart_config": {"title": "Test Chart"},
    }

    async def test_tool_publishes_and_returns_the_link(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        mock_existing_chart_flow.get_public_url.return_value = "https://dw.example/abc"

        result = await client.call_tool("publish_for_preview", {"chart_id": "abc123"})

        mock_existing_chart_flow.publish.assert_called_once()
        assert result.structured_content == {
            "chart_id": "abc123",
            "public_url": "https://dw.example/abc",
        }

    async def test_tool_is_marked_as_only_for_the_preview(self, client):
        tools = {tool.name: tool for tool in await client.list_tools()}

        assert tools["publish_for_preview"].meta["ui"]["visibility"] == ["app"]

    async def test_tool_uses_the_header_token(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        with (
            patch("datawrapper_mcp.middleware.is_hosted", return_value=True),
            patch(
                "datawrapper_mcp.middleware.get_http_headers",
                return_value={"authorization": "Bearer header_token"},
            ),
        ):
            await client.call_tool("publish_for_preview", {"chart_id": "abc123"})

        publish = mock_existing_chart_flow.publish
        assert publish.call_args.kwargs["access_token"] == "header_token"

    @pytest.mark.parametrize(
        ("tool", "arguments", "offered"),
        [
            ("create_chart", CREATE, True),
            (
                "update_chart",
                {"chart_id": "abc123", "chart_config": {"title": "New"}},
                True,
            ),
            # A published chart's preview has nothing left to publish.
            ("publish_chart", {"chart_id": "abc123"}, False),
        ],
    )
    async def test_button_is_on_the_right_previews(
        self, client, mock_api_token, mock_existing_chart_flow, tool, arguments, offered
    ):
        result = await client.call_tool(tool, arguments)

        preview = json.dumps(result.structured_content)
        assert ("publish_for_preview" in preview) is offered

    async def test_button_is_left_out_for_a_token_argument(
        self, client, mock_api_token, mock_existing_chart_flow
    ):
        """The button can't pass on a token that was given as an argument."""
        result = await client.call_tool(
            "create_chart", self.CREATE | {"access_token": "mine"}
        )

        preview = json.dumps(result.structured_content)
        assert "publish_for_preview" not in preview
        assert "mine" not in preview


class TestSearchCharts:
    """search_charts through the full MCP stack."""

    async def test_search_charts(self, client, mock_api_token):
        listing = {
            "total": 1,
            "list": [{"id": "abc12", "title": "Jobs", "type": "d3-bars"}],
        }
        with patch(
            "datawrapper_mcp.handlers.search.Datawrapper.get_charts",
            return_value=listing,
        ):
            result = await client.call_tool("search_charts", {"search": "jobs"})

        assert not result.is_error
        data = json.loads(result.content[0].text)
        assert data["charts"][0]["chart_id"] == "abc12"
