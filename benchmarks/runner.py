"""Run tasks against models, keeping what has already been done."""

import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from .harnesses import HARNESSES, Harness, NotRunError, Server, Transcript
from .models import Model
from .results import ResultStore, RunResult
from .tasks import Task


@dataclass(frozen=True)
class Job:
    """One try of one task by one model.

    Attributes:
        model: The model.
        task: The task.
        try_number: Which try.
    """

    model: Model
    task: Task
    try_number: int


def to_result(job: Job, library: str, transcript: Transcript) -> RunResult:
    """Pick out what is worth keeping from a run.

    Args:
        job: What was asked.
        library: The datawrapper version the server had.
        transcript: What the model did.

    Returns:
        The run to save.

    Examples:
        >>> from .models import MODELS
        >>> from .tasks import load_tasks
        >>> job = Job(MODELS[0], load_tasks()[0], 1)
        >>> to_result(job, "1", Transcript(finished=True)).sent is None
        True
    """
    made = [c for c in transcript.calls if c.name == "create_chart"]
    names = [c.name for c in transcript.calls]
    before = names[: names.index("create_chart")] if made else []

    def clean(arguments: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in arguments.items() if k != "access_token"}

    accepted = next((c for c in made if c.error is None), None)
    return RunResult(
        task_id=job.task.id,
        model=job.model.key,
        try_number=job.try_number,
        library=library,
        model_id=transcript.model_id,
        sent=clean(made[0].arguments) if made else None,
        rejected=made[0].error if made else None,
        accepted=clean(accepted.arguments) if accepted else None,
        reply=transcript.reply,
        looked_up="get_chart_schema" in before,
        seconds=transcript.seconds,
        cost_usd=transcript.cost_usd,
        input_tokens=transcript.input_tokens,
        output_tokens=transcript.output_tokens,
    )


# Words that mean the provider wants us to slow down.
RATE_LIMITED = re.compile(r"429|529|rate.?limit|too many requests|overloaded", re.I)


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
        server: The chart server the models get.
        store: Where runs are kept.
        jobs: How many runs go at the same time.
        attempts: How many times to try a run that does not get to happen.
        report: Where to send progress messages.
        throttle: Shared pause for rate limits.
        harnesses: How to reach each kind of model.
    """

    server: Server
    store: ResultStore
    jobs: int = 8
    attempts: int = 6
    report: Callable[[str], None] = print
    throttle: Throttle = field(default_factory=Throttle)
    harnesses: dict[str, Harness] = field(
        default_factory=lambda: {name: kind() for name, kind in HARNESSES.items()}
    )

    def run(self, models: list[Model], tasks: list[Task], tries: int) -> int:
        """Run every missing try.

        Args:
            models: The models to ask.
            tasks: The tasks to ask them.
            tries: How many times each model tries each task.

        Returns:
            How many tries failed to run.

        Examples:
            >>> Runner(server, ResultStore()).run(
            ...     MODELS, load_tasks(), 3
            ... )  # doctest: +SKIP
        """
        library = self.server.library_version()
        todo = [
            Job(model, task, number)
            for number in range(1, tries + 1)
            for task in tasks
            for model in models
            if not self.store.path(library, model.key, task.id, number).exists()
        ]
        self.report(f"{len(todo)} runs to do with datawrapper {library}")
        with ThreadPoolExecutor(self.jobs) as pool:
            done = list(pool.map(lambda job: self._one(job, library), todo))
        return done.count(False)

    def _one(self, job: Job, library: str) -> bool:
        """Do one run and save it, trying again if it does not happen.

        Errors, rate limits and running out of time say nothing about the
        model, so nothing is saved for them.

        Args:
            job: What to ask.
            library: The datawrapper version the server has.

        Returns:
            Whether the model got to try.

        Examples:
            >>> runner._one(job, "3.0.0rc5")  # doctest: +SKIP
        """
        name = f"{job.model.key} task {job.task.id} try {job.try_number}"
        for attempt in range(1, self.attempts + 1):
            self.throttle.wait()
            try:
                transcript = self.harnesses[job.model.harness].ask(
                    job.task.request, job.model.name, self.server
                )
            except NotRunError as error:
                self.report(f"{name}: attempt {attempt} did not run, {error}")
                if RATE_LIMITED.search(str(error)):
                    self.throttle.slow_down()
                continue
            result = to_result(job, library, transcript)
            self.store.save(result)
            made = "made a chart" if result.sent else "made no chart"
            self.report(f"{name}: {made} in {result.seconds:.0f}s")
            return True
        return False
