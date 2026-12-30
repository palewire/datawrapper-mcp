"""Keep the browser tests out of every run that does not ask for them.

They need Playwright and a built MCP Apps host, which most test runs do not
have. A marker alone is not enough: ``-m "not integration"`` would still pick
them up, and pytest would still import the files to look for doctests.
"""

import pytest


def pytest_ignore_collect(config: pytest.Config) -> bool | None:
    """Skip this folder unless the run is ``pytest -m browser``.

    Args:
        config: The settings of this pytest run.

    Returns:
        True to leave the files alone, or None to let pytest decide.

    Examples:
        $ pytest tests/browser -m browser
    """
    return None if config.getoption("markexpr") == "browser" else True
