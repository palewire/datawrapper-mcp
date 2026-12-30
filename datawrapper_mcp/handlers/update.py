"""Handler for updating Datawrapper charts."""

import asyncio
from typing import Any

import pandas as pd
from datawrapper import get_chart
from mcp.types import ImageContent

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.errors import ConfigError
from datawrapper_mcp.label_checks import LabelChecker
from datawrapper_mcp.label_fixes import LabelFixer
from datawrapper_mcp.types import UpdateChartArgs

from .preview import try_export_preview


async def update_chart(
    arguments: UpdateChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Update an existing chart's data or configuration.

    Args:
        arguments: The chart ID, optional new data or chart configuration,
            and an optional Datawrapper access token.

    Returns:
        A tuple of (metadata_dict, preview_images). The metadata has a
        "warnings" list when `chart.check()` finds likely mistakes.

    Raises:
        ConfigError: If the chart configuration is invalid.
    """
    chart_id = arguments["chart_id"]
    token = arguments.get("access_token")

    # Get chart using factory function - returns correct Pydantic class
    # instance. Synchronous and network-bound, so run it off the event loop
    # (see export.py/preview.py).
    chart = await asyncio.to_thread(get_chart, chart_id, access_token=token)

    # Since datawrapper 3.0, update() deletes any saved setting that is
    # missing from the new value, so changing one color would erase the
    # others. This tool promises to merge, so drop the library's record of
    # what was saved. With no record, update() removes nothing.
    chart._saved_settings = None

    # With no new data, the label checks look at the rows the chart has now.
    saved = getattr(chart, "data", None) if arguments.get("data") is None else None
    rows = saved if isinstance(saved, pd.DataFrame) else None

    # Update data if provided. Otherwise the chart's data is left alone.
    ChartData(arguments.get("data")).apply_to(chart, replace=True)

    # Update config if provided
    if "chart_config" in arguments:
        # Directly set attributes on the chart instance
        # Pydantic will validate each assignment automatically due to validate_assignment=True
        try:
            # Build a mapping of aliases to field names
            alias_to_field = {}
            for field_name, field_info in chart.model_fields.items():
                # Add the field name itself
                alias_to_field[field_name] = field_name
                # Add any aliases
                if field_info.alias:
                    alias_to_field[field_info.alias] = field_name

            problems: list[Exception] = []
            for key, value in arguments["chart_config"].items():
                # Convert alias to field name if needed
                field_name = alias_to_field.get(key, key)
                try:
                    setattr(chart, field_name, value)
                except (ValueError, TypeError) as problem:
                    problems.append(problem)

        except Exception as e:
            raise ConfigError(e) from e

        if problems:
            # Report every bad setting at once, not just the first.
            raise ConfigError(problems)

    # Stop number labels and years being drawn as something else.
    LabelFixer(chart, rows).fix()

    # Look for likely mistakes. This never blocks the save: some charts do these
    # things on purpose, so the assistant sees the list and decides.
    warnings = [str(problem) for problem in chart.check()]
    warnings += LabelChecker(chart, rows).warnings(warnings)

    # Update using Pydantic instance method
    await asyncio.to_thread(chart.update, access_token=token)

    metadata: dict[str, Any] = {
        "chart_id": chart.chart_id,
        "title": chart.title,
        "edit_url": chart.get_editor_url(),
    }
    if warnings:
        metadata["warnings"] = warnings

    images: list[ImageContent] = []
    # A chart that sizes its own height needs a new one after new data or text.
    preview = await try_export_preview(
        chart, access_token=token, fit_height=chart.sizes_own_height
    )
    if preview:
        images.append(preview)

    return metadata, images
