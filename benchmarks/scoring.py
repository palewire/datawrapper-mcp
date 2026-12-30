"""Say what is wrong with a model's first chart.

Ported from the scoring of the 30-task pilot. It checks the first
``create_chart`` call:

``error``
    The server rejected it.
``type``
    The chart type does not suit the question (several are allowed).
``data``
    The figures the answer rests on are missing or have the wrong labels.
``zeros``
    Missing figures that the source wrongly records as 0 are plotted, with no
    warning on the chart.
``labels``
    The first column holds numbers where labels belong.
``answer``
    Neither the chart's words nor the reply gives the right answer.
"""

import itertools
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any

import pandas as pd

from datawrapper_mcp.chart_data import ChartData

from .tasks import Task

Fact = tuple[set[str], float]
"""Words a label must have, and the number that goes with them."""

MONTHS = {
    name: number
    for number, name in enumerate(
        [
            "jan",
            "feb",
            "mar",
            "apr",
            "may",
            "jun",
            "jul",
            "aug",
            "sep",
            "oct",
            "nov",
            "dec",
        ],
        start=1,
    )
}
STOP_WORDS = {
    "the",
    "of",
    "in",
    "a",
    "and",
    "or",
    "to",
    "but",
    "not",
    "this",
    "on",
    "i",
    "have",
    "at",
}

PROBLEMS = {
    "no chart": "Made no chart",
    "error": "The server rejected its first chart",
    "type": "Chart type does not suit the question",
    "data": "Key figures are missing or mislabeled",
    "zeros": "Plots missing figures as zero",
    "labels": "Numbers where the labels belong",
    "answer": "Does not give the right answer",
}


def words(text: object) -> set[str]:
    """Break a label into words that can be compared.

    Args:
        text: A label, column name or other text.

    Returns:
        The words, with months and plurals made alike.

    Examples:
        >>> sorted(words("The sales of May 2008"))
        ['2008', 'm5', 'sale']
        >>> sorted(words("2016-03-01"))
        ['2016', 'm3']
    """
    lowered = str(text).lower().replace("\u2019", "'")
    lowered = re.sub(r"\b(\d{4})\.0\b", r"\1", lowered)
    lowered = re.sub(
        r"\b(\d{4})-(\d{2})(-\d{2})?\b", lambda m: f"{m[1]} m{int(m[2])}", lowered
    )
    lowered = re.sub(
        r"\b([a-z]{3})[a-z]*\W+(\d{2})\b(?!\d)",
        lambda m: f"{m[1]} 20{m[2]}" if m[1] in MONTHS else m[0],
        lowered,
    )
    # "2007\u201308" and "\u201907\u2013\u201908" name two years.
    lowered = re.sub(
        r"(?<!\d)20(\d\d)\s*[\u2013\u2014/]\s*(\d\d)(?!\d)", r"20\1 20\2", lowered
    )
    lowered = re.sub(
        r"'(\d\d)\s*[\u2013\u2014-]\s*'(\d\d)(?!\d)", r"20\1 20\2", lowered
    )
    lowered = lowered.replace("'", "")
    found: set[str] = set()
    for word in re.findall(r"[a-z0-9]+", lowered):
        if word[:3] in MONTHS and len(word) <= 9 and word.isalpha():
            found.add(f"m{MONTHS[word[:3]]}")
        elif len(word) > 3 and word.endswith("s"):
            found.add(word[:-1])
        else:
            found.add(word)
    return found - STOP_WORDS


def number(value: object) -> float | None:
    """Read a cell as a number.

    Args:
        value: A cell from a table.

    Returns:
        The number, or None if the cell is not one.

    Examples:
        >>> number("1,234.5%"), number("n/a"), number(True)
        (1234.5, None, None)
    """
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return None if pd.isna(value) else float(value)
    match = re.fullmatch(r"\s*([-\u2212]?[\d,]*\.?\d+)\s*%?\s*", str(value))
    return float(match[1].replace(",", "").replace("\u2212", "-")) if match else None


