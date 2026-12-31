"""Ask a model for a chart, giving it only the chart server's tools.

Two ways in: the ``claude`` command and the ``codex`` command. Neither loads
your own instructions, plugins or other tools, and Datawrapper is faked.
"""

import asyncio
import json
import os
import re
import tempfile
import time
import tomllib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Any
from urllib.parse import urlsplit

ROOT = Path(__file__).parents[1]
SERVER = "datawrapper"
PREFIX = f"mcp__{SERVER}__"
SECONDS_ALLOWED = 1500
CREATED = re.compile(r"created \(ID: (\w+)\)")
# Only these reach the commands from your shell, so no stray token or setting does.
DATAWRAPPER_VARIABLE = "DATAWRAPPER_ACCESS_TOKEN"
KEPT = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "TMPDIR", "LANG", "LC_ALL", "TERM")


class NotRunError(Exception):
    """The model never got to try, so the attempt says nothing about it."""


@dataclass(frozen=True)
class Call:
    """One use of one of the server's tools.

    Attributes:
        name: The tool.
        arguments: What the model sent.
        error: The error that came back, or None.
        made: The ID of the chart the call created, or None.
    """

    name: str
    arguments: dict[str, Any]
    error: str | None = None
    made: str | None = None


def created_id(answer: object) -> str | None:
    """Find the ID in create_chart's reply.

    Args:
        answer: The reply, in whatever shape the command printed it.

    Returns:
        The ID, or None if the reply does not announce a new chart.

    Examples:
        >>> created_id("Chart 'x' created (ID: ab1CD). Edit: ...")
        'ab1CD'
    """
    found = CREATED.search(str(answer))
    return str(found.group(1)) if found else None


@dataclass
class Transcript:
    """What a model did.

    Attributes:
        calls: Its tool calls, in order.
        reply: Its final words.
        finished: Whether it got to the end.
        failure: Why it did not, if known.
        model_id: The exact model name, when reported.
        cost_usd: Price, when reported.
        input_tokens: Tokens read, when reported.
        output_tokens: Tokens written, when reported.
        seconds: How long it took.
    """

    calls: list[Call] = field(default_factory=list)
    reply: str = ""
    finished: bool = False
    failure: str = ""
    model_id: str | None = None
    cost_usd: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    seconds: float = 0


@dataclass(frozen=True)
class Server:
    """The chart server for one run, with its data and output folders.

    Attributes:
        data: The week's data files, which the model may only read.
        out: The folder the model may write to.
        checkout: The copy of this project whose server the model gets.
        python: The Python that runs it.
        drafts: When set, the server draws with the REAL Datawrapper, so the
            model sees its chart, and lists the drafts it makes in this file.
            When None, Datawrapper is faked.
        plain: Whether to serve the server as it is, with no tool for running
            code and nothing changed in its replies.
    """

    data: Path
    out: Path
    checkout: Path = ROOT
    python: Path = ROOT / ".venv/bin/python"
    drafts: Path | None = None
    plain: bool = False

    @property
    def command(self) -> dict[str, Any]:
        """Say how to start the server with Datawrapper faked.

        Returns:
            The command and its arguments.

        Examples:
            >>> Server(Path("d"), Path("o"), python=Path("/a/py")).command["command"]
            '/a/py'
        """
        script = Path(__file__).with_name("chart_server.py")
        args = [str(script), str(self.checkout), str(self.data), str(self.out)]
        if self.drafts:
            args.append(str(self.drafts))
        if self.plain:
            args.append("--plain")
        return {"command": str(self.python), "args": args}

    @property
    def secrets(self) -> dict[str, str]:
        """Say what the server needs from your environment.

        Returns:
            The Datawrapper token when drawing for real, otherwise nothing.

        Raises:
            NotRunError: Drawing for real with no token set.

        Examples:
            >>> Server(Path("d"), Path("o")).secrets
            {}
        """
        if not self.drafts:
            return {}
        token = os.environ.get(DATAWRAPPER_VARIABLE)
        if not token:
            raise NotRunError("no Datawrapper token is set")
        return {DATAWRAPPER_VARIABLE: token}


