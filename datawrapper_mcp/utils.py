"""Utility functions for the Datawrapper MCP server."""

import os
from importlib.metadata import PackageNotFoundError, version

from fastmcp.server.dependencies import get_http_request

UNKNOWN_VERSION = "0+unknown"
"""Version reported when there is no way to tell, as in an unreleased Docker image."""


def server_version() -> str:
    """Look up the installed version of this package.

    FastMCP reports its own version to clients unless told otherwise. This
    gives it ours. The Docker image runs from copied files, not an installed
    package, so there the version comes from ``DATAWRAPPER_MCP_VERSION``, which
    is set when a release's image is built.

    Returns:
        The installed version of datawrapper-mcp, or the one the
        Docker image was built for. ``UNKNOWN_VERSION`` if there is neither.

    Examples:
        >>> isinstance(server_version(), str)
        True
    """
    try:
        return version("datawrapper-mcp")
    except PackageNotFoundError:
        return os.environ.get("DATAWRAPPER_MCP_VERSION") or UNKNOWN_VERSION


def is_hosted() -> bool:
    """Say whether the current request reached this server over HTTP.

    A server reached over HTTP may be shared with strangers, so it must not use
    its operator's Datawrapper token or read files from its own disk. The answer
    is worked out for each request, so there is no setting to forget.

    Returns:
        True during an HTTP request. False over stdio, where the server runs on
        the caller's own computer, and outside a request.

    Examples:
        >>> is_hosted()
        False
    """
    try:
        get_http_request()
    except RuntimeError:
        return False
    return True
