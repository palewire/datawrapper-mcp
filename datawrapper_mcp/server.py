"""Main MCP server implementation for Datawrapper chart creation.

The tools themselves live in the ``tools`` package, one module per topic.
"""

import os

from fastmcp import FastMCP

from .icon import server_icon
from .local_token import LocalTokenMiddleware
from .middleware import (
    BearerTokenMiddleware,
    ErrorHandlingMiddleware,
    RateLimitingMiddleware,
    TimingMiddleware,
)
from .tools import account, charts, discovery, folders, preview_buttons
from .utils import server_version

# Tools that take an ``access_token`` argument, which the bearer token fills in.
TOKEN_TOOLS = frozenset(
    {
        "create_chart",
        "publish_chart",
        "get_chart",
        "update_chart",
        "delete_chart",
        "export_chart",
        "download_chart",
        "publish_for_preview",
        "check_datawrapper_connection",
        "duplicate_chart",
        "list_folders",
        "create_folder",
        "move_chart",
        "search_charts",
    }
)

# Order matters: the first entry is outermost (runs first on the way in, last
# on the way out), so ErrorHandlingMiddleware wraps everything below it,
# BearerTokenMiddleware injects the token before RateLimitingMiddleware keys
# off it, LocalTokenMiddleware asks for a token when a server on someone's own
# computer has none, and TimingMiddleware sits innermost to time the tool call alone.
mcp = FastMCP(
    "datawrapper-mcp",
    # Report our own version to clients, not FastMCP's.
    version=server_version(),
    icons=[server_icon()],
    # Lets whoever installs the server hand the model house-style guidance
    # (e.g. required custom fields, naming conventions) without any code
    # change here — the MCP client folds this into the model's context.
    instructions=os.environ.get("DATAWRAPPER_MCP_INSTRUCTIONS"),
    middleware=[
        ErrorHandlingMiddleware(),
        BearerTokenMiddleware(inject_for=TOKEN_TOOLS),
        RateLimitingMiddleware(max_calls=200, period=60),
        LocalTokenMiddleware(tools=TOKEN_TOOLS),
        TimingMiddleware(),
    ],
)

# The order here is the order clients list the tools in.
for module in (discovery, account, charts, preview_buttons, folders):
    module.register(mcp)


def main() -> None:  # pragma: no cover - trivial stdio entry point
    """Run the MCP server with stdio transport."""
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
