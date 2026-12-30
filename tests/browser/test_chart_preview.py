"""Open the chart preview from create_chart in a real MCP Apps host.

Run it with ``make browser-test``. The preview's renderer comes from the
jsDelivr CDN, as it does for users, so this needs an internet connection.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from playwright.sync_api import (
    ConsoleMessage,
    FrameLocator,
    Page,
    Route,
    expect,
    sync_playwright,
)

from tests.browser.fake_datawrapper_server import PNG_WIDTH, SVG, make_png
from tests.integration.conftest import free_port, wait_until_ready

pytestmark = [pytest.mark.browser, pytest.mark.timeout(120)]

ROOT = Path(__file__).resolve().parents[2]
HOST_DIR = ROOT / ".cache" / "mcp-apps-host"
SCREENSHOTS = ROOT / "browser-screenshots"
# The built host page has this address written into it, so it cannot move.
SANDBOX_PORT = 8081
TITLE = "Browser test chart"
CALLER_TOKEN = "fake-token-of-the-person-in-the-browser"


@contextmanager
def server(
    command: list[str], url: str, log: Path, cwd: Path, env: dict[str, str]
) -> Iterator[None]:
    """Run a server while the block runs, and print its output afterwards."""
    with log.open("w") as output:
        process = subprocess.Popen(
            command, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT
        )
        try:
            wait_until_ready(url, timeout=30)
            assert process.poll() is None, f"{command} stopped: {log.read_text()}"
            yield
        finally:
            process.terminate()
            process.wait(timeout=10)
            # pytest only shows this when the test fails.
            print(f"--- {log.name}\n{log.read_text()}")


@pytest.fixture
def host_url(tmp_path: Path) -> Iterator[str]:
    """Start the MCP server and the host, and give the host page's address."""
    if not (HOST_DIR / ".built").exists():
        pytest.fail("The MCP Apps host is not built. Run: make mcp-apps-host")
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", SANDBOX_PORT)) == 0:
            pytest.fail(f"Port {SANDBOX_PORT} is in use, and the host needs it.")
    node = shutil.which("node")
    assert node, "Node.js is not installed"

    mcp_port, host_port = free_port(), free_port()
    mcp_url = f"http://127.0.0.1:{mcp_port}/mcp"
    url = f"http://localhost:{host_port}"
    # Built from nothing, so no real token or setting of yours is passed on.
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    mcp_env = env | {
        "DATAWRAPPER_ACCESS_TOKEN": "fake-token-for-browser-test",
        "FASTMCP_CHECK_FOR_UPDATES": "off",
        # Stops FastMCP reading a .env file in this folder.
        "FASTMCP_ENV_FILE": os.devnull,
    }
    host_env = env | {
        "HOST_PORT": str(host_port),
        "SANDBOX_PORT": str(SANDBOX_PORT),
        "SERVERS": json.dumps([mcp_url]),
    }
    mcp_command = [
        sys.executable,
        "-m",
        "tests.browser.fake_datawrapper_server",
        f"--port={mcp_port}",
        f"--allow-origin={url}",
    ]
    host_command = [node, "--import", "tsx", "examples/basic-host/serve.ts"]

    with server(mcp_command, mcp_url, tmp_path / "mcp.log", ROOT, mcp_env):
        with server(host_command, url, tmp_path / "host.log", HOST_DIR, host_env):
            yield url


def watch_for_problems(page: Page) -> list[str]:
    """Collect blocked content, script errors and failed requests in any frame."""
    problems: list[str] = []

    def on_console(message: ConsoleMessage) -> None:
        # Chromium reports anything the security policy blocks in the console.
        if "Content Security Policy" in message.text:
            problems.append(f"blocked: {message.text}")

    def on_response(response) -> None:
        # The host page has no icon, so the browser's request for one fails.
        if response.status >= 400 and not response.url.endswith("/favicon.ico"):
            problems.append(f"HTTP {response.status}: {response.url}")

    page.on("console", on_console)
    page.on("pageerror", lambda error: problems.append(f"page error: {error}"))
    page.on(
        "requestfailed",
        lambda request: problems.append(f"failed: {request.url} {request.failure}"),
    )
    page.on("response", on_response)
    return problems


