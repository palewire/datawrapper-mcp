"""What one run did, and where it is kept."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

RESULTS = Path(__file__).with_name("results")


class RunResult(BaseModel):
    """One week worked by one model.

    Attributes:
        task_id: The week.
        model: The model's short name.
        chart: What it sent to create_chart, with any later updates folded in
            and the data written out, or None if it made no chart.
        code: The Python it ran to explore the data.
        reply: The model's final words.
        seconds: How long the run took.
        cost_usd: The price Claude Code reports, when it reports one.
        input_tokens: Tokens read, when reported.
        output_tokens: Tokens written, when reported.
    """

    task_id: str
    model: str
    chart: dict[str, Any] | None = None
    code: list[str] = []
    reply: str = ""
    seconds: float = 0
    cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass(frozen=True)
class ResultStore:
    """One JSON file for each run.

    Attributes:
        root: The folder holding them.
    """

    root: Path = RESULTS

    def path(self, task_id: str, model: str) -> Path:
        """Say where one run is kept.

        Args:
            task_id: The week.
            model: The model's short name.

        Returns:
            The file's path.

        Examples:
            >>> ResultStore(Path("r")).path("2026-01-13", "haiku").as_posix()
            'r/2026-01-13/haiku.json'
        """
        return self.root / task_id / f"{model}.json"

    def save(self, result: RunResult) -> Path:
        """Write one run.

        Args:
            result: The run.

        Returns:
            The file written.

        Examples:
            >>> import tempfile
            >>> with tempfile.TemporaryDirectory() as folder:
            ...     run = RunResult(task_id="w", model="m")
            ...     ResultStore(Path(folder)).save(run).name
            'm.json'
        """
        path = self.path(result.task_id, result.model)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(indent=1) + "\n", encoding="utf-8")
        return path

    def load(self) -> Iterator[RunResult]:
        """Read every run.

        Yields:
            Each run.

        Examples:
            >>> list(ResultStore(Path("nowhere")).load())
            []
        """
        for path in sorted(self.root.glob("*/*.json")):
            yield RunResult.model_validate_json(path.read_text("utf-8"))
