"""Utility functions for the Datawrapper MCP server."""

from importlib.metadata import PackageNotFoundError, version

UNKNOWN_VERSION = "0+unknown"
"""Version reported when the package is not installed, as in our Docker image."""


def server_version() -> str:
    """Look up the installed version of this package.

    FastMCP reports its own version to clients unless told otherwise. This
    gives it ours. The Docker image runs from copied files, not an installed
    package, so there the lookup fails and the fallback is used.

    Returns:
        The installed version of datawrapper-mcp, or ``UNKNOWN_VERSION`` if the
        package is not installed.

    Examples:
        >>> isinstance(server_version(), str)
        True
    """
    try:
        return version("datawrapper-mcp")
    except PackageNotFoundError:
        return UNKNOWN_VERSION
