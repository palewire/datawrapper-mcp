"""The benchmark package, with no model, network or Datawrapper calls."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from benchmarks import cli
from benchmarks.harnesses import (
    Call,
    ClaudeHarness,
    CodexHarness,
    Finished,
    NotRunError,
    Server,
    Transcript,
)
from benchmarks.models import MODELS
from benchmarks.render import Renderer, build_chart
from benchmarks.results import LIBRARY, OLD_LIBRARY, ResultStore, RunResult
from benchmarks.runner import Job, Runner, Throttle, to_result
from benchmarks.scoring import RULES, Scorer
from benchmarks.site import SiteBuilder
from benchmarks.tasks import load_tasks

TASKS = {task.id: task for task in load_tasks()}
MODEL = {model.key: model for model in MODELS}
RIGHT = {
    "chart_type": "column",
    "data": [
        {"Year": "2013", "Leave EU": 46, "Remain in EU": None},
        {"Year": "2014", "Leave EU": None, "Remain in EU": 50},
        {"Year": "2015", "Leave EU": 36, "Remain in EU": 55},
    ],
    "chart_config": {"title": "Remain passed Leave in 2014"},
}


def a_run(**changes):
    values = {
        "task_id": "1212",
        "model": "sonnet",
        "try_number": 1,
        "library": LIBRARY,
        "sent": RIGHT,
        "accepted": RIGHT,
        "seconds": 12,
    }
    return RunResult(**values | changes)


def test_tasks_and_rules_cover_each_other():
    assert len(TASKS) == 30
    unanswerable = {t.id for t in TASKS.values() if t.unanswerable}
    assert unanswerable == {"347", "367", "537"}
    assert set(RULES) == set(TASKS) - unanswerable


@pytest.mark.parametrize("task_id", sorted(RULES))
def test_every_rule_can_be_built(task_id):
    scorer = Scorer(TASKS[task_id])
    rule = RULES[task_id](scorer.source)
    assert rule.types
    assert all(rule.wanted)


def test_a_right_chart_has_no_problems():
    assert Scorer(TASKS["1212"]).problems(RIGHT, None, "") == []


@pytest.mark.parametrize(
    "sent,rejected,expected",
    [
        (None, None, ["no chart"]),
        (RIGHT, "bad setting", ["error"]),
        (RIGHT | {"chart_type": "pie"}, None, ["type"]),
        (RIGHT | {"data": "/etc/passwd"}, None, ["data"]),
        (RIGHT | {"chart_config": {"title": "Views"}}, None, ["answer"]),
    ],
)
def test_problems(sent, rejected, expected):
    assert Scorer(TASKS["1212"]).problems(sent, rejected, "") == expected


def test_to_result_keeps_the_first_call_and_the_first_accepted():
    transcript = Transcript(
        calls=[
            Call("get_chart_schema", {}),
            Call("create_chart", {"a": 1, "access_token": "x"}, "bad"),
            Call("create_chart", {"a": 2}),
        ],
        finished=True,
    )
    result = to_result(Job(MODEL["haiku"], TASKS["59"], 1), "1", transcript)
    assert result.sent == {"a": 1}
    assert result.rejected == "bad"
    assert result.accepted == {"a": 2}
    assert result.looked_up


class FakeHarness:
    def __init__(self, log):
        self.log = log

    def ask(self, request, model, server):
        self.log.append(model)
        if model == "opus":
            raise NotRunError("429 too many requests")
        return Transcript(finished=True)


def test_runner_retries_and_never_saves_a_run_that_did_not_happen(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(Server, "library_version", lambda self: LIBRARY)
    log = []
    fake = FakeHarness(log)
    now = [0.0]
    throttle = Throttle(
        sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0]
    )
    runner = Runner(
        Server(tmp_path, tmp_path / "python"),
        ResultStore(tmp_path),
        jobs=1,
        attempts=3,
        report=lambda _: None,
        throttle=throttle,
        harnesses={"claude": fake, "codex": fake},
    )
    models = [MODEL["sonnet"], MODEL["opus"]]
    tasks = [TASKS["59"], TASKS["208"]]

    assert runner.run(models, tasks, 1) == 2
    assert log.count("opus") == 6
    assert throttle.length == 300 or throttle.length > throttle.first
    assert len(list(tmp_path.rglob("*.json"))) == 2
    log.clear()
    assert runner.run(models, tasks, 1) == 2
    assert set(log) == {"opus"}


def test_running_out_of_time_is_not_a_result(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "benchmarks.harnesses.run_program",
        lambda *_, **__: Finished("", "", 0, timed_out=True),
    )
    with pytest.raises(NotRunError, match="ran out of time"):
        ClaudeHarness(tmp_path / "none").ask(
            "hi", "m", Server(tmp_path, tmp_path / "python")
        )


def test_claude_gets_only_the_sign_in_from_your_settings(tmp_path, monkeypatch):
    settings = tmp_path / "settings.json"
    env = {"ANTHROPIC_AUTH_TOKEN": "secret", "OTHER": "no"}
    settings.write_text(json.dumps({"env": env, "hooks": {}}))
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("SOMETHING_GATEWAY_TOKEN", "secret")

    server = Server(tmp_path, tmp_path / "python")
    command, environment = ClaudeHarness(settings).command("m", server, tmp_path)

    assert environment["ANTHROPIC_AUTH_TOKEN"] == "secret"
    assert not {"OTHER", "CLAUDECODE", "SOMETHING_GATEWAY_TOKEN"} & set(environment)
    assert "--setting-sources=" in command
    assert "--tools=" in command
    assert not any("secret" in part for part in command)


def test_codex_settings_hold_only_the_provider_and_the_server(tmp_path, monkeypatch):
    config = tmp_path / "config.toml"
    config.write_text(
        'model_provider = "p"\nnotify = ["x"]\n'
        '[model_providers.p]\nname = "p"\nbase_url = "https://host.invalid/v1"\n'
        '[model_providers.p.auth]\ncommand = "/bin/token"\n'
    )
    harness = CodexHarness(config)
    monkeypatch.setattr(
        CodexHarness, "catalog", lambda self, model: {"models": [{"slug": model}]}
    )
    home = tmp_path / "home"
    home.mkdir()

    harness.command("m", Server(tmp_path, tmp_path / "python"), home)

    written = (home / "config.toml").read_text()
    assert "[model_providers.p.auth]" in written
    assert "[mcp_servers.datawrapper]" in written
    assert "notify" not in written
    assert (
        harness._hide("https://host.invalid/v1 and host.invalid failed")
        == "(provider) and (provider) failed"
    )


def test_codex_events_are_read():
    events = [
        {
            "type": "item.completed",
            "item": {
                "type": "mcp_tool_call",
                "tool": "create_chart",
                "arguments": {"chart_type": "bar"},
                "status": "failed",
                "error": {"message": "bad"},
            },
        },
        {"type": "item.completed", "item": {"type": "agent_message", "text": "Done"}},
        {"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 2}},
    ]

    transcript = CodexHarness().read(events)

    assert transcript.finished
    assert transcript.reply == "Done"
    assert transcript.calls[0].error
    assert transcript.input_tokens == 5


class FakeChart:
    made = 0

    def __init__(self, log, fails=None):
        self.log, self.fails, self.chart_id = log, fails, None

    def create(self):
        if self.fails == "create":
            raise RuntimeError("no")
        FakeChart.made += 1
        self.chart_id = f"mine{FakeChart.made}"
        self.log.append(("create", self.chart_id))

    def export_png(self, **_):
        if self.fails == "export":
            raise RuntimeError("no")
        return b"png"

    def delete(self):
        self.log.append(("delete", self.chart_id))


@pytest.mark.parametrize("fails", [None, "export", "create"])
def test_render_deletes_exactly_the_chart_it_made(tmp_path, fails):
    store = ResultStore(tmp_path / "results")
    store.save(a_run())
    store.save(a_run(try_number=2, task_id="59"))
    log = []
    renderer = Renderer(
        store,
        tmp_path / "images",
        lambda _: FakeChart(log, fails),
        lambda _: None,
    )

    failed = renderer.render(LIBRARY)

    assert failed == bool(fails)
    assert [kind for kind, _ in log] == (
        [] if fails == "create" else ["create", "delete"]
    )
    assert len({chart_id for _, chart_id in log}) <= 1
    assert (tmp_path / "images/sonnet/1212.png").is_file() is (fails is None)


def test_build_chart_ignores_folders_and_never_reads_files(tmp_path):
    chart = build_chart(RIGHT | {"folder": "x", "access_token": "y"})
    assert chart.chart_id is None
    path = tmp_path / "secret.csv"
    path.write_text("a,b\n1,2\n")
    with pytest.raises(ValueError, match="not written out"):
        build_chart(RIGHT | {"data": str(path)})


def test_site_shows_scores_pictures_and_missing_ones(tmp_path):
    store = ResultStore(tmp_path / "results")
    store.save(a_run())
    store.save(a_run(try_number=2, sent=None, accepted=None, seconds=30))
    store.save(a_run(library=OLD_LIBRARY, sent=None, accepted=None))
    docs = tmp_path / "docs"
    image = docs / "_static/benchmarks/sonnet/1212.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"png")

    SiteBuilder(store, docs).build()

    landing = (docs / "benchmarks/index.md").read_text()
    assert "text2vis" in landing.lower()
    assert '<img src="../_static/benchmarks/sonnet/1212.png"' in landing
    assert "No image yet" in landing
    assert "| Claude Sonnet 5.6 | 1 of 2 |" in landing
    assert "| Claude Sonnet 5.6 | 0 of 1 | 1 of 1 |" in landing
    page = (docs / "benchmarks/task-1212.md").read_text()
    assert "1 of 2 right" in page
    assert "Made no chart" in page
    assert "Not run yet" in page
    assert len(list((docs / "benchmarks").glob("task-*.md"))) == 30


def test_the_run_command_rejects_an_unknown_task():
    result = CliRunner().invoke(cli.cli, ["run", "--task", "nope"])
    assert result.exit_code == 1
    assert "No such task" in result.output


def test_saved_results_name_no_provider():
    root = Path(__file__).parents[1] / "benchmarks"
    for path in root.rglob("*.json"):
        if not any(part.startswith(".venv") for part in path.parts):
            assert "thomson" not in path.read_text("utf-8").lower(), path