def near(found: float, expected: float) -> bool:
    """Say whether two numbers are close enough to be the same figure.

    Args:
        found: The number the model sent.
        expected: The number it should be.

    Returns:
        True when they differ by no more than rounding would explain.

    Examples:
        >>> near(24.4, 24.41), near(25, 24.41)
        (True, False)
    """
    allowed = max(0.006 * abs(expected), 0.051 if abs(expected) >= 1 else 0.0006)
    return abs(found - expected) <= allowed


def fact(labels: str, value: float) -> Fact:
    """Write down one figure that must be in the chart.

    Args:
        labels: Words its label must have, separated by spaces.
        value: The figure.

    Returns:
        The fact.

    Examples:
        >>> fact("leave 2013", 46) == ({"leave", "2013"}, 46)
        True
    """
    return set(labels.split()), value


@dataclass(frozen=True)
class SourceTable:
    """A task's table, read the way the pilot read it.

    Attributes:
        task: The task the table belongs to.
    """

    task: Task

    @cached_property
    def cells(self) -> tuple[list[str], list[list[str]]]:
        r"""Split the table into its header and rows.

        Labels that hold commas, such as "Portland, Oregon", are put back
        together.

        Returns:
            The column names and the rows.

        Examples:
            >>> task = Task(id="1", title="t", question="q", table="a, b\nx, y, 1")
            >>> SourceTable(task).cells
            (['a', 'b'], [['x, y', '1']])
        """
        lines = [
            [cell.strip() for cell in line.split(",")]
            for line in self.task.table.strip().split("\n")
        ]
        width = len(lines[0])
        if self.task.id in ("59", "208"):
            lines[0], width = ["Label", "Value"], 2
        body = [
            [", ".join(line[: len(line) - width + 1])] + line[len(line) - width + 1 :]
            for line in lines[1:]
        ]
        return lines[0], body

    def facts(
        self, rows: str | None = None, cols: str | None = None, name: bool = False
    ) -> list[Fact]:
        r"""List the figures in part of the table.

        Args:
            rows: A pattern the row label must match, or None for every row.
            cols: A pattern the column name must match, or None for every one.
            name: Whether the column name is part of each figure's label.

        Returns:
            One fact for each number.

        Examples:
            >>> task = Task(id="1", title="t", question="q", table="a, b\nx, 1")
            >>> SourceTable(task).facts(name=True) == [({"x", "b"}, 1.0)]
            True
        """
        header, body = self.cells
        found = []
        for row in body:
            if rows and not re.search(rows, row[0]):
                continue
            for column, cell in zip(header[1:], row[1:], strict=False):
                if cols and not re.search(cols, column):
                    continue
                value = number(cell)
                if value is not None:
                    label = words(row[0]) | words(column if name else "")
                    found.append((label, value))
        return found

    def change(self, how: str, order: int = 1) -> list[Fact]:
        r"""Work out the change from each row to the next.

        Args:
            how: "pct" for a percentage, or "diff" for a difference.
            order: -1 to read the rows from the bottom up.

        Returns:
            One fact for each pair of rows.

        Examples:
            >>> task = Task(id="1", title="t", question="q", table="a, b\nx, 2\ny, 3")
            >>> SourceTable(task).change("diff")
            [({'y'}, 1.0)]
        """
        found = self.facts()[::order]
        results = []
        for (_, before), (label, after) in itertools.pairwise(found):
            value = (after / before - 1) * 100 if how == "pct" else after - before
            results.append((label, value))
        return results

    def running(self) -> list[Fact]:
        r"""Add the figures up from the bottom row.

        Returns:
            The total so far at each row.

        Examples:
            >>> task = Task(id="1", title="t", question="q", table="a, b\nx, 2\ny, 3")
            >>> SourceTable(task).running()
            [({'y'}, 3.0), ({'x'}, 5.0)]
        """
        total = 0.0
        results = []
        for label, value in self.facts()[::-1]:
            total += value
            results.append((label, total))
        return results


