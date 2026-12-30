"""The chart server with Datawrapper faked, plus a sealed tool that runs Python.

The model's code runs in a Docker container with no network, which can read the
week's data and write only to this run's folder.

Run as: python chart_server.py CHECKOUT DATA OUT
"""

import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult

IMAGE = "datawrapper-benchmark-python"
SECONDS_ALLOWED = 120
CHARACTERS_SHOWN = 15000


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


def main(checkout: Path, data: Path, out: Path) -> None:
    """Serve the checkout's tools, faking Datawrapper.

    Args:
        checkout: The copy of this project to serve.
        data: The week's files.
        out: Where the model may save files.

    Examples:
        The benchmark starts it for each run::

            main(Path("."), Path("data/2026-01-13"), Path("runs/x"))
    """
    sys.path.insert(0, str(checkout))
    # Imported here so they come from the checkout being served.
    from tests.model.fake_server import fake_datawrapper

    fake_datawrapper()

    from datawrapper_mcp.server import mcp

    sandbox = Sandbox(data.resolve(), out.resolve())
    mcp.add_middleware(KeepFilesInside(sandbox))
    mcp.tool(sandbox.run_python)
    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main(*(Path(argument).resolve() for argument in sys.argv[1:4]))
