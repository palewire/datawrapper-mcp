"""The chart server with Datawrapper faked, plus a sealed tool that runs Python.

The model's code runs in a Docker container with no network, which can read the
week's data and write only to this run's folder.

Given a DRAFTS file, it uses the REAL Datawrapper so the model can see its
chart. It then limits the model to drafts it made itself, and lists them there
so they can be deleted.

Run as: python chart_server.py CHECKOUT DATA OUT [DRAFTS]
"""

import os
import sys
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult

IMAGE = "datawrapper-benchmark-python"
SECONDS_ALLOWED = 120
CHARACTERS_SHOWN = 15000
# The only tools a model may use on a real account.
DRAFT_TOOLS = frozenset(
    {
        "run_python",
        "get_chart_schema",
        "get_guide",
        "create_chart",
        "update_chart",
        "get_chart",
    }
)


@dataclass(frozen=True)
class Sandbox:
    """The folders one run may use.

    Attributes:
        data: The week's files, read only.
        out: Where the model may save files.
    """

    data: Path
    out: Path

    def allows(self, data: object) -> bool:
        """Say whether a chart may be made from this ``data`` argument.

        Rows written out in the call are fine. A file path must be inside one
        of the two folders, after following links.

        Args:
            data: The argument.

        Returns:
            Whether it is allowed.

        Examples:
            >>> Sandbox(Path("/d"), Path("/o")).allows("/etc/hosts")
            False
            >>> Sandbox(Path("/d"), Path("/o")).allows("[]")
            True
        """
        if not isinstance(data, str) or data.lstrip().startswith(("[", "{", '"')):
            return True
        path = Path(data).resolve()
        return any(path.is_relative_to(f.resolve()) for f in (self.data, self.out))

    def command(self, name: str) -> list[str]:
        """Say how to start the sealed container.

        Args:
            name: The container's name.

        Returns:
            The docker command, which reads the program from its input.

        Examples:
            >>> "--network=none" in Sandbox(Path("/d"), Path("/o")).command("x")
            True
        """
        return [
            "docker",
            "run",
            "--rm",
            "-i",
            f"--name={name}",
            "--network=none",
            "--memory=2g",
            "--cpus=2",
            "--pids-limit=256",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--tmpfs=/tmp",
            f"--user={os.getuid()}:{os.getgid()}",
            f"--volume={self.data}:{self.data}:ro",
            f"--volume={self.out}:{self.out}",
            f"--workdir={self.out}",
            IMAGE,
            "python",
            "-",
        ]

    def run_python(self, code: str) -> str:
        """Run Python code to explore the data. pandas and numpy are installed.

        Each call starts a fresh interpreter with no internet. Print what you
        want to see. Files you save in the output folder stay between calls.

        Args:
            code: The program.

        Returns:
            What it printed, including any errors.
        """
        # Imported here because the server runs this file as a script.
        from benchmarks.harnesses import run_program

        name = f"benchmark-{uuid.uuid4().hex[:12]}"
        done = run_program(self.command(name), SECONDS_ALLOWED, code)
        if done.timed_out:
            run_program(["docker", "kill", name])
            return f"Stopped: the code ran for more than {SECONDS_ALLOWED} seconds."
        printed = done.stdout + done.stderr
        if len(printed) > CHARACTERS_SHOWN:
            return printed[:CHARACTERS_SHOWN] + "\n... (cut off)"
        return printed or "(nothing printed)"


class KeepFilesInside(Middleware):
    """Stop a chart from reading files outside this run's folders."""

    def __init__(self, sandbox: Sandbox) -> None:
        """Remember the folders.

        Args:
            sandbox: The run's folders.

        Examples:
            >>> KeepFilesInside(Sandbox(Path("d"), Path("o"))).sandbox.data
            PosixPath('d')
        """
        self.sandbox = sandbox

    async def on_call_tool(
        self, context: MiddlewareContext, call_next: CallNext
    ) -> ToolResult:
        """Check the ``data`` argument of every call.

        Args:
            context: The call.
            call_next: What runs the tool.

        Returns:
            What the tool returns.

        Raises:
            ToolError: The data names a file outside the run's folders.

        Examples:
            The server calls this on its own::

                await middleware.on_call_tool(context, call_next)
        """
        arguments = context.message.arguments or {}
        if not self.sandbox.allows(arguments.get("data")):
            raise ToolError(
                f"Data files must be in {self.sandbox.out} or {self.sandbox.data}."
            )
        return cast("ToolResult", await call_next(context))


