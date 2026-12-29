"""Try every example config in the tool instructions on the real chart classes.

Agents copy these examples, so one the library rejects or ignores causes
failed or wrong charts.
"""

import ast
import warnings

import pandas as pd
import pytest

from datawrapper_mcp.config import CHART_CLASSES
from datawrapper_mcp.server import create_chart, update_chart
from datawrapper_mcp.utils import set_chart_data

DATA = pd.DataFrame({"year": [2020, 2021], "sales": [100, 150], "profit": [10, 20]})


def find_examples(docstring: str) -> list[str]:
    """Find each outermost {...} in the text before the "Args:" section.

    What follows "Args:" are examples of data, not of chart_config.
    """
    examples = []
    depth = start = 0
    text = docstring.split("Args:")[0]
    for position, character in enumerate(text):
        if character == "{":
            if depth == 0:
                start = position
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                examples.append(text[start : position + 1])
    assert depth == 0, "Unmatched { in the docstring"
    return examples


# Settings that share a name with the examples' but take a different shape on
# these chart types (a dict of lines instead of a list, other grid values).
DIFFERENT_SHAPE = {
    "dual_axis": {"lines"},
    "multiple_line": {"lines"},
    "grouped_column": {"x_grid", "y_grid"},
}

EXAMPLES = [
    example
    for tool in (create_chart, update_chart)
    for example in find_examples(tool.__doc__)
]


def test_examples_are_found():
    """Guard against the search quietly finding nothing."""
    assert len(EXAMPLES) >= 8
    assert any("interpolation" in example for example in EXAMPLES)


@pytest.mark.parametrize("example", EXAMPLES)
def test_example_works(example):
    """The library accepts the example on every chart type with its settings."""
    config = ast.literal_eval(example)
    matching = [
        chart_class
        for chart_type, chart_class in CHART_CLASSES.items()
        if set(config) <= set(chart_class.model_fields)
        and not set(config) & DIFFERENT_SHAPE.get(chart_type, set())
    ]
    assert matching, f"No chart type has all of these settings: {list(config)}"

    for chart_class in matching:
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            chart = chart_class.model_validate(config)
            set_chart_data(chart, DATA.assign(longitude=10.0, latitude=60.0))
            # Some values are only checked when the chart is prepared for sending.
            chart.serialize_model()
