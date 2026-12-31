"""Tests for asking Datawrapper whether a token works."""

from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest
import requests
from datawrapper import Datawrapper
from datawrapper.exceptions import FailedRequestError, RateLimitError
from pydantic import SecretStr

from datawrapper_mcp.sign_in.check import TokenCheck, TokenStatus

TOKEN = "synthetic-token"


@pytest.fixture
def get() -> Iterator[MagicMock]:
    with patch.object(Datawrapper, "get", return_value={"list": [], "total": 0}) as get:
        yield get


async def test_a_working_token_only_asks_for_the_persons_own_charts(get):
    assert await TokenCheck().check(SecretStr(TOKEN)) is TokenStatus.WORKS
    assert get.call_args.kwargs["params"] == {"userId": "me", "limit": 1}


@pytest.mark.parametrize(
    ("status", "expected"),
    [(401, TokenStatus.REJECTED), (403, TokenStatus.MISSING_SCOPES)],
)
async def test_a_refused_token_is_not_called_unreachable(get, status, expected):
    get.side_effect = FailedRequestError(MagicMock(status_code=status, content=b"{}"))

    assert await TokenCheck().check(SecretStr(TOKEN)) is expected


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (requests.ReadTimeout(f"slow {TOKEN}"), "ReadTimeout"),
        (requests.exceptions.SSLError(f"bad {TOKEN}"), "SSLError"),
        (KeyError("content-type"), "KeyError"),
        (RateLimitError(MagicMock(status_code=429, content=b"{}")), "status 429"),
        (FailedRequestError(MagicMock(status_code=500, content=b"{}")), "status 500"),
    ],
)
async def test_the_log_says_why_datawrapper_was_unreachable(get, caplog, error, reason):
    get.side_effect = error

    assert await TokenCheck().check(SecretStr(TOKEN)) is TokenStatus.UNREACHABLE
    assert reason in caplog.text
    assert TOKEN not in caplog.text
