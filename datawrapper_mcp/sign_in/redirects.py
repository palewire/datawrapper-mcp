"""Which apps may use the sign-in page, judged by where they ask to be sent."""

from urllib.parse import urlparse

from fastmcp.server.auth.cimd import CIMDDocument
from fastmcp.server.auth.redirect_validation import matches_allowed_pattern
from mcp.shared.auth import InvalidRedirectUriError, OAuthClientInformationFull
from pydantic import AnyUrl, BaseModel, ConfigDict, Field

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
"""Host names that always mean the computer the browser is running on."""

KNOWN_APPS = (
    "https://claude.ai/api/mcp/auth_callback",
    "https://claude.com/api/mcp/auth_callback",
    "https://chatgpt.com/connector_platform_oauth_redirect",
    "https://chatgpt.com/connector/oauth/*",
    "https://vscode.dev/redirect",
    "https://insiders.vscode.dev/redirect",
    "cursor://anysphere.cursor-mcp/oauth/callback",
)


def is_loopback_redirect(uri: str) -> bool:
    """Say whether a return address points at the person's own computer.

    Args:
        uri: The return address.

    Returns:
        True for a plain http address on localhost, on any port.

    Examples:
        >>> is_loopback_redirect("http://127.0.0.1:5000/callback")
        True
        >>> is_loopback_redirect("http://localhost@evil.example/callback")
        False
    """
    parsed = urlparse(uri)
    return (
        parsed.scheme == "http"
        and parsed.hostname in LOOPBACK_HOSTS
        and parsed.username is None
        and parsed.password is None
        and not parsed.fragment
        and "\\" not in parsed.netloc
    )


class AllowedApps(BaseModel):
    """The return addresses this server is willing to send people to.

    Attributes:
        extra: Addresses the operator added. ``*`` is a wildcard.
    """

    model_config = ConfigDict(frozen=True)

    extra: tuple[str, ...] = ()

    def allows(self, uri: str) -> bool:
        """Say whether a return address is on the list.

        Args:
            uri: The return address.

        Returns:
            True for a known app, an app on the person's own computer, or an
            address the operator added.

        Examples:
            >>> AllowedApps().allows("https://claude.ai/api/mcp/auth_callback")
            True
            >>> AllowedApps().allows("https://evil.example/callback")
            False
        """
        if is_loopback_redirect(uri):
            return True
        return any(
            matches_allowed_pattern(uri, pattern)
            for pattern in (*KNOWN_APPS, *self.extra)
        )


class SignInClient(OAuthClientInformationFull):
    """An app that wants to connect.

    A return address must pass two checks: the app listed it itself, and this
    server allows it.

    Attributes:
        allowed: The server's list of return addresses.
        cimd_document: The app's published description of itself, when its ID
            is the web address of one.
    """

    allowed: AllowedApps = Field(exclude=True)
    cimd_document: CIMDDocument | None = Field(default=None, exclude=True)

    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        """Check where the app asks for the person to be sent.

        Args:
            redirect_uri: The address in the request, or None if it gave none.

        Returns:
            The address to use.

        Raises:
            InvalidRedirectUriError: If the address can't be worked out, the
                app did not list it, or this server does not allow it.

        Examples:
            >>> client = SignInClient(
            ...     client_id="a",
            ...     redirect_uris=["http://localhost/cb"],
            ...     allowed=AllowedApps(),
            ... )
            >>> str(client.validate_redirect_uri(AnyUrl("http://localhost:81/cb")))
            'http://localhost:81/cb'
        """
        listed = (
            self.cimd_document.redirect_uris
            if self.cimd_document
            else [str(uri) for uri in self.redirect_uris or []]
        )
        if redirect_uri is None:
            if len(listed) != 1 or "*" in listed[0]:
                raise InvalidRedirectUriError("The app must say where to return to.")
            redirect_uri = AnyUrl(listed[0])
        uri = str(redirect_uri)
        if not any(self._is_listed(uri, entry) for entry in listed):
            raise InvalidRedirectUriError(
                "The app asked to return to an address it did not register."
            )
        if not self.allowed.allows(uri):
            raise InvalidRedirectUriError(
                "This server does not know the app that is asking, so it will not "
                "send you there. Whoever runs the server can allow it with "
                "SIGN_IN_EXTRA_APPS."
            )
        return redirect_uri

    def _is_listed(self, uri: str, entry: str) -> bool:
        """Compare a return address with one the app listed.

        Args:
            uri: The address in the request.
            entry: An address the app listed.

        Returns:
            True when they match. An app on the person's own computer may use
            a different port each time.

        Examples:
            >>> client = SignInClient(client_id="a", allowed=AllowedApps())
            >>> client._is_listed("http://localhost:5/a", "http://localhost/a")
            True
        """
        if uri == entry:
            return True
        if self.cimd_document and matches_allowed_pattern(uri, entry):
            return True
        if not (is_loopback_redirect(uri) and is_loopback_redirect(entry)):
            return False
        asked, listed = urlparse(uri), urlparse(entry)
        return (asked.hostname, asked.path or "/", asked.query) == (
            listed.hostname,
            listed.path or "/",
            listed.query,
        )

    def validate_scope(self, requested_scope: str | None) -> list[str] | None:
        """Accept any request for permissions, and grant none.

        What a connection can do is set by the Datawrapper token the person
        pastes, so an app that asks for scopes anyway is not turned away.

        Args:
            requested_scope: The scopes the app asked for.

        Returns:
            None, meaning no scopes.

        Examples:
            >>> SignInClient(client_id="a", allowed=AllowedApps()).validate_scope("x")
        """
        del requested_scope  # Named to match the parent class, but not needed.
        return None
