"""Utility functions for the Datawrapper MCP server."""

import json
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import pandas as pd
from datawrapper import LocatorMap, Marker, PointMarker
from datawrapper.charts import BaseChart

from datawrapper_mcp.config import resolve_chart_type


def json_to_dataframe(data: str | list[Any] | dict[str, Any]) -> pd.DataFrame:
    """Convert JSON data to a pandas DataFrame.

    Args:
        data: One of:
            - File path to CSV or JSON file (e.g., "/path/to/data.csv")
            - List of records: [{"col1": val1, "col2": val2}, ...]
            - Dict of arrays: {"col1": [val1, val2], "col2": [val3, val4]}
            - JSON string in either format above

    Returns:
        pandas DataFrame

    Raises:
        ValueError: If the data is empty, is raw CSV text, is not valid JSON,
            is a file of an unsupported type, or is not a list of records or
            a dict of arrays.

    Examples:
        >>> json_to_dataframe("/tmp/data.csv")
        >>> json_to_dataframe("/tmp/data.json")
        >>> json_to_dataframe([{"a": 1, "b": 2}, {"a": 3, "b": 4}])
        >>> json_to_dataframe({"a": [1, 3], "b": [2, 4]})
        >>> json_to_dataframe('[{"a": 1, "b": 2}]')
    """
    if isinstance(data, str):
        # Check if it's a file path that exists
        if Path(data).is_file():
            if data.endswith(".csv"):
                return pd.read_csv(data)
            if data.endswith(".json"):
                with Path(data).open() as f:
                    file_data = json.load(f)
                # Recursively process the loaded JSON data
                return json_to_dataframe(file_data)
            raise ValueError(
                f"Unsupported file type: {data}\n\n"
                "Supported file types:\n"
                "  - .csv (CSV files)\n"
                "  - .json (JSON files containing list of dicts or dict of arrays)"
            )

        # Check if it looks like CSV content (not a file path)
        if "\n" in data and "," in data and not data.strip().startswith(("[", "{")):
            raise ValueError(
                "CSV strings are not supported. Please save to a file first.\n\n"
                "Options:\n"
                "  1. Save CSV to a file and pass the file path\n"
                '  2. Parse CSV to list of dicts: [{"col": val}, ...]\n'
                '  3. Parse CSV to dict of arrays: {"col": [vals]}\n\n'
                "Example:\n"
                '  data = [{"year": 2020, "value": 100}, {"year": 2021, "value": 150}]'
            )

        # Try to parse as JSON string
        try:
            data = json.loads(data)
        except json.JSONDecodeError as e:
            raise ValueError(
                f"Invalid JSON string: {e}\n\n"
                "Expected one of:\n"
                "  1. File path: '/path/to/data.csv' or '/path/to/data.json'\n"
                '  2. JSON string: \'[{"year": 2020, "value": 100}, ...]\'\n'
                '  3. JSON string: \'{"year": [2020, 2021], "value": [100, 150]}\''
            ) from e

    if isinstance(data, list):
        if not data:
            raise ValueError(
                "Data list is empty. Please provide at least one row of data."
            )
        if not all(isinstance(item, dict) for item in data):
            raise ValueError(
                "List format must contain dictionaries.\n\n"
                "Expected format:\n"
                '  [{"year": 2020, "value": 100}, {"year": 2021, "value": 150}]\n\n'
                f"Got: {type(data[0]).__name__} in list"
            )
        # List of records: [{"col1": val1, "col2": val2}, ...]
        return pd.DataFrame(data)
    if isinstance(data, dict):
        if not data:
            raise ValueError(
                "Data dict is empty. Please provide at least one column of data."
            )
        # Check if it's a dict of arrays (all values should be lists)
        if not all(isinstance(v, list) for v in data.values()):
            value_types = [type(v).__name__ for v in data.values()]
            raise ValueError(
                "Dict format must have lists as values.\n\n"
                "Expected format:\n"
                '  {"year": [2020, 2021], "value": [100, 150]}\n\n'
                f"Got dict with values of type: {value_types}"
            )
        # Dict of arrays: {"col1": [val1, val2], "col2": [val3, val4]}
        return pd.DataFrame(data)
    raise ValueError(
        f"Unsupported data type: {type(data).__name__}\n\n"
        "Data must be one of:\n"
        '  1. List of dicts: [{"year": 2020, "value": 100}, ...]\n'
        '  2. Dict of arrays: {"year": [2020, 2021], "value": [100, 150]}\n'
        "  3. JSON string in either format above"
    )


