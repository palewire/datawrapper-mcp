"""The real datawrapper-mcp server, with Datawrapper's own API faked.

Only for the browser test. Everything from the tool call down to the HTTP
request is the real code; the request is answered here, so nothing reaches
Datawrapper and no real token is used.
"""

import json
import os
import struct
import zlib
from typing import Any
from urllib.parse import urlsplit

import click
import requests
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg"><text>Zürich 東京 €</text></svg>'.encode()
)
PNG_WIDTH = 600
PNG_HEIGHT = 400


def make_png() -> bytes:
    """Draw a small bar chart as a PNG of PNG_WIDTH by PNG_HEIGHT pixels.

    Returns:
        The PNG file.

    Examples:
        >>> make_png()[:4]
        b'\\x89PNG'
    """
    white, blue = b"\xff\xff\xff", b"\x1d\x81\xa2"
    bar_widths = [520, 390, 260]
    rows = b""
    for y in range(PNG_HEIGHT):
        bar, offset = divmod(y - 50, 110)
        width = bar_widths[bar] if 0 <= bar < 3 and offset < 80 else 0
        # Each row starts with a zero byte, which means "stored as plain pixels".
        rows += b"\x00" + white * 40 + blue * width + white * (PNG_WIDTH - 40 - width)

    def chunk(kind: bytes, data: bytes) -> bytes:
        checksum = struct.pack(">I", zlib.crc32(kind + data))
        return struct.pack(">I", len(data)) + kind + data + checksum

    # 8 bits per colour, colour type 2 (red, green, blue).
    header = struct.pack(">IIBBBBB", PNG_WIDTH, PNG_HEIGHT, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def fake_request(
    session: requests.Session, method: str, url: str, **kwargs: Any
) -> requests.Response:
    """Answer the requests that creating and exporting a chart send to Datawrapper.

    This stands in for ``requests.Session.request``, which every ``requests``
    call goes through, so no request can leave this process that way.

    Args:
        session: The session making the request. Not used.
        method: The HTTP method.
        url: The address asked for.
        **kwargs: Headers, body and so on. Not used.

    Returns:
        The made-up response.

    Raises:
        RuntimeError: The request is not one this fake knows about.

    Examples:
        >>> url = "https://api.datawrapper.de/v3/charts"
        >>> fake_request(requests.Session(), "post", url).json()
        {'id': 'fake1'}
    """
    path = urlsplit(url).path
    response = requests.Response()
    response.url = url
    response.status_code = 200
    match method.upper(), path:
        case "POST", "/v3/charts":
            response.headers["content-type"] = "application/json"
            response._content = json.dumps({"id": "fake1"}).encode()
        case "PUT", "/v3/charts/fake1/data":
            response.status_code = 204
            response._content = b""
        case "GET", "/v3/charts/fake1/export/png":
            response.headers["content-type"] = "image/png"
            response._content = make_png()
        case "GET", "/v3/charts/fake1":
            response.headers["content-type"] = "application/json"
            response._content = json.dumps(
                {"id": "fake1", "type": "d3-bars", "title": "Fake", "metadata": {}}
            ).encode()
        case "GET", "/v3/charts/fake1/data":
            response.headers["content-type"] = "text/csv"
            response._content = b"fruit,count\nApples,8\n"
        case "POST", "/v3/charts/fake1/publish":
            response.headers["content-type"] = "application/json"
            response._content = json.dumps({"data": {"id": "fake1"}}).encode()
        case "GET", "/v3/charts/fake1/export/svg":
            response.headers["content-type"] = "image/svg+xml"
            response._content = SVG
        case "GET", "/v3/charts/fake1/export/pdf":
            # Lets the test see what happens when an export fails.
            response.status_code = 500
            response._content = b"Server broke"
        case _:
            raise RuntimeError(f"The fake Datawrapper API has no {method} {url}")
    return response


@click.command()
@click.option("--port", type=int, required=True, help="Port to listen on.")
@click.option("--allow-origin", required=True, help="Address of the host page.")
def main(port: int, allow_origin: str) -> None:
    """Serve the MCP server over HTTP with Datawrapper faked.

    Args:
        port: Port to listen on.
        allow_origin: Address of the host page, which the browser lets call
            this server from another port.

    Examples:
        $ python -m tests.browser.fake_datawrapper_server --port 8000 \
            --allow-origin http://localhost:8080
    """
    # Replace any real token before the library that reads it is imported.
    os.environ["DATAWRAPPER_ACCESS_TOKEN"] = "fake-token-for-browser-test"
    requests.sessions.Session.request = fake_request

    from datawrapper_mcp.server import mcp

    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=port,
        middleware=[
            Middleware(
                CORSMiddleware,
                allow_origins=[allow_origin],
                allow_methods=["*"],
                allow_headers=["*"],
                expose_headers=["mcp-session-id"],
            )
        ],
    )


if __name__ == "__main__":
    main()
