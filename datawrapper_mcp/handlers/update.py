"""Handler for updating Datawrapper charts."""

import asyncio
from typing import Any

from datawrapper import get_chart
from mcp.types import ImageContent

from datawrapper_mcp.types import UpdateChartArgs
from datawrapper_mcp.utils import (
    explain_config_error,
    json_to_dataframe,
    leave_chart_data_alone,
    set_chart_data,
)

from .preview import try_export_preview


async def update_chart(
    arguments: UpdateChartArgs,
) -> tuple[dict[str, Any], list[ImageContent]]:
    """Update an existing chart's data or configuration.

    Args:
        arguments: The chart ID, optional new data or chart configuration,
            and an optional Datawrapper access token.

    Returns:
        A tuple of (metadata_dict, preview_images).

    Raises:
        ValueError: If the new data cannot be read or the chart configuration
            is invalid.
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

    # Update data if provided. Otherwise leave the chart's data alone: empty
    # data isn't uploaded, while sending back what get_chart parsed would
    # rewrite it (blank header cells come back as "Unnamed: 1", and so on).
    if "data" in arguments:
        df = json_to_dataframe(arguments["data"])
        set_chart_data(chart, df, replace=True)
    else:
        leave_chart_data_alone(chart)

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
            raise ValueError(explain_config_error(e)) from e

        if problems:
            # Report every bad setting at once, not just the first.
            raise ValueError(explain_config_error(problems))

    # Update using Pydantic instance method
    await asyncio.to_thread(chart.update, access_token=token)

    metadata: dict[str, Any] = {
        "chart_id": chart.chart_id,
        "title": chart.title,
        "edit_url": chart.get_editor_url(),
    }

    images: list[ImageContent] = []
    preview = await try_export_preview(chart, access_token=token)
    if preview:
        images.append(preview)

    return metadata, images
