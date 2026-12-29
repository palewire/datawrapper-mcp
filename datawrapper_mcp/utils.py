"""Utility functions for the Datawrapper MCP server."""

import json
import re
import threading
import warnings
from collections.abc import Generator
from contextlib import contextmanager
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, TextIO

import pandas as pd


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
    problems: list[str] = []
    settings: list[str] = []

    for each in error if isinstance(error, list) else [error]:
        details = getattr(each, "errors", None)
        if not callable(details):
            problems.append(str(each))
            continue
        for item in details():
            location = ".".join(str(part) for part in item.get("loc", ()))
            message = str(item.get("msg", "")).removeprefix("Value error, ")
            problems.append(f"{location}: {message}" if location else message)
            if item.get("loc"):
                settings.append(str(item["loc"][0]))

    for problem in problems:
        settings.extend(re.findall(r"Did you mean '([^']+)'", problem))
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


@contextmanager
def collect_warnings() -> Generator[list[str]]:
    """Collect the warnings the Datawrapper library gives inside a ``with`` block.

    The library warns, rather than fails, when it drops something it does not
    recognize, such as a misspelled setting. Collecting the text lets a tool
    pass it on to the agent.

    Python's warning settings are shared by the whole process, so do not
    ``await`` inside the block. Warnings from other threads, which may be
    working on someone else's chart, are left alone. So are deprecation
    warnings, which are about the library's own code.

    Yields:
        The text of each different warning, filled in as warnings arrive.

    Examples:
        >>> with collect_warnings() as messages:
        ...     warnings.warn("Unknown setting: sort_bar", stacklevel=1)
        >>> messages
        ['Unknown setting: sort_bar']
    """
    messages: list[str] = []
    this_thread = threading.get_ident()

    with warnings.catch_warnings():
        # Python normally shows a repeated warning only once per process.
        warnings.simplefilter("always", UserWarning)
        show_normally = warnings.showwarning

        def keep(
            message: Warning | str,
            category: type[Warning],
            filename: str,
            lineno: int,
            file: TextIO | None = None,
            line: str | None = None,
        ) -> None:
            if threading.get_ident() != this_thread or not issubclass(
                category, UserWarning
            ):
                show_normally(message, category, filename, lineno, file, line)
            elif str(message) not in messages:
                messages.append(str(message))

        # Replacing this function is Python's documented way to redirect warnings,
        # but type checkers see it as fixed.
        warnings_module: Any = warnings
        warnings_module.showwarning = keep
        yield messages


def format_warnings(messages: list[str]) -> str:
    """Write library warnings as text to add to the end of a tool's result.

    Args:
        messages: The text of each warning.

    Returns:
        A heading and one line per warning, or an empty string if there are none.

    Examples:
        >>> format_warnings([])
        ''
        >>> print(format_warnings(["Unknown setting: sort_bar"]).strip())
        Warnings (part of your request may not have been applied):
        - Unknown setting: sort_bar
    """
    if not messages:
        return ""
    lines = "\n".join(f"- {message}" for message in messages)
    return f"\n\nWarnings (part of your request may not have been applied):\n{lines}"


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