def shell_environment() -> dict[str, str]:
    """Keep only the harmless parts of this process's environment.

    Returns:
        The variables named in ``KEPT``.

    Examples:
        >>> set(shell_environment()) <= set(KEPT)
        True
    """
    return {name: os.environ[name] for name in KEPT if name in os.environ}


def json_lines(text: str) -> list[dict[str, Any]]:
    r"""Read the lines of JSON a command printed.

    Args:
        text: What it printed, maybe cut off part way.

    Returns:
        The lines that can be read.

    Examples:
        >>> json_lines('{"a": 1}\nnoise\n{"b"')
        [{'a': 1}]
    """
    found = []
    for line in text.splitlines():
        if line.startswith("{"):
            try:
                found.append(json.loads(line))
            except ValueError:
                continue
    return found


@dataclass(frozen=True)
class Finished:
    """How a program ended.

    Attributes:
        stdout: What it printed.
        stderr: Its error messages.
        returncode: Its exit code.
        timed_out: Whether it was stopped for taking too long.
    """

    stdout: str
    stderr: str
    returncode: int
    timed_out: bool = False


def run_program(
    command: list[str],
    seconds: float | None = None,
    text: str = "",
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> Finished:
    r"""Run a program with a list of arguments, never through a shell.

    Args:
        command: The program and its arguments.
        seconds: How long to allow.
        text: What to type into it.
        cwd: The folder to run it in.
        env: Its environment, instead of this process's.

    Returns:
        How it ended, with what it printed up to then.

    Examples:
        >>> import sys
        >>> run_program([sys.executable, "-c", "print(input())"], text="hi").stdout
        'hi\n'
    """

    async def run(out: IO[bytes], errors: IO[bytes]) -> tuple[int, bool]:
        process = await asyncio.create_subprocess_exec(
            *command,
            stdin=asyncio.subprocess.PIPE,
            stdout=out,
            stderr=errors,
            cwd=cwd,
            env=env,
        )
        try:
            await asyncio.wait_for(process.communicate(text.encode()), seconds)
        except TimeoutError:
            process.kill()
            return await process.wait(), True
        return await process.wait(), False

    # Printing to files keeps what was said before a program is stopped.
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as errors:
        code, timed_out = asyncio.run(run(out, errors))
        out.seek(0)
        errors.seek(0)
        return Finished(
            out.read().decode("utf-8", "replace"),
            errors.read().decode("utf-8", "replace"),
            code,
            timed_out,
        )


class Harness(ABC):
    """One command that can put a request to a model."""

    seconds_allowed = SECONDS_ALLOWED

    @abstractmethod
    def command(
        self, model: str, server: Server, home: Path
    ) -> tuple[list[str], dict[str, str]]:
        """Say what to run.

        Args:
            model: The model's name.
            server: The server to give it.
            home: An empty folder for this run's settings.

        Returns:
            The command and its environment.
        """

    @abstractmethod
    def read(self, events: list[dict[str, Any]]) -> Transcript:
        """Read what the command printed.

        Args:
            events: One dict for each line of JSON.

        Returns:
            What the model did.
        """

    def ask(self, request: str, model: str, server: Server) -> Transcript:
        """Give one request to a model.

        Args:
            request: What to ask.
            model: The model's name.
            server: The server to give it.

        Returns:
            What the model did.

        Raises:
            NotRunError: The command could not start, failed or ran out of
                time, so the try says nothing about the model.

        Examples:
            >>> ClaudeHarness().ask("Hi", "haiku", server)  # doctest: +SKIP
        """
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder) / "home"
            work = Path(folder) / "work"
            home.mkdir()
            work.mkdir()
            command, environment = self.command(model, server, home)
            started = time.monotonic()
            done = run_program(
                command, self.seconds_allowed, request, cwd=work, env=environment
            )
            seconds = time.monotonic() - started
        transcript = self.read(json_lines(done.stdout))
        transcript.seconds = round(seconds, 1)
        if done.timed_out:
            raise NotRunError("ran out of time")
        if not transcript.finished:
            raise NotRunError((transcript.failure or done.stderr.strip())[-300:])
        return transcript


