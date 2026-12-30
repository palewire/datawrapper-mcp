"""Ask Datawrapper whether a token works."""

import asyncio
from enum import Enum

from datawrapper import Datawrapper
from datawrapper.exceptions import FailedRequestError
from pydantic import SecretStr

CHARTS_URL = "https://api.datawrapper.de/v3/charts"
TIMEOUT_SECONDS = 10


class TokenStatus(Enum):
    """What Datawrapper said about a token."""

    WORKS = "works"
    REJECTED = "rejected"
    MISSING_SCOPES = "missing scopes"
    UNREACHABLE = "unreachable"


class TokenCheck:
    """Checks a token with a small request that needs ``chart:read``."""

    async def check(self, token: SecretStr) -> TokenStatus:
        """Ask Datawrapper for one chart with the token.

        Args:
            token: The token to try.

        Returns:
            What Datawrapper said.

        Examples:
            >>> status = await TokenCheck().check(token)  # doctest: +SKIP
        """
        return await asyncio.to_thread(self._ask, token)

    def _ask(self, token: SecretStr) -> TokenStatus:
        """Make the request. It blocks, so it runs off the event loop.

        Args:
            token: The token to try.

        Returns:
            What Datawrapper said.

        Examples:
            >>> status = TokenCheck()._ask(token)  # doctest: +SKIP
        """
        client = Datawrapper(access_token=token.get_secret_value())
        try:
            client.get(CHARTS_URL, params={"limit": 1}, timeout=TIMEOUT_SECONDS)
        except FailedRequestError as error:
            if error.status_code == 401:
                return TokenStatus.REJECTED
            if error.status_code == 403:
                return TokenStatus.MISSING_SCOPES
            return TokenStatus.UNREACHABLE
        # The network failed, or the reply made no sense.
        except (OSError, ValueError, KeyError):
            return TokenStatus.UNREACHABLE
        return TokenStatus.WORKS
