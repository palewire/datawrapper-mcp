"""The real datawrapper-mcp server over standard input, with Datawrapper faked.

Only for the model check. It answers Datawrapper's API the same way the browser
test does, so nothing reaches Datawrapper and no real token is used.
"""

import os
import sys
from pathlib import Path


def fake_datawrapper() -> None:
    """Answer Datawrapper's API calls here, so nothing reaches Datawrapper."""
    import requests

    from tests.browser.fake_datawrapper_server import fake_request

    # Replace any real token before the library that reads it is imported.
    os.environ["DATAWRAPPER_ACCESS_TOKEN"] = "fake-token-for-model-check"
    requests.sessions.Session.request = fake_request


def main() -> None:
    """Serve the MCP server of one copy of this project, with Datawrapper faked.

    Raises:
        RuntimeError: The server was loaded from another copy, so the results
            would be about the wrong code.

    Examples:
        $ python tests/model/fake_server.py .
    """
    # The copy to serve comes first, so its server is the one loaded.
    checkout = Path(sys.argv[1]).resolve()
    sys.path[:0] = [str(checkout), str(Path(__file__).parents[2])]

    fake_datawrapper()

    import datawrapper_mcp
    from datawrapper_mcp.server import mcp

    if not Path(datawrapper_mcp.__file__).is_relative_to(checkout):
        raise RuntimeError(f"Loaded {datawrapper_mcp.__file__}, not {checkout}")

    mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
