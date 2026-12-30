"""The benchmark commands."""

import shutil
from pathlib import Path

import click

from .harnesses import ROOT, Server
from .models import MODELS
from .render import Renderer
from .results import LIBRARY, RESULTS, ResultStore
from .runner import Runner
from .site import SiteBuilder
from .tasks import load_tasks


@click.group()
def cli() -> None:
    """Compare the charts AI models make with this server."""


@cli.command(
    help="Ask models for charts. Uses your accounts; finished runs are skipped."
)
@click.option(
    "--model",
    "model_keys",
    multiple=True,
    type=click.Choice([m.key for m in MODELS]),
    help="Model to ask. Repeat for more. Default: all.",
)
@click.option("--task", "task_ids", multiple=True, help="Task ID. Default: all.")
@click.option("--tries", default=3, show_default=True, help="Tries for each task.")
@click.option("--jobs", default=8, show_default=True, help="Runs at once.")
@click.option(
    "--checkout",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=ROOT,
    help="The copy of this project whose server the models get.",
)
@click.option(
    "--python",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Python that runs the server, to try another library release. "
    "Default: the checkout's .venv.",
)
def run(
    model_keys: tuple[str, ...],
    task_ids: tuple[str, ...],
    tries: int,
    jobs: int,
    checkout: Path,
    python: Path | None,
) -> None:
    """Ask models for charts. Uses your accounts; finished runs are skipped.

    Raises:
        ClickException: A task or command is missing, or some runs failed.
    """
    models = [m for m in MODELS if not model_keys or m.key in model_keys]
    tasks = [t for t in load_tasks() if not task_ids or t.id in task_ids]
    if missing := set(task_ids) - {t.id for t in tasks}:
        raise click.ClickException(f"No such task: {', '.join(sorted(missing))}")
    for command in sorted(
        {"codex" if m.harness == "codex" else "claude" for m in models}
    ):
        if shutil.which(command) is None:
            raise click.ClickException(f"The {command} command is not installed.")
    checkout = checkout.resolve()
    # Not resolved: a virtual environment's Python is a link that must stay one.
    python = python.absolute() if python else checkout / ".venv/bin/python"
    runner = Runner(Server(checkout, python), ResultStore(), jobs, report=click.echo)
    if failed := runner.run(models, tasks, tries):
        raise click.ClickException(f"{failed} runs did not happen. Run it again.")


@cli.command(
    help="Draw first tries with the REAL Datawrapper, then delete the drafts. "
    'Run it with: make run-with-secrets ARGS="python -m benchmarks render"'
)
@click.option("--library", default=LIBRARY, show_default=True, help="Runs to draw.")
@click.option("--again", is_flag=True, help="Redraw pictures that already exist.")
def render(library: str, again: bool) -> None:
    """Draw first tries with the REAL Datawrapper, then delete the drafts.

    Run it with: make run-with-secrets ARGS="python -m benchmarks render"

    Raises:
        ClickException: Some charts could not be drawn.
    """
    if failed := Renderer(ResultStore(RESULTS), report=click.echo).render(
        library, again
    ):
        raise click.ClickException(f"{failed} charts could not be drawn.")


@cli.command()
def docs() -> None:
    """Write the documentation pages. Building the docs does this too."""
    SiteBuilder().build()
    click.echo("Wrote docs/benchmarks")
