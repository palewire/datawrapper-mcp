"""Write the Benchmarks pages of the documentation."""

import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from .models import MODELS, Model
from .tasks import INSTRUCTION, Task, load_tasks

DOCS = Path(__file__).parents[1] / "docs"
TIDYTUESDAY = "https://github.com/rfordatascience/tidytuesday"
# Whose chart goes on the front of each week.
COVER = "opus"


@dataclass
class SiteBuilder:
    """Turn the weeks and their pictures into Markdown pages.

    Attributes:
        docs: The documentation folder.
        tasks: The weeks to show.
        models: The models to show.
    """

    docs: Path = DOCS
    tasks: list[Task] = field(default_factory=load_tasks)
    models: list[Model] = field(default_factory=lambda: MODELS)

    def build(self) -> None:
        """Write the landing page and one page for each week.

        Examples:
            >>> SiteBuilder().build()  # doctest: +SKIP
        """
        pages = self.docs / "benchmarks"
        pages.mkdir(parents=True, exist_ok=True)
        self._write(pages / "index.md", self.landing())
        for task in self.tasks:
            self._write(pages / f"week-{task.id}.md", self.task_page(task))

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

    def _image(self, model: Model, task: Task) -> str | None:
        """Find the picture of a model's chart.

        Args:
            model: The model.
            task: The week.

        Returns:
            Its address as seen from a benchmark page, or None.

        Examples:
            >>> SiteBuilder(docs=Path("nowhere"))._image(MODELS[0], load_tasks()[0])
        """
        name = f"benchmarks/{model.key}/{task.id}.png"
        if (self.docs / "_static" / name).is_file():
            return f"../_static/{name}"
        return None

    def _cover(self, task: Task) -> str | None:
        """Pick one picture for a week.

        Args:
            task: The week.

        Returns:
            The picture's address, or None.

        Examples:
            >>> builder = SiteBuilder(docs=Path("nowhere"))
            >>> builder._cover(builder.tasks[0])
        """
        first = sorted(self.models, key=lambda model: model.key != COVER)
        pictures = (self._image(model, task) for model in first)
        return next((picture for picture in pictures if picture), None)

    def landing(self) -> str:
        """Write the landing page.

        Returns:
            The page as Markdown.

        Examples:
            >>> SiteBuilder().landing().startswith("# Benchmarks")
            True
        """
        cards = []
        for task in self.tasks:
            picture = self._cover(task)
            inside = (
                f'<img src="{picture}" alt="" loading="lazy">'
                if picture
                else '<span class="bm-empty">No image yet</span>'
            )
            cards.append(
                f'<a class="bm-card" href="week-{task.id}.html">{inside}'
                f"<strong>{html.escape(task.title)}</strong></a>"
            )
        toctree = "\n".join(f"week-{task.id}" for task in self.tasks)
        parts = [
            "# Benchmarks",
            f"[TidyTuesday]({TIDYTUESDAY}) is a weekly social data project that "
            "shares real-world datasets so people can learn to work with data. We "
            "gave a set of AI models the same challenge, to see what charts they "
            "make with this MCP server.",
            "We picked one week at random from each month of 2026. Each model got "
            "TidyTuesday's instructions, that week's text and the untouched data "
            "files, which it could explore with Python, and was asked for a "
            "Datawrapper graphic. Each had one try.",
            "## Challenges",
            '<div class="bm-grid bm-gallery">\n' + "\n".join(cards) + "\n</div>",
            f"```{{toctree}}\n:hidden:\n\n{toctree}\n```",
        ]
        return "\n\n".join(parts) + "\n"

    @staticmethod
    def _quote(text: str) -> str:
        r"""Write text as a quotation, with quotation marks around it all.

        Headings become bold lines, so they don't join the page's outline.

        Args:
            text: Markdown.

        Returns:
            The same text as a Markdown block quote.

        Examples:
            >>> SiteBuilder._quote("## One\n\ntwo")
            '> \u201c**One**\n>\n> two\u201d'
        """
        text = re.sub(r"(?m)^#+[ \t]+(.*?)[ \t]*$", r"**\1**", text.strip())
        lines = f"\u201c{text}\u201d".splitlines()
        return "\n".join(f"> {line}".rstrip() for line in lines)

    def task_page(self, task: Task) -> str:
        """Write the page for one week.

        Args:
            task: The week.

        Returns:
            The page as Markdown.

        Examples:
            >>> task = load_tasks()[0]
            >>> SiteBuilder().task_page(task).startswith("# The Languages")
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
        # The page's title already says the week's name.
        prompt = task.prompt.removeprefix(f"# {task.title}").strip()
        parts = [
            f"# {task.title}",
            html.escape(task.summary, quote=False),
            f"[See this challenge on TidyTuesday's GitHub]({task.url})",
            # The blank lines let Markdown work inside the fold.
            "<details>\n<summary>Show the full prompt</summary>",
            self._quote(f"{INSTRUCTION}\n\n{prompt}"),
            "</details>",
            '<div class="bm-grid">\n' + "\n".join(cards) + "\n</div>",
        ]
        return "\n\n".join(parts) + "\n"
