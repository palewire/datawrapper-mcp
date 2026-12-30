"""The twelve TidyTuesday weeks each model is given."""

import json
from http import HTTPStatus
from http.client import HTTPSConnection
from pathlib import Path

from pydantic import BaseModel, ConfigDict

TASKS_FILE = Path(__file__).with_name("weeks.json")
DATA = Path(__file__).with_name("data")
TIDYTUESDAY = "https://github.com/rfordatascience/tidytuesday/tree/main/data/2026"
RAW_HOST = "raw.githubusercontent.com"
RAW_PATH = "/rfordatascience/tidytuesday/main/data/2026"
INSTRUCTION = (
    "TidyTuesday is a weekly challenge where data analysts are challenged to turn a "
    "real-world dataset into a visualization that answers questions posed by the "
    "organizers. You are a participant in that challenge. Think it over like a "
    "journalist would: study the dataset, investigate the questions the organizers "
    "ask and weigh what you find. Then use the Datawrapper MCP to create the graphic "
    "that best shows your conclusions about the following:\n\n{title}"
)
"""What every request starts with, with the week's name filled in."""


REVIEW = (
    "Look at the preview of your graphic, fix any problems you see, and check your "
    "figures against the data."
)
"""Added when the model can see its chart."""


class Task(BaseModel):
    """One week of TidyTuesday.

    Attributes:
        id: The week's date, such as 2026-01-13.
        title: The week's name.
        summary: A sentence on what the challenge was.
        prompt: The text at the top of the week's README, links removed.
        files: The week's data files.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    summary: str
    prompt: str
    files: list[str]

    @property
    def url(self) -> str:
        """Say where TidyTuesday keeps the week.

        Returns:
            The address.

        Examples:
            >>> load_tasks()[0].url.endswith("/2026-01-13")
            True
        """
        return f"{TIDYTUESDAY}/{self.id}"

    @property
    def opening(self) -> str:
        """Write the start of the request, which names the challenge.

        Returns:
            The instruction with the week's name in it.

        Examples:
            >>> load_tasks()[0].opening.splitlines()[-1]
            'The Languages of Africa'
        """
        return INSTRUCTION.format(title=self.title)

    def request(self, data: Path, out: Path, review: bool = False) -> str:
        r"""Write what is sent to the model.

        Args:
            data: The folder holding the week's files.
            out: The folder the model may save files in.
            review: Whether to ask for a second look.

        Returns:
            The opening, the week's text and where the files are.

        Examples:
            >>> task = Task(
            ...     id="1", title="t", summary="s", prompt="Why?", files=["a.csv"]
            ... )
            >>> task.request(Path("d"), Path("o")).split("The data")[0][-6:]
            'Why?\n\n'
        """
        return (
            f"{self.opening}\n\n{self.prompt}\n\nThe data\n\n"
            f"The week's files are in {data}: {', '.join(self.files)}. readme.md has "
            "the data dictionary. Use the run_python tool to work with them. You can "
            f"save files, such as a CSV to chart, in {out}."
        ) + (f"\n\n{REVIEW}" if review else "")

    def fetch(self, root: Path = DATA) -> Path:
        """Download any of the week's files that are missing.

        Args:
            root: The folder that holds one folder for each week.

        Returns:
            The week's folder.

        Raises:
            OSError: A file could not be downloaded.

        Examples:
            >>> load_tasks()[0].fetch()  # doctest: +SKIP
        """
        folder = root / self.id
        folder.mkdir(parents=True, exist_ok=True)
        for name in self.files:
            if not (folder / name).is_file():
                connection = HTTPSConnection(RAW_HOST, timeout=60)
                connection.request("GET", f"{RAW_PATH}/{self.id}/{name}")
                answer = connection.getresponse()
                if answer.status != HTTPStatus.OK:
                    raise OSError(
                        f"Could not download {self.id}/{name}: {answer.status}"
                    )
                (folder / name).write_bytes(answer.read())
                connection.close()
        return folder


def load_tasks(path: Path = TASKS_FILE) -> list[Task]:
    """Read the weeks.

    Args:
        path: The JSON file holding them.

    Returns:
        The weeks, oldest first.

    Examples:
        >>> len(load_tasks())
        12
    """
    return [Task.model_validate(row) for row in json.loads(path.read_text("utf-8"))]
