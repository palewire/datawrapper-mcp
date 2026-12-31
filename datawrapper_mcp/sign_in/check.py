"""Ask Datawrapper whether a token works."""

import asyncio
import logging
from enum import Enum

from datawrapper import Datawrapper
from datawrapper.exceptions import FailedRequestError
from pydantic import SecretStr

CHARTS_URL = "https://api.datawrapper.de/v3/charts"
TIMEOUT_SECONDS = 30

logger = logging.getLogger("datawrapper_mcp")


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
            # Only the person's own charts. An account in big teams can see so many
            # that listing them all may be slow.
            client.get(
                CHARTS_URL,
                params={"userId": "me", "limit": 1},
                timeout=TIMEOUT_SECONDS,
            )
        except FailedRequestError as error:
            if error.status_code == 401:
                return TokenStatus.REJECTED
            if error.status_code == 403:
                return TokenStatus.MISSING_SCOPES
            logger.warning("Token check failed: status %s", error.status_code)
            return TokenStatus.UNREACHABLE
        # The network failed, or the reply made no sense.
        except (OSError, ValueError, KeyError) as error:
            # Only the kind of error, in case its text repeats something private.
            logger.warning("Token check failed: %s", type(error).__name__)
            return TokenStatus.UNREACHABLE
        return TokenStatus.WORKS
