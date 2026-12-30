"""Try every example config in the tool instructions on the real chart classes.

Agents copy these examples, so one the library rejects or ignores causes
failed or wrong charts. Each example names the chart types it is for, and
has to work on all of them.
"""

import json
import re
import warnings

import pandas as pd
import pytest

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.config import CHART_TYPES
from datawrapper_mcp.server import create_chart, update_chart

DATA = pd.DataFrame({"year": [2020, 2021], "sales": [100, 150], "profit": [10, 20]})
ALL_TYPES = [chart_type.name for chart_type in CHART_TYPES]

# These place a note by its row. The library accepts "y" too, but Datawrapper
# doesn't place the note by it.
PLACES_NOTES_BY_ROW = {
    "bar",
    "stacked_bar",
    "grouped_bar",
    "bullet_bar",
    "split_bar",
    "dot_plot",
    "range_plot",
    "arrow",
}


def find_examples(docstring: str) -> list[tuple[str, str]]:
    """Split each "- chart types: {...}" line into its two parts.

    Only looks before "Args:". The examples after it are data, not chart_config.
    """
    examples = []
    for line in docstring.split("Args:")[0].splitlines():
        if "{" in line:
            match = re.fullmatch(r"\s*- ([^{]+): (\{.*\})", line)
            assert match, f"Example doesn't name its chart types: {line}"
            examples.append((match[1], match[2]))
    return examples


def named_types(label: str) -> list[str]:
    """Turn "bar, line" or "every type except bar" into chart type names."""
    if label == "every type":
        return ALL_TYPES
    names = label.removeprefix("every type except ").split(", ")
    assert set(names) <= set(ALL_TYPES), f"Not all chart types: {names}"
    if label.startswith("every type except "):
        return [name for name in ALL_TYPES if name not in names]
    return names


CASES = [
    (name, config)
    for tool in (create_chart, update_chart)
    for label, config in find_examples(tool.__doc__)
    for name in named_types(label)
]


def test_examples_are_found():
    """Guard against the search quietly finding nothing."""
    assert len({config for _, config in CASES}) >= 8
    assert any("interpolation" in config for _, config in CASES)


@pytest.mark.parametrize(("chart_type", "config"), CASES)
def test_example_works(chart_type, config):
    """The library accepts the example on each chart type it is labelled for."""
    chart_class = CHART_TYPES.get(chart_type).chart_class
    settings = json.loads(config)
    unknown = set(settings) - set(chart_class.model_fields)
    assert not unknown, f"{chart_type} has no setting {unknown}"

    for note in settings.get("text_annotations", []):
        place = "row_index" if chart_type in PLACES_NOTES_BY_ROW else "y"
        assert set(note) == {"x", place, "text", "align"}

    with warnings.catch_warnings():
        warnings.simplefilter("error", UserWarning)
        chart = chart_class.model_validate(settings)
        ChartData(
            DATA.assign(longitude=10.0, latitude=60.0).to_dict("records")
        ).apply_to(chart)
        # Some values are only checked when the chart is prepared for sending.
        chart.serialize_model()


def test_every_chart_type_is_named():
    """Models often pick from this list without looking further."""
    listed = create_chart.__doc__.split("chart_type: ")[1].split("chart_config: ")[0]
    assert set(ALL_TYPES) <= set(re.findall(r"\w+", listed))