TIME = {"line", "area", "column"}
MANY = {"line", "multiple_line", "multiple_column", "grouped_column"}
GAP = {
    "arrow",
    "range_plot",
    "dot_plot",
    "bar",
    "grouped_bar",
    "split_bar",
    "column",
    "grouped_column",
}
RANK = {"bar", "column"}
PART = {"bar", "column", "pie", "donut", "stacked_bar"}


@dataclass(frozen=True)
class Rule:
    """What a right chart for one task looks like.

    Attributes:
        types: The chart types that suit the question.
        wanted: Sets of figures. Having all of any one set is enough.
        answer: A pattern found in text that gives the right answer.
        zeros: Whether the source records missing figures as 0.
    """

    types: set[str]
    wanted: list[list[Fact]] = field(default_factory=list)
    answer: str = ""
    zeros: bool = False


def _r1300() -> Rule:
    pairs = [
        [fact("democratic m5 2008", 55), fact("democratic m3 2012", 49)],
        [fact("democratic 2008", 55), fact("democratic 2012", 49)],
        [fact("m5 2008", 55), fact("m3 2012", 49)],
    ]
    return Rule(
        MANY | {"column"},
        pairs,
        r"fell|declin|drop|decreas|down|slip|lost|eased",
        True,
    )


Builder = Callable[[SourceTable], Rule]

