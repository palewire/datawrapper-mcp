"""Encrypt the values the server hands to apps, and read them back.

The server keeps no database. Everything it needs to remember travels with the
app, encrypted, so the app can neither read it nor change it. Each kind of
value has its own key, so one kind can never be passed off as another.
"""

import base64
from typing import Any, ClassVar, TypeVar

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pydantic import (
    BaseModel,
    ConfigDict,
    SecretStr,
    SerializationInfo,
    ValidationError,
    field_serializer,
)

from datawrapper_mcp.sign_in.tokens import SEALED_PREFIX

MAX_SEALED_LENGTH = 16_000


class Sealed(BaseModel):
    """What every encrypted value holds.

    Attributes:
        audience: The MCP address the value was made for.
        expires_at: When it stops working, in seconds since 1970.
    """

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    kind: ClassVar[str]
    # Every prefix starts with SEALED_PREFIX, so no sealed value can be taken
    # for a Datawrapper token sent in the header.
    prefix: ClassVar[str]

    audience: str
    expires_at: float


class ClientRegistration(Sealed):
    """An app's registration. It is the app's client ID."""

    kind = "client"
    prefix = f"{SEALED_PREFIX}c_"

    redirect_uris: list[str]


class SignInRequest(Sealed):
    """What an app asked for, carried to the sign-in page and back."""

    kind = "request"
    prefix = f"{SEALED_PREFIX}q_"

    client_hash: str
    document_host: str | None
    redirect_uri: str
    redirect_uri_provided_explicitly: bool
    state: str | None
    code_challenge: str


class TokenHolder(Sealed):
    """A value that carries a Datawrapper token."""

    client_hash: str
    token: SecretStr

    @field_serializer("token", when_used="json")
    def _reveal_to_seal(self, token: SecretStr, info: SerializationInfo) -> str:
        """Write out the real token only when about to encrypt it.

        Args:
            token: The hidden token.
            info: How the model is being dumped.

        Returns:
            The token when sealing, and stars otherwise.

        Examples:
            >>> holder = TokenHolder(
            ...     audience="a", expires_at=0, client_hash="c", token="secret"
            ... )
            >>> "secret" in holder.model_dump_json()
            False
        """
        sealing = bool(info.context and info.context.get("sealing"))
        return token.get_secret_value() if sealing else str(token)


class CodeGrant(TokenHolder):
    """The one-time code an app trades for tokens."""

    kind = "code"
    prefix = f"{SEALED_PREFIX}a_"

    code_id: str
    redirect_uri: str
    redirect_uri_provided_explicitly: bool
    code_challenge: str


class AccessGrant(TokenHolder):
    """An access token."""

    kind = "access"
    prefix = SEALED_PREFIX


class RefreshGrant(TokenHolder):
    """A refresh token.

    Attributes:
        refresh_id: Names this refresh token, so it can be used only once.
        ends_at: When the whole connection ends, however often it is renewed.
    """

    kind = "refresh"
    prefix = f"{SEALED_PREFIX}r_"

    refresh_id: str
    ends_at: float


SealedT = TypeVar("SealedT", bound=Sealed)


class Sealer:
    """Encrypts and decrypts with keys made from the server's one secret."""

    def __init__(self, secret: SecretStr) -> None:
        """Keep the secret to make keys from.

        Args:
            secret: The server's SIGN_IN_SECRET.

        Examples:
            >>> sealer = Sealer(SecretStr("x" * 32))
        """
        self._secret = secret
        self._keys: dict[str, Fernet] = {}

    def _key(self, kind: str) -> Fernet:
        """Make, once, the key for one kind of value.

        Args:
            kind: The kind of value.

        Returns:
            The cipher for that kind.

        Examples:
            >>> cipher = Sealer(SecretStr("x" * 32))._key("code")
        """
        if kind not in self._keys:
            derived = HKDF(
                algorithm=hashes.SHA256(),
                length=32,
                salt=None,
                info=f"datawrapper-mcp sign-in {kind}".encode(),
            ).derive(self._secret.get_secret_value().encode())
            self._keys[kind] = Fernet(base64.urlsafe_b64encode(derived))
        return self._keys[kind]

    def seal(self, value: Sealed) -> str:
        """Encrypt a value.

        Args:
            value: What to encrypt.

        Returns:
            The encrypted text, with the prefix for its kind.

        Examples:
            >>> sealer = Sealer(SecretStr("x" * 32))
            >>> value = ClientRegistration(audience="a", expires_at=9, redirect_uris=[])
            >>> sealer.seal(value).startswith("dwmcp_c_")
            True
        """
        context: dict[str, Any] = {"sealing": True}
        data = value.model_dump_json(context=context).encode()
        return value.prefix + self._key(value.kind).encrypt(data).decode()

    def unseal(
        self, model: type[SealedT], sealed: str, *, audience: str, now: float
    ) -> SealedT | None:
        """Decrypt a value and check it can be used here and now.

        Args:
            model: The kind of value expected.
            sealed: The encrypted text.
            audience: This server's MCP address.
            now: The time, in seconds since 1970.

        Returns:
            The value, or None if it can't be read, is another kind, was made
            for another address or has expired. Nothing about it is logged.

        Examples:
            >>> sealer = Sealer(SecretStr("x" * 32))
            >>> sealer.unseal(CodeGrant, "junk", audience="a", now=0) is None
            True
        """
        if len(sealed) > MAX_SEALED_LENGTH or not sealed.startswith(model.prefix):
            return None
        try:
            data = self._key(model.kind).decrypt(sealed.removeprefix(model.prefix))
            value = model.model_validate_json(data)
        except (InvalidToken, ValidationError, ValueError, TypeError):
            return None
        if value.audience != audience or value.expires_at <= now:
            return None
        return value
