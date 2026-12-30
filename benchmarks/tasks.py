"""The questions each model is asked."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict

TASKS_FILE = Path(__file__).with_name("tasks.json")
INSTRUCTION = "Make a Datawrapper chart that answers this question."
"""What every request starts with."""


class Task(BaseModel):
    """One question and the table that goes with it.

    Attributes:
        id: The row's ID in the Text2Vis dataset.
        title: A short name for the page.
        question: What the model is asked.
        table: The data, as comma separated lines.
        unanswerable: Why the table can't answer the question, or None if it can.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    question: str
    table: str
    unanswerable: str | None = None

    @property
    def request(self) -> str:
        r"""Write what is sent to the model.

        Returns:
            The request, with the question and the data.

        Examples:
            >>> task = Task(id="1", title="t", question="Why?", table="a,b")
            >>> task.request
            'Make a Datawrapper chart that answers this question.\n\nWhy?\n\nData:\n\na,b'
        """
        return f"{INSTRUCTION}\n\n{self.question}\n\nData:\n\n{self.table}"


def load_tasks(path: Path = TASKS_FILE) -> list[Task]:
    """Read the tasks.

    Args:
        path: The JSON file holding them.

    Returns:
        The tasks, in the order they appear on the site.

    Examples:
        >>> len(load_tasks())
        30
    """
    return [Task.model_validate(row) for row in json.loads(path.read_text("utf-8"))]