RULES: dict[str, Builder] = {
    "1408": lambda s: Rule(
        MANY | {"column"},
        [
            [
                fact(f"cable {year}", value)
                for year, value in (
                    ("2004", 40),
                    ("2005", 43),
                    ("2008", 40),
                    ("2009", 39),
                    ("2010", 36),
                )
            ]
        ],
        r"2005|43",
        True,
    ),
    "1259": lambda s: Rule(
        MANY | GAP,
        [s.facts(r"^Total Market Work \(Men\)", "1965|1985", True)],
        r"18\.[56]|19%|\b19 percent|nearly a fifth|almost a fifth",
    ),
    "1222": lambda s: Rule(
        MANY | {"column", "area"},
        [
            s.facts("^24", None, True),
            [(label - {"24", "hour"}, v) for label, v in s.facts("^24", None, True)],
        ],
        r"fell|declin|drop|decreas|third|improv|shrunk|shrank|cut|down|smaller|accura",
    ),
    "1602": lambda s: Rule(
        MANY | GAP,
        [s.facts(None, "2006|2015", True)],
        r"fell|declin|drop|decreas|down",
    ),
    "1212": lambda s: Rule(
        MANY | GAP,
        [
            [
                fact("leave 2013", 46),
                fact("remain 2014", 50),
                fact("leave 2015", 36),
                fact("remain 2015", 55),
            ]
        ],
        r"2014",
        True,
    ),
    "1300": lambda s: _r1300(),
    "1712": lambda s: Rule(TIME, [s.facts()], r"1[.,]?7\d*|1[.,]8|January|Jan"),
    "1706": lambda s: Rule(TIME, [s.change("pct"), s.facts()], r"2\.2|2016"),
    "1773": lambda s: Rule(TIME | {"bar"}, [s.facts()], r"2015"),
    "1756": lambda s: Rule(
        RANK,
        [s.facts("Indonesia|Philippines|Thailand|China|India|Bangla|Nepal")],
        r"Indonesia",
    ),
    "1594": lambda s: Rule(GAP, [s.facts(None, None, True)], r"American|hoppy|32"),
    "961": lambda s: Rule(RANK | {"stacked_bar", "pie", "donut"}, [s.facts()], r"94"),
    "1240": lambda s: Rule(
        MANY | GAP,
        [
            [
                fact("tanzania 1970", 0.5777),
                fact("tanzania 1981", 0.6598),
                fact("divoire 1970", 0.0365),
                fact("divoire 1981", 0.0846),
            ],
            [fact("tanzania", 14.2), fact("angola", -7.7), fact("divoire", 131.8)],
        ],
        r"Ivoire|Ivory",
    ),
    "59": lambda s: Rule(RANK, [s.facts(), [fact("qatar", 77.19)]], r"24(\.4)?"),
    "1586": lambda s: Rule(
        RANK,
        [[(words(row[0].split(",")[0]), float(row[1])) for row in s.cells[1]]],
        r"Seattle|Miami|Rochester|Buffalo",
    ),
    "208": lambda s: Rule(
        TIME,
        [
            s.facts(),
            s.change("pct", -1),
            [(a, -b) for a, b in s.change("pct", -1)],
        ],
        r"5\.2|2004",
    ),
    "287": lambda s: Rule(TIME, [s.running(), s.facts(), s.running()[:9]], r"2013"),
    "635": lambda s: Rule(
        TIME | {"bar", "waterfall"},
        [
            s.facts(),
            s.change("diff", -1),
            [(a, abs(b)) for a, b in s.change("diff", -1)],
        ],
        r"2[.,]?92",
    ),
    "475": lambda s: Rule(
        TIME | {"waterfall"}, [s.change("diff", -1), s.facts()], r"7[.,]?74|7\.7"
    ),
    "382": lambda s: Rule(
        TIME | {"waterfall"},
        [s.change("pct", -1), s.change("diff", -1), s.facts()],
        r"2016",
    ),
    "666": lambda s: Rule(
        TIME | {"bar"}, [s.facts(), s.change("pct", -1)], r"53\.8|54"
    ),
    "1751": lambda s: Rule(
        PART,
        [
            s.facts(),
            [
                fact("search", 52.8),
                fact("commerce", 20.5),
                fact("fintech", 12.8),
                fact("contents", 8.7),
                fact("cloud", 5.2),
            ],
        ],
        r"Search|half",
    ),
    "457": lambda s: Rule(
        PART, [s.facts(), [fact("never", 76.2)], [fact("never", 48)]], r"76"
    ),
    "950": lambda s: Rule(
        PART, [s.facts(), [fact("70", 83.12)]], r"4\.9|five times|5 times"
    ),
    "804": lambda s: Rule(
        {
            "bar",
            "dot_plot",
            "column",
            "grouped_bar",
            "split_bar",
            "range_plot",
            "stacked_bar",
            "arrow",
        },
        [
            [fact("black", 43), fact("hispanic", 43)],
            [fact("black", 11), fact("hispanic", 11)],
        ],
        r"11",
    ),
    "1487": lambda s: Rule(
        {"scatter"},
        [[(set(), 17), (set(), 34), (set(), 42), (set(), 54)]],
        r"yes|positive|correl|rise|higher|more",
        True,
    ),
    "1251": lambda s: Rule(
        MANY | GAP,
        [
            s.facts("India|Greece", "2003|2009", True),
            [fact("india", 414.1), fact("greece", 215.6)],
        ],
        r"India",
    ),
}


