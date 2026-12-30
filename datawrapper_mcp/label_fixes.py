"""Fix labels Datawrapper would draw wrong because of how it reads a column."""

import re
from dataclasses import dataclass

import pandas as pd
from datawrapper import (
    ArrowChart,
    DotPlot,
    RangePlot,
    ScatterPlot,
    TableChart,
)
from datawrapper.charts import BaseChart
from datawrapper.charts.models.transforms import ColumnFormat, Transform

NUMBER_FORMAT = re.compile(r"[0#,.\[\]]+")
"""A plain number format, such as "0" or "0,0.00"."""


@dataclass
class LabelFixer:
    """Change a chart's settings so its labels come out as written.

    Datawrapper guesses what each column holds. It reads a column of numbers
    where the row labels belong as values, and labels the rows A, B, C. It
    reads a column of years as dates, and then draws a number format such as
    "0" as the text "0". Both were checked against Datawrapper itself.

    Attributes:
        chart: The chart. It is changed in place.
        table: The chart's rows, when the chart itself holds none, as when an
            update sends only settings.

    Examples:
        >>> from datawrapper import BarChart
        >>> chart = BarChart(data=pd.DataFrame({"Digit": ["0"], "n": [1]}))
        >>> LabelFixer(chart).fix()
        >>> chart.transformations.column_format.formats[0].type
        'text'
    """

    chart: BaseChart
    table: pd.DataFrame | None = None

    def fix(self) -> None:
        """Make both kinds of fix.

        Returns:
            None.

        Examples:
            >>> from datawrapper import BarChart
            >>> LabelFixer(BarChart()).fix()
        """
        if not isinstance(self.chart, BaseChart):
            return
        data = self.chart.data if self.table is None else self.table
        if not isinstance(data, pd.DataFrame) or data.empty:
            return
        self._keep_row_labels(data)
        if isinstance(self.chart, DotPlot | RangePlot | ArrowChart):
            self._year_values(data)
        else:
            self._year_axes(data)

    def _keep_row_labels(self, data: pd.DataFrame) -> None:
        """Mark a column of number labels as text.

        Years are left alone, since they are drawn correctly. So are tables and
        scatter plots, and charts whose first column is a number axis.

        Args:
            data: The chart's table.

        Returns:
            None.

        Examples:
            >>> from datawrapper import TableChart
            >>> chart = TableChart()
            >>> LabelFixer(chart)._keep_row_labels(pd.DataFrame({"a": [1]}))
            >>> chart.transformations.column_format.formats
            []
        """
        kind = self.chart.chart_type
        if isinstance(self.chart, TableChart | ScatterPlot):
            return
        if any(word in kind for word in ("line", "area", "dual", "map")):
            return
        name = getattr(self.chart, "label_column", None) or str(data.columns[0])
        if name not in data.columns or name == getattr(self.chart, "bar_column", None):
            return
        column = pd.Series(data[name])
        if self._numbers(column) is not None and not self._are_years(column):
            self._set_type(name, "text")

    def _year_values(self, data: pd.DataFrame) -> None:
        """Have years on a value axis read as numbers, not dates.

        Nothing changes when a format asks for dates, such as "YYYY".

        Args:
            data: The chart's table.

        Returns:
            None.

        Examples:
            >>> from datawrapper import DotPlot
            >>> chart = DotPlot()
            >>> LabelFixer(chart)._year_values(pd.DataFrame({"a": ["x"], "y": [1990]}))
            >>> chart.axis_label_format
            '0'
        """
        label = getattr(self.chart, "label_column", None) or str(data.columns[0])
        years = [
            str(name)
            for name in data.columns
            if str(name) != label and self._are_years(pd.Series(data[name]))
        ]
        settings = ("axis_label_format", "value_label_format")
        formats = [self._format(setting) for setting in settings]
        if not years or any(f and not NUMBER_FORMAT.fullmatch(f) for f in formats):
            return
        for name in years:
            self._set_type(name, "number")
        fields = self.chart.__class__.model_fields
        for setting, value in zip(settings, formats, strict=True):
            # A format nobody chose would put commas in the years.
            if not value or value == fields[setting].default:
                setattr(self.chart, setting, "0")

    def _year_axes(self, data: pd.DataFrame) -> None:
        """Turn a number format on an axis of years into a year format.

        Args:
            data: The chart's table.

        Returns:
            None.

        Examples:
            >>> from datawrapper import LineChart
            >>> chart = LineChart(x_grid_format="0")
            >>> LabelFixer(chart)._year_axes(pd.DataFrame({"year": [1990]}))
            >>> chart.x_grid_format
            'YYYY'
        """
        first = str(data.columns[0])
        if isinstance(self.chart, ScatterPlot):
            axes = {"x_format": self.chart.x_column, "y_format": self.chart.y_column}
        else:
            x = getattr(self.chart, "x_column", None) or first
            axes = {"x_grid_format": x, "tooltip_x_format": x}
        for setting, name in axes.items():
            if (
                setting in self.chart.__class__.model_fields
                and name in data.columns
                and self._are_years(pd.Series(data[name]))
                and NUMBER_FORMAT.fullmatch(self._format(setting))
            ):
                setattr(self.chart, setting, "YYYY")

    def _format(self, setting: str) -> str:
        """Read a format setting as text.

        Args:
            setting: The setting's name. The chart may not have it.

        Returns:
            The format, or an empty string.

        Examples:
            >>> from datawrapper import LineChart
            >>> LabelFixer(LineChart())._format("x_grid_format")
            ''
        """
        value = getattr(self.chart, setting, None)
        return str(getattr(value, "value", value) or "")

    def _set_type(self, name: str, kind: str) -> None:
        """Say what a column holds, unless the chart already says.

        Args:
            name: The column.
            kind: "text" or "number".

        Returns:
            None.

        Examples:
            >>> from datawrapper import BarChart
            >>> chart = BarChart()
            >>> LabelFixer(chart)._set_type("a", "text")
            >>> chart.transformations.column_format.formats[0].column
            'a'
        """
        transforms = self.chart.transformations
        if not isinstance(transforms, Transform):
            return
        formats = transforms.column_format.formats
        if all(item.column != name for item in formats):
            formats.append(ColumnFormat.model_validate({"column": name, "type": kind}))

    @staticmethod
    def _numbers(column: pd.Series) -> pd.Series | None:
        """Read a column as numbers.

        Args:
            column: One column of the table.

        Returns:
            Its numbers without the blanks, or None when any cell is not a
            number or all are blank.

        Examples:
            >>> LabelFixer._numbers(pd.Series(["1", "x"])) is None
            True
        """
        cells = column.dropna()
        numbers = pd.to_numeric(cells, errors="coerce")
        if cells.empty or numbers.isna().any():
            return None
        return pd.Series(numbers)

    @classmethod
    def _are_years(cls, column: pd.Series) -> bool:
        """Say whether Datawrapper would read a column as years.

        It did for 1970 to 2022, and not for spans reaching 1500 or 2250.

        Args:
            column: One column of the table.

        Returns:
            True when every number is a whole number from 1900 to 2099.

        Examples:
            >>> LabelFixer._are_years(pd.Series(["1990", "2001"]))
            True
        """
        numbers = cls._numbers(column)
        if numbers is None:
            return False
        return bool(numbers.between(1900, 2099).all() and (numbers % 1 == 0).all())
