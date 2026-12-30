"""Write the Benchmarks pages of the documentation from the saved runs."""

import html
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median

from .models import MODELS, Model
from .results import LIBRARY, OLD_LIBRARY, ResultStore, RunResult
from .scoring import PROBLEMS, Scorer
from .tasks import Task, load_tasks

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
            self._write(pages / f"task-{task.id}.md", self.task_page(task, runs))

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

    def _note(self, task: Task, runs: list[RunResult]) -> str:
        """Say in a few words what went wrong.

        Args:
            task: The task.
            runs: A model's tries.

        Returns:
            The note, or an empty string when nothing went wrong.

        Examples:
            >>> SiteBuilder()._note(load_tasks()[0], [])
            'Not run yet'
        """
        if not runs:
            return "Not run yet"
        first = runs[0]
        notes = []
        if task.unanswerable:
            notes.append("Made a chart" if first.sent else "Made no chart")
        else:
            seen: dict[str, None] = {}
            for run in runs:
                seen.update(dict.fromkeys(self._wrong(task, run)))
            notes += [PROBLEMS[name] for name in seen]
        if first.rejected and first.accepted:
            notes.append("Picture shows a later, accepted attempt")
        return ". ".join(notes)

    def _score(self, task: Task, runs: list[RunResult]) -> str:
        """Say how many tries were right.

        Args:
            task: The task.
            runs: A model's tries.

        Returns:
            Such as "2 of 3 right".

        Examples:
            >>> SiteBuilder()._score(load_tasks()[0], [])
            ''
        """
        if not runs:
            return ""
        if task.unanswerable:
            return "Not scored"
        right = sum(not self._wrong(task, run) for run in runs)
        return f"{right} of {len(runs)} right"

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
            "We give the same questions, each with a small table of data, to "
            "several AI models and see what charts they make with this MCP "
            "server. Each model gets only this server's tools and no other "
            "instructions, and tries each question three times.",
            "A try counts as right when the first chart the model sends is "
            "accepted, is a suitable type, has the figures against the right "
            "labels and gives the right answer. The checks are done by code, "
            "so treat them as a guide. The pictures are of each model's first "
            "try.",
            f"The questions and tables come from [Text2Vis]({DATASET}), which is "
            "listed under the MIT license. We have not checked the rights to the "
            "original tables. A few questions can't be answered from "
            "their table; those are shown but not scored.",
            "## Questions",
            '<div class="bm-grid">\n' + "\n".join(cards) + "\n</div>",
            "## Totals",
            self.totals(runs),
            "Each model ran with its maker's own command-line tool and default "
            "effort setting. Times were measured with eight runs going at once. "
            "Cost is Claude Code's own estimate; the tool used for the OpenAI "
            "models does not report one.",
            "## Datawrapper library releases",
            self.comparison(runs),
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

    def task_page(
        self, task: Task, runs: dict[tuple[str, str], list[RunResult]]
    ) -> str:
        """Write the page for one task.

        Args:
            task: The task.
            runs: The runs, by model and task.

        Returns:
            The page as Markdown.

        Examples:
            >>> task = load_tasks()[0]
            >>> SiteBuilder().task_page(task, {}).startswith("# Cable")
            True
        """
        cards = []
        for model in self.models:
            tries = runs.get((model.key, task.id), [])
            picture = self._image(model, task)
            alt = html.escape(f"Chart by {model.label}")
            inside = (
                f'<a href="{picture}"><img src="{picture}" alt="{alt}" loading="lazy"></a>'
                if picture
                else '<span class="bm-empty">No image</span>'
            )
            note = self._note(task, tries)
            cards.append(
                f'<figure class="bm-card">{inside}<figcaption>'
                f"<strong>{html.escape(model.label)}</strong> "
                f"<span>{self._score(task, tries)}</span>"
                f"{f'<p>{html.escape(note)}</p>' if note else ''}"
                "</figcaption></figure>"
            )
        parts = [
            f"# {task.title}",
            f'<p class="bm-prompt">{html.escape(task.question)}</p>',
        ]
        if task.unanswerable:
            parts.append(
                f"```{{warning}}\n**Don't rely on these charts.** "
                f"{task.unanswerable} Models may have filled the gap with guesses, "
                "and may name sources they never opened.\n```"
            )
        # A blank line would end the HTML block, so write line breaks as entities.
        table = "&#10;".join(html.escape(line) for line in task.table.splitlines())
        parts += [
            f"<details><summary>Data</summary><pre>{table}</pre></details>",
            '<div class="bm-grid">\n' + "\n".join(cards) + "\n</div>",
            "[All questions](index.md)",
        ]
        return "\n\n".join(parts) + "\n"

    def totals(self, runs: dict[tuple[str, str], list[RunResult]]) -> str:
        """Write the table of totals.

        Args:
            runs: The runs, by model and task.

        Returns:
            A Markdown table.

        Examples:
            >>> "No runs yet" in SiteBuilder().totals({})
            True
        """
        rows = [
            "| Model | Tries right | Typical time | Cost |",
            "| --- | --- | --- | --- |",
        ]
        for model in self.models:
            done = [
                (task, run)
                for task in self.tasks
                for run in runs.get((model.key, task.id), [])
            ]
            if not done:
                continue
            scored = [(t, r) for t, r in done if not t.unanswerable]
            right = sum(not self._wrong(t, r) for t, r in scored)
            prices = [r.cost_usd for _, r in done if r.cost_usd is not None]
            cost = f"${sum(prices):.2f}" if prices else "not reported"
            seconds = median(r.seconds for _, r in done)
            rows.append(
                f"| {model.label} | {right} of {len(scored)} | {seconds:.0f} seconds "
                f"| {cost} |"
            )
        if len(rows) == 2:
            return "No runs yet."
        return "\n".join(rows)

    def comparison(self, runs: dict[tuple[str, str], list[RunResult]]) -> str:
        """Compare the two library releases on the tries both have.

        Args:
            runs: The runs with the current release, by model and task.

        Returns:
            A Markdown table with a short explanation.

        Examples:
            >>> builder = SiteBuilder(ResultStore(Path("nowhere")))
            >>> "No comparison yet" in builder.comparison({})
            True
        """
        old = self._runs(OLD_LIBRARY)
        rows = [
            f"| Model | {OLD_LIBRARY} | {LIBRARY} |",
            "| --- | --- | --- |",
        ]
        for model in self.models:
            before, after, count = 0, 0, 0
            for task in self.tasks:
                if task.unanswerable:
                    continue
                new = {r.try_number: r for r in runs.get((model.key, task.id), [])}
                for run in old.get((model.key, task.id), []):
                    if run.try_number not in new:
                        continue
                    count += 1
                    before += not self._wrong(task, run)
                    after += not self._wrong(task, new[run.try_number])
            if count:
                rows.append(
                    f"| {model.label} | {before} of {count} | {after} of {count} |"
                )
        if len(rows) == 2:
            return "No comparison yet."
        return (
            "The same server code, run with two releases of the `datawrapper` "
            "Python library. The older release can't check charts for likely "
            "mistakes, so those runs got no warnings. Version 3.0.0 has since come "
            "out and was not tested here. Tries right:\n\n" + "\n".join(rows)
        )
