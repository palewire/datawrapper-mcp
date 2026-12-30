"""The real datawrapper-mcp server over standard input, with Datawrapper faked.

Only for the model check. It answers Datawrapper's API the same way the browser
test does, so nothing reaches Datawrapper and no real token is used.
"""

import os
import sys
from pathlib import Path

# Last on the path, so the server comes from the checkout being checked.
sys.path.append(str(Path(__file__).parents[2]))

import requests

from tests.browser.fake_datawrapper_server import fake_request


def main() -> None:
    """Serve the MCP server with Datawrapper faked.

    Examples:
        $ python tests/model/fake_server.py
    """
    # Replace any real token before the library that reads it is imported.
    os.environ["DATAWRAPPER_ACCESS_TOKEN"] = "fake-token-for-model-check"
    requests.sessions.Session.request = fake_request

    from datawrapper_mcp.server import mcp

    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
