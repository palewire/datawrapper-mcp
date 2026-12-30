"""Give weeks to models, keeping what has already been done."""

import json
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from datawrapper import get_chart

from .harnesses import (
    HARNESSES,
    ROOT,
    Call,
    Harness,
    NotRunError,
    Server,
    Transcript,
)
from .models import Model
from .render import DATAWRAPPER_ERRORS, PICTURE_WIDTH
from .results import ResultStore, RunResult
from .tasks import DATA, Task

RUNS = Path(__file__).with_name("runs")
# Words that mean the provider wants us to slow down.
RATE_LIMITED = re.compile(r"429|529|rate.?limit|too many requests|overloaded", re.I)


def delete_draft(chart_id: str) -> None:
    """Move one draft to the Datawrapper trash.

    Args:
        chart_id: The draft.

    Examples:
        >>> delete_draft("abcde")  # doctest: +SKIP
    """
    get_chart(chart_id).delete()


def draft_picture(chart_id: str) -> bytes:
    """Draw one of the model's own drafts.

    Args:
        chart_id: The draft.

    Returns:
        The PNG.

    Examples:
        >>> draft_picture("abcde")  # doctest: +SKIP
    """
    return bytes(get_chart(chart_id).export_png(width=PICTURE_WIDTH, zoom=1))


def inline(arguments: dict[str, Any], folders: tuple[Path, ...]) -> dict[str, Any]:
    """Swap a file path for the rows in it, so the chart can be drawn later.

    Args:
        arguments: What the model sent to create_chart or update_chart.
        folders: The only folders a file may be read from.

    Returns:
        The arguments, with the data written out and no access token.

    Examples:
        >>> inline({"data": "/etc/hosts", "access_token": "x"}, ())
        {'data': '/etc/hosts'}
    """
    arguments = {k: v for k, v in arguments.items() if k != "access_token"}
    value = arguments.get("data")
    if not isinstance(value, str) or value.lstrip().startswith(("[", "{", '"')):
        return arguments
    path = Path(value).resolve()
    inside = any(path.is_relative_to(folder.resolve()) for folder in folders)
    if not inside or not path.is_file():
        return arguments
    if path.suffix == ".csv":
        rows = json.loads(str(pd.read_csv(path).to_json(orient="records")))
    else:
        rows = json.loads(path.read_text("utf-8"))
    return arguments | {"data": rows}


def final_chart(
    calls: list[Call], folders: tuple[Path, ...]
) -> tuple[str, dict[str, Any]] | None:
    """Work out the chart a model ended on.

    A model may make more than one. The one it last created or changed counts,
    with only its own changes folded in.

    Args:
        calls: The tool calls, in order.
        folders: The only folders a data file may be read from.

    Returns:
        The chart's ID and the arguments that draw it, or None if it made none.

    Examples:
        >>> first = Call("create_chart", {"chart_type": "bar"}, made="a")
        >>> second = Call("create_chart", {"chart_type": "line"}, made="b")
        >>> final_chart([first, second], ())
        ('b', {'chart_type': 'line'})
    """
    charts: dict[str, dict[str, Any]] = {}
    last = None
    for call in calls:
        if call.error is not None:
            continue
        if call.name == "create_chart" and call.made:
            last = call.made
            charts[last] = inline(call.arguments, folders)
        elif call.name == "update_chart" and call.arguments.get("chart_id") in charts:
            last = call.arguments["chart_id"]
            chart = charts[last]
            change = inline(call.arguments, folders)
            config = chart.get("chart_config") or {}
            chart["chart_config"] = config | (change.get("chart_config") or {})
            if change.get("data"):
                chart["data"] = change["data"]
    return (last, charts[last]) if last else None


def to_result(
    task: Task, model: Model, transcript: Transcript, data: Path, out: Path
) -> RunResult:
    """Pick out what is worth keeping from a run.

    Folders on this computer are taken out of the code and the reply.

    Args:
        task: The week.
        model: The model.
        transcript: What the model did.
        data: The folder holding the week's files.
        out: The folder the model saved files in.

    Returns:
        The run to save.

    Examples:
        >>> from .models import MODELS
        >>> from .tasks import load_tasks
        >>> run = to_result(
        ...     load_tasks()[0],
        ...     MODELS[0],
        ...     Transcript(reply="Saved to /o/a.csv"),
        ...     Path("/d"),
        ...     Path("/o"),
        ... )
        >>> run.reply
        'Saved to {out}/a.csv'
    """
    # Models sometimes retype a path, so the folders above are taken out too.
    folders = ((out, "{out}"), (data, "{data}"), (ROOT, "{repo}"), (Path.home(), "~"))

    def hide(text: str) -> str:
        for folder, name in folders:
            text = text.replace(str(folder), name)
        return text

    chart = final_chart(transcript.calls, (data, out))
    return RunResult(
        task_id=task.id,
        model=model.key,
        chart=chart[1] if chart else None,
        code=[
            hide(str(c.arguments.get("code", "")))
            for c in transcript.calls
            if c.name == "run_python"
        ],
        reply=hide(transcript.reply),
        seconds=transcript.seconds,
        cost_usd=transcript.cost_usd,
        input_tokens=transcript.input_tokens,
        output_tokens=transcript.output_tokens,
    )


