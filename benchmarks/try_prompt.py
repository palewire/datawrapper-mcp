"""Give one prompt to a real model and keep the picture of what it makes."""

import json
import socket
import ssl
import tempfile
import threading
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .harnesses import (
    HARNESSES,
    Call,
    ClaudeHarness,
    Harness,
    NotRunError,
    Server,
    Transcript,
)
from .models import Model
from .render import DATAWRAPPER_ERRORS
from .runner import RUNS, delete_draft, draft_picture

TRIES = RUNS / "try"
SECONDS_ALLOWED = 180


def check_address(url: str, seconds: float = 8) -> None:
    """Fail quickly when the model's address cannot be reached.

    Without this, ``claude`` retries for minutes and says nothing. The address
    is never shown.

    Args:
        url: Where the model is reached. An address that is not https is not
            checked.
        seconds: How long to wait.

    Raises:
        NotRunError: No secure connection could be made.

    Examples:
        >>> check_address("")
    """
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return
    try:
        address = (parts.hostname, parts.port or 443)
        context = ssl.create_default_context()
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        with socket.create_connection(address, seconds) as raw:
            with context.wrap_socket(raw, server_hostname=parts.hostname):
                return
    except OSError as error:
        raise NotRunError(
            "Can't reach the model address in your Claude settings. Check your "
            "VPN or network."
        ) from error


@dataclass
class PromptTry:
    """One real model turn with this checkout's server.

    The model makes real, unpublished drafts, which are deleted afterwards.

    Attributes:
        model: The model to ask.
        folder: Where the pictures go.
        keep: Whether to leave the drafts in your Datawrapper account.
        attempts: How many times to try when the model cannot be reached.
        report: Where to send progress messages.
        harness: How to reach the model. Tests pass a fake.
        picture: Draws one draft. Tests pass a fake.
        delete: Deletes one draft. Tests pass a fake.
        beat: Seconds between "still waiting" messages.
    """

    model: Model
    folder: Path = TRIES
    keep: bool = False
    attempts: int = 2
    report: Callable[[str], None] = print
    harness: Harness | None = None
    picture: Callable[[str], bytes] = draft_picture
    delete: Callable[[str], None] = delete_draft
    beat: float = 15
    drafts: list[str] = field(default_factory=list)

    def run(self, prompt: str) -> Path | None:
        """Ask the model, show what it did and save its chart.

        Args:
            prompt: What to ask.

        Returns:
            The picture of the last chart it made, or None if it made none.

        Examples:
            >>> PromptTry(MODELS[1]).run("Chart this")  # doctest: +SKIP
        """
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            listed = root / "drafts"
            server = Server(root, root, drafts=listed, plain=True)
            try:
                transcript = self._ask(prompt, server)
                return self._show(transcript)
            finally:
                if listed.is_file():
                    self.drafts = listed.read_text("utf-8").split()
                self._clean()

    def _ask(self, prompt: str, server: Server) -> Transcript:
        """Ask the model, trying again when it cannot be reached.

        Args:
            prompt: What to ask.
            server: The server to give it.

        Returns:
            What the model did.

        Raises:
            NotRunError: Every attempt failed.

        Examples:
            >>> PromptTry(MODELS[1])._ask("Hi", server)  # doctest: +SKIP
        """
        harness = self.harness or HARNESSES[self.model.harness]()
        harness.seconds_allowed = SECONDS_ALLOWED
        if isinstance(harness, ClaudeHarness):
            check_address(harness.sign_in().get("ANTHROPIC_BASE_URL", ""))
        for attempt in range(1, self.attempts + 1):
            self.report(f"Asking {self.model.label}, attempt {attempt}...")
            try:
                with self._heartbeat():
                    return harness.ask(prompt, self.model.name, server)
            except NotRunError as error:
                self.report(f"That did not run: {error}")
                if attempt == self.attempts:
                    raise
        raise NotRunError("no attempts were allowed")

    @contextmanager
    def _heartbeat(self) -> Generator[None]:
        """Say now and then that the model is still working.

        Yields:
            Nothing. Messages stop when the block ends.

        Examples:
            >>> from .models import MODELS
            >>> with PromptTry(MODELS[1])._heartbeat():
            ...     pass
        """
        done = threading.Event()
        started = time.monotonic()

        def beat() -> None:
            while not done.wait(self.beat):
                self.report(f"Still waiting, {time.monotonic() - started:.0f}s")

        thread = threading.Thread(target=beat, daemon=True)
        thread.start()
        try:
            yield
        finally:
            done.set()
            thread.join()

    def _show(self, transcript: Transcript) -> Path | None:
        """Print what the model did and save the picture.

        Args:
            transcript: What the model did.

        Returns:
            The picture, or None if the model made no chart.

        Examples:
            >>> from .models import MODELS
            >>> PromptTry(MODELS[1])._show(Transcript()) is None
            no chart was made
            True
        """
        for call in transcript.calls:
            self.report(self._describe(call))
        if transcript.reply:
            self.report(f"\nThe model said:\n{transcript.reply}\n")
        charts = [
            call.made or call.arguments.get("chart_id")
            for call in transcript.calls
            if call.name in ("create_chart", "update_chart") and call.error is None
        ]
        if not charts or not charts[-1]:
            self.report("no chart was made")
            return None
        path = self.folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{self.model.key}.png"
        png = self.picture(str(charts[-1]))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
        self.report(f"Picture: {path}")
        return path

    @staticmethod
    def _describe(call: Call) -> str:
        """Write one tool call on a line or two.

        Args:
            call: The call.

        Returns:
            The tool, what was sent and any error.

        Examples:
            >>> PromptTry._describe(Call("get_guide", {"name": "data"}))
            'get_guide {"name": "data"}'
        """
        shown = {k: v for k, v in call.arguments.items() if k != "access_token"}
        line = f"{call.name} {json.dumps(shown, ensure_ascii=False)}"
        return f"{line}\n  error: {call.error}" if call.error else line

    def _clean(self) -> None:
        """Delete the drafts, or say which were kept.

        Examples:
            >>> from .models import MODELS
            >>> PromptTry(MODELS[1])._clean()
        """
        for chart_id in self.drafts:
            edit = f"https://app.datawrapper.de/edit/{chart_id}/visualize"
            if self.keep:
                self.report(f"Kept draft: {edit}")
                continue
            try:
                self.delete(chart_id)
            except DATAWRAPPER_ERRORS:
                self.report(f"Could not delete a draft. Delete it by hand: {edit}")
