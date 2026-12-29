"""Tests for export handler."""

import asyncio
import base64
import time
from unittest.mock import MagicMock, patch

import pytest
from mcp.types import BlobResourceContents, TextContent, TextResourceContents

from datawrapper_mcp.handlers.export import export_chart
from datawrapper_mcp.types import ExportChartArgs


class TestExportChartAsImage:
    """Tests for the export_chart handler with PNG, the default."""

    async def test_export_with_border_parameters(self):
        """Test export_chart with border_width and border_color."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments with border parameters
            args: ExportChartArgs = {
                "chart_id": "test123",
                "border_width": 10,
                "border_color": "#FF0000",
            }

            # Call handler
            result = await export_chart(args)

            # Verify get_chart was called correctly
            mock_get_chart.assert_called_once_with("test123", access_token=None)

            # Verify export_png was called with border parameters
            mock_chart.export_png.assert_called_once_with(
                border_width=10, border_color="#FF0000", access_token=None
            )

            # Verify result
            assert len(result) == 1
            assert result[0].type == "image"
            assert result[0].mime_type == "image/png"
            expected_base64 = base64.b64encode(b"PNG_IMAGE_DATA").decode("utf-8")
            assert result[0].data == expected_base64

    async def test_export_with_all_parameters(self):
        """Test export_chart with all parameters including borders."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments with all parameters
            args: ExportChartArgs = {
                "chart_id": "test123",
                "width": 800,
                "height": 600,
                "plain": True,
                "zoom": 2,
                "transparent": True,
                "border_width": 5,
                "border_color": "#00FF00",
            }

            # Call handler
            result = await export_chart(args)

            # Verify export_png was called with all parameters
            mock_chart.export_png.assert_called_once_with(
                width=800,
                height=600,
                plain=True,
                zoom=2,
                transparent=True,
                border_width=5,
                border_color="#00FF00",
                access_token=None,
            )

            # Verify result
            assert len(result) == 1
            assert result[0].type == "image"
            assert result[0].mime_type == "image/png"

    async def test_export_forwards_custom_timeout(self):
        """A custom timeout argument is forwarded to chart.export_png."""
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            args: ExportChartArgs = {"chart_id": "test123", "timeout": 90}

            await export_chart(args)

            mock_chart.export_png.assert_called_once_with(timeout=90, access_token=None)

    async def test_export_runs_off_the_event_loop(self):
        """export_chart shouldn't block the event loop while it waits.

        Regression test for the bug where a slow, synchronous Datawrapper
        API call would freeze every other concurrent tool call on the
        server. A concurrently-scheduled task should be able to make
        progress while the (mocked, slow) export is in flight.
        """
        released_at: dict[str, float] = {}

        def slow_export(**_kwargs):
            time.sleep(0.2)
            return b"PNG_IMAGE_DATA"

        async def other_task():
            await asyncio.sleep(0.05)
            released_at["other_task"] = time.monotonic()

        mock_chart = MagicMock()
        mock_chart.export_png.side_effect = slow_export

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            start = time.monotonic()
            other = asyncio.create_task(other_task())
            await export_chart({"chart_id": "test123"})
            await other

        # The unrelated task should have completed well before the slow
        # export finished, proving the event loop wasn't blocked.
        assert released_at["other_task"] - start < 0.15

    async def test_export_without_border_parameters(self):
        """Test export_chart without border parameters."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments without border parameters
            args: ExportChartArgs = {
                "chart_id": "test123",
                "width": 800,
                "height": 600,
            }

            # Call handler
            result = await export_chart(args)

            # Verify export_png was called without border parameters
            mock_chart.export_png.assert_called_once_with(
                width=800, height=600, access_token=None
            )

            # Verify result
            assert len(result) == 1
            assert result[0].type == "image"

    async def test_explicit_png_matches_the_default(self):
        chart = MagicMock()
        chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart", return_value=chart):
            default = await export_chart({"chart_id": "abc"})
            explicit = await export_chart({"chart_id": "abc", "format": "png"})

        assert explicit == default
        chart.export_svg.assert_not_called()
        chart.export_pdf.assert_not_called()

    async def test_export_minimal_parameters(self):
        """Test export_chart with only chart_id."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments with only chart_id
            args: ExportChartArgs = {"chart_id": "test123"}

            # Call handler
            result = await export_chart(args)

            # Verify export_png was called with no parameters
            mock_chart.export_png.assert_called_once_with(access_token=None)

            # Verify result
            assert len(result) == 1
            assert result[0].type == "image"
            assert result[0].mime_type == "image/png"

    async def test_export_with_only_border_width(self):
        """Test export_chart with only border_width (no color)."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments with only border_width
            args: ExportChartArgs = {
                "chart_id": "test123",
                "border_width": 15,
            }

            # Call handler
            result = await export_chart(args)

            # Verify export_png was called with only border_width
            mock_chart.export_png.assert_called_once_with(
                border_width=15, access_token=None
            )

            # Verify result
            assert len(result) == 1
            assert result[0].type == "image"

    async def test_export_with_only_border_color(self):
        """Test export_chart with only border_color (no width)."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        mock_chart.export_png.return_value = b"PNG_IMAGE_DATA"

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments with only border_color
            args: ExportChartArgs = {
                "chart_id": "test123",
                "border_color": "#0000FF",
            }

            # Call handler
            result = await export_chart(args)

            # Verify export_png was called with only border_color
            mock_chart.export_png.assert_called_once_with(
                border_color="#0000FF", access_token=None
            )

            # Verify result
            assert len(result) == 1
            assert result[0].type == "image"

    async def test_export_base64_encoding(self):
        """Test that PNG data is correctly base64 encoded."""
        # Mock chart with export_png method
        mock_chart = MagicMock()
        test_png_data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
        mock_chart.export_png.return_value = test_png_data

        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.return_value = mock_chart

            # Create arguments
            args: ExportChartArgs = {
                "chart_id": "test123",
                "border_width": 10,
                "border_color": "#FFFFFF",
            }

            # Call handler
            result = await export_chart(args)

            # Verify base64 encoding
            expected_base64 = base64.b64encode(test_png_data).decode("utf-8")
            assert result[0].data == expected_base64

    async def test_export_error_handling(self):
        """Test error handling when chart export fails."""
        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            mock_get_chart.side_effect = Exception("Chart not found")

            # Create arguments
            args: ExportChartArgs = {
                "chart_id": "invalid123",
                "border_width": 10,
                "border_color": "#FF0000",
            }

            # Verify exception is raised
            with pytest.raises(Exception, match="Chart not found"):
                await export_chart(args)