@dataclass
class Throttle:
    """Make every run wait after the provider asks us to slow down.

    Each new request to slow down waits twice as long, up to five minutes.

    Attributes:
        first: Seconds to wait the first time.
        longest: The most seconds to wait.
        sleep: How to wait. Tests pass a fake.
        clock: Seconds passed. Tests pass a fake.
    """

    first: float = 20
    longest: float = 300
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    _until: float = 0
    _length: float = 0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def wait(self) -> None:
        """Wait out any pause in force.

        Examples:
            >>> Throttle().wait()
        """
        while (left := self._until - self.clock()) > 0:
            self.sleep(left)

    def slow_down(self) -> None:
        """Start a pause, unless one is already running.

        Examples:
            >>> throttle = Throttle(first=5, clock=lambda: 0)
            >>> throttle.slow_down()
            >>> throttle.length
            5
        """
        with self._lock:
            if self.clock() < self._until:
                return
            self._length = min(max(self.first, self._length * 2), self.longest)
            self._until = self.clock() + self._length

    @property
    def length(self) -> float:
        """Say how long the latest pause was.

        Returns:
            Seconds.

        Examples:
            >>> Throttle().length
            0
        """
        return self._length


@dataclass
class Runner:
    """Do the runs that have not been done.

    Attributes:
        store: Where runs are kept.
        jobs: How many runs go at the same time.
        attempts: How many times to try a run that does not get to happen.
        data: Where downloaded data goes.
        runs: Where the models save files.
        report: Where to send progress messages.
        throttle: Shared pause for rate limits.
        harnesses: How to reach each kind of model.
        review: Whether models see real previews and are asked to check them.
        delete: Deletes one draft. Tests pass a fake.
        picture: Draws one draft. Tests pass a fake.
    """

    store: ResultStore
    jobs: int = 6
    attempts: int = 3
    data: Path = DATA
    runs: Path = RUNS
    report: Callable[[str], None] = print
    throttle: Throttle = field(default_factory=Throttle)
    harnesses: dict[str, Harness] = field(
        default_factory=lambda: {name: kind() for name, kind in HARNESSES.items()}
    )
    review: bool = False
    delete: Callable[[str], None] = delete_draft
    picture: Callable[[str], bytes] = draft_picture

    def run(self, models: list[Model], tasks: list[Task]) -> int:
        """Run every missing pair of model and week.

        Args:
            models: The models to ask.
            tasks: The weeks to give them.

        Returns:
            How many failed to run.

        Examples:
            >>> Runner(ResultStore()).run(MODELS, load_tasks())  # doctest: +SKIP
        """
        todo = [
            (task, model)
            for task in tasks
            for model in models
            if not self.store.path(task.id, model.key).exists()
        ]
        self.report(f"{len(todo)} runs to do")
        for task in {task.id: task for task, _ in todo}.values():
            task.fetch(self.data)
        with ThreadPoolExecutor(self.jobs) as pool:
            done = list(pool.map(lambda pair: self._one(*pair), todo))
        return done.count(False)

    def _one(self, task: Task, model: Model) -> bool:
        """Do one run and save it, trying again if it does not happen.

        Errors, rate limits and running out of time say nothing about the
        model, so nothing is saved for them.

        Args:
            task: The week.
            model: The model.

        Returns:
            Whether the model got to try.

        Examples:
            >>> runner._one(task, model)  # doctest: +SKIP
        """
        name = f"{model.key} week {task.id}"
        data = (self.data / task.id).resolve()
        out = (self.runs / task.id / model.key).resolve()
        out.mkdir(parents=True, exist_ok=True)
        # Beside the model's folder, not in it, so the model cannot change it.
        drafts = out.with_suffix(".drafts") if self.review else None
        server = Server(data, out, drafts=drafts)
        for attempt in range(1, self.attempts + 1):
            self.throttle.wait()
            try:
                transcript = self.harnesses[model.harness].ask(
                    task.request(data, out, self.review), model.name, server
                )
            except NotRunError as error:
                self.report(f"{name}: attempt {attempt} did not run, {error}")
                if RATE_LIMITED.search(str(error)):
                    self.throttle.slow_down()
                continue
            else:
                result = to_result(task, model, transcript, data, out)
                self.store.save(result)
                # Before the draft is deleted below.
                if drafts:
                    self._keep_picture(result, transcript, (data, out))
            finally:
                if drafts:
                    self._clean(drafts)
            made = "made a chart" if result.chart else "made no chart"
            self.report(f"{name}: {made} in {result.seconds:.0f}s")
            return True
        return False

    def _keep_picture(
        self, result: RunResult, transcript: Transcript, folders: tuple[Path, ...]
    ) -> None:
        """Save a picture of the chart a model ended on, from its own draft.

        If it cannot be drawn now, the render command can rebuild it later.

        Args:
            result: The run.
            transcript: What the model did.
            folders: The only folders a data file may be read from.

        Examples:
            >>> runner._keep_picture(result, transcript, ())  # doctest: +SKIP
        """
        path = self.runs / "images" / result.model / f"{result.task_id}.png"
        path.unlink(missing_ok=True)
        chart = final_chart(transcript.calls, folders)
        if not chart:
            return
        try:
            picture = self.picture(chart[0])
        # The run still counts without its picture.
        except DATAWRAPPER_ERRORS as error:
            self.report(f"{result.model} week {result.task_id}: no picture, {error}")
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(picture)

    def _clean(self, drafts: Path) -> None:
        """Delete the drafts one run made.

        A draft that cannot be deleted stays listed in the file.

        Args:
            drafts: The file listing them.

        Examples:
            >>> Runner(ResultStore())._clean(Path("nowhere"))
        """
        if not drafts.is_file():
            return
        left = []
        for chart_id in drafts.read_text("utf-8").split():
            try:
                self.delete(chart_id)
            # One draft that will not delete should not stop the rest.
            except DATAWRAPPER_ERRORS:
                self.report(f"Could not delete draft {chart_id}. Delete it by hand.")
                left.append(chart_id)
        drafts.write_text("".join(f"{i}\n" for i in left), encoding="utf-8")
