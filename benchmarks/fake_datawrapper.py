"""Answer Datawrapper's API on this computer, for runs that draw nothing."""

import os
from typing import Any, cast

PRETEND = "fake-for-benchmarks"


def fake_datawrapper() -> None:
    """Answer Datawrapper's API calls here, so nothing reaches Datawrapper.

    It replaces any real token with a made-up one, so call it before the server
    is imported, and only in a process of its own.

    Examples:
        >>> fake_datawrapper()  # doctest: +SKIP
    """
    import requests

    from tests.browser.fake_datawrapper_server import fake_request

    os.environ["DATAWRAPPER_ACCESS_TOKEN"] = PRETEND
    requests.sessions.Session.request = cast("Any", fake_request)
