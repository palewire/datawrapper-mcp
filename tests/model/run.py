"""Ask a real model for charts, and count how often its first try is right.

Run it with ``make model-check``. It uses the ``claude`` command and the Claude
account it is signed in to, so each run costs model usage. Datawrapper is faked.
The model gets only this server's tools, and none of your own Claude settings
unless you ask for them with ``--my-settings``.
"""

import json
import os
import shutil
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import click

from .cases import CASES, Case

ROOT = Path(__file__).parents[2]
SERVER = "datawrapper"
PREFIX = f"mcp__{SERVER}__"
AT_ONCE = 4
SECONDS_ALLOWED = 420
"""Long enough for Claude to retry when its connection keeps dropping."""


@dataclass(frozen=True)
class Attempt:
    """What a model did with one request.

    Attributes:
        problem: What was wrong with its first chart, or None if it was right.
        looked_up: Whether it called get_chart_schema before its first chart.
        cost: The price of the run in dollars, as Claude reports it.
        sent: What it sent to create_chart the first time.
    """

    problem: str | None
    looked_up: bool = False
    cost: float = 0
    sent: dict[str, Any] | None = None


class NotRunError(Exception):
    """The model never got to try, so the attempt says nothing about it."""


def read_attempt(case: Case, events: list[dict[str, Any]]) -> Attempt:
    """Score the first chart in what Claude printed.

    Args:
        case: The request that was made.
        events: Claude's ``stream-json`` output, one dict for each line.

    Returns:
        How the model did.

    Raises:
        NotRunError: The server did not start, or Claude itself failed.
    """
    parts = [
        part
        for event in events
        if event.get("type") in ("assistant", "user")
        and isinstance(event["message"]["content"], list)
        for part in event["message"]["content"]
    ]
    end = next((event for event in events if event.get("type") == "result"), {})
    servers = next((e["mcp_servers"] for e in events if "mcp_servers" in e), [])
    if any(server["status"] == "failed" for server in servers):
        raise NotRunError("the chart server did not start")
    calls = [part for part in parts if part.get("type") == "tool_use"]
    names = [call["name"].removeprefix(PREFIX) for call in calls]
    cost = end.get("total_cost_usd", 0)
    if "create_chart" not in names:
        if end.get("is_error", True):
            raise NotRunError(f"Claude stopped early: {end.get('result', 'no answer')}")
        return Attempt("made no chart", cost=cost)

    place = names.index("create_chart")
    call = calls[place]
    looked_up = "get_chart_schema" in names[:place]
    answer = next(
        (part for part in parts if part.get("tool_use_id") == call["id"]), None
    )
    if answer is None:
        raise NotRunError("Claude stopped before the chart was made")
    if answer.get("is_error"):
        return Attempt(
            f"error: {str(answer['content'])[:160]}", looked_up, cost, call["input"]
        )

    arguments = dict(call["input"])
    config = arguments.get("chart_config")
    arguments["chart_config"] = (
        json.loads(config) if isinstance(config, str) else config or {}
    )
    return Attempt(case.problem(arguments), looked_up, cost, arguments)


def claude_environment(environment: dict[str, str]) -> dict[str, str]:
    """Leave out what a Claude session passes to the commands it runs.

    Its settings and sign-in are only for that session, and they stop a second
    ``claude`` from using the account you are signed in to.

    Args:
        environment: The environment of this process.

    Returns:
        The environment to start ``claude`` with.

    Examples:
        >>> claude_environment({"CLAUDECODE": "1", "ANTHROPIC_MODEL": "a", "HOME": "/"})
        {'HOME': '/'}
        >>> claude_environment({"ANTHROPIC_MODEL": "a"})
        {'ANTHROPIC_MODEL': 'a'}
    """
    if "CLAUDECODE" not in environment:
        return environment
    ours = ("CLAUDE", "ANTHROPIC_")
    return {k: v for k, v in environment.items() if not k.startswith(ours)}


