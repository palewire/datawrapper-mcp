"""Draw pictures of the models' charts with the real Datawrapper.

Each chart is made as an unpublished draft, saved as a PNG and then moved to the
Datawrapper trash. Only the chart just made is ever deleted.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, cast

from datawrapper.exceptions import FailedRequestError

from datawrapper_mcp.chart_data import ChartData
from datawrapper_mcp.config import CHART_TYPES

from .results import ResultStore, RunResult

IMAGES = Path(__file__).parents[1] / "docs/_static/benchmarks"
PICTURE_WIDTH = 600
# What a bad chart or a Datawrapper problem raises.
DATAWRAPPER_ERRORS = (
    ValueError,
    TypeError,
    KeyError,
    RuntimeError,
    OSError,
    FailedRequestError,
)


class DraftChart(Protocol):
    """The parts of a datawrapper chart that drawing a picture uses.

    Attributes:
        chart_id: Its ID once Datawrapper has made it, or None.
    """

    chart_id: str | None

    def create(self) -> object:
        """Save it to Datawrapper as a draft."""

    def export_png(self, *, width: int, zoom: int) -> bytes:
        """Draw it.

        Args:
            width: Width in pixels.
            zoom: How many times larger to draw it.

        Returns:
            The PNG.
        """

    def delete(self) -> object:
        """Move it to the trash."""


def build_chart(arguments: dict[str, Any]) -> DraftChart:
    """Turn saved create_chart arguments back into a chart, not yet saved.

    Folders and tokens the model sent are ignored.

    Args:
        arguments: The saved arguments.

    Returns:
        The chart.

    Raises:
        ValueError: If the arguments can't be turned into a chart, or the data
            is not written out in them.

    Examples:
        >>> arguments = {"chart_type": "bar", "data": [{"a": "x", "b": 1}]}
        >>> build_chart(arguments | {"chart_config": {}}).chart_id is None
        True
    """
    data = arguments.get("data")
    # A model could name a file on this computer. Never read it.
    if isinstance(data, str) and not data.lstrip().startswith(("[", "{")):
        raise ValueError("The data is not written out in the call.")
    config = arguments.get("chart_config") or {}
    if isinstance(config, str):
        config = json.loads(config)
    chart_class: type[Any] = CHART_TYPES.get(
        str(arguments.get("chart_type"))
    ).chart_class
    chart = chart_class.model_validate(config)
    ChartData(data).apply_to(chart)
    return cast("DraftChart", chart)


@dataclass
class Renderer:
    """Save a picture of each first try.

    Attributes:
        store: Where the runs are.
        images: Where the pictures go.
        build: Turns arguments into a chart. Tests pass a fake.
        report: Where to send progress messages.
    """

    store: ResultStore
    images: Path = IMAGES
    build: Callable[[dict[str, Any]], DraftChart] = build_chart
    report: Callable[[str], None] = field(default=print)

    def draw(self, arguments: dict[str, Any]) -> bytes:
        """Make a draft chart, save it as a PNG and delete it.

        Args:
            arguments: The saved create_chart arguments.

        Returns:
            The PNG.

        Examples:
            >>> Renderer(ResultStore()).draw(arguments)  # doctest: +SKIP
        """
        chart = self.build(arguments)
        try:
            chart.create()
            return bytes(chart.export_png(width=PICTURE_WIDTH, zoom=1))
        finally:
            # Only set once Datawrapper has made this chart.
            chart_id = chart.chart_id
            if chart_id:
                try:
                    chart.delete()
                except DATAWRAPPER_ERRORS:
                    self.report(
                        f"Could not delete draft {chart_id}. Delete it by hand."
                    )
                    raise

    def path(self, result: RunResult) -> Path:
        """Say where a run's picture goes.

        Args:
            result: The run.

        Returns:
            The PNG's path.

        Examples:
            >>> run = RunResult(task_id="1", model="m", try_number=1, library="1")
            >>> Renderer(ResultStore(), Path("i")).path(run).as_posix()
            'i/m/1.png'
        """
        return self.images / result.model / f"{result.task_id}.png"

    def render(self, library: str, again: bool = False) -> int:
        """Draw every first try that has a chart and no picture yet.

        Args:
            library: Which runs to draw.
            again: Whether to redraw pictures that exist.

        Returns:
            How many could not be drawn.

        Examples:
            >>> Renderer(ResultStore()).render("3.0.0rc5")  # doctest: +SKIP
        """
        failed = 0
        for result in self.store.load(library):
            path = self.path(result)
            if result.try_number != 1 or result.accepted is None:
                continue
            if path.exists() and not again:
                continue
            try:
                picture = self.draw(result.accepted)
            # One bad chart should not stop the rest.
            except DATAWRAPPER_ERRORS as error:
                failed += 1
                self.report(f"{result.model} task {result.task_id}: {error}")
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(picture)
            self.report(f"{result.model} task {result.task_id}: saved")
        return failed
