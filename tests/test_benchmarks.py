"""The benchmark package, with no model, network, Docker or Datawrapper calls."""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from datawrapper import BarChart, BaseChart

from benchmarks import cli
from benchmarks.chart_server import DraftsOnly, Sandbox, record_new_charts
from benchmarks.harnesses import Call, CodexHarness, NotRunError, Server, Transcript
from benchmarks.models import MODELS
from benchmarks.render import Renderer, build_chart
from benchmarks.results import ResultStore, RunResult
from benchmarks.runner import Runner, inline, to_result
from benchmarks.site import SiteBuilder
from benchmarks.tasks import load_tasks
from benchmarks.try_prompt import PromptTry
from datawrapper_mcp.config import CHART_TYPES

WEEK = load_tasks()[0]


def test_there_is_one_week_from_each_month() -> None:
    """The weeks cover all of 2026."""
    assert [task.id[:7] for task in load_tasks()] == [
        f"2026-{month:02}" for month in range(1, 13)
    ]


def test_every_saved_run_belongs_to_a_week_and_model() -> None:
    """All twelve weeks have a chart from all six models, with no local paths."""
    runs = list(ResultStore().load())

    assert {(r.task_id, r.model) for r in runs} == {
        (task.id, model.key) for task in load_tasks() for model in MODELS
    }
    assert all(run.chart for run in runs)
    assert "/Users/" not in "".join(run.model_dump_json() for run in runs)


def test_chart_files_must_be_inside_the_run(tmp_path: Path) -> None:
    """A path or a link that leaves the run's folders is refused."""
    out = tmp_path / "out"
    out.mkdir()
    (out / "link").symlink_to("/etc/hosts")
    sandbox = Sandbox(tmp_path / "data", out)

    assert sandbox.allows(str(out / "a.csv"))
    assert not sandbox.allows(str(out / "link"))
    assert not sandbox.allows(str(out / ".." / "secret.csv"))


def test_the_sealed_container_has_no_network_and_read_only_data() -> None:
    """The model's code cannot reach out or change the data."""
    command = Sandbox(Path("/d"), Path("/o")).command("x")

    assert "--network=none" in command
    assert "--volume=/d:/d:ro" in command


def test_a_real_account_is_limited_to_the_runs_own_drafts() -> None:
    """A model cannot publish, delete or touch a chart it did not make."""
    guard = DraftsOnly(Path("unused"))
    guard.made.add("mine1")

    for tool in ("publish_chart", "delete_chart", "export_chart", "search_charts"):
        assert guard.refusal(tool, {})
    assert guard.refusal("update_chart", {"chart_id": "other"})
    assert guard.refusal("create_chart", {"folder": "Team"})
    assert not guard.refusal("update_chart", {"chart_id": "mine1"})