def ask(case: Case, model: str, checkout: Path, my_settings: bool) -> Attempt:
    """Give one request to a model that has only this server's tools.

    Args:
        case: The request to make.
        model: The Claude model to ask.
        checkout: The copy of this project whose server the model gets.
        my_settings: Whether to load your own Claude settings.

    Returns:
        How the model did.

    Raises:
        NotRunError: Claude ran out of time or could not start.
    """
    server = {
        "command": str(checkout / ".venv/bin/python"),
        "args": [str(ROOT / "tests/model/fake_server.py"), str(checkout)],
    }
    command = [
        "claude",
        "--print",
        "--output-format=stream-json",
        "--verbose",
        f"--model={model}",
        "--tools=",
        f"--setting-sources={'user' if my_settings else ''}",
        "--strict-mcp-config",
        f"--mcp-config={json.dumps({'mcpServers': {SERVER: server}})}",
        f"--allowedTools=mcp__{SERVER}",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]
    with tempfile.TemporaryDirectory() as empty:
        try:
            done = subprocess.run(
                command,
                input=case.request,
                cwd=empty,
                capture_output=True,
                text=True,
                timeout=SECONDS_ALLOWED,
                check=False,
                env=claude_environment(dict(os.environ)),
            )
        except subprocess.TimeoutExpired as error:
            raise NotRunError("Claude ran out of time") from error
    events = [json.loads(x) for x in done.stdout.splitlines() if x.startswith("{")]
    if not events:
        raise NotRunError(done.stderr.strip()[:200] or "Claude printed nothing")
    return read_attempt(case, events)


@click.command()
@click.option("--model", default="sonnet", show_default=True, help="Claude model.")
@click.option("--tries", default=5, show_default=True, help="Tries for each request.")
@click.option("--only", help="Check just this chart type.")
@click.option(
    "--checkout",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=ROOT,
    help="Another copy of this project to check, to compare the two.",
)
@click.option("--show", is_flag=True, help="Print what was sent for each wrong chart.")
@click.option(
    "--my-settings",
    is_flag=True,
    help="Load your own Claude settings. Needed if your sign-in is kept there. "
    "Your personal instructions may then reach the model too.",
)
def main(
    model: str,
    tries: int,
    only: str | None,
    checkout: Path,
    show: bool,
    my_settings: bool,
) -> None:
    """Ask a real model for charts, and count how often its first try is right."""
    if shutil.which("claude") is None:
        raise click.ClickException("Install Claude Code first: https://claude.com/code")
    cases = [case for case in CASES if only in (None, case.chart_type)]
    if not cases:
        known = ", ".join(case.chart_type for case in CASES)
        raise click.ClickException(f"No request for {only}. There are: {known}")

    def attempt(case: Case) -> Attempt | NotRunError:
        try:
            return ask(case, model, checkout.resolve(), my_settings)
        except NotRunError as error:
            return error

    with ThreadPoolExecutor(AT_ONCE) as pool:
        jobs = {
            c.chart_type: [pool.submit(attempt, c) for _ in range(tries)] for c in cases
        }
        results = {name: [job.result() for job in done] for name, done in jobs.items()}

    click.echo(f"Right on the first try, {model}, {checkout.resolve().name}\n")
    everything: list[Attempt] = []
    failures = 0
    for name, outcomes in results.items():
        tried = [o for o in outcomes if isinstance(o, Attempt)]
        broken = [o for o in outcomes if isinstance(o, NotRunError)]
        everything += tried
        failures += len(broken)
        right = sum(o.problem is None for o in tried)
        looked = sum(o.looked_up for o in tried)
        click.echo(f"{name:<16}{right}/{len(tried)}   looked up the type: {looked}")
        for problem, count in Counter(o.problem for o in tried if o.problem).items():
            click.echo(f"    {count}x {problem}")
        for wrong in [o.sent for o in tried if show and o.problem and o.sent]:
            click.echo(f"      sent {json.dumps(wrong, ensure_ascii=False)}")
        for problem, count in Counter(str(o) for o in broken).items():
            click.echo(f"    {count}x not counted, {problem}")
    right = sum(o.problem is None for o in everything)
    cost = sum(o.cost for o in everything)
    click.echo(f"\n{'All':<16}{right}/{len(everything)}   usage: about ${cost:.2f}")
    if failures:
        raise click.ClickException(
            f"{failures} tries say nothing about the model. If you aren't signed in, "
            "run 'claude auth login', or add --my-settings if your sign-in is there."
        )


if __name__ == "__main__":
    main()
