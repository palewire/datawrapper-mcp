"""Write the Benchmarks pages of the documentation from the saved runs."""

import html
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .models import MODELS, Model
from .results import LIBRARY, ResultStore, RunResult
from .scoring import Scorer
from .tasks import INSTRUCTION, Task, load_tasks

DOCS = Path(__file__).parents[1] / "docs"
DATASET = "https://huggingface.co/datasets/mizanurr/Text2Vis"


@dataclass
class SiteBuilder:
    """Turn saved runs into Markdown pages.

    Attributes:
        store: Where the runs are.
        docs: The documentation folder.
        tasks: The tasks to show.
        models: The models to show.
    """

    store: ResultStore = field(default_factory=ResultStore)
    docs: Path = DOCS
    tasks: list[Task] = field(default_factory=load_tasks)
    models: list[Model] = field(default_factory=lambda: MODELS)

    def build(self) -> None:
        """Write the landing page and one page for each task.

        Examples:
            >>> SiteBuilder().build()  # doctest: +SKIP
        """
        runs = self._runs(LIBRARY)
        pages = self.docs / "benchmarks"
        pages.mkdir(parents=True, exist_ok=True)
        self._write(pages / "index.md", self.landing(runs))
        for task in self.tasks:
            self._write(pages / f"task-{task.id}.md", self.task_page(task))

    @staticmethod
    def _write(path: Path, text: str) -> None:
        """Write a file only if it changed, so live reload does not loop.

        Args:
            path: The file.
            text: Its contents.

        Examples:
            >>> SiteBuilder._write(path, "text")  # doctest: +SKIP
        """
        if not path.is_file() or path.read_text("utf-8") != text:
            path.write_text(text, encoding="utf-8")

    def _runs(self, library: str) -> dict[tuple[str, str], list[RunResult]]:
        """Group the runs by model and task.

        Args:
            library: Which runs to read.

        Returns:
            The runs for each model and task, first try first.

        Examples:
            >>> SiteBuilder(ResultStore(Path("nowhere")))._runs("1")
            defaultdict(<class 'list'>, {})
        """
        grouped: defaultdict[tuple[str, str], list[RunResult]] = defaultdict(list)
        for run in self.store.load(library):
            grouped[run.model, run.task_id].append(run)
        for runs in grouped.values():
            runs.sort(key=lambda run: run.try_number)
        return grouped

    def _image(self, model: Model, task: Task) -> str | None:
        """Find the picture of a model's first chart.

        Args:
            model: The model.
            task: The task.

        Returns:
            Its address as seen from a benchmark page, or None.

        Examples:
            >>> SiteBuilder(docs=Path("nowhere"))._image(MODELS[0], load_tasks()[0])
        """
        name = f"benchmarks/{model.key}/{task.id}.png"
        if (self.docs / "_static" / name).is_file():
            return f"../_static/{name}"
        return None

    @staticmethod
    def _wrong(task: Task, run: RunResult) -> list[str]:
        """List what was wrong with one run.

        Args:
            task: The task.
            run: The run.

        Returns:
            The problems, by their short names.

        Examples:
            >>> run = RunResult(task_id="1408", model="m", try_number=1, library="1")
            >>> SiteBuilder._wrong(load_tasks()[0], run)
            ['no chart']
        """
        return Scorer(task).problems(run.sent, run.rejected, run.reply)

    def landing(self, runs: dict[tuple[str, str], list[RunResult]]) -> str:
        """Write the landing page.

        Args:
            runs: The runs, by model and task.

        Returns:
            The page as Markdown.

        Examples:
            >>> SiteBuilder().landing({}).startswith("# Benchmarks")
            True
        """
        cards = []
        for task in self.tasks:
            picture = self._thumbnail(task, runs)
            inside = (
                f'<img src="{picture}" alt="" loading="lazy">'
                if picture
                else '<span class="bm-empty">No image yet</span>'
            )
            cards.append(
                f'<a class="bm-card" href="task-{task.id}.html">{inside}'
                f"<strong>{html.escape(task.title)}</strong></a>"
            )
        parts = [
            "# Benchmarks",
            "We gave 30 prompts, each with a small table of data, to a set of AI "
            "models to see what charts they make with this MCP server.",
            f"The prompts and tables came from [Text2Vis]({DATASET}), an open "
            "source benchmark for measuring the quality of graphics produced by "
            "AI agents.",
            "## Prompts",
            '<div class="bm-grid bm-gallery">\n' + "\n".join(cards) + "\n</div>",
        ]
        toctree = "\n".join(f"task-{task.id}" for task in self.tasks)
        parts.append(f"```{{toctree}}\n:hidden:\n\n{toctree}\n```")
        return "\n\n".join(parts) + "\n"

    def _thumbnail(
        self, task: Task, runs: dict[tuple[str, str], list[RunResult]]
    ) -> str | None:
        """Pick one picture for a task, preferring a right chart.

        Args:
            task: The task.
            runs: The runs, by model and task.

        Returns:
            The picture's address, or None.

        Examples:
            >>> builder = SiteBuilder(docs=Path("nowhere"))
            >>> builder._thumbnail(builder.tasks[0], {})
        """
        spare = None
        for model in self.models:
            picture = self._image(model, task)
            if picture is None:
                continue
            tries = runs.get((model.key, task.id))
            if tries and not self._wrong(task, tries[0]):
                return picture
            spare = spare or picture
        return spare

    def task_page(self, task: Task) -> str:
        """Write the page for one task.

        Args:
            task: The task.

        Returns:
            The page as Markdown.

        Examples:
            >>> task = load_tasks()[0]
            >>> SiteBuilder().task_page(task).startswith("# Cable")
            True
        """
        cards = []
        for model in self.models:
            picture = self._image(model, task)
            alt = html.escape(f"Chart by {model.label}")
            inside = (
                f'<a href="{picture}"><img src="{picture}" alt="{alt}" loading="lazy"></a>'
                if picture
                else '<span class="bm-empty">No image</span>'
            )
            cards.append(
                f'<figure class="bm-card">{inside}<figcaption>'
                f"<strong>{html.escape(model.label)}</strong></figcaption></figure>"
            )
        parts = [
            f"# {task.title}",
            f'<p class="bm-prompt">\u201c{html.escape(INSTRUCTION)} '
            f"{html.escape(task.question)}\u201d</p>",
        ]
        # A blank line would end the HTML block, so write line breaks as entities.
        table = "&#10;".join(html.escape(line) for line in task.table.splitlines())
        parts += [
            f"<details><summary>Data</summary><pre>{table}</pre></details>",
            '<div class="bm-grid">\n' + "\n".join(cards) + "\n</div>",
        ]
        return "\n\n".join(parts) + "\n"
