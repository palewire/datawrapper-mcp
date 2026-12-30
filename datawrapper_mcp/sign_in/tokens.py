"""What the server knows about the caller of a signed-in request."""

from fastmcp.server.auth.auth import AccessToken
from pydantic import Field, SecretStr

SEALED_PREFIX = "dwmcp_"
"""Start of everything this server encrypts and hands out."""


class DatawrapperAccessToken(AccessToken):
    """An access token that also carries the caller's Datawrapper token.

    The extra field is left out of dumps and hidden in printed values, and is
    never put in ``claims``.

    Attributes:
        datawrapper_token: The caller's own Datawrapper API token.
    """

    datawrapper_token: SecretStr = Field(exclude=True)