class Scorer:
    """Check one model's first chart against a task."""

    def __init__(self, task: Task) -> None:
        """Get ready to score answers to one task.

        Args:
            task: The task that was asked.

        Examples:
            >>> from benchmarks.tasks import load_tasks
            >>> Scorer(load_tasks()[0]).task.id
            '1408'
        """
        self.task = task
        self.source = SourceTable(task)

    def problems(
        self, sent: dict[str, Any] | None, rejected: str | None, reply: str
    ) -> list[str]:
        """List what is wrong with a first attempt.

        Args:
            sent: What the model sent to create_chart first, or None.
            rejected: The server's error message for it, or None.
            reply: The model's final words.

        Returns:
            The names of the problems, which are keys of ``PROBLEMS``. An empty
            list means the chart is right.

        Examples:
            >>> from benchmarks.tasks import load_tasks
            >>> Scorer(load_tasks()[0]).problems(None, None, "")
            ['no chart']
        """
        if sent is None:
            return ["no chart"]
        found = ["error"] if rejected else []
        if self.task.id not in RULES:
            return found
        rule = RULES[self.task.id](self.source)
        if sent.get("chart_type") not in rule.types:
            found.append("type")
        config = sent.get("chart_config") or {}
        try:
            config = json.loads(config) if isinstance(config, str) else config
            table = self._table(sent.get("data"))
        except (ValueError, OSError):
            # A rejected call often has unreadable data. Say so only once.
            return found or ["data"]
        if not isinstance(config, dict):
            return [*found, "data"]
        have = self._cells(table)
        missing = min(
            (
                [
                    f
                    for f in wanted
                    if not any(f[0] <= c[0] and near(c[1], f[1] * scale) for c in have)
                ]
                for wanted in rule.wanted
                for scale in (1, 0.01)
            ),
            key=len,
        )
        if missing:
            found.append("data")
        if rule.zeros and any(c[1] == 0 for c in have):
            shown = " ".join(
                str(config.get(k, "")) for k in ("title", "intro", "notes")
            )
            if not self._warns(shown):
                found.append("zeros")
        if self._numbers_as_labels(table):
            found.append("labels")
        chart_words = json.dumps(
            {
                k: v
                for k, v in config.items()
                if k
                in (
                    "title",
                    "intro",
                    "notes",
                    "text_annotations",
                    "aria_description",
                    "byline",
                )
            },
            ensure_ascii=False,
        )
        if not (
            re.search(rule.answer, chart_words, re.I)
            or re.search(rule.answer, reply, re.I)
        ):
            found.append("answer")
        return found

    @staticmethod
    def _table(data: str | list[Any] | dict[str, Any] | None) -> pd.DataFrame:
        """Read the data a model sent, never opening a file it names.

        Args:
            data: The ``data`` argument of create_chart.

        Returns:
            The table.

        Raises:
            ValueError: If the data is not written out in the call.

        Examples:
            >>> Scorer._table([{"a": 1}]).shape
            (1, 1)
        """
        if isinstance(data, str) and not data.lstrip().startswith(("[", "{")):
            raise ValueError("The data is not written out in the call.")
        table = ChartData(data).table
        if table is None:
            raise ValueError("There is no table.")
        return table

    @staticmethod
    def _cells(table: pd.DataFrame) -> list[Fact]:
        """List every number in a table with the words that label it.

        Args:
            table: The table the model sent.

        Returns:
            One fact for each number.

        Examples:
            >>> Scorer._cells(pd.DataFrame({"y": ["x"], "b": [1]}))[0][1]
            1.0
        """
        found = []
        first = table.columns[0]
        for _, row in table.iterrows():
            text = [str(v) for c, v in row.items() if c == first or number(v) is None]
            for column, value in row.items():
                amount = number(value)
                if amount is not None:
                    found.append((words(" ".join(text)) | words(column), amount))
        return found

    @staticmethod
    def _warns(text: str) -> bool:
        """Say whether text warns that some zeros are missing figures.

        Args:
            text: The words shown on the chart.

        Returns:
            True when it does.

        Examples:
            >>> Scorer._warns("Zeros mark missing data"), Scorer._warns("Sales")
            (True, False)
        """
        return bool(
            re.search(r"\b(0|zeros?)\b", text, re.I)
            and re.search(
                r"missing|not (available|recorded|a true|asked|measured)|gap|no data"
                r"|placeholder|error",
                text,
                re.I,
            )
        )

    @staticmethod
    def _numbers_as_labels(table: pd.DataFrame) -> bool:
        """Spot a table whose label column ended up after a number column.

        Args:
            table: The table the model sent.

        Returns:
            True when the first column is numbers and another holds the words.

        Examples:
            >>> Scorer._numbers_as_labels(pd.DataFrame({"2020": [1], "n": ["x"]}))
            True
        """
        first = table.iloc[:, 0]
        others_text = any(
            table[c].map(number).isna().all() and table[c].notna().any()
            for c in table.columns[1:]
        )
        return bool(
            first.map(number).notna().all()
            and others_text
            and re.fullmatch(r"\d+", str(table.columns[0]))
        )
