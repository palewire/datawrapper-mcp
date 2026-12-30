"""The sign-in server that FastMCP runs in front of the tools.

It speaks OAuth, the sign-in standard MCP apps use, and saves nothing to disk.
The only things remembered, in memory, are which one-time codes and refresh
tokens have been used. A restart forgets them.
"""

import hashlib
import secrets
import time
from collections.abc import Callable
from urllib.parse import urlparse

from fastmcp.server.auth.auth import (
    AccessToken,
    OAuthProvider,
    PrivateKeyJWTClientAuthenticator,
    TokenHandler,
    body_limited_cors_endpoint,
    body_limited_endpoint,
)
from fastmcp.server.auth.cimd import ASSERTION_ALGORITHMS, CIMDClientManager
from fastmcp.server.auth.handlers.authorize import AuthorizationHandler
from fastmcp.server.auth.identity_assertion import normalize_resource_url
from fastmcp.server.auth.redirect_validation import build_client_redirect
from mcp.server.auth.handlers.metadata import MetadataHandler
from mcp.server.auth.handlers.register import RegistrationHandler
from mcp.server.auth.provider import (
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.server.auth.routes import (
    build_metadata,
    cors_middleware,
    create_protected_resource_routes,
)
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl, SecretStr
from starlette.routing import Route

from datawrapper_mcp.sign_in.check import TokenCheck, TokenStatus
from datawrapper_mcp.sign_in.page import PAGE_PATH, SignInEndpoint
from datawrapper_mcp.sign_in.redirects import AllowedApps, SignInClient
from datawrapper_mcp.sign_in.sealing import (
    AccessGrant,
    ClientRegistration,
    CodeGrant,
    RefreshGrant,
    Sealer,
    SignInRequest,
)
from datawrapper_mcp.sign_in.settings import SignInSettings
from datawrapper_mcp.sign_in.tokens import SEALED_PREFIX, DatawrapperAccessToken

DAY = 24 * 60 * 60
REGISTRATION_SECONDS = 2 * 365 * DAY
REQUEST_SECONDS = 10 * 60
CODE_SECONDS = 60
ACCESS_SECONDS = 60 * 60
REFRESH_SECONDS = 30 * DAY
CONNECTION_SECONDS = 180 * DAY
REFRESH_GRACE_SECONDS = 60
MAX_REDIRECT_URIS = 10
MAX_REDIRECT_URI_LENGTH = 500
MAX_STATE_LENGTH = 2000
# Apps get no client secret: they prove themselves with PKCE.
PUBLIC_CLIENT = "none"
# Stands in for a token sent in the header, so printing the caller can't show it.
HEADER_STAND_IN = "datawrapper-token-from-header"


class SealedCode(AuthorizationCode):
    """A one-time code, with what was inside it."""

    grant: CodeGrant


class SealedRefreshToken(RefreshToken):
    """A refresh token, with what was inside it."""

    grant: RefreshGrant


class UsedIds:
    """Remembers, in memory, which one-time values have been used."""

    def __init__(self) -> None:
        """Start with nothing used.

        Examples:
            >>> used = UsedIds()
        """
        self._used: dict[str, tuple[float, float]] = {}

    def used_at(self, value_id: str) -> float | None:
        """Say when a value was first used.

        Args:
            value_id: The value's ID.

        Returns:
            The time, or None if it has not been used.

        Examples:
            >>> UsedIds().used_at("a") is None
            True
        """
        entry = self._used.get(value_id)
        return entry[1] if entry else None

    def add(self, value_id: str, *, expires_at: float, now: float) -> None:
        """Record a use, and forget values that have expired anyway.

        Args:
            value_id: The value's ID.
            expires_at: When the value stops working.
            now: The time.

        Examples:
            >>> used = UsedIds()
            >>> used.add("a", expires_at=10, now=1)
            >>> used.used_at("a")
            1
        """
        for old, (expiry, _) in list(self._used.items()):
            if expiry <= now:
                del self._used[old]
        self._used.setdefault(value_id, (expires_at, now))


class DatawrapperSignIn(OAuthProvider):
    """Signs people in with their own Datawrapper token."""

    def __init__(
        self,
        settings: SignInSettings,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        """Set up the sign-in server.

        Args:
            settings: The secret, the public address and any extra apps.
            clock: Returns the time in seconds since 1970.

        Examples:
            >>> mcp.auth = DatawrapperSignIn(settings)  # doctest: +SKIP
        """
        super().__init__(base_url=settings.public_url)
        self.clock = clock
        self.token_check = TokenCheck()
        self.allowed = AllowedApps(extra=settings.extra_apps)
        self.sealer = Sealer(settings.secret)
        self.cimd = CIMDClientManager(default_scope="")
        self._used_codes = UsedIds()
        self._used_refresh_tokens = UsedIds()

    @property
    def audience(self) -> str:
        """The MCP address that everything handed out is made for."""
        return str(self._resource_url or self._get_resource_url("/mcp"))

    @property
    def issuer(self) -> str:
        """This sign-in server's name, exactly as apps see it."""
        return str(self.issuer_url)

    @staticmethod
    def _hash(value: str) -> str:
        """Shorten a value to a fingerprint that can't be turned back.

        Args:
            value: What to fingerprint.

        Returns:
            A hex digest.

        Examples:
            >>> len(DatawrapperSignIn._hash("a"))
            64
        """
        return hashlib.sha256(value.encode()).hexdigest()

    def get_routes(self, mcp_path: str | None = None) -> list[Route]:
        """List the addresses the sign-in server answers.

        Args:
            mcp_path: Where the MCP endpoint is, usually ``/mcp``.

        Returns:
            The routes.

        Examples:
            >>> routes = provider.get_routes("/mcp")  # doctest: +SKIP
        """
        self.set_mcp_path(mcp_path)
        assert self.base_url is not None
        assert self.issuer_url is not None
        assert self._resource_url is not None
        registration = ClientRegistrationOptions(enabled=True)
        metadata = build_metadata(
            self.base_url, None, registration, RevocationOptions()
        )
        metadata.issuer = self.issuer_url
        metadata.token_endpoint_auth_methods_supported = ["none", "private_key_jwt"]
        metadata.token_endpoint_auth_signing_alg_values_supported = sorted(
            ASSERTION_ALGORITHMS
        )
        metadata.client_id_metadata_document_supported = True
        metadata.authorization_response_iss_parameter_supported = True

        authorize = AuthorizationHandler(
            provider=self, base_url=self.base_url, issuer_url=self.issuer_url
        )
        authenticator = PrivateKeyJWTClientAuthenticator(
            provider=self,
            cimd_manager=self.cimd,
            token_endpoint_url=f"{str(self.base_url).rstrip('/')}/token",
        )
        token = TokenHandler(provider=self, client_authenticator=authenticator)
        register = RegistrationHandler(self, options=registration)
        return [
            Route(
                "/.well-known/oauth-authorization-server",
                endpoint=cors_middleware(
                    MetadataHandler(metadata).handle, ["GET", "OPTIONS"]
                ),
                methods=["GET", "OPTIONS"],
            ),
            Route(
                "/authorize",
                endpoint=body_limited_endpoint(authorize.handle),
                methods=["GET", "POST"],
            ),
            Route(
                "/token",
                endpoint=body_limited_cors_endpoint(token.handle, ["POST", "OPTIONS"]),
                methods=["POST", "OPTIONS"],
            ),
            Route(
                "/register",
                endpoint=body_limited_cors_endpoint(
                    register.handle, ["POST", "OPTIONS"]
                ),
                methods=["POST", "OPTIONS"],
            ),
            Route(
                PAGE_PATH,
                endpoint=SignInEndpoint(self).handle,
                methods=["GET", "POST"],
            ),
            *create_protected_resource_routes(
                resource_url=self._resource_url,
                authorization_servers=[self.issuer_url],
            ),
        ]

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        """Register an app by putting its details inside its client ID.

        The object is changed in place, because it is also what gets sent back.

        Args:
            client_info: What the app sent.

        Raises:
            RegistrationError: If none of its return addresses is allowed.

        Examples:
            >>> await provider.register_client(client_info)  # doctest: +SKIP
        """
        uris = [str(uri) for uri in client_info.redirect_uris or []]
        allowed = [
            uri
            for uri in uris
            if len(uri) <= MAX_REDIRECT_URI_LENGTH and self.allowed.allows(uri)
        ][:MAX_REDIRECT_URIS]
        if not allowed:
            raise RegistrationError(
                "invalid_redirect_uri",
                "This server does not know this app, so it can't sign in here. "
                "Whoever runs the server can allow it with SIGN_IN_EXTRA_APPS.",
            )
        client_info.redirect_uris = [AnyUrl(uri) for uri in allowed]
        client_info.client_id = self.sealer.seal(
            ClientRegistration(
                audience=self.audience,
                expires_at=self.clock() + REGISTRATION_SECONDS,
                redirect_uris=allowed,
            )
        )
        client_info.token_endpoint_auth_method = PUBLIC_CLIENT
        client_info.client_secret = None
        client_info.client_secret_expires_at = None
        client_info.grant_types = ["authorization_code", "refresh_token"]

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        """Work out who an app is from its client ID.

        Args:
            client_id: A registration made here, or the web address of the
                app's description of itself.

        Returns:
            The app, or None if the ID can't be trusted.

        Examples:
            >>> client = await provider.get_client(client_id)  # doctest: +SKIP
        """
        grant_types = ["authorization_code", "refresh_token"]
        if self.cimd.is_cimd_client_id(client_id):
            found = await self.cimd.get_client(client_id)
            if found is None:
                return None
            return SignInClient(
                client_id=client_id,
                token_endpoint_auth_method=found.token_endpoint_auth_method,
                grant_types=grant_types,
                cimd_document=found.cimd_document,
                allowed=self.allowed,
            )
        registration = self.sealer.unseal(
            ClientRegistration, client_id, audience=self.audience, now=self.clock()
        )
        if registration is None:
            return None
        return SignInClient(
            client_id=client_id,
            redirect_uris=[AnyUrl(uri) for uri in registration.redirect_uris],
            token_endpoint_auth_method=PUBLIC_CLIENT,
            grant_types=grant_types,
            allowed=self.allowed,
        )

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """Send the person to the sign-in page.

        Args:
            client: The app that is asking.
            params: What it asked for.

        Returns:
            The address of the sign-in page, with the request encrypted in it.

        Raises:
            AuthorizeError: If the app asked for a different server, or sent
                values that are far too long.

        Examples:
            >>> url = await provider.authorize(client, params)  # doctest: +SKIP
        """
        if params.resource and normalize_resource_url(
            str(params.resource)
        ) != normalize_resource_url(self.audience):
            raise AuthorizeError(
                error="invalid_target",
                error_description="Resource does not match this server",
            )
        if (
            len(params.state or "") > MAX_STATE_LENGTH
            or len(params.code_challenge) > 128
        ):
            raise AuthorizeError(
                error="invalid_request", error_description="A value is too long"
            )
        assert client.client_id is not None
        document_host = (
            urlparse(client.client_id).hostname
            if self.cimd.is_cimd_client_id(client.client_id)
            else None
        )
        sealed = self.sealer.seal(
            SignInRequest(
                audience=self.audience,
                expires_at=self.clock() + REQUEST_SECONDS,
                client_hash=self._hash(client.client_id),
                document_host=document_host,
                redirect_uri=str(params.redirect_uri),
                redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
                state=params.state,
                code_challenge=params.code_challenge,
            )
        )
        return f"{str(self.base_url).rstrip('/')}{PAGE_PATH}?request={sealed}"

    def read_request(self, sealed: str) -> SignInRequest | None:
        """Read back the request carried by the sign-in page.

        Args:
            sealed: The encrypted request.

        Returns:
            The request, or None if it can't be used.

        Examples:
            >>> wanted = provider.read_request(sealed)  # doctest: +SKIP
        """
        return self.sealer.unseal(
            SignInRequest, sealed, audience=self.audience, now=self.clock()
        )

    def finish_sign_in(self, wanted: SignInRequest, token: SecretStr) -> str:
        """Make the one-time code that sends the person back to their app.

        Args:
            wanted: What the app asked for.
            token: The person's Datawrapper token, already checked.

        Returns:
            The app's address, with the code.

        Examples:
            >>> url = provider.finish_sign_in(wanted, token)  # doctest: +SKIP
        """
        code = self.sealer.seal(
            CodeGrant(
                audience=self.audience,
                expires_at=self.clock() + CODE_SECONDS,
                client_hash=wanted.client_hash,
                token=token,
                code_id=secrets.token_urlsafe(16),
                redirect_uri=wanted.redirect_uri,
                redirect_uri_provided_explicitly=wanted.redirect_uri_provided_explicitly,
                code_challenge=wanted.code_challenge,
            )
        )
        response = {"code": code}
        if wanted.state is not None:
            response["state"] = wanted.state
        return build_client_redirect(wanted.redirect_uri, response, iss=self.issuer)

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> SealedCode | None:
        """Read a one-time code an app has sent.

        Args:
            client: The app sending it.
            authorization_code: The code.

        Returns:
            The code, or None if it is bad, expired, used or another app's.

        Examples:
            >>> code = await provider.load_authorization_code(
            ...     client, value
            ... )  # doctest: +SKIP
        """
        grant = self.sealer.unseal(
            CodeGrant, authorization_code, audience=self.audience, now=self.clock()
        )
        assert client.client_id is not None
        if (
            grant is None
            or grant.client_hash != self._hash(client.client_id)
            or self._used_codes.used_at(grant.code_id) is not None
        ):
            return None
        return SealedCode(
            code=authorization_code,
            scopes=[],
            expires_at=grant.expires_at,
            client_id=client.client_id,
            code_challenge=grant.code_challenge,
            redirect_uri=AnyUrl(grant.redirect_uri),
            redirect_uri_provided_explicitly=grant.redirect_uri_provided_explicitly,
            grant=grant,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        """Trade a one-time code for tokens.

        Args:
            client: The app.
            authorization_code: The code, as read by load_authorization_code.

        Returns:
            New access and refresh tokens.

        Raises:
            TokenError: If the code has already been used.

        Examples:
            >>> tokens = await provider.exchange_authorization_code(
            ...     client, code
            ... )  # doctest: +SKIP
        """
        assert isinstance(authorization_code, SealedCode)
        grant = authorization_code.grant
        if self._used_codes.used_at(grant.code_id) is not None:
            raise TokenError(
                "invalid_grant", "authorization code has already been used"
            )
        now = self.clock()
        self._used_codes.add(grant.code_id, expires_at=grant.expires_at, now=now)
        return self._issue(grant.client_hash, grant.token, now + CONNECTION_SECONDS)

    def _issue(self, client_hash: str, token: SecretStr, ends_at: float) -> OAuthToken:
        """Make an access token and a refresh token.

        Args:
            client_hash: Fingerprint of the app they are for.
            token: The person's Datawrapper token.
            ends_at: When the whole connection ends.

        Returns:
            The tokens.

        Examples:
            >>> tokens = provider._issue("hash", token, ends_at)  # doctest: +SKIP
        """
        now = self.clock()
        access_expires = min(now + ACCESS_SECONDS, ends_at)
        access = AccessGrant(
            audience=self.audience,
            expires_at=access_expires,
            client_hash=client_hash,
            token=token,
        )
        refresh = RefreshGrant(
            audience=self.audience,
            expires_at=min(now + REFRESH_SECONDS, ends_at),
            client_hash=client_hash,
            token=token,
            refresh_id=secrets.token_urlsafe(16),
            ends_at=ends_at,
        )
        return OAuthToken(
            access_token=self.sealer.seal(access),
            expires_in=max(0, int(access_expires - now)),
            refresh_token=self.sealer.seal(refresh),
        )

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> SealedRefreshToken | None:
        """Read a refresh token an app has sent.

        Args:
            client: The app sending it.
            refresh_token: The token.

        Returns:
            The token, or None if it is bad, expired, another app's, or was
            used more than a minute ago.

        Examples:
            >>> token = await provider.load_refresh_token(
            ...     client, value
            ... )  # doctest: +SKIP
        """
        now = self.clock()
        grant = self.sealer.unseal(
            RefreshGrant, refresh_token, audience=self.audience, now=now
        )
        assert client.client_id is not None
        if grant is None or grant.client_hash != self._hash(client.client_id):
            return None
        used_at = self._used_refresh_tokens.used_at(grant.refresh_id)
        if used_at is not None and now - used_at > REFRESH_GRACE_SECONDS:
            return None
        return SealedRefreshToken(
            token=refresh_token,
            client_id=client.client_id,
            scopes=[],
            expires_at=int(grant.expires_at),
            grant=grant,
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        """Renew a connection, if the Datawrapper token still works.

        Args:
            client: The app.
            refresh_token: The token, as read by load_refresh_token.
            scopes: Always empty.

        Returns:
            New access and refresh tokens.

        Raises:
            TokenError: If Datawrapper no longer accepts the person's token.

        Examples:
            >>> tokens = await provider.exchange_refresh_token(
            ...     client, token, []
            ... )  # doctest: +SKIP
        """
        assert isinstance(refresh_token, SealedRefreshToken)
        grant = refresh_token.grant
        # If Datawrapper can't be reached, carry on: the tools will say so.
        if await self.token_check.check(grant.token) is TokenStatus.REJECTED:
            raise TokenError("invalid_grant", "Datawrapper no longer accepts the token")
        self._used_refresh_tokens.add(
            grant.refresh_id, expires_at=grant.expires_at, now=self.clock()
        )
        return self._issue(grant.client_hash, grant.token, grant.ends_at)

    async def load_access_token(self, token: str) -> AccessToken | None:
        """Check the bearer token on an MCP request.

        A value without this server's prefix is taken to be a Datawrapper token
        sent in the header, which works as it did before sign-in existed.

        Args:
            token: What followed ``Bearer`` in the header.

        Returns:
            Who is calling, or None so the app is told to sign in again.

        Examples:
            >>> caller = await provider.load_access_token(value)  # doctest: +SKIP
        """
        token = token.strip()
        if not token:
            return None
        if token.startswith(SEALED_PREFIX):
            grant = self.sealer.unseal(
                AccessGrant, token, audience=self.audience, now=self.clock()
            )
            if grant is None:
                return None
            return DatawrapperAccessToken(
                token=token,
                client_id=grant.client_hash,
                scopes=[],
                expires_at=int(grant.expires_at),
                subject=self._hash(grant.token.get_secret_value()),
                datawrapper_token=grant.token,
            )
        return DatawrapperAccessToken(
            token=HEADER_STAND_IN,
            client_id="header",
            scopes=[],
            subject=self._hash(token),
            datawrapper_token=SecretStr(token),
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """Do nothing: there is no list of tokens to strike one from.

        A person cuts off access by deleting the token in Datawrapper.

        Args:
            token: Not used.

        Examples:
            >>> await provider.revoke_token(token)  # doctest: +SKIP
        """
