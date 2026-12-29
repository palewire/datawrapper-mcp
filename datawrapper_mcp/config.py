"""Configuration and constants for the Datawrapper MCP server."""

import difflib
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

# Map of chart type names to their Pydantic classes
CHART_CLASSES: dict[str, type[Any]] = {
    "bar": BarChart,
    "line": LineChart,
    "area": AreaChart,
    "arrow": ArrowChart,
    "column": ColumnChart,
    "multiple_column": MultipleColumnChart,
    "scatter": ScatterPlot,
    "stacked_bar": StackedBarChart,
    "bullet_bar": BulletBarChart,
    "donut": DonutChart,
    "dot_plot": DotPlot,
    "dual_axis": DualAxisChart,
    "election_donut": ElectionDonutChart,
    "grouped_bar": GroupedBarChart,
    "grouped_column": GroupedColumnChart,
    "multiple_donut": MultipleDonutChart,
    "multiple_line": MultipleLineChart,
    "multiple_pie": MultiplePieChart,
    "pie": PieChart,
    "range_plot": RangePlot,
    "split_bar": SplitBarChart,
    "stacked_column": StackedColumnChart,
    "waterfall": WaterfallChart,
    "table": TableChart,
    "choropleth_map": ChoroplethMap,
    "symbol_map": SymbolMap,
    "locator_map": LocatorMap,
}


def resolve_chart_type(chart_type: str) -> type[Any]:
    """Look up a chart type's Pydantic class, or raise a helpful error.

    The error lists close spelling matches (e.g. "stackedbar" ->
    "stacked_bar") so a calling model can self-correct on its next tool
    call, without needing an interactive round-trip back to a human.

    Args:
        chart_type: The simplified chart type name, such as "bar".

    Returns:
        The Pydantic class for that chart type.

    Raises:
        ValueError: If the name is not a known chart type. The message lists
            close spelling matches.

    Examples:
        >>> resolve_chart_type("bar").__name__
        'BarChart'
    """
    try:
        return CHART_CLASSES[chart_type]
    except KeyError:
        suggestions = difflib.get_close_matches(
            chart_type, CHART_CLASSES, n=3, cutoff=0.5
        )
        hint = (
            f"Did you mean: {', '.join(suggestions)}?"
            if suggestions
            else f"Valid chart types: {', '.join(CHART_CLASSES)}."
        )
        msg = f"Unknown chart_type '{chart_type}'. {hint}"
        raise ValueError(msg) from None


# Map Datawrapper API type IDs to simplified names
# See: https://developer.datawrapper.de/docs/chart-types
API_TYPE_TO_SIMPLIFIED: dict[str, str] = {
    "d3-bars": "bar",
    "d3-bars-stacked": "stacked_bar",
    "d3-arrow-plot": "arrow",
    "column-chart": "column",
    "multiple-columns": "multiple_column",
    "d3-area": "area",
    "d3-lines": "line",
    "d3-scatter-plot": "scatter",
    "d3-bars-bullet": "bullet_bar",
    "d3-donuts": "donut",
    "d3-dot-plot": "dot_plot",
    "dual-axis": "dual_axis",
    "election-donut-chart": "election_donut",
    "d3-bars-grouped": "grouped_bar",
    "grouped-column-chart": "grouped_column",
    "d3-multiple-donuts": "multiple_donut",
    "multiple-lines": "multiple_line",
    "d3-multiple-pies": "multiple_pie",
    "d3-pies": "pie",
    "d3-range-plot": "range_plot",
    "d3-bars-split": "split_bar",
    "stacked-column-chart": "stacked_column",
    "waterfall": "waterfall",
    "tables": "table",
    "d3-maps-choropleth": "choropleth_map",
    "d3-maps-symbols": "symbol_map",
    "locator-map": "locator_map",
}
