"""The data an agent sends for a chart."""

import json
import re
from pathlib import Path
from typing import Any

import pandas as pd
from datawrapper import LocatorMap, Marker, PointMarker
from datawrapper.charts import BaseChart

from datawrapper_mcp.utils import is_hosted

SEND_ROWS = (
    "Send the rows themselves, as a list of records or a dict of arrays.\n\n"
    "Examples:\n"
    '  [{"year": 2020, "value": 100}, {"year": 2021, "value": 150}]\n'
    '  {"year": [2020, 2021], "value": [100, 150]}'
)

HOSTED_TEXT_ERROR = f"This hosted server can't open files or read CSV text. {SEND_ROWS}"

CSV_TEXT_ERROR = f"CSV strings are not supported. Convert the text first. {SEND_ROWS}"


class ChartData:
    """The data an agent sends for a chart, read into a table.

    Leave ``data`` out when there is no new data. Putting that on a fetched
    chart then keeps the chart's data as Datawrapper has it.

    JavaScript apps, Claude's among them, move columns named with whole numbers,
    such as years, ahead of the others before we see them. So when a list or
    dict arrives that way, the other columns go back to the front. Files and
    JSON text arrive untouched, so they keep their order.

    Attributes:
        table: The data as a table, or None when no data was sent.

    Examples:
        >>> ChartData([{"a": 1, "b": 2}]).table.shape
        (1, 2)
        >>> ChartData().table is None
        True
        >>> list(ChartData([{"2020": 36, "Country": "Norway"}]).table)
        ['Country', '2020']
    """

    def __init__(self, data: str | list[Any] | dict[str, Any] | None = None) -> None:
        """Read the data an agent sent.

        Args:
            data: One of:

                - File path to CSV or JSON file (e.g., "/path/to/data.csv"),
                  only when the server runs on the caller's own computer
                - List of records: [{"col1": val1, "col2": val2}, ...]
                - Dict of arrays: {"col1": [val1, val2], "col2": [val3, val4]}
                - JSON string in either format above
                - None, when no data was sent

        A ValueError is raised if the data is empty, is raw CSV text, is not
        valid JSON, is a file of an unsupported type, or is not a list of
        records or a dict of arrays. Over HTTP, text that is not JSON is
        refused without looking at the server's disk.
        """
        self.table: pd.DataFrame | None = None if data is None else self._read(data)
        if self.table is not None and isinstance(data, list | dict):
            self.table = self._put_labels_first(self.table)

    @staticmethod
    def _put_labels_first(table: pd.DataFrame) -> pd.DataFrame:
        """Move columns not named with a whole number back to the front.

        Only a table that starts with a whole-number column is changed. The
        order within each group of columns stays the same. JavaScript only moves
        names written like "2020", not "007" or "1.5".

        Args:
            table: The data, in the order it arrived.

        Returns:
            The table with its label columns first.

        Examples:
            >>> table = pd.DataFrame(
            ...     {"2015": [30], "2020": [36], "Country": ["Norway"]}
            ... )
            >>> list(ChartData._put_labels_first(table))
            ['Country', '2015', '2020']
        """
        names = list(table.columns)
        is_number = [bool(re.fullmatch(r"0|[1-9][0-9]*", str(n))) for n in names]
        if not any(is_number[:1]):
            return table
        numbers = [n for n, number in zip(names, is_number, strict=True) if number]
        others = [n for n, number in zip(names, is_number, strict=True) if not number]
        return table.reindex(columns=others + numbers)

    @staticmethod
    def _read(data: str | list[Any] | dict[str, Any]) -> pd.DataFrame:
        """Convert data an agent sent into a pandas table.

        Args:
            data: A file path, a list of records, a dict of arrays, or a JSON
                string of either. File paths only work over stdio.

        Returns:
            The data as a table.

        Raises:
            ValueError: If the data cannot be read as a table.

        Examples:
            >>> ChartData._read('[{"a": 1}]').shape
            (1, 1)
        """
        if isinstance(data, str):
            # This must come before anything that looks at the disk.
            if is_hosted():
                return ChartData._read_hosted_text(data)

            # Check if it's a file path that exists
            if ChartData._is_file(data):
                if data.endswith(".csv"):
                    return pd.read_csv(data)
                if data.endswith(".json"):
                    with Path(data).open() as f:
                        file_data = json.load(f)
                    # Recursively process the loaded JSON data
                    return ChartData._read(file_data)
                raise ValueError(
                    f"Unsupported file type: {data}\n\n"
                    "Supported file types:\n"
                    "  - .csv (CSV files)\n"
                    "  - .json (JSON files containing list of dicts or dict of arrays)"
                )

            # Check if it looks like CSV content (not a file path)
            if "\n" in data and "," in data and not data.strip().startswith(("[", "{")):
                raise ValueError(CSV_TEXT_ERROR)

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
            # Some assistants turn the data into JSON text twice.
            if isinstance(data, str):
                return ChartData._read(data)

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

    @staticmethod
    def _is_file(text: str) -> bool:
        """Check whether text is the path of a file on this computer.

        Args:
            text: A file path, or the data itself as text.

        Returns:
            True if a file has that path. False if not, including when the text
            is too long to be a file name, as data sent as text often is.

        Examples:
            >>> ChartData._is_file("a" * 5000)
            False
        """
        try:
            return Path(text).is_file()
        except OSError:
            return False

    @staticmethod
    def _read_hosted_text(text: str) -> pd.DataFrame:
        """Read text sent over HTTP, which may only be JSON.

        The server's disk is never looked at, so the answer is the same whether
        or not the text names a file that exists.

        Args:
            text: A JSON string of a list of records or a dict of arrays.

        Returns:
            The data as a table.

        Raises:
            ValueError: If the text is not JSON, or cannot be read as a table.

        Examples:
            >>> ChartData._read_hosted_text('{"a": [1, 2]}').shape
            (2, 1)
        """
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise ValueError(HOSTED_TEXT_ERROR) from None
        # JSON may hold more text, which comes back through the same check.
        return ChartData._read(data)

    def apply_to(self, chart: BaseChart, replace: bool = False) -> None:
        """Put the data on a chart.

        With no data sent, the chart's data is left as it was. A chart fetched
        from Datawrapper holds its data as pandas read it, and saving sends that
        back. That rewrites the data: a blank header cell comes back as
        "Unnamed: 1", which breaks settings that point to the column by its
        Datawrapper name. The library does not upload an empty table, so that
        is what the chart gets.

        A locator map takes no data table. Its pins are markers, so each row of
        the table becomes one pin, placed by the ``longitude`` and ``latitude``
        columns and labeled by a ``title`` column when there is one. When
        creating a chart, pins already set in chart_config are kept. When
        updating (``replace=True``), the rows replace the chart's pins. With no
        data sent, a locator map keeps its pins.

        Args:
            chart: The chart to put the data on.
            replace: For a locator map, whether the rows replace pins the chart
                already has. Leave False to keep pins set in chart_config.

        Raises:
            ValueError: If a locator map table is missing a place column.

        Examples:
            >>> chart = LocatorMap()
            >>> places = pd.DataFrame({"longitude": [10.7], "latitude": [59.9]})
            >>> ChartData(places.to_dict("records")).apply_to(chart)
            >>> len(chart.markers)
            1
        """
        if not isinstance(chart, LocatorMap):
            chart.data = pd.DataFrame() if self.table is None else self.table
            return
        if self.table is None or (chart.markers and not replace):
            return
        missing = {"longitude", "latitude"} - set(self.table.columns)
        if missing:
            raise ValueError(
                "A locator map needs a table with 'longitude' and 'latitude' "
                f"columns (degrees), one row per pin. Missing: "
                f"{', '.join(sorted(missing))}. "
                "An optional 'title' column labels each pin."
            )
        title = "title" if "title" in self.table.columns else None
        pins: list[Marker] = list(PointMarker.from_dataframe(self.table, title=title))
        chart.markers = pins
