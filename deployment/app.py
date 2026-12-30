"""HTTP server entry point for Kubernetes deployment."""

import os

from mcp.types import LATEST_PROTOCOL_VERSION
from starlette.requests import Request
from starlette.responses import JSONResponse

from datawrapper_mcp.server import mcp
from datawrapper_mcp.sign_in.provider import DatawrapperSignIn
from datawrapper_mcp.sign_in.settings import SignInSettings, SignInSettingsError


@mcp.custom_route("/healthz", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    """Health check endpoint for Kubernetes liveness/readiness probes.

    Args:
        request: The incoming request. Not used.

    Returns:
        A JSON response saying the service is healthy.
    """
    return JSONResponse({"status": "healthy", "service": "datawrapper-mcp"})


@mcp.custom_route("/.well-known/mcp.json", methods=["GET"])
async def well_known_mcp(request: Request) -> JSONResponse:
    """MCP server discovery endpoint (SEP-1960).

    Args:
        request: The incoming request. Not used.

    Returns:
        A JSON response that describes this server to MCP clients.
    """
    return JSONResponse(
        {
            "mcp": {
                # Read from the installed SDK so this never goes stale across upgrades.
                "versions": [LATEST_PROTOCOL_VERSION],
                "endpoint": "/mcp",
                "name": "datawrapper-mcp",
                "description": "Create Datawrapper charts via MCP",
                "capabilities": {
                    "tools": True,
                    "resources": True,
                    "apps": True,
                },
            }
        }
    )


if __name__ == "__main__":
    # Get configuration from environment variables
    host = os.getenv("MCP_SERVER_HOST", "0.0.0.0")  # noqa: S104 - container listens on all interfaces
    port = int(os.getenv("MCP_SERVER_PORT", "8501"))

    # The sign-in page is off unless SIGN_IN_SECRET is set.
    try:
        sign_in = SignInSettings.from_env(os.environ)
    except SignInSettingsError as error:
        raise SystemExit(f"Sign-in is not set up: {error}") from None
    if sign_in:
        mcp.auth = DatawrapperSignIn(sign_in)
        print(f"Sign-in page is on for {sign_in.public_url}")

    # Log server start information
    print(f"Starting datawrapper-mcp on {host}:{port}")
    print(f"Health check available at http://{host}:{port}/healthz")

    # Run with streamable-http transport
    mcp.run(transport="streamable-http", host=host, port=port)
