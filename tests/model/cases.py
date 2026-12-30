"""The requests the model check makes, and what a right answer looks like.

Each request names the kind of chart in plain words, so what is checked is how the
model lays out the data. The data comes in a shape that has to be rearranged.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pandas as pd

from datawrapper_mcp.chart_data import ChartData

Check = Callable[[pd.DataFrame, dict[str, Any]], str | None]


@dataclass(frozen=True)
class Case:
    """One request, and how to tell whether the chart is right.

    Attributes:
        chart_type: The chart type the model should pick.
        request: What a person would ask for.
        check: Looks at the table and the settings the model sent, and returns
            what is wrong with them, or None.
    """

    chart_type: str
    request: str
    check: Check

    def problem(self, arguments: dict[str, Any]) -> str | None:
        """Say what is wrong with a create_chart call.

        Args:
            arguments: What the model sent to create_chart, with chart_config
                already read as a dict.

        Returns:
            The first problem found, or None when the chart is right.
        """
        chosen = arguments.get("chart_type")
        if chosen != self.chart_type:
            return f"picked {chosen}"
        try:
            table = ChartData(arguments.get("data")).table
        except ValueError as error:
            return f"unreadable data: {str(error).splitlines()[0]}"
        if table is None or table.shape[1] < 2:
            return "too few columns"
        return self.check(table, arguments["chart_config"])


def by_label(table: pd.DataFrame, columns: list[Any]) -> dict[str, list[Any]]:
    """Read some columns of a table as one list of values for each row label.

    Args:
        table: The table the model sent. Its first column holds the labels.
        columns: The columns to read, in order.

    Returns:
        The values of each row, by its label.

    Examples:
        >>> by_label(pd.DataFrame({"a": ["x"], "b": [1], "c": [2]}), ["c", "b"])
        {'x': [2, 1]}
    """
    labels = [str(label).strip() for label in table.iloc[:, 0]]
    return dict(zip(labels, table[columns].to_numpy().tolist(), strict=True))


def one_column_each(expected: dict[str, list[float]]) -> Check:
    """Check for one row per label and one number column per series, in any order.

    Args:
        expected: The numbers in each row, by its label.

    Returns:
        The check.
    """

    def check(table: pd.DataFrame, _: dict[str, Any]) -> str | None:
        found = by_label(table, list(table.columns[1:]))
        if len(table) != len(expected) or set(found) != set(expected):
            return f"rows are {list(table.iloc[:, 0])}, not one for each label"
        series = sorted(zip(*(found[label] for label in expected), strict=True))
        if series != sorted(zip(*expected.values(), strict=True)):
            return f"columns are {list(table.columns)}, not one for each series"
        return None

    return check


def waterfall(table: pd.DataFrame, config: dict[str, Any]) -> str | None:
    """Check that the steps add up to where the budget ended.

    Datawrapper adds a total at the end by itself, so a total sent as one more
    change is counted twice.

    Args:
        table: The table the model sent.
        config: The settings the model sent.

    Returns:
        What is wrong, or None.
    """
    numbers = table.iloc[:, 1].tolist()
    if config.get("data_format") == "runningTotals":
        # A last row that repeats the end result is a change of nothing.
        right = numbers in ([100, 140, 110, 90], [100, 140, 110, 90, 90])
    else:
        right = numbers == [100, 40, -30, -20]
    return None if right else f"steps are {numbers}"


def range_plot(table: pd.DataFrame, config: dict[str, Any]) -> str | None:
    """Check that the start and end settings name the two number columns.

    Args:
        table: The table the model sent.
        config: The settings the model sent.

    Returns:
        What is wrong, or None.
    """
    ends = [config.get("start_column"), config.get("end_column")]
    if not set(ends) <= set(table.columns):
        return f"start and end are {ends}, but the columns are {list(table.columns)}"
    expected = {"Bachelor's": [61, 79], "Master's": [72, 93], "Doctorate": [88, 105]}
    found = by_label(table, ends)
    if {label: sorted(pair) for label, pair in found.items()} != expected:
        return f"rows are {found}"
    return None


def election_donut(table: pd.DataFrame, _: dict[str, Any]) -> str | None:
    """Check that the slices are seats and not shares of the vote.

    Args:
        table: The table the model sent.

    Returns:
        What is wrong, or None.
    """
    found = by_label(table, [table.columns[1]])
    if found != {"Red": [62], "Blue": [51], "Green": [17]}:
        return f"slices are {found}"
    return None


CASES = [
    Case(
        "waterfall",
        "Make a waterfall chart of how our budget went from 100 last year to 90 this "
        "year. Sales added 40, costs took away 30 and tax took away 20. All figures "
        "are in millions of dollars; use the numbers as I gave them.",
        waterfall,
    ),
    Case(
        "dot_plot",
        "Make a dot plot comparing the share of adults who cycle to work in each "
        "country in 2015, 2020 and 2025, one line of dots for each country.\n\n"
        "year,country,share\n2015,Norway,30\n2015,Sweden,45\n2015,Denmark,50\n"
        "2020,Norway,36\n2020,Sweden,41\n2020,Denmark,58\n"
        "2025,Norway,42\n2025,Sweden,38\n2025,Denmark,65",
        one_column_each(
            {"Norway": [30, 36, 42], "Sweden": [45, 41, 38], "Denmark": [50, 58, 65]}
        ),
    ),
    Case(
        "range_plot",
        "Make a range plot of the pay gap between women and men for each degree. Pay "
        "is in thousands of dollars.\n\n"
        "sex,degree,pay\nWomen,Bachelor's,61\nMen,Bachelor's,79\nWomen,Master's,72\n"
        "Men,Master's,93\nWomen,Doctorate,88\nMen,Doctorate,105",
        range_plot,
    ),
    Case(
        "election_donut",
        "Make an election donut of the new parliament. Red won 46% of the vote and 62 "
        "seats, Blue won 41% and 51 seats, and Green won 13% and 17 seats. Name the "
        "parties just Red, Blue and Green.",
        election_donut,
    ),
    Case(
        "split_bar",
        "Make a split bar chart with men in one panel and women in the other, and the "
        "age groups lined up. The numbers are millions of people.\n\n"
        "sex,age,people\nMen,0-19,24\nMen,20-64,59\nMen,65+,17\n"
        "Women,0-19,22\nWomen,20-64,57\nWomen,65+,21",
        one_column_each({"0-19": [24, 22], "20-64": [59, 57], "65+": [17, 21]}),
    ),
]
