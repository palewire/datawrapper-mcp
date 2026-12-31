"""The benchmark commands."""

import shutil
from pathlib import Path

import click

from .chart_server import IMAGE
from .harnesses import NotRunError, run_program
from .models import MODELS
from .render import Renderer
from .results import ResultStore
from .runner import RUNS, Runner
from .site import SiteBuilder
from .tasks import load_tasks
from .try_prompt import PromptTry

REVIEWED = RUNS / "review"


@click.group()
def cli() -> None:
    """Compare the charts AI models make with this server."""


@cli.command(
    help="Ask models for charts. Needs Docker and uses your accounts; finished "
    "runs are skipped."
)
@click.option(
    "--model",
    "model_keys",
    multiple=True,
    type=click.Choice([m.key for m in MODELS]),
    help="Model to ask. Repeat for more. Default: all.",
)
@click.option("--week", "weeks", multiple=True, help="Week's date. Default: all.")
@click.option("--jobs", default=6, show_default=True, help="Runs at once.")
@click.option(
    "--review",
    is_flag=True,
    help="Show models REAL previews of their charts and ask them to check them. "
    "Needs your Datawrapper token. Results are kept apart, in benchmarks/runs.",
)
def run(
    model_keys: tuple[str, ...], weeks: tuple[str, ...], jobs: int, review: bool
) -> None:
    """Ask models for charts.

    Raises:
        ClickException: A week or command is missing, or some runs failed.
    """
    models = [m for m in MODELS if not model_keys or m.key in model_keys]
    tasks = [t for t in load_tasks() if not weeks or t.id in weeks]
    if missing := set(weeks) - {t.id for t in tasks}:
        raise click.ClickException(f"No such week: {', '.join(sorted(missing))}")
    harnesses = {"codex" if m.harness == "codex" else "claude" for m in models}
    for command in sorted(harnesses | {"docker"}):
        if shutil.which(command) is None:
            raise click.ClickException(f"The {command} command is not installed.")
    folder = Path(__file__).parent
    built = run_program(["docker", "build", "-q", "-t", IMAGE, str(folder)])
    if built.returncode:
        raise click.ClickException(built.stderr.strip()[-500:])
    runner = Runner(ResultStore(), jobs, report=click.echo)
    if review:
        runner = Runner(
            ResultStore(REVIEWED / "results"),
            jobs,
            runs=REVIEWED,
            report=click.echo,
            review=True,
        )
    if failed := runner.run(models, tasks):
        raise click.ClickException(f"{failed} runs did not happen. Run it again.")


@cli.command(
    help="Draw the charts with the REAL Datawrapper, then delete the drafts. "
    'Run it with: make run-with-secrets ARGS="python -m benchmarks render"'
)
@click.option("--again", is_flag=True, help="Redraw pictures that already exist.")
@click.option("--review", is_flag=True, help="Draw the --review runs instead.")
def render(again: bool, review: bool) -> None:
    """Draw the charts with the REAL Datawrapper, then delete the drafts.

    Raises:
        ClickException: Some charts could not be drawn.
    """
    renderer = Renderer(ResultStore(), report=click.echo)
    if review:
        store = ResultStore(REVIEWED / "results")
        renderer = Renderer(store, REVIEWED / "images", report=click.echo)
    if failed := renderer.render(again):
        raise click.ClickException(f"{failed} charts could not be drawn.")


@cli.command(
    "try",
    help="Give one prompt to a real model and save a picture of its chart. Uses "
    "your accounts. Run it with: make try ARGS='\"your prompt\"'",
)
@click.argument("prompt")
@click.option(
    "--model",
    "model_key",
    default="sonnet",
    show_default=True,
    type=click.Choice([m.key for m in MODELS]),
)
@click.option("--keep", is_flag=True, help="Leave the draft in your account.")
def try_prompt(prompt: str, model_key: str, keep: bool) -> None:
    """Give one prompt to a real model.

    Raises:
        ClickException: The model's command is missing, or the model could not
            be reached.
    """
    model = next(m for m in MODELS if m.key == model_key)
    command = "codex" if model.harness == "codex" else "claude"
    if shutil.which(command) is None:
        raise click.ClickException(f"The {command} command is not installed.")
    try:
        PromptTry(model, keep=keep, report=click.echo).run(prompt)
    except NotRunError as error:
        raise click.ClickException(f"The model never ran: {error}") from error


@cli.command()
def docs() -> None:
    """Write the documentation pages. Building the docs does this too."""
    SiteBuilder().build()
    click.echo("Wrote docs/benchmarks")
