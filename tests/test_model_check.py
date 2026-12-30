"""Tests for how the model check scores a chart. No model is asked."""

import json
import shutil
import subprocess
import sys

import pytest

from tests.model.cases import CASES
from tests.model.run import PREFIX, ROOT, NotRunError, read_attempt

CASE = {case.chart_type: case for case in CASES}
AGES = ["0-19", "20-64", "65+"]
DEGREES = ["Bachelor's", "Master's", "Doctorate"]
PLACES = ["Norway", "Sweden", "Denmark"]
STEPS = ["Last year", "Sales", "Costs", "Tax"]
PAY = {"Degree": DEGREES, "Women": [61, 72, 88], "Men": [79, 93, 105]}
ENDS = {"start_column": "Women", "end_column": "Men"}
SHARES = {"2015": [30, 45, 50], "2020": [36, 41, 58], "2025": [42, 38, 65]}
PARTIES = ["Red", "Blue", "Green"]

RIGHT = [
    ("waterfall", {"Step": STEPS, "Change": [100, 40, -30, -20]}, {}),
    (
        "waterfall",
        {"Step": STEPS, "Total": [100, 140, 110, 90]},
        {"data_format": "runningTotals"},
    ),
    ("dot_plot", {"Country": PLACES} | SHARES, {}),
    ("range_plot", PAY, ENDS),
    ("range_plot", PAY, {"start_column": "Men", "end_column": "Women"}),
    ("election_donut", {"Party": PARTIES, "Seats": [62, 51, 17]}, {}),
    ("split_bar", {"Age": AGES, "Men": [24, 59, 17], "Women": [22, 57, 21]}, {}),
    # The order of the rows and panels is the model's to choose.
    (
        "split_bar",
        {"Age": AGES[::-1], "Women": [21, 57, 22], "Men": [17, 59, 24]},
        {},
    ),
]
WRONG = [
    # Datawrapper adds the total, so this one counts it twice.
    (
        "waterfall",
        {"Step": [*STEPS, "This year"], "Change": [100, 40, -30, -20, 90]},
        {},
    ),
    ("waterfall", {"Step": STEPS, "Total": [100, 140, 110, 90]}, {}),
    ("dot_plot", {"Year": ["2015"], "Norway": [30], "Sweden": [45]}, {}),
    ("range_plot", PAY, {}),
    ("range_plot", PAY, {"start_column": "women", "end_column": "men"}),
    ("election_donut", {"Party": PARTIES, "Votes": [46, 41, 13]}, {}),
    ("split_bar", {"Sex": ["Men", "Men"], "Age": ["0-19", "65+"], "N": [24, 17]}, {}),
    ("split_bar", {"Age": AGES, "Men": [24, 59, 17], "Women": [21, 57, 22]}, {}),
]


def events(tool_input, error=False, names=("create_chart",)):
    """Make what Claude prints for a run that calls some tools."""
    calls = [
        {"type": "tool_use", "id": name, "name": PREFIX + name, "input": tool_input}
        for name in names
    ]
    answers = [
        {"type": "tool_result", "tool_use_id": n, "is_error": error, "content": "Oops"}
        for n in names
    ]
    return [
        {"type": "system", "mcp_servers": [{"name": "x", "status": "connected"}]},
        {"type": "assistant", "message": {"content": calls}},
        {"type": "user", "message": {"content": answers}},
        {"type": "result", "is_error": False, "total_cost_usd": 0.5},
    ]


def score(name, data, config, **options):
    sent = {"chart_type": name, "data": data, "chart_config": config}
    return read_attempt(CASE[name], events(sent, **options))


@pytest.mark.parametrize(("name", "data", "config"), RIGHT)
def test_a_right_chart_passes(name, data, config):
    assert score(name, data, config).problem is None
    # Claude may send both as JSON text.
    assert score(name, json.dumps(data), json.dumps(config)).problem is None


@pytest.mark.parametrize(("name", "data", "config"), WRONG)
def test_a_wrong_chart_fails(name, data, config):
    assert score(name, data, config).problem


def test_the_wrong_type_or_an_error_fails():
    wrong = {"chart_type": "bar", "data": PAY, "chart_config": {}}
    assert read_attempt(CASE["range_plot"], events(wrong)).problem == "picked bar"
    assert score("range_plot", PAY, ENDS, error=True).problem == "error: Oops"


def test_only_the_first_chart_counts():
    """A chart fixed on the second try was not right the first time."""
    printed = events({"chart_type": "range_plot", "data": PAY, "chart_config": {}})
    fixed = events({"chart_type": "range_plot", "data": PAY, "chart_config": ENDS})
    assert read_attempt(CASE["range_plot"], printed[:3] + fixed[1:]).problem


def test_notes_whether_the_type_was_looked_up_first():
    names = ("get_chart_schema", "create_chart")
    assert score("range_plot", PAY, ENDS, names=names).looked_up
    assert not score("range_plot", PAY, ENDS, names=names[::-1]).looked_up


def test_a_run_that_never_reached_the_model_is_not_a_failure():
    """Being signed out says nothing about how good the guidance is."""
    signed_out = [{"type": "result", "is_error": True, "result": "Not logged in"}]
    with pytest.raises(NotRunError, match="Not logged in"):
        read_attempt(CASE["waterfall"], signed_out)
    down = [{"type": "system", "mcp_servers": [{"name": "x", "status": "failed"}]}]
    with pytest.raises(NotRunError, match="did not start"):
        read_attempt(CASE["waterfall"], down)


def start_server(checkout):
    """Start the server the model gets, and say hello as an MCP client would."""
    hello = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    }
    return subprocess.run(
        [sys.executable, str(ROOT / "tests/model/fake_server.py"), str(checkout)],
        input=json.dumps(hello) + "\n",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_the_fake_server_starts():
    done = start_server(ROOT)
    assert '"serverInfo"' in done.stdout, done.stderr


def test_the_fake_server_refuses_to_serve_another_copy(tmp_path):
    """Comparing two versions means nothing if both load the same code."""
    done = start_server(tmp_path)
    assert done.returncode != 0
    assert "not " + str(tmp_path.resolve()) in done.stderr


def test_checking_another_copy_loads_that_copy(tmp_path):
    copy = tmp_path / "copy"
    shutil.copytree(ROOT / "datawrapper_mcp", copy / "datawrapper_mcp")
    done = start_server(copy)
    assert '"serverInfo"' in done.stdout, done.stderr