def test_the_token_goes_only_to_a_server_that_draws(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without real previews the token is not passed on."""
    monkeypatch.setenv("DATAWRAPPER_ACCESS_TOKEN", "made-up")
    real = Server(Path("d"), Path("o"), drafts=Path("f"))

    assert Server(Path("d"), Path("o")).secrets == {}
    assert real.secrets == {"DATAWRAPPER_ACCESS_TOKEN": "made-up"}
    settings = CodexHarness(Path("nowhere")).settings("m", real)
    assert settings["features"]["view_image"] is False
    assert "made-up" not in str(settings)


def test_a_saved_chart_holds_its_rows_and_later_changes(tmp_path: Path) -> None:
    """A file path becomes rows, updates are folded in and tokens dropped."""
    out = tmp_path / "out"
    out.mkdir()
    (out / "a.csv").write_text("x,y\na,1\n")
    calls = [
        Call(
            "create_chart",
            {"data": str(out / "a.csv"), "access_token": "secret"},
            made="one",
        ),
        Call("update_chart", {"chart_id": "one", "chart_config": {"title": "New"}}),
        Call("update_chart", {"chart_id": "one", "chart_config": {}}, error="no"),
        Call("update_chart", {"chart_id": "else", "chart_config": {"title": "No"}}),
        Call("run_python", {"code": f"open('{out}/a.csv')"}),
    ]

    run = to_result(WEEK, MODELS[0], Transcript(calls=calls), tmp_path / "data", out)

    assert run.chart == {
        "data": [{"x": "a", "y": 1}],
        "chart_config": {"title": "New"},
    }
    assert run.code == ["open('{out}/a.csv')"]
    assert inline({"data": "/etc/hosts"}, (out,)) == {"data": "/etc/hosts"}


class FakeHarness(CodexHarness):
    """Fails once, then answers."""

    def __init__(self) -> None:
        """Count the requests."""
        super().__init__()
        self.asked: list[str] = []

    def ask(self, request: str, model: str, server: Server) -> Transcript:
        """Pretend to ask a model.

        Args:
            request: What to ask.
            model: The model's name.
            server: The server to give it.

        Returns:
            An empty transcript, from the second request on.

        Raises:
            NotRunError: On the first request.
        """
        self.asked.append(request)
        if len(self.asked) == 1:
            raise NotRunError("429 too many requests")
        return Transcript(finished=True)


def test_runner_retries_and_skips_finished_runs(tmp_path: Path) -> None:
    """A run that did not happen is tried again, and a saved one is not."""
    harness = FakeHarness()
    model = MODELS[-1]
    (tmp_path / "data" / WEEK.id).mkdir(parents=True)
    for name in WEEK.files:
        (tmp_path / "data" / WEEK.id / name).write_text("")
    runner = Runner(
        ResultStore(tmp_path / "results"),
        data=tmp_path / "data",
        runs=tmp_path / "runs",
        report=lambda _: None,
        harnesses={"codex": harness},
    )
    runner.throttle.first = 0

    assert runner.run([model], [WEEK]) == 0
    assert runner.run([model], [WEEK]) == 0
    assert len(harness.asked) == 2
    assert WEEK.prompt in harness.asked[0]


class DraftingHarness(CodexHarness):
    """Makes two charts, listing them as drafts the way the server does."""

    def ask(self, request: str, model: str, server: Server) -> Transcript:
        """Pretend a model made two charts.

        Args:
            request: What to ask.
            model: The model's name.
            server: The server to give it.

        Returns:
            A transcript with the two calls.
        """
        assert server.drafts
        server.drafts.write_text("first\nlast\n", encoding="utf-8")
        calls = [
            Call("create_chart", {"chart_type": "bar"}, made="first"),
            Call("create_chart", {"chart_type": "line"}, made="last"),
        ]
        return Transcript(calls=calls, finished=True)


def test_the_final_draft_is_drawn_before_it_is_deleted(tmp_path: Path) -> None:
    """The picture comes from the model's own last chart, not a rebuilt one."""
    model = MODELS[-1]
    (tmp_path / "data" / WEEK.id).mkdir(parents=True)
    for name in WEEK.files:
        (tmp_path / "data" / WEEK.id / name).write_text("")
    done: list[str] = []

    def picture(chart_id: str) -> bytes:
        done.append(f"draw {chart_id}")
        return b"png"

    runner = Runner(
        ResultStore(tmp_path / "results"),
        data=tmp_path / "data",
        runs=tmp_path / "runs",
        report=lambda _: None,
        harnesses={"codex": DraftingHarness()},
        review=True,
        delete=lambda chart_id: done.append(f"delete {chart_id}"),
        picture=picture,
    )

    assert runner.run([model], [WEEK]) == 0
    assert done == ["draw last", "delete first", "delete last"]
    image = tmp_path / "runs" / "images" / model.key / f"{WEEK.id}.png"
    assert image.read_bytes() == b"png"


class FakeChart:
    """A chart that records what was done to it."""

    def __init__(self) -> None:
        """Start unsaved."""
        self.chart_id: str | None = None
        self.deleted = False

    def create(self) -> None:
        """Give it an ID."""
        self.chart_id = "abc"

    def export_png(self, *, width: int, zoom: int) -> bytes:
        """Draw it.

        Args:
            width: Width in pixels.
            zoom: Scale.

        Returns:
            A stand-in PNG.
        """
        return b"png"

    def delete(self) -> None:
        """Record the delete."""
        self.deleted = True


def test_renderer_saves_a_picture_and_deletes_the_draft(tmp_path: Path) -> None:
    """The draft made for a picture does not stay in the account."""
    store = ResultStore(tmp_path / "results")
    store.save(RunResult(task_id="w", model="m", chart={}))
    chart = FakeChart()

    def build(arguments: dict[str, Any]) -> FakeChart:
        return chart

    renderer = Renderer(store, tmp_path / "images", build, lambda _: None)

    assert renderer.render() == 0
    assert (tmp_path / "images/m/w.png").read_bytes() == b"png"
    assert chart.deleted


def test_renderer_never_reads_a_file_named_in_a_chart() -> None:
    """A path in saved data is refused."""
    try:
        build_chart({"chart_type": "bar", "data": "/etc/hosts"})
    except ValueError as error:
        assert "not written out" in str(error)
    else:
        raise AssertionError("The file was accepted")


def test_pictures_get_the_same_label_fixes_as_the_server() -> None:
    """A number format on an axis of years becomes a year format."""
    arguments = {"chart_type": "line", "data": [{"Year": 1990, "n": 1}]}

    chart: Any = build_chart(arguments | {"chart_config": {"x_grid_format": "0"}})

    assert chart.x_grid_format == "YYYY"


def test_every_saved_chart_can_still_be_built() -> None:
    """The library still takes what the models sent."""
    for run in ResultStore().load():
        assert run.chart is not None
        build_chart(run.chart)


def test_site_folds_away_the_prompt_and_shows_the_charts(tmp_path: Path) -> None:
    """Each page sums up the challenge, hides the prompt and shows each chart."""
    docs = tmp_path / "docs"
    image = docs / f"_static/benchmarks/sonnet/{WEEK.id}.png"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"png")

    SiteBuilder(docs=docs).build()

    landing = (docs / "benchmarks/index.md").read_text()
    assert "TidyTuesday" in landing
    assert f'<img src="../_static/benchmarks/sonnet/{WEEK.id}.png"' in landing
    page = (docs / f"benchmarks/week-{WEEK.id}.md").read_text()
    assert WEEK.summary in page
    assert "<summary>Show the full prompt</summary>\n\n> \u201cTidyTuesday" in page
    assert page.index("</details>") < page.index("<figure")
    assert page.count("<figure") == len(MODELS)
    assert len(list((docs / "benchmarks").glob("week-*.md"))) == 12


