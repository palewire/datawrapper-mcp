"""Configuration and constants for the Datawrapper MCP server."""

import difflib
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from datawrapper import (
    AreaChart,
    ArrowChart,
    BarChart,
    BulletBarChart,
    ChoroplethMap,
    ColumnChart,
    DonutChart,
    DotPlot,
    DualAxisChart,
    ElectionDonutChart,
    GroupedBarChart,
    GroupedColumnChart,
    LineChart,
    LocatorMap,
    MultipleColumnChart,
    MultipleDonutChart,
    MultipleLineChart,
    MultiplePieChart,
    PieChart,
    RangePlot,
    ScatterPlot,
    SplitBarChart,
    StackedBarChart,
    StackedColumnChart,
    SymbolMap,
    TableChart,
    WaterfallChart,
)


@dataclass(frozen=True)
class ChartType:
    """One chart type the server can create.

    Attributes:
        name: The simplified name agents use, such as ``"stacked_bar"``.
        chart_class: The datawrapper chart class for this type.
        description: A short description for ``list_chart_types``.

    Examples:
        >>> ChartType("bar", BarChart, "Bars").api_id
        'd3-bars'
    """

    name: str
    chart_class: type[Any]
    description: str

    @property
    def api_id(self) -> str:
        """The type ID Datawrapper uses for this chart, such as ``"d3-bars"``."""
        return str(self.chart_class.model_fields["chart_type"].default)


class ChartTypes:
    """The chart types the server can create, in the order agents see them.

    Examples:
        >>> CHART_TYPES.get("bar").chart_class.__name__
        'BarChart'
        >>> CHART_TYPES.from_api_id("d3-bars").name
        'bar'
    """

    def __init__(self, chart_types: list[ChartType]) -> None:
        """Index the chart types by name.

        Args:
            chart_types: Every chart type, in the order to list them.
        """
        self._by_name = {chart_type.name: chart_type for chart_type in chart_types}

    def __iter__(self) -> Iterator[ChartType]:
        """Go through the chart types in listing order.

        Returns:
            An iterator of chart types.
        """
        return iter(self._by_name.values())

    def __len__(self) -> int:
        """Count the chart types.

        Returns:
            How many chart types there are.
        """
        return len(self._by_name)

    def get(self, name: str) -> ChartType:
        """Look up a chart type by name, or raise a helpful error.

        The error lists close spelling matches (e.g. "stackedbar" ->
        "stacked_bar") so a calling model can self-correct on its next tool
        call, without needing an interactive round-trip back to a human.

        Args:
            name: The simplified chart type name, such as "bar".

        Returns:
            The chart type.

        Raises:
            ValueError: If the name is not a known chart type. The message lists
                close spelling matches.
        """
        try:
            return self._by_name[name]
        except KeyError:
            suggestions = difflib.get_close_matches(
                name, self._by_name, n=3, cutoff=0.5
            )
            hint = (
                f"Did you mean: {', '.join(suggestions)}?"
                if suggestions
                else f"Valid chart types: {', '.join(self._by_name)}."
            )
            msg = f"Unknown chart_type '{name}'. {hint}"
            raise ValueError(msg) from None

    def from_api_id(self, api_id: str) -> ChartType | None:
        """Find the chart type for a Datawrapper type ID.

        Args:
            api_id: The type ID Datawrapper uses, such as "d3-bars".

        Returns:
            The chart type, or None if the server does not know that ID.
        """
        return next(
            (chart_type for chart_type in self if chart_type.api_id == api_id), None
        )


CHART_TYPES = ChartTypes(
    [
        ChartType(
            "bar", BarChart, "Horizontal bar chart - good for comparing categories"
        ),
        ChartType("line", LineChart, "Line chart - ideal for showing trends over time"),
        ChartType(
            "area",
            AreaChart,
            "Area chart - filled line chart for emphasizing magnitude",
        ),
        ChartType(
            "arrow",
            ArrowChart,
            "Arrow chart - shows before/after comparisons with arrows",
        ),
        ChartType(
            "column",
            ColumnChart,
            "Vertical column chart - classic bar chart orientation",
        ),
        ChartType(
            "multiple_column",
            MultipleColumnChart,
            "Grouped column chart - compare multiple series side-by-side",
        ),
        ChartType(
            "scatter",
            ScatterPlot,
            "Scatter plot - visualize correlations between two variables",
        ),
        ChartType(
            "stacked_bar",
            StackedBarChart,
            "Stacked bar chart - show part-to-whole relationships",
        ),
        ChartType(
            "stacked_column",
            StackedColumnChart,
            "Stacked column chart - part-to-whole relationships, vertical",
        ),
        ChartType(
            "grouped_bar",
            GroupedBarChart,
            "Grouped bar chart - compare several series per category, horizontal",
        ),
        ChartType(
            "grouped_column",
            GroupedColumnChart,
            "Grouped column chart - compare several series per category, vertical",
        ),
        ChartType(
            "bullet_bar",
            BulletBarChart,
            "Bullet bar chart - compare a value against a target or range",
        ),
        ChartType(
            "split_bar",
            SplitBarChart,
            "Split bar chart - one aligned panel per series; "
            "set mirror_bars=True for a population pyramid",
        ),
        ChartType("pie", PieChart, "Pie chart - show shares of a whole"),
        ChartType("donut", DonutChart, "Donut chart - pie chart with a hollow center"),
        ChartType(
            "multiple_pie",
            MultiplePieChart,
            "Multiple pies - small multiples of pie charts",
        ),
        ChartType(
            "multiple_donut",
            MultipleDonutChart,
            "Multiple donuts - small multiples of donut charts",
        ),
        ChartType(
            "election_donut",
            ElectionDonutChart,
            "Election donut - half-donut for seats in a parliament or legislature",
        ),
        ChartType(
            "multiple_line",
            MultipleLineChart,
            "Multiple lines - small multiples of line charts, one panel per series",
        ),
        ChartType(
            "dual_axis",
            DualAxisChart,
            "Dual axis chart - columns and lines on two different y-axes",
        ),
        ChartType(
            "waterfall",
            WaterfallChart,
            "Waterfall chart - show how steps add up to a total",
        ),
        ChartType("dot_plot", DotPlot, "Dot plot - show values as dots along an axis"),
        ChartType(
            "range_plot",
            RangePlot,
            "Range plot - show the span between two values per category",
        ),
        ChartType(
            "table",
            TableChart,
            "Table - rows and columns, with optional bars, heatmap colors and sorting",
        ),
        ChartType(
            "choropleth_map",
            ChoroplethMap,
            "Choropleth map - color regions such as countries or states by a value",
        ),
        ChartType(
            "symbol_map",
            SymbolMap,
            "Symbol map - draw sized or colored symbols at places on a map",
        ),
        ChartType(
            "locator_map",
            LocatorMap,
            "Locator map - pins, labels and shapes placed on a map",
        ),
    ]
)
