"""Configuration and constants for the Datawrapper MCP server."""

import difflib
import importlib
import inspect
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from datawrapper_mcp.samples import SAMPLES, ChartSample

LOCATOR_MAP_DATA = (
    "One row per pin, with columns named longitude and latitude, in degrees, and an "
    "optional title column for the labels. For lines, areas or styled pins, set "
    "markers in chart_config instead, and the rows are not used."
)
"""The library takes no table for a locator map, but this server makes pins of one."""


NUMBER_LABELS_TIP = (
    'If the labels are numbers other than years, read get_guide("data").'
)
"""Shown with the layout of chart types that label rows from a column."""

ROW_LABEL_TYPES = frozenset(
    {
        "arrow",
        "bar",
        "bullet_bar",
        "column",
        "donut",
        "dot_plot",
        "election_donut",
        "grouped_bar",
        "grouped_column",
        "multiple_donut",
        "multiple_pie",
        "pie",
        "range_plot",
        "split_bar",
        "stacked_bar",
        "stacked_column",
        "waterfall",
    }
)
"""The chart types that get the tip about number labels."""


@dataclass(frozen=True)
class ChartType:
    """One chart type the server can create.

    Attributes:
        name: The simplified name agents use, such as ``"stacked_bar"``.
        chart_ref: The datawrapper chart class for this type, or just its name,
            such as ``"BarChart"``. A name is looked up only when the class is
            first needed, so the server starts without loading the library.

    Examples:
        >>> bar = ChartType("bar", "BarChart")
        >>> bar.chart_class.__name__
        'BarChart'
        >>> bar.api_id
        'd3-bars'
        >>> bar.description
        'A bar chart: one number compared across categories, as horizontal bars.'
        >>> bar.data_note.split(".")[0]
        'One row per bar'
        >>> bar.sample.data["Score"]
        [7.7, 7.4, 7.6]
    """

    name: str
    chart_ref: type[Any] | str

    @property
    def chart_class(self) -> type[Any]:
        """The datawrapper chart class for this type.

        The first call loads the datawrapper library, which takes a moment.
        """
        if isinstance(self.chart_ref, str):
            return getattr(importlib.import_module("datawrapper"), self.chart_ref)
        return self.chart_ref

    @property
    def api_id(self) -> str:
        """The type ID Datawrapper uses for this chart, such as ``"d3-bars"``."""
        return str(self.chart_class.model_fields["chart_type"].default)

    @property
    def description(self) -> str:
        """A one-line description for ``list_chart_types``.

        It is the first paragraph of the chart class's own docstring, so the
        wording matches the datawrapper library.
        """
        summary = (inspect.getdoc(self.chart_class) or "").split("\n\n")[0]
        return " ".join(summary.split())

    @property
    def data_note(self) -> str:
        """How to lay out the data, such as what one row and each column mean.

        It is the paragraph that starts with "Data:" in the chart class's own
        docstring, except for a locator map, which this server fills differently.
        """
        if self.name == "locator_map":
            return LOCATOR_MAP_DATA
        paragraphs = (inspect.getdoc(self.chart_class) or "").split("\n\n")
        note = next((text for text in paragraphs if text.startswith("Data:")), "")
        return " ".join(note.removeprefix("Data:").replace("``", "").split())

    @property
    def data_tip(self) -> str:
        """A known trap in this type's data, or an empty string.

        Kept apart from ``data_note``, which the short list of types repeats.
        """
        return NUMBER_LABELS_TIP if self.name in ROW_LABEL_TYPES else ""

    @property
    def sample(self) -> ChartSample:
        """A tiny table that makes a working chart of this type."""
        return SAMPLES[self.name]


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
        ChartType("bar", "BarChart"),
        ChartType("line", "LineChart"),
        ChartType("area", "AreaChart"),
        ChartType("arrow", "ArrowChart"),
        ChartType("column", "ColumnChart"),
        ChartType("multiple_column", "MultipleColumnChart"),
        ChartType("scatter", "ScatterPlot"),
        ChartType("stacked_bar", "StackedBarChart"),
        ChartType("stacked_column", "StackedColumnChart"),
        ChartType("grouped_bar", "GroupedBarChart"),
        ChartType("grouped_column", "GroupedColumnChart"),
        ChartType("bullet_bar", "BulletBarChart"),
        ChartType("split_bar", "SplitBarChart"),
        ChartType("pie", "PieChart"),
        ChartType("donut", "DonutChart"),
        ChartType("multiple_pie", "MultiplePieChart"),
        ChartType("multiple_donut", "MultipleDonutChart"),
        ChartType("election_donut", "ElectionDonutChart"),
        ChartType("multiple_line", "MultipleLineChart"),
        ChartType("dual_axis", "DualAxisChart"),
        ChartType("waterfall", "WaterfallChart"),
        ChartType("dot_plot", "DotPlot"),
        ChartType("range_plot", "RangePlot"),
        ChartType("table", "TableChart"),
        ChartType("choropleth_map", "ChoroplethMap"),
        ChartType("symbol_map", "SymbolMap"),
        ChartType("locator_map", "LocatorMap"),
    ]
)