def act_like_an_app(route: Route) -> None:
    """Make the example host behave like an app people use, such as Claude.

    It adds a person's own token, which the server requires over HTTP and the
    host has no setting for. It also says the host can show app previews,
    which the host does without saying, and the server only sends a preview to
    those that say so.
    """
    request = route.request
    body = request.post_data
    message = json.loads(body) if body else None
    if isinstance(message, dict) and message.get("method") == "initialize":
        message["params"]["capabilities"]["extensions"] = {
            "io.modelcontextprotocol/ui": {"mimeTypes": ["text/html;profile=mcp-app"]}
        }
        body = json.dumps(message)
    route.continue_(
        headers=request.headers | {"authorization": f"Bearer {CALLER_TOKEN}"},
        post_data=body,
    )


@contextmanager
def open_preview(
    host_url: str, options: str = ""
) -> Iterator[tuple[Page, FrameLocator]]:
    """Create a chart in the host and give the page and the preview inside it."""
    tool_input = {
        "data": [{"fruit": "Apples", "count": 8}, {"fruit": "Pears", "count": 5}],
        "chart_type": "bar",
        "chart_config": {"title": TITLE},
    }
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        problems = watch_for_problems(page)
        page.route("**/mcp", act_like_an_app)
        try:
            page.goto(f"{host_url}/?tool=create_chart&theme=hide{options}")
            # The host fills in the tool's defaults when it picks the tool, so
            # wait for that before typing over them.
            expect(page.locator("select").nth(1)).to_have_value("create_chart")
            page.locator("textarea").fill(json.dumps(tool_input))
            page.get_by_role("button", name="Call Tool").click()

            # The host shows the page in a frame inside a frame.
            preview = page.frame_locator("iframe").frame_locator("iframe")
            image = preview.get_by_role("img", name=TITLE)
            expect(image).to_be_visible(timeout=30_000)
            # A broken image can still be "visible"; only a decoded one has a width.
            expect(image).to_have_js_property("naturalWidth", PNG_WIDTH)
            yield page, preview
            # Let the host finish resizing the frame and late errors show up.
            page.wait_for_timeout(1000)
        finally:
            SCREENSHOTS.mkdir(exist_ok=True)
            name = "chart-preview-downloads.png" if options else "chart-preview.png"
            page.screenshot(path=SCREENSHOTS / name, full_page=True)
            print("--- browser problems", *problems, sep="\n")
            browser.close()

    assert problems == []


def test_preview_without_downloads(host_url: str) -> None:
    """An app that can't save files shows no download buttons, but can publish."""
    with open_preview(host_url) as (page, preview):
        # The buttons would appear a moment after the image.
        page.wait_for_timeout(1000)
        expect(preview.get_by_role("button", name="Download")).to_have_count(0)
        expect(preview.get_by_role("button", name="Publish")).to_be_visible()


def test_preview_downloads_a_file(host_url: str) -> None:
    """The buttons save the file, and explain when the export fails."""
    with open_preview(host_url, "&downloads") as (page, preview):
        pdf = preview.get_by_role("button", name="Download PDF")
        for file_format, contents in [("png", make_png()), ("svg", SVG)]:
            name = f"Download {file_format.upper()}"
            with page.expect_download() as download:
                preview.get_by_role("button", name=name).click()
            file = download.value
            assert file.suggested_filename == f"datawrapper-fake1.{file_format}"
            assert Path(file.path()).read_bytes() == contents
            expect(preview.get_by_role("button", name=name)).to_be_enabled()

        # The fake Datawrapper fails every PDF export.
        pdf.click()
        expect(preview.get_by_text("The PDF couldn't be made")).to_be_visible()
        expect(pdf).to_be_enabled()


def test_publish_button_turns_into_the_link(host_url: str) -> None:
    """Publishing from the preview replaces the button with the live link."""
    with open_preview(host_url) as (_, preview):
        publish = preview.get_by_role("button", name="Publish")
        expect(publish).to_be_enabled()
        publish.click()

        link = preview.get_by_role("link", name="https://datawrapper.dwcdn.net/fake1/")
        expect(link).to_be_visible()
        expect(publish).to_have_count(0)