class DraftsOnly(Middleware):
    """Keep a model on a real account to drafts it made itself."""

    def __init__(self, drafts: Path) -> None:
        """Remember where to list the drafts.

        Args:
            drafts: The file. It must be somewhere the model cannot write.

        Examples:
            >>> DraftsOnly(Path("d")).made
            set()
        """
        self.drafts = drafts
        self.made: set[str] = set()

    def refusal(self, tool: str, arguments: dict[str, object]) -> str | None:
        """Say why a call is not allowed.

        Args:
            tool: The tool.
            arguments: What the model sent.

        Returns:
            The reason, or None if the call is allowed.

        Examples:
            >>> DraftsOnly(Path("d")).refusal("delete_chart", {})
            'delete_chart is turned off here.'
            >>> DraftsOnly(Path("d")).refusal("get_chart", {"chart_id": "abc"})
            'You can only work on charts you created in this task.'
        """
        if tool not in DRAFT_TOOLS:
            return f"{tool} is turned off here."
        if (
            tool in ("get_chart", "update_chart")
            and arguments.get("chart_id") not in self.made
        ):
            return "You can only work on charts you created in this task."
        config = str(arguments.get("chart_config", ""))
        if arguments.get("folder") or "folder_id" in config or "organization" in config:
            return "Charts cannot be put in folders or teams here."
        return None

    async def on_call_tool(
        self, context: MiddlewareContext, call_next: CallNext
    ) -> ToolResult:
        """Check each call, and note each draft made.

        Args:
            context: The call.
            call_next: What runs the tool.

        Returns:
            What the tool returns.

        Raises:
            ToolError: The call is not allowed.

        Examples:
            The server calls this on its own::

                await middleware.on_call_tool(context, call_next)
        """
        arguments = context.message.arguments or {}
        # Only the token the benchmark was started with is ever used.
        arguments.pop("access_token", None)
        if reason := self.refusal(context.message.name, arguments):
            raise ToolError(reason)
        return cast("ToolResult", await call_next(context))

    def note(self, chart_id: str) -> None:
        """List a chart as a draft this model made.

        Args:
            chart_id: The ID Datawrapper gave the new chart.

        Examples:
            >>> import tempfile
            >>> with tempfile.TemporaryDirectory() as folder:
            ...     guard = DraftsOnly(Path(folder, "drafts"))
            ...     guard.note("abc12")
            ...     guard.made
            {'abc12'}
        """
        self.made.add(chart_id)
        with self.drafts.open("a", encoding="utf-8") as listed:
            listed.write(f"{chart_id}\n")


def record_new_charts(note: Callable[[str], None]) -> None:
    """Report the ID of every chart the library creates from now on.

    The ID comes from the chart object, never from a reply's words. A reply
    repeats the chart's title, which the model writes and could use to pass off
    an existing chart as its own draft.

    Args:
        note: Called with each new chart's ID.

    Examples:
        The benchmark's server calls this once, before serving::

            record_new_charts(DraftsOnly(Path("drafts")).note)
    """
    from datawrapper.charts.base import BaseChart

    create = cast("Callable[..., BaseChart]", BaseChart.create)

    def create_and_note(chart: BaseChart, *args: object, **kwargs: object) -> BaseChart:
        """Create the chart, then report its ID.

        Args:
            chart: The chart to create.
            *args: Passed to the library.
            **kwargs: Passed to the library.

        Returns:
            What the library returns.

        Examples:
            It takes the place of the library's method::

                chart.create()
        """
        # A config may arrive with an ID already filled in, which is not ours.
        before = chart.chart_id
        try:
            return create(chart, *args, **kwargs)
        finally:
            if chart.chart_id and chart.chart_id != before:
                note(chart.chart_id)

    BaseChart.create = cast("Any", create_and_note)


class TextAndPicture(Middleware):
    """Send models the reply's words and picture, not the app preview.

    Claude Code and Codex hand a model a reply's structured content in place of
    its text and picture. This server puts its app preview there, so without
    this the model gets the picture only as a long run of characters.
    """

    async def on_call_tool(
        self, context: MiddlewareContext, call_next: CallNext
    ) -> ToolResult:
        """Drop the app preview from a reply that has other content.

        Args:
            context: The call.
            call_next: What runs the tool.

        Returns:
            The reply's content.

        Examples:
            The server calls this on its own::

                await middleware.on_call_tool(context, call_next)
        """
        result = cast("ToolResult", await call_next(context))
        if context.message.name not in ("create_chart", "update_chart"):
            return result
        return ToolResult(content=result.content)


def main(
    checkout: Path,
    data: Path,
    out: Path,
    drafts: Path | None = None,
    plain: bool = False,
) -> None:
    """Serve the checkout's tools, faking Datawrapper unless drafts are listed.

    Args:
        checkout: The copy of this project to serve.
        data: The week's files.
        out: Where the model may save files.
        drafts: When set, use the real Datawrapper and list the drafts here.
        plain: Leave out the code tool and the changes to replies.

    Examples:
        The benchmark starts it for each run::

            main(Path("."), Path("data/2026-01-13"), Path("runs/x"))
    """
    sys.path.insert(0, str(checkout))
    # Imported here so they come from the checkout being served.
    from benchmarks.fake_datawrapper import fake_datawrapper

    if drafts is None:
        fake_datawrapper()

    from datawrapper_mcp.server import mcp

    sandbox = Sandbox(data.resolve(), out.resolve())
    mcp.add_middleware(KeepFilesInside(sandbox))
    if drafts is not None:
        guard = DraftsOnly(drafts)
        record_new_charts(guard.note)
        mcp.add_middleware(guard)
    if not plain:
        mcp.add_middleware(TextAndPicture())
        mcp.tool(sandbox.run_python)
    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    arguments = [a for a in sys.argv[1:] if a != "--plain"]
    main(
        *(Path(argument).resolve() for argument in arguments),
        plain="--plain" in sys.argv,
    )