SVG_BYTES = (
    '<svg xmlns="http://www.w3.org/2000/svg"><text>Zürich 東京 €</text></svg>'.encode()
)
PDF_BYTES = b"%PDF-1.7\n\x00\xff\xfe binary"


@pytest.fixture
def file_chart():
    """Patch get_chart to return a chart that exports SVG and PDF."""
    chart = MagicMock()
    chart.export_svg.return_value = SVG_BYTES
    chart.export_pdf.return_value = PDF_BYTES
    with patch("datawrapper_mcp.handlers.export.get_chart", return_value=chart):
        yield chart


class TestExportChartAsFile:
    """Tests for the export_chart handler with SVG and PDF."""

    async def test_svg_result(self, file_chart):
        note, file = await export_chart({"chart_id": "abc", "format": "svg"})

        assert isinstance(note, TextContent)
        assert note.text == (
            f"Exported chart abc as SVG: datawrapper-abc.svg ({len(SVG_BYTES)} bytes)."
        )
        assert file.type == "resource"
        assert isinstance(file.resource, TextResourceContents)
        assert file.resource.mime_type == "image/svg+xml"
        assert str(file.resource.uri) == "file:///datawrapper-abc.svg"
        assert file.resource.text.encode("utf-8") == SVG_BYTES
        file_chart.export_svg.assert_called_once_with(access_token=None)
        file_chart.export_pdf.assert_not_called()

    async def test_pdf_result(self, file_chart):
        note, file = await export_chart({"chart_id": "abc", "format": "pdf"})

        assert isinstance(note, TextContent)
        assert note.text == (
            f"Exported chart abc as PDF: datawrapper-abc.pdf ({len(PDF_BYTES)} bytes)."
        )
        assert file.type == "resource"
        assert isinstance(file.resource, BlobResourceContents)
        assert file.resource.mime_type == "application/pdf"
        assert str(file.resource.uri) == "file:///datawrapper-abc.pdf"
        assert base64.b64decode(file.resource.blob, validate=True) == PDF_BYTES
        file_chart.export_pdf.assert_called_once_with(mode="rgb", access_token=None)
        file_chart.export_svg.assert_not_called()

    @pytest.mark.parametrize(
        ("file_format", "extra"), [("svg", {}), ("pdf", {"mode": "cmyk"})]
    )
    async def test_forwards_options(self, file_chart, file_format, extra):
        options = {
            "width": 800,
            "height": 600,
            "plain": True,
            "transparent": True,
            "border_width": 5,
            "border_color": "#00FF00",
            "timeout": 90,
        }
        args: ExportChartArgs = {
            "chart_id": "abc",
            "format": file_format,
            "mode": "cmyk" if file_format == "pdf" else "rgb",
            **options,
        }

        await export_chart(args)

        export = getattr(file_chart, f"export_{file_format}")
        export.assert_called_once_with(**options, **extra, access_token=None)

    @pytest.mark.parametrize("file_format", ["png", "svg"])
    async def test_cmyk_without_pdf_fails_before_any_request(self, file_format):
        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            with pytest.raises(ValueError, match="only available for PDF"):
                await export_chart(
                    {"chart_id": "abc", "format": file_format, "mode": "cmyk"}
                )

        mock_get_chart.assert_not_called()

    @pytest.mark.parametrize("file_format", ["svg", "pdf"])
    async def test_zoom_without_png_fails_before_any_request(self, file_format):
        with patch("datawrapper_mcp.handlers.export.get_chart") as mock_get_chart:
            with pytest.raises(ValueError, match="only available for PNG"):
                await export_chart(
                    {"chart_id": "abc", "format": file_format, "zoom": 2}
                )

        mock_get_chart.assert_not_called()

    @pytest.mark.parametrize("file_format", ["svg", "pdf"])
    async def test_export_runs_off_the_event_loop(self, file_format):
        """Neither slow call may block other work on the server."""
        released_at: dict[str, float] = {}
        chart = MagicMock()

        def slow_export(**_kwargs):
            time.sleep(0.2)
            return b"<svg/>"

        def slow_get_chart(*_args, **_kwargs):
            time.sleep(0.2)
            return chart

        async def other_task():
            await asyncio.sleep(0.05)
            released_at["other_task"] = time.monotonic()

        chart.export_svg.side_effect = slow_export
        chart.export_pdf.side_effect = slow_export

        with patch(
            "datawrapper_mcp.handlers.export.get_chart", side_effect=slow_get_chart
        ):
            start = time.monotonic()
            other = asyncio.create_task(other_task())
            await export_chart({"chart_id": "abc", "format": file_format})
            await other

        assert released_at["other_task"] - start < 0.15
