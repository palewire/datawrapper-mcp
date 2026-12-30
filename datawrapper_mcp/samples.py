"""A tiny example of the data each chart type needs.

``get_chart_schema`` shows these to agents, and ``make live-test`` creates a real
chart from every one, so what agents copy is known to work.
"""

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ChartSample:
    """A small table for one chart type, and the settings it can't do without.

    Attributes:
        data: The table, as a list of values for each column.
        chart_config: Settings that say which column is which, for the chart
            types that need them.

    Examples:
        >>> sample = ChartSample({"Part": ["Food", "Rent"], "Share": [40, 60]})
        >>> sample.as_dict()
        {'data': {'Part': ['Food', 'Rent'], 'Share': [40, 60]}}
    """

    data: dict[str, list[Any]]
    chart_config: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        """Lay the sample out as the arguments of ``create_chart``.

        Returns:
            The table, and the settings when there are any.

        Examples:
            >>> list(ChartSample({"a": [1]}, {"y_columns": ["a"]}).as_dict())
            ['data', 'chart_config']
        """
        arguments: dict[str, Any] = {"data": self.data}
        if self.chart_config:
            arguments["chart_config"] = self.chart_config
        return arguments


MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04"]

SAMPLES: dict[str, ChartSample] = {
    "bar": ChartSample(
        {"Country": ["Norway", "Sweden", "Denmark"], "Score": [7.7, 7.4, 7.6]}
    ),
    "line": ChartSample(
        {"Month": MONTHS, "Iowa": [3.4, 3.4, 3.3, 3.5], "US": [4.3, 4.4, 4.3, 4.2]}
    ),
    "area": ChartSample(
        {"Month": MONTHS, "Wind": [10, 12, 15, 14], "Solar": [4, 6, 9, 13]}
    ),
    "arrow": ChartSample(
        {
            "Country": ["Norway", "Sweden", "Denmark"],
            "2020": [30, 45, 50],
            "2025": [42, 38, 65],
        }
    ),
    "column": ChartSample(
        {"Year": ["2023", "2024", "2025"], "Visitors": [120, 180, 150]}
    ),
    "multiple_column": ChartSample(
        {
            "Month": MONTHS,
            "North": [12, 15, 14, 18],
            "South": [20, 18, 15, 13],
            "West": [8, 9, 13, 16],
        }
    ),
    "scatter": ChartSample(
        {
            "Country": ["Norway", "Sweden", "Denmark"],
            "Income": [68, 55, 61],
            "Life expectancy": [83.2, 83.1, 81.4],
        }
    ),
    "stacked_bar": ChartSample(
        {
            "Country": ["Norway", "Sweden", "Denmark"],
            "Agree": [50, 45, 60],
            "Not sure": [20, 25, 15],
            "Disagree": [30, 30, 25],
        }
    ),
    "stacked_column": ChartSample(
        {"Pet": ["Cats", "Dogs"], "2023": [3, 4], "2024": [5, 2], "2025": [6, 3]}
    ),
    "grouped_bar": ChartSample(
        {
            "Country": ["Norway", "Sweden", "Denmark"],
            "Men": [81, 82, 80],
            "Women": [85, 85, 84],
        }
    ),
    "grouped_column": ChartSample(
        {"Pet": ["Cats", "Dogs"], "2023": [3, 4], "2024": [5, 2], "2025": [6, 3]}
    ),
    "bullet_bar": ChartSample(
        {
            "Project": ["Bridge", "Tunnel", "Road"],
            "Budget": [50, 90, 60],
            "Spent": [40, 75, 58],
        }
    ),
    "split_bar": ChartSample(
        {
            "Age": ["0-19", "20-64", "65+"],
            "Men": [24, 59, 17],
            "Women": [22, 57, 21],
        }
    ),
    "pie": ChartSample({"Part": ["Food", "Rent", "Travel"], "Share": [30, 50, 20]}),
    "donut": ChartSample({"Part": ["Food", "Rent", "Travel"], "Share": [30, 50, 20]}),
    "multiple_pie": ChartSample(
        {
            "Status": ["Married", "Single", "Divorced"],
            "Germany": [50, 40, 10],
            "Berlin": [35, 55, 10],
        }
    ),
    "multiple_donut": ChartSample(
        {
            "Status": ["Married", "Single", "Divorced"],
            "Germany": [50, 40, 10],
            "Berlin": [35, 55, 10],
        }
    ),
    "election_donut": ChartSample(
        {"Party": ["Red", "Blue", "Green"], "Seats": [60, 55, 15]}
    ),
    "multiple_line": ChartSample(
        {
            "Month": MONTHS,
            "North": [12, 15, 14, 18],
            "South": [20, 18, 15, 13],
            "West": [8, 9, 13, 16],
        }
    ),
    "dual_axis": ChartSample(
        {"Month": MONTHS, "Rain (mm)": [80, 60, 70, 40], "Temp (C)": [2, 4, 8, 12]},
        {"y_columns": ["Rain (mm)"], "y2_columns": ["Temp (C)"]},
    ),
    "waterfall": ChartSample(
        {"Step": ["Start", "Sales", "Costs", "Tax"], "Change": [100, 40, -30, -10]},
        {"data_format": "differences"},
    ),
    "dot_plot": ChartSample(
        {
            "Country": ["Norway", "Sweden", "Denmark"],
            "2015": [30, 45, 50],
            "2020": [36, 41, 58],
            "2025": [42, 38, 65],
        }
    ),
    "range_plot": ChartSample(
        {
            "Degree": ["Bachelor's", "Master's", "Doctorate"],
            "Women": [60, 70, 80],
            "Men": [80, 90, 95],
        },
        {"start_column": "Women", "end_column": "Men"},
    ),
    "table": ChartSample(
        {
            "Museum": ["Louvre", "Prado"],
            "City": ["Paris", "Madrid"],
            "Rooms": [403, 120],
        }
    ),
    "choropleth_map": ChartSample(
        {"State": ["Ohio", "Texas", "Iowa"], "Rate": [4.1, 3.9, 2.8]},
        {
            "basemap": "us-states",
            "basemap_key": "NAME",
            "key_column": "State",
            "value_column": "Rate",
        },
    ),
    "symbol_map": ChartSample(
        {
            "City": ["Des Moines", "Cedar Rapids"],
            "Population": [213096, 137904],
            "lat": [41.573, 41.964],
            "lon": [-93.610, -91.679],
        },
        {
            "basemap": "iowa-counties",
            "latitude_column": "lat",
            "longitude_column": "lon",
            "size_column": "Population",
        },
    ),
    "locator_map": ChartSample(
        {
            "title": ["Oslo", "Bergen"],
            "longitude": [10.75, 5.32],
            "latitude": [59.91, 60.39],
        }
    ),
}