class ClaudeHarness(Harness):
    """Claude models, through the ``claude`` command."""

    def __init__(self, settings: Path | None = None) -> None:
        """Remember where the sign-in details are.

        Args:
            settings: Your Claude settings file. Only its ``ANTHROPIC_`` values
                are used, which say how to reach the models.

        Examples:
            >>> ClaudeHarness(Path("settings.json")).settings.name
            'settings.json'
        """
        self.settings = settings or Path.home() / ".claude/settings.json"

    def sign_in(self) -> dict[str, str]:
        """Read how to reach the models, and nothing else.

        Returns:
            The ``ANTHROPIC_`` environment variables in your settings, if any.

        Examples:
            >>> ClaudeHarness(Path("nowhere")).sign_in()
            {}
        """
        if not self.settings.is_file():
            return {}
        values = json.loads(self.settings.read_text("utf-8")).get("env", {})
        return {k: v for k, v in values.items() if k.startswith("ANTHROPIC_")}

    def environment(self, model: str, home: Path) -> dict[str, str]:
        """Build the environment for ``claude``.

        Args:
            model: The model's name.
            home: An empty folder for this run's settings.

        Returns:
            The environment.

        Examples:
            >>> env = ClaudeHarness(Path("x")).environment("haiku", Path("h"))
            >>> "CLAUDE_CONFIG_DIR" in env
            False
        """
        sign_in = self.sign_in()
        environment = shell_environment() | sign_in
        environment["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        environment["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
        # A fresh settings folder also hides a sign-in kept by Claude Code itself.
        if sign_in:
            environment["CLAUDE_CONFIG_DIR"] = str(home)
        return environment

    def command(
        self, model: str, server: Server, home: Path
    ) -> tuple[list[str], dict[str, str]]:
        """Say how to run ``claude``.

        Args:
            model: The model's name.
            server: The server to give it.
            home: An empty folder for this run's settings.

        Returns:
            The command and its environment.

        Examples:
            >>> server = Server(Path("d"), Path("o"))
            >>> command, _ = ClaudeHarness(Path("x")).command("m", server, Path("h"))
            >>> command[0]
            'claude'
        """
        servers = json.dumps({"mcpServers": {SERVER: server.command}})
        command = [
            "claude",
            "--print",
            "--output-format=stream-json",
            "--verbose",
            f"--model={model}",
            "--tools=",
            "--setting-sources=",
            "--strict-mcp-config",
            f"--mcp-config={servers}",
            f"--allowedTools=mcp__{SERVER}",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]
        return command, self.environment(model, home) | server.secrets

    def read(self, events: list[dict[str, Any]]) -> Transcript:
        """Read ``claude``'s stream of events.

        Args:
            events: One dict for each line.

        Returns:
            What the model did.

        Raises:
            NotRunError: The chart server did not start.

        Examples:
            >>> ClaudeHarness().read([]).finished
            False
        """
        parts = [
            part
            for event in events
            if event.get("type") in ("assistant", "user")
            and isinstance(event["message"]["content"], list)
            for part in event["message"]["content"]
        ]
        first = next((e for e in events if "mcp_servers" in e), {})
        if any(s["status"] == "failed" for s in first.get("mcp_servers", [])):
            raise NotRunError("the chart server did not start")
        end = next((e for e in events if e.get("type") == "result"), {})
        results = {p["tool_use_id"]: p for p in parts if p.get("type") == "tool_result"}
        calls = []
        for part in parts:
            answer = results.get(part.get("id"))
            if part.get("type") != "tool_use" or answer is None:
                continue
            error = str(answer["content"])[:500] if answer.get("is_error") else None
            name = part["name"].removeprefix(PREFIX)
            made = created_id(answer["content"]) if name == "create_chart" else None
            calls.append(Call(name, part["input"], error, made))
        usage = end.get("usage", {})
        read = sum(
            usage.get(k, 0)
            for k in (
                "input_tokens",
                "cache_creation_input_tokens",
                "cache_read_input_tokens",
            )
        )
        finished = bool(end) and not end.get("is_error", True)
        return Transcript(
            calls=calls,
            reply=str(end.get("result", "")) if finished else "",
            finished=finished,
            failure="" if finished else str(end.get("result", "")),
            model_id=first.get("model"),
            cost_usd=end.get("total_cost_usd"),
            input_tokens=read or None,
            output_tokens=usage.get("output_tokens"),
        )


def toml(table: dict[str, Any], name: str = "") -> str:
    """Write a dict as TOML, for Codex's settings file.

    Args:
        table: Strings, numbers, true or false, lists and nested dicts.
        name: The table's full name, for nested calls.

    Returns:
        The TOML text.

    Examples:
        >>> print(toml({"a": "x", "b": {"c": True}}), end="")
        a = "x"
        [b]
        c = true
    """
    # JSON writes strings, numbers, true, false and lists the way TOML does.
    lines = [
        f"{key} = {json.dumps(value)}\n"
        for key, value in table.items()
        if not isinstance(value, dict)
    ]
    for key, value in table.items():
        if isinstance(value, dict):
            full = f"{name}.{key}" if name else key
            inner = toml(value, full)
            header = "" if inner.startswith("[") else f"[{full}]\n"
            lines.append(header + inner)
    return "".join(lines)


# Everything Codex could offer a model besides the server's own tools.
CODEX_OFF = (
    "shell_tool",
    "unified_exec",
    "apps",
    "plugins",
    "remote_plugin",
    "multi_agent",
    "goals",
    "image_generation",
    "browser_use",
    "computer_use",
    "in_app_browser",
    "tool_suggest",
    "hooks",
    "shell_snapshot",
    "workspace_dependencies",
    "skill_mcp_dependency_install",
    "sleep_tool",
    "view_image",
)


# Changes to Codex's description of a model that take away its own tools.
CODEX_NO_TOOLS: dict[str, Any] = {
    "shell_type": "disabled",
    "tool_mode": "direct",
    "apply_patch_tool_type": None,
    "multi_agent_version": "disabled",
    "experimental_supported_tools": [],
    # Images let a model see its chart. The tool that opens files is off above.
    "input_modalities": ["text", "image"],
    "supports_search_tool": False,
}


class CodexHarness(Harness):
    """OpenAI models, through ``codex exec``."""

    def __init__(self, config: Path | None = None) -> None:
        """Remember where your Codex settings are.

        Args:
            config: Your Codex settings file. Only the model provider is read
                from it.

        Examples:
            >>> CodexHarness(Path("config.toml")).config.name
            'config.toml'
        """
        self.config = config or Path.home() / ".codex/config.toml"

    def provider(self) -> tuple[str, dict[str, Any]] | None:
        """Read how to reach the models.

        Returns:
            The provider's name and settings, or None to use Codex's own.

        Examples:
            >>> CodexHarness(Path("nowhere")).provider() is None
            True
        """
        if not self.config.is_file():
            return None
        settings = tomllib.loads(self.config.read_text("utf-8"))
        name = settings.get("model_provider")
        if name is None:
            return None
        return name, settings["model_providers"][name]

    def catalog(self, model: str) -> dict[str, Any] | None:
        """Describe the model to Codex as one with no tools of its own.

        Codex's newest models come with a shell, file editing, helper agents and
        a JavaScript sandbox that the settings file cannot turn off. This takes
        Codex's own description of the model and removes them.

        Args:
            model: The model's name.

        Returns:
            A model catalog holding just this model, or None if Codex does not
            list it.

        Raises:
            NotRunError: Codex could not list its models.

        Examples:
            >>> CodexHarness().catalog("gpt-6.2-sol")  # doctest: +SKIP
        """
        done = run_program(["codex", "debug", "models"])
        if done.returncode:
            raise NotRunError("Codex could not list its models.")
        for entry in json.loads(done.stdout)["models"]:
            if entry["slug"] == model:
                return {"models": [entry | CODEX_NO_TOOLS]}
        return None

    def settings(self, model: str, server: Server) -> dict[str, Any]:
        """Build the settings file for one run.

        Args:
            model: The model's name.
            server: The server to give it.

        Returns:
            The settings: the provider, the chart server, and nothing personal.

        Examples:
            >>> server = Server(Path("d"), Path("o"))
            >>> CodexHarness(Path("x")).settings("m", server)["web_search"]
            'disabled'
        """
        settings: dict[str, Any] = {
            "model": model,
            "approval_policy": "never",
            "sandbox_mode": "read-only",
            "web_search": "disabled",
            "project_doc_max_bytes": 0,
            "features": dict.fromkeys(CODEX_OFF, False),
            "skills": {"bundled": {"enabled": False}, "include_instructions": False},
            "mcp_servers": {
                SERVER: server.command
                | {
                    "default_tools_approval_mode": "approve",
                    "startup_timeout_sec": 60,
                    "required": True,
                }
            },
        }
        if server.drafts:
            # Codex passes the server only the variables named here.
            settings["mcp_servers"][SERVER]["env_vars"] = [DATAWRAPPER_VARIABLE]
        provider = self.provider()
        if provider:
            name, values = provider
            settings["model_provider"] = name
            settings["model_providers"] = {name: values}
        return settings

    def command(
        self, model: str, server: Server, home: Path
    ) -> tuple[list[str], dict[str, str]]:
        """Say how to run ``codex``, with a settings folder of its own.

        Args:
            model: The model's name.
            server: The server to give it.
            home: An empty folder for this run's settings.

        Returns:
            The command and its environment.

        Examples:
            >>> import tempfile
            >>> server = Server(Path("d"), Path("o"))
            >>> with tempfile.TemporaryDirectory() as folder:
            ...     _, env = CodexHarness(Path("x")).command(
            ...         "m", server, Path(folder)
            ...     )  # doctest: +SKIP
        """
        settings = self.settings(model, server)
        catalog = self.catalog(model)
        if catalog:
            path = home / "models.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            settings["model_catalog_json"] = str(path)
        (home / "config.toml").write_text(toml(settings), encoding="utf-8")
        environment = shell_environment() | {"CODEX_HOME": str(home)} | server.secrets
        # The provider's sign-in script may read a token from your shell.
        if self.provider():
            for name, value in os.environ.items():
                if name.endswith("_GATEWAY_TOKEN"):
                    environment[name] = value
        command = [
            "codex",
            "exec",
            "--json",
            "--ephemeral",
            "--skip-git-repo-check",
            "-",
        ]
        return command, environment

    def read(self, events: list[dict[str, Any]]) -> Transcript:
        """Read ``codex exec --json`` events.

        Args:
            events: One dict for each line.

        Returns:
            What the model did.

        Examples:
            >>> CodexHarness().read([{"type": "turn.completed"}]).finished
            True
        """
        transcript = Transcript()
        for event in events:
            item = event.get("item", {})
            if event.get("type") == "item.completed":
                if item.get("type") == "agent_message":
                    transcript.reply = item.get("text", "")
                elif item.get("type") == "mcp_tool_call":
                    transcript.calls.append(self._call(item))
            elif event.get("type") == "turn.completed":
                usage = event.get("usage", {})
                transcript.finished = True
                transcript.input_tokens = usage.get("input_tokens")
                transcript.output_tokens = usage.get("output_tokens")
            elif event.get("type") in ("turn.failed", "error"):
                detail = event.get("error", event)
                transcript.failure = self._hide(str(detail.get("message", detail)))
        return transcript

    def _call(self, item: dict[str, Any]) -> Call:
        """Read one tool call.

        Args:
            item: The finished item.

        Returns:
            The call.

        Examples:
            >>> CodexHarness()._call({"tool": "a", "status": "completed"}).name
            'a'
        """
        result = item.get("result") or {}
        error = item.get("error")
        failed = item.get("status") == "failed" or result.get("is_error")
        failed = failed or result.get("isError")
        message = None
        if failed or error:
            message = str(error or result.get("content") or "failed")[:500]
        arguments = item.get("arguments") or {}
        if isinstance(arguments, str):
            arguments = json.loads(arguments)
        tool = item.get("tool", "")
        made = created_id(result) if tool == "create_chart" else None
        return Call(tool, arguments, message, made)

    def _hide(self, text: str) -> str:
        """Take the provider's address and name out of an error message.

        Args:
            text: The message.

        Returns:
            The message without them.

        Examples:
            >>> CodexHarness(Path("nowhere"))._hide("oops")
            'oops'
        """
        provider = self.provider()
        if not provider:
            return text
        _, values = provider
        address = values.get("base_url", "")
        for secret in (address, urlsplit(address).hostname):
            if secret:
                text = text.replace(secret, "(provider)")
        if name := values.get("name"):
            text = re.sub(rf"\b{re.escape(name)}\b", "(provider)", text)
        return text


HARNESSES: dict[str, type[Harness]] = {
    "claude": ClaudeHarness,
    "codex": CodexHarness,
}
