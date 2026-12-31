"""Configuration file for the Sphinx documentation builder."""

from __future__ import annotations

import re
import sys
from datetime import UTC, datetime
from importlib.metadata import metadata
from importlib.metadata import version as distribution_version
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sphinx.application import Sphinx

# The Benchmarks pages are written by the benchmarks package in the top folder.
sys.path.insert(0, str(Path(__file__).parents[1]))

distribution = metadata("datawrapper-mcp")
project = distribution["Name"]
author = distribution["Author"] or distribution["Author-email"]
version = distribution_version(project)
release = version
year = datetime.now(UTC).year
copyright = f"{year}, Ben Welsh"

language = "en"
templates_path = []
html_static_path = ["_static"]
html_css_files = ["benchmarks.css"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store", "proposals"]
pygments_style = "sphinx"

extensions = [
    "palewire",
    "myst_parser",
    "sphinx.ext.autodoc",
    "sphinx.ext.autosummary",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinxcontrib.mermaid",
    "sphinx_copybutton",
]

# Let links such as "#kubernetes-deployment" in INSTALLATION.md work.
myst_heading_anchors = 3

autodoc_member_order = "bysource"
autodoc_typehints = "description"
autodoc_default_options = {
    "members": True,
    "member-order": "bysource",
    "special-members": "__init__",
    "undoc-members": True,
    "show-inheritance": True,
}
autosummary_generate = True
# List a class's "Attributes" once, not a second time as undocumented members.
napoleon_use_ivar = True

nitpicky = True
intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "datawrapper": ("https://datawrapper.readthedocs.io/en/latest/", None),
}
# These libraries publish no list of names that Sphinx can link to.
nitpick_ignore_regex = [
    ("py:.*", r"(fastmcp|mcp|mcp_types|prefab_ui|pydantic|starlette)\..*"),
    # Errors from those libraries that docstrings name without the module.
    ("py:exc", r"(Authorize|InvalidRedirectUri|Registration|Token)Error"),
    ("py:class", r".*\.SealedT"),
]

linkcheck_timeout = 10
linkcheck_retries = 2
# This page asks you to sign in, so the link checker cannot open it.
linkcheck_ignore = [r"https://app\.datawrapper\.de/account/.*"]

html_theme = "palewire"
html_baseurl = "https://palewi.re/docs/datawrapper-mcp/"
palewire_layout = "wide"
palewire_navigation = "minimal"

GITHUB_TREE = "https://github.com/palewire/datawrapper-mcp/tree/main/"


def adapt_included_markdown(
    app: Sphinx, relative_path: Path, parent_docname: str, content: list[str]
) -> None:
    """Make Markdown borrowed from the repository's top folder work as a docs page.

    The files stay as they are, so GitHub shows them correctly. Only the copy
    that goes into the docs is changed.

    Args:
        app: The Sphinx application.
        relative_path: The included file, relative to the docs folder.
        parent_docname: The page doing the including.
        content: A one-item list holding the file's text, changed in place.

    Returns:
        None.

    Examples:
        >>> from pathlib import Path
        >>> text = ["See [the plugin](openclaw-plugin/)."]
        >>> adapt_included_markdown(
        ...     None, Path("../INSTALLATION.md"), "installation", text
        ... )
        >>> text
        ['See [the plugin](https://github.com/palewire/datawrapper-mcp/tree/main/openclaw-plugin/).']
    """
    # Links to folders only work on GitHub.
    content[0] = re.sub(
        r"\]\((\.claude-plugin/|desktop-extension/|openclaw-plugin/)\)",
        rf"]({GITHUB_TREE}\1)",
        content[0],
    )


def show_tool_docstrings_as_written(
    app: Sphinx,
    what: str,
    name: str,
    obj: object,
    options: object,
    lines: list[str],
) -> None:
    """Show the tools' docstrings exactly as written.

    The tool docstrings are instructions that AI models read, so they are not
    laid out like the rest of the docstrings and should not be changed to suit
    Sphinx.

    Args:
        app: The Sphinx application.
        what: The kind of thing being documented, such as "function".
        name: The full name of the thing being documented.
        obj: The thing being documented.
        options: The options given to the autodoc directive.
        lines: The docstring's lines, changed in place.

    Returns:
        None.

    Examples:
        >>> lines = ["Delete a chart."]
        >>> show_tool_docstrings_as_written(
        ...     None,
        ...     "function",
        ...     "datawrapper_mcp.tools.charts.delete_chart",
        ...     None,
        ...     None,
        ...     lines,
        ... )
        >>> lines
        ['.. code-block:: text', '', '   Delete a chart.', '']
    """
    is_tool = name.startswith("datawrapper_mcp.tools.") and not name.endswith(
        ".register"
    )
    if what == "function" and is_tool:
        lines[:] = [".. code-block:: text", "", *[f"   {line}" for line in lines], ""]


def write_benchmark_pages(app: Sphinx) -> None:
    """Write the Benchmarks pages from the saved runs.

    Args:
        app: The Sphinx application.

    Returns:
        None.

    Examples:
        Sphinx calls this before it reads the pages::

            write_benchmark_pages(app)
    """
    from benchmarks.site import SiteBuilder

    SiteBuilder().build()


def setup(app: Sphinx) -> None:
    """Connect our small fixes to Sphinx.

    Args:
        app: The Sphinx application.

    Returns:
        None.

    Examples:
        Sphinx calls this on its own when it loads this file::

            setup(app)
    """
    app.connect("builder-inited", write_benchmark_pages)
    app.connect("include-read", adapt_included_markdown)
    # Run before the step that reads Google-style docstrings.
    app.connect(
        "autodoc-process-docstring", show_tool_docstrings_as_written, priority=400
    )
