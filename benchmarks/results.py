"""What one run did, and where it is kept."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

RESULTS = Path(__file__).with_name("results")
LIBRARY = "3.0.0rc5"
"""The datawrapper release the site shows."""
OLD_LIBRARY = "3.0.0rc4"
"""The release it is compared with."""


class RunResult(BaseModel):
    """One try of one task by one model.

    Scores are not saved. They are worked out from these when the site is built,
    so the scoring can change without asking the models again.

    Attributes:
        task_id: The task asked.
        model: The model's short name.
        try_number: 1, 2 or 3.
        library: The datawrapper library version the server ran with.
        model_id: The exact model name, when the tool that ran it says.
        sent: What it sent to create_chart first, or None if it never did.
        rejected: The server's error for that first call, or None.
        accepted: The first create_chart call the server accepted, or None.
        reply: The model's final words.
        looked_up: Whether it asked for a chart type's settings first.
        seconds: How long the run took.
        cost_usd: The price Claude Code reports, when it reports one.
        input_tokens: Tokens read, when reported.
        output_tokens: Tokens written, when reported.
    """

    task_id: str
    model: str
    try_number: int
    library: str
    model_id: str | None = None
    sent: dict[str, Any] | None = None
    rejected: str | None = None
    accepted: dict[str, Any] | None = None
    reply: str = ""
    looked_up: bool = False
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

    def path(self, library: str, model: str, task_id: str, try_number: int) -> Path:
        """Say where one run is kept.

        Args:
            library: The datawrapper version.
            model: The model's short name.
            task_id: The task.
            try_number: Which try.

        Returns:
            The file's path.

        Examples:
            >>> ResultStore(Path("r")).path("1", "haiku", "59", 2).as_posix()
            'r/1/haiku/59-2.json'
        """
        return self.root / library / model / f"{task_id}-{try_number}.json"

    def save(self, result: RunResult) -> Path:
        """Write one run.

        Args:
            result: The run.

        Returns:
            The file written.

        Examples:
            >>> import tempfile
            >>> with tempfile.TemporaryDirectory() as folder:
            ...     run = RunResult(task_id="1", model="m", try_number=1, library="1")
            ...     ResultStore(Path(folder)).save(run).name
            '1-1.json'
        """
        path = self.path(
            result.library, result.model, result.task_id, result.try_number
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(result.model_dump_json(indent=1) + "\n", encoding="utf-8")
        return path

    def load(self, library: str) -> Iterator[RunResult]:
        """Read every run made with one library version.

        Args:
            library: The datawrapper version.

        Yields:
            Each run.

        Examples:
            >>> list(ResultStore(Path("nowhere")).load("1"))
            []
        """
        for path in sorted((self.root / library).glob("*/*.json")):
            yield RunResult.model_validate_json(path.read_text("utf-8"))