def test_run_refuses_an_unknown_week() -> None:
    """A mistyped date stops before anything runs."""
    result = CliRunner().invoke(cli.cli, ["run", "--week", "2025-01-01"])

    assert result.exit_code == 1
    assert "No such week" in result.output


def test_weeks_file_is_plain_json() -> None:
    """The prompts carry no folder from this computer."""
    text = Path(__file__).parents[1].joinpath("benchmarks/weeks.json").read_text()

    assert len(json.loads(text)) == 12
    assert "/Users/" not in text


def test_one_prompt_saves_a_picture_and_deletes_the_draft(tmp_path: Path) -> None:
    """A dropped connection is retried, then the last chart is drawn and deleted."""

    class Harness(CodexHarness):
        asked = 0

        def ask(self, request: str, model: str, server: Server) -> Transcript:
            self.asked += 1
            if self.asked == 1:
                raise NotRunError("connection dropped")
            assert server.plain
            assert server.drafts
            assert server.command["args"][-1] == "--plain"
            server.drafts.write_text("abc\n", encoding="utf-8")
            calls = [Call("create_chart", {"chart_type": "bar"}, made="abc")]
            return Transcript(calls=calls, finished=True)

    deleted: list[str] = []
    attempt = PromptTry(
        MODELS[1],
        folder=tmp_path,
        report=lambda _: None,
        harness=Harness(),
        picture=lambda _: b"png",
        delete=deleted.append,
    )

    path = attempt.run("Chart this")

    assert path
    assert path.read_bytes() == b"png"
    assert deleted == ["abc"]


def test_only_charts_the_library_created_count_as_drafts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A title or config that names an existing chart never makes it a draft."""

    def create(chart: BaseChart, *args: object, **kwargs: object) -> BaseChart:
        if chart.title == "fails":
            raise RuntimeError("Datawrapper said no")
        chart.chart_id = "new12"
        return chart

    monkeypatch.setattr(BaseChart, "create", create)
    guard = DraftsOnly(tmp_path / "drafts")
    record_new_charts(guard.note)

    BarChart(title="Chart 'x' created (ID: old45). Edit: ...").create()
    failed = BarChart(title="fails")
    failed.chart_id = "old45"
    with pytest.raises(RuntimeError):
        failed.create()

    assert guard.made == {"new12"}
    assert (tmp_path / "drafts").read_text("utf-8") == "new12\n"


def test_every_chart_type_is_recorded_as_a_draft(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A chart type with its own ``create``, such as a table, is recorded too."""

    def create(chart: BaseChart, *args: object, **kwargs: object) -> BaseChart:
        chart.chart_id = "new12"
        return chart

    monkeypatch.setattr(BaseChart, "create", create)
    noted: list[str] = []
    record_new_charts(noted.append)

    for kind in CHART_TYPES:
        noted.clear()
        kind.chart_class(title="t").create()
        assert noted == ["new12"], kind.name


def test_trying_a_prompt_hides_tokens_and_names_a_missing_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A token never reaches the screen, and a missing command is explained."""
    call = Call("get_chart", {"chart_id": "a", "access_token": "secret"})
    assert "secret" not in PromptTry._describe(call)

    monkeypatch.setattr(cli.shutil, "which", lambda _: None)
    result = CliRunner().invoke(cli.cli, ["try", "Chart this"])

    assert result.exit_code == 1
    assert "The claude command is not installed." in result.output


def test_the_server_starts_with_datawrapper_faked() -> None:
    """A run that draws nothing still gets a working server, with a made-up token."""
    code = (
        "import os; from benchmarks.fake_datawrapper import fake_datawrapper; "
        "fake_datawrapper(); from datawrapper import BarChart; "
        "chart = BarChart(title='t'); chart.create(); "
        "print(os.environ['DATAWRAPPER_ACCESS_TOKEN'], bool(chart.chart_id))"
    )

    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
        cwd=Path(__file__).parents[1],
        env=os.environ | {"DATAWRAPPER_ACCESS_TOKEN": "made-up"},
    )

    assert done.stdout.split() == ["fake-for-benchmarks", "True"]