def set_chart_data(chart: BaseChart, df: pd.DataFrame, replace: bool = False) -> None:
    """Put a table of data on a chart.

    A locator map takes no data table. Its pins are markers, so each row of the
    table becomes one pin, placed by the ``longitude`` and ``latitude`` columns
    and labeled by a ``title`` column when there is one. When creating a chart,
    pins already set in chart_config are kept. When updating (``replace=True``),
    the table's rows replace the chart's existing pins.

    Args:
        chart: The chart to put the data on.
        df: The table. For a locator map it needs ``longitude`` and
            ``latitude`` columns.
        replace: For a locator map, whether the rows replace pins the chart
            already has. Leave False to keep pins set in chart_config.

    Raises:
        ValueError: If a locator map table is missing a place column.

    Examples:
        >>> chart = LocatorMap()
        >>> set_chart_data(
        ...     chart, pd.DataFrame({"longitude": [10.7], "latitude": [59.9]})
        ... )
        >>> len(chart.markers)
        1
    """
    if not isinstance(chart, LocatorMap):
        chart.data = df
        return
    if chart.markers and not replace:
        return
    missing = {"longitude", "latitude"} - set(df.columns)
    if missing:
        raise ValueError(
            "A locator map needs a table with 'longitude' and 'latitude' columns "
            f"(degrees), one row per pin. Missing: {', '.join(sorted(missing))}. "
            "An optional 'title' column labels each pin."
        )
    pins: list[Marker] = list(
        PointMarker.from_dataframe(df, title="title" if "title" in df.columns else None)
    )
    chart.markers = pins


def leave_chart_data_alone(chart: BaseChart) -> None:
    """Make sure saving a chart does not upload its data again.

    A chart fetched from Datawrapper holds its data as pandas read it, and
    saving sends that back. That rewrites the data: a blank header cell comes
    back as "Unnamed: 1", which breaks settings that point to the column by
    its Datawrapper name. An empty table is not uploaded, so the chart's data
    stays as it was. A locator map has no data table, so there is nothing to
    clear.

    Args:
        chart: The fetched chart that is about to be saved.

    Examples:
        >>> from datawrapper import BarChart
        >>> chart = BarChart(data=pd.DataFrame({"a": [1]}))
        >>> leave_chart_data_alone(chart)
        >>> chart.serialize_data() is None
        True
    """
    if not isinstance(chart, LocatorMap):
        chart.data = pd.DataFrame()


def explain_config_error(
    error: Exception | list[Exception], chart_type: str | None = None
) -> str:
    """Explain a rejected chart_config so an agent can fix it in one more try.

    Lists each problem on its own line, naming the setting, then says the
    exact call to make next. Datawrapper 3.0 rejects an unknown setting with a
    "did you mean" hint, which is carried through.

    Args:
        error: The error raised while checking or applying chart_config, or a
            list of them. A pydantic ``ValidationError`` is split into one line
            per problem.
        chart_type: The chart type, to name in the next call. Leave out when
            it is not known, such as when updating an existing chart.

    Returns:
        A message that starts with "Invalid chart configuration".

    Examples:
        >>> error = ValueError(
        ...     "BarChart has no setting 'sort_bar'. Did you mean 'sort_bars'?"
        ... )
        >>> print(explain_config_error(error, "bar"))
        Invalid chart configuration:
        - BarChart has no setting 'sort_bar'. Did you mean 'sort_bars'?
        <BLANKLINE>
        Next: call get_chart_schema(chart_type='bar', settings=['sort_bars'])
    """
    # The names get_chart_schema accepts for this chart type, and the aliases
    # (such as "sort-bars") that stand for them. Only these go in the next call.
    valid_names: set[str] = set()
    aliases: dict[str, str] = {}
    if chart_type:
        for field, info in resolve_chart_type(chart_type).model_fields.items():
            valid_names.add(field)
            if info.alias:
                aliases[info.alias] = field

    problems: list[str] = []
    settings: list[str] = []

    for each in error if isinstance(error, list) else [error]:
        details = getattr(each, "errors", None)
        if not callable(details):
            problems.append(str(each))
            continue
        for item in details():
            path = [str(part) for part in item.get("loc", ())]
            if path:
                path[0] = aliases.get(path[0], path[0])
                if path[0] in valid_names:
                    settings.append(path[0])
            location = ".".join(path)
            message = str(item.get("msg", "")).removeprefix("Value error, ")
            problems.append(f"{location}: {message}" if location else message)

    # A "did you mean" hint is only used when it names a setting of the chart
    # itself, not a key inside a nested setting such as lines.
    for problem in problems:
        settings.extend(
            hint
            for hint in re.findall(r"Did you mean '([^']+)'", problem)
            if hint in valid_names
        )
    settings = list(dict.fromkeys(settings))

    if chart_type and settings:
        names = ", ".join(repr(name) for name in settings)
        call = f"get_chart_schema(chart_type='{chart_type}', settings=[{names}])"
    elif chart_type:
        call = f"get_chart_schema(chart_type='{chart_type}')"
    else:
        call = "get_chart_schema with this chart's type"
    lines = "\n".join(f"- {problem}" for problem in problems)
    return f"Invalid chart configuration:\n{lines}\n\nNext: call {call}"


UNKNOWN_VERSION = "0+unknown"
"""Version reported when the package is not installed, as in our Docker image."""


def server_version() -> str:
    """Look up the installed version of this package.

    FastMCP reports its own version to clients unless told otherwise. This
    gives it ours. The Docker image runs from copied files, not an installed
    package, so there the lookup fails and the fallback is used.

    Returns:
        The installed version of datawrapper-mcp, or ``UNKNOWN_VERSION`` if the
        package is not installed.

    Examples:
        >>> isinstance(server_version(), str)
        True
    """
    try:
        return version("datawrapper-mcp")
    except PackageNotFoundError:
        return UNKNOWN_VERSION
