"""The settings that switch the sign-in page on."""

from collections.abc import Mapping
from typing import Self
from urllib.parse import urlparse

from fastmcp.server.auth.redirect_validation import UNSAFE_REDIRECT_URI_SCHEMES
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, SecretStr, ValidationError

from datawrapper_mcp.sign_in.redirects import LOOPBACK_HOSTS

MIN_SECRET_LENGTH = 32


class SignInSettingsError(ValueError):
    """A sign-in setting is missing or wrong. The message never shows a value."""


class SignInSettings(BaseModel):
    """What the server needs to know to run the sign-in page.

    Attributes:
        secret: The key everything the server hands out is encrypted with.
        public_url: The address people reach the server at, with no path.
        extra_apps: More return addresses that may use the page.
    """

    model_config = ConfigDict(frozen=True)

    secret: SecretStr
    public_url: AnyHttpUrl
    extra_apps: tuple[str, ...] = ()

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> Self | None:
        """Read the settings from environment variables.

        Args:
            environ: The variables to read, usually ``os.environ``.

        Returns:
            The settings, or None when SIGN_IN_SECRET is not set, which leaves
            the sign-in page off.

        Raises:
            SignInSettingsError: If the secret is set but a setting is wrong.

        Examples:
            >>> SignInSettings.from_env({}) is None
            True
        """
        secret = environ.get("SIGN_IN_SECRET", "")
        if not secret:
            return None
        if len(secret.strip()) < MIN_SECRET_LENGTH:
            raise SignInSettingsError(
                f"SIGN_IN_SECRET must be at least {MIN_SECRET_LENGTH} characters. "
                "Make one with: openssl rand -base64 32"
            )
        extra = environ.get("SIGN_IN_EXTRA_APPS", "").split(",")
        return cls(
            secret=SecretStr(secret.strip()),
            public_url=cls._public_url(environ.get("PUBLIC_URL", "").strip()),
            extra_apps=tuple(cls._extra_app(p.strip()) for p in extra if p.strip()),
        )

    @staticmethod
    def _public_url(value: str) -> AnyHttpUrl:
        """Check the server's public address.

        Args:
            value: The PUBLIC_URL setting.

        Returns:
            The address.

        Raises:
            SignInSettingsError: If it is missing, is not https (http is fine
                for this computer only), or has a path, query or password.

        Examples:
            >>> str(SignInSettings._public_url("https://example.com"))
            'https://example.com/'
        """
        problem = (
            "PUBLIC_URL must be the server's https address with nothing after "
            "the host name, such as https://charts.example.com"
        )
        try:
            url = AnyHttpUrl(value)
        except ValidationError:
            raise SignInSettingsError(problem) from None
        local = (url.host or "").strip("[]") in LOOPBACK_HOSTS
        if url.scheme != "https" and not local:
            raise SignInSettingsError(problem)
        if url.path not in (None, "", "/") or url.query or url.fragment:
            raise SignInSettingsError(problem)
        if url.username or url.password:
            raise SignInSettingsError(problem)
        return url

    @staticmethod
    def _extra_app(pattern: str) -> str:
        """Check one extra return address.

        Args:
            pattern: An address from SIGN_IN_EXTRA_APPS. ``*`` is a wildcard.

        Returns:
            The same pattern.

        Raises:
            SignInSettingsError: If it is not an https or app-link address.

        Examples:
            >>> SignInSettings._extra_app("https://example.com/callback")
            'https://example.com/callback'
        """
        scheme = urlparse(pattern).scheme.lower()
        if not scheme or scheme == "http" or scheme in UNSAFE_REDIRECT_URI_SCHEMES:
            raise SignInSettingsError(
                "Each address in SIGN_IN_EXTRA_APPS must start with https:// or "
                "an app's own link type, such as myapp://"
            )
        return pattern
