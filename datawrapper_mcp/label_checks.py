"""Catch labels that would be drawn wrong, beyond what the library's check finds."""

from dataclasses import dataclass

import pandas as pd
from datawrapper.charts import BaseChart

VALUE_FORMATS = (
    "value_label_format",
    "value_labels_format",
    "axis_label_format",
    "y_grid_format",
    "tooltip_number_format",
)
"""Settings that format the numbers a chart draws."""


@dataclass
class LabelChecker:
    """Look for percent formats on numbers that are shares of one.

    Datawrapper adds the percent sign without multiplying by 100, so 0.93 is
    drawn as "1%". The library warns only when every number in the table is a
    share. This looks at the columns the chart draws, so a count kept alongside
    a share does not hide the mistake.

    Attributes:
        chart: The chart, with its data on it.

    Examples:
        >>> from datawrapper import BarChart
        >>> chart = BarChart(
        ...     data=pd.DataFrame({"City": ["Rome"], "Share": [0.4], "Count": [9]}),
        ...     value_label_format="0%",
        ... )
        >>> LabelChecker(chart).warnings()[0][:40]
        'value_label_format: "0%" does not multip'
    """

    chart: BaseChart

    def warnings(self, known: list[str] | None = None) -> list[str]:
        """List the percent formats that would draw shares wrongly.

        Args:
            known: Warnings already found. A setting named in one of them is
                not reported again.

        Returns:
            One line for each setting to fix, or an empty list.

        Examples:
            >>> from datawrapper import BarChart
            >>> LabelChecker(BarChart()).warnings()
            []
        """
        if not isinstance(self.chart, BaseChart):
            return []
        data = self.chart.data
        if not isinstance(data, pd.DataFrame) or data.empty or self._percentages():
            return []
        already = {warning.split(":", 1)[0] for warning in known or []}
        found = []
        for setting, columns in self._formats(data).items():
            value = self._text(getattr(self.chart, setting, None))
            if setting in already or "%" not in value or "0" not in value:
                continue
            shares = [name for name in columns if self._is_share(pd.Series(data[name]))]
            if shares:
                found.append(
                    f'{setting}: "{value}" does not multiply by 100, so the shares '
                    f'in "{shares[0]}" would be drawn about 100 times too small. '
                    "Send them as percentages (57.4, not 0.574) with update_chart, "
                    "all the rows, and adjust any custom_range or grid lines."
                )
        return found

    def _percentages(self) -> bool:
        """Say whether the chart works percentages out by itself.

        Returns:
            True for pies, donuts and charts stacked to 100 percent.

        Examples:
            >>> from datawrapper import PieChart
            >>> LabelChecker(PieChart())._percentages()
            True
        """
        kind = self.chart.chart_type
        return (
            "pie" in kind
            or "donut" in kind
            or bool(getattr(self.chart, "stack_percentages", False))
        )

    def _formats(self, data: pd.DataFrame) -> dict[str, list[str]]:
        """Pair each format setting with the columns it formats.

        Args:
            data: The chart's table.

        Returns:
            The column names for each setting.

        Examples:
            >>> from datawrapper import ScatterPlot
            >>> chart = ScatterPlot(
            ...     data=pd.DataFrame({"a": [1], "b": [2]}),
            ...     x_column="a",
            ...     y_column="b",
            ... )
            >>> LabelChecker(chart)._formats(chart.data)["x_format"]
            ['a']
        """
        names = [str(name) for name in data.columns]
        label = getattr(self.chart, "label_column", None)
        x = getattr(self.chart, "x_column", None)
        y = getattr(self.chart, "y_column", None)
        if "x_format" in self.chart.__class__.model_fields:
            return {
                "x_format": [n for n in names if n == x],
                "y_format": [n for n in names if n == y],
            }
        # The first column holds the labels unless the chart names another.
        skip = {label, x} - {None, ""} or set(names[:1])
        drawn = [n for n in names if n not in skip]
        if "bar_column" in self.chart.__class__.model_fields:
            # A bar chart draws one column: the one named, or the first of numbers.
            chosen = getattr(self.chart, "bar_column", None)
            numbers = [
                n for n in drawn if self._numbers(pd.Series(data[n])) is not None
            ]
            drawn = [n for n in names if n == chosen] or numbers[:1]
        return dict.fromkeys(VALUE_FORMATS, drawn)

    @staticmethod
    def _text(value: object) -> str:
        """Read a format setting as text.

        Args:
            value: A string, an enum of formats, or None.

        Returns:
            The format, or an empty string.

        Examples:
            >>> LabelChecker._text(None)
            ''
        """
        return str(getattr(value, "value", value) or "")

    @staticmethod
    def _numbers(column: pd.Series) -> pd.Series | None:
        """Read a column as numbers.

        Args:
            column: One column of the table.

        Returns:
            Its numbers without the blanks, or None when any cell is not a
            number or all are blank.

        Examples:
            >>> LabelChecker._numbers(pd.Series(["1", "x"])) is None
            True
        """
        cells = column.dropna()
        numbers = pd.to_numeric(cells, errors="coerce")
        if cells.empty or numbers.isna().any():
            return None
        return pd.Series(numbers)

    @classmethod
    def _is_share(cls, column: pd.Series) -> bool:
        """Say whether a column holds shares of one.

        Args:
            column: One column of the table.

        Returns:
            True when every number is between -1 and 1 and some have decimals.

        Examples:
            >>> LabelChecker._is_share(pd.Series([0.4, 1]))
            True
        """
        numbers = cls._numbers(column)
        if numbers is None:
            return False
        return bool((numbers.abs() <= 1).all() and (numbers % 1 != 0).any())
