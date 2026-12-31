# datawrapper-mcp

MCP server providing tools for creating Datawrapper charts through AI assistants.

## Critical: Using This MCP Server

**This MCP server IS the Datawrapper integration.**

When users ask to create Datawrapper charts:

- Use the `create_chart` MCP tool from this server
- Use `get_chart_schema` to explore configuration options
- Use `update_chart`, `publish_chart`, and other MCP tools as needed

Do NOT:

- Install the `datawrapper` Python package
- Use the Datawrapper API directly
- Import `from datawrapper import ...`
- Run `pip install datawrapper`

The MCP tools are the ONLY interface for Datawrapper chart operations.

## Environment Setup

The Datawrapper API token lives in a 1Password Environment (a named set of
variables). This runs one command with it, from any worktree, without a `.env`:

```bash
make run-with-secrets ARGS="datawrapper-mcp"
```

Setup is in [CONTRIBUTING.md](CONTRIBUTING.md#keeping-your-token-in-1password).

This uses a real token that can change live charts, so ask before running it.
Tests never need it. Don't write a real token to a file, a command or the chat.
Never read, print or copy the key file in `~/.config/datawrapper-mcp`, and don't
use `op read`, `op environment secret` or `--no-masking` to show a value.

## Build and Test Commands

```bash
# Prepare the checkout and install all dependency groups
make bootstrap

# Run the MCP server
uv run datawrapper-mcp

# Run tests
make test

# Run tests with a coverage report
make coverage

# Check the chart preview renders in a real browser (needs Node.js)
make browser-test

# Fast, non-mutating checks (Ruff lint/format, ty, Deptry, Vulture, Zizmor, suppression baseline, version numbers)
make check

# Run a command that needs the Datawrapper token from 1Password
make run-with-secrets ARGS="datawrapper-mcp"

# Create and delete one chart of every type in your real account (ask first)
make live-test

# Give a real model one prompt and save a picture of its chart. Uses your
# Claude account and Datawrapper token, so ask before running it.
make try ARGS='"make a bar chart of apples 5, pears 3 and plums 2"'

# Build the Claude Desktop extension from desktop-extension/ (needs Node.js)
make desktop-extension

# Run any command in the project environment
make run ARGS="pytest -x"

# List finished worktrees that are safe to remove (add ARGS=--apply to remove them)
make prune-worktrees

# Full local verification suite (check + test + manifest + build)
make verify
```

See `make help` for the complete list of available commands.

## Project Structure

```
datawrapper_mcp/
├── __init__.py          # Package initialization
├── server.py            # Builds the server, middleware and registers the tools
├── tools/               # The MCP tools, one module per topic (each has register())
├── guides/              # Short how-to guides (Markdown) read through get_guide
├── config.py            # ChartType and the CHART_TYPES registry
├── samples.py           # SAMPLES: a tiny working table for each chart type
├── chart_data.py        # ChartData: reads rows and puts them on a chart
├── label_fixes.py       # Keeps years from being drawn wrong
├── label_checks.py      # Warns about percent formats on shares
├── errors.py            # ConfigError: plain-language config problems
├── setting_hints.py     # What to suggest for commonly mistaken setting names
├── folders.py           # Folders: find a folder by its path
├── local_token.py       # Asks for a token on a page on the person's own computer
├── local_token_page.py  # What that page says
├── preview_app.py       # Chart preview shown inside apps such as Claude
├── utils.py             # Server version lookup
├── sign_in/             # Sign-in page for hosted servers (see deployment/app.py)
│   ├── settings.py      # SIGN_IN_SECRET, PUBLIC_URL, SIGN_IN_EXTRA_APPS
│   ├── provider.py      # The OAuth server: registration, codes and tokens
│   ├── sealing.py       # Encrypts and reads what apps are handed
│   ├── redirects.py     # Which apps may use the page
│   ├── page.py          # The page people paste their token into
│   ├── check.py         # Asks Datawrapper whether a token works
│   └── tokens.py        # The signed-in caller, as tools see it
└── handlers/            # Handler modules for each operation
    ├── create.py        # Chart creation handler
    ├── update.py        # Chart update handler
    ├── delete.py        # Chart deletion handler
    ├── publish.py       # Chart publishing handler
    ├── export.py        # Chart export handler
    ├── retrieve.py      # Chart retrieval handler
    ├── folders.py       # Folder listing/creation and chart moving handlers
    ├── schema.py        # Schema retrieval handler
    └── search.py        # Chart search handler
```

## Available MCP Tools

| Tool | Description |
|------|-------------|
| `create_chart` | Create chart with full Pydantic config |
| `get_guide` | Read a short how-to guide (styling, annotations, data, folders) |
| `get_chart_schema` | Show the data layout, a sample and the settings of a chart type, or get full details for the ones you name |
| `get_chart` | Retrieve a chart's data and complete configuration |
| `update_chart` | Update chart data or configuration |
| `delete_chart` | Delete a chart |
| `publish_chart` | Publish chart (only on explicit user request) |
| `export_chart` | Export as PNG, SVG or PDF (only on explicit user request) |
| `duplicate_chart` | Duplicate a chart, optionally with a new title or folder |
| `list_folders` | List personal and team folders and their paths |
| `search_charts` | Find charts by title, folder or team, drafts included |
| `create_folder` | Create a folder |
| `move_chart` | Move a chart into a folder |

`download_chart` also exists, but only for the download buttons in the chart
preview (`preview_app.py`). Use `export_chart` instead.

**Important**: `publish_chart` and `export_chart` should ONLY be used when explicitly requested by the user.

### Optional: Using your own Datawrapper token

All tools accept an optional `access_token` parameter. When provided, the tool
uses that token to authenticate with the Datawrapper API, meaning all charts are
created and owned by the token holder's account.

**Over stdio** (the server runs on your own computer): when omitted, the server
uses its `DATAWRAPPER_ACCESS_TOKEN` environment variable. If that is missing too,
`LocalTokenMiddleware` uses the token saved in the computer's keychain, or gives
the person a link to a page on their own computer where they paste one.

**Over HTTP**: every tool that touches Datawrapper needs the caller's own token,
and the server never uses its own `DATAWRAPPER_ACCESS_TOKEN`. Pass the token via
the HTTP `Authorization` header, or as the argument:

```
Authorization: Bearer <your-datawrapper-token>
```

The server automatically injects the bearer token into tool arguments. An explicit
`access_token` tool argument that is not blank takes precedence over the header.
A new tool with an `access_token` parameter must be added to
`BearerTokenMiddleware`'s `inject_for` list in `server.py`; a test checks this.

Note: over SSE/HTTP the transport should use TLS to protect tokens in transit.

### Sign-in page

When `SIGN_IN_SECRET` is set, `deployment/app.py` turns on a sign-in page where
people paste their token (see
[INSTALLATION.md](INSTALLATION.md#turning-on-the-sign-in-page)). The header then
holds an encrypted value starting `dwmcp_`, and `bearer_token()` returns the
Datawrapper token found inside it. A header without that prefix is still a
Datawrapper token. The server saves no tokens. Never send an encrypted value to
Datawrapper, log a token or put one in `claims`.

## Supported Chart Types

- `bar`: BarChart
- `line`: LineChart
- `area`: AreaChart
- `arrow`: ArrowChart
- `column`: ColumnChart
- `multiple_column`: MultipleColumnChart
- `scatter`: ScatterPlot
- `stacked_bar`: StackedBarChart
- `bullet_bar`: BulletBarChart
- `donut`: DonutChart
- `dot_plot`: DotPlot
- `dual_axis`: DualAxisChart
- `election_donut`: ElectionDonutChart
- `grouped_bar`: GroupedBarChart
- `grouped_column`: GroupedColumnChart
- `multiple_donut`: MultipleDonutChart
- `multiple_line`: MultipleLineChart
- `multiple_pie`: MultiplePieChart
- `pie`: PieChart
- `range_plot`: RangePlot
- `split_bar`: SplitBarChart
- `stacked_column`: StackedColumnChart
- `waterfall`: WaterfallChart
- `table`: TableChart
- `choropleth_map`: ChoroplethMap
- `symbol_map`: SymbolMap
- `locator_map`: LocatorMap

## Data Format Guidelines

**Recommended: Pass data inline as lists or dicts**

```python
# List of records (RECOMMENDED)
[{"year": 2020, "value": 100}, {"year": 2021, "value": 150}]

# Dict of arrays
{"year": [2020, 2021], "value": [100, 150]}

# JSON string representation of above formats
```

**For extremely large datasets only**: Pass file paths to CSV or JSON files. This
works only over stdio. Over HTTP the server never reads files from its disk.

Do NOT pass:
- Raw CSV strings (e.g., `"col1,col2\nval1,val2"`)
- File objects or file handles

## Code Style Guidelines

### Architecture: Handler/Tool Separation

1. **Handlers** (in `handlers/`): Business logic
   - Return `list[TextContent]` or `list[TextContent | ImageContent]`
   - Handle Datawrapper API interactions
   - Perform Pydantic validation

2. **Tools** (in `tools/`): Thin MCP wrappers. Import handlers inside the tool
   function, not at the top, so the server starts without loading datawrapper
   and pandas (a test guards this)
   - Return `Sequence[TextContent | ImageContent]`
   - Pass through handler results
   - Wrap exceptions in TextContent

Clients that do not say they can show app previews get only text and a picture
(`preview_result` in `tools/charts.py`). Some, such as Codex in the terminal,
give the model a reply's structured content in place of the rest.

### Docstrings

Write Google-style docstrings with `Args`, `Returns` and `Raises` sections.
Ruff enforces this (the `D` and `DOC` rules). Tests are exempt. So are the
tool functions in `tools/`, because their docstrings are the descriptions
models read; the schema snapshot test guards them.

### Pydantic-Only Implementation

Always use Pydantic class instance methods:

```python
# Correct
chart.create()  # Create chart
chart.publish()  # Publish chart
chart.update()  # Update chart
chart.delete()  # Delete chart
get_chart(chart_id)  # Retrieve chart (factory function)
```

Never use deprecated methods:

```python
# Wrong - these are deprecated
dw.create_chart()
dw.publish_chart()
dw.add_data()
dw.update_metadata()
dw.delete_chart()
dw.get_chart()
```

### API Token Handling

- All tools accept an optional `access_token` parameter for per-request authentication
- When `access_token` is provided, it is passed directly to the library's API methods
- Over stdio, when omitted, the library falls back to the `DATAWRAPPER_ACCESS_TOKEN` environment variable, which `LocalTokenMiddleware` fills in from the keychain or the token page
- Over HTTP (`utils.is_hosted()`), the middleware refuses calls with no token, so that fallback is never reached
- Never log or include tokens in error messages

### Type Annotations

```python
# Required for ty - annotate chart classes as type[Any]
from typing import Any

# Use CHART_TYPES.get(), which raises a helpful ValueError with
# "did you mean" suggestions instead of a bare KeyError.
chart_class: type[Any] = CHART_TYPES.get(chart_type).chart_class
```

Run `make type-check` (or `uv run ty check`) to check static types.

## Testing Guidelines

### Running Tests

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/test_create.py

# Run with verbose output
pytest -v
```

### Mocking FailedRequestError

```python
from datawrapper.exceptions import FailedRequestError
from unittest.mock import MagicMock

# Create mock response with status_code attribute
mock_response = MagicMock()
mock_response.status_code = 401
mock_response.text = "Unauthorized"

# Pass mock response to FailedRequestError
mock_get_chart.side_effect = FailedRequestError(mock_response)
```

**Important**: `FailedRequestError` expects a response object with `status_code` attribute, not a string.

## Chart Styling Workflow

1. Use `get_chart_schema` to list the available settings, then again with `settings=[...]` for details of the ones you plan to use
2. Reference documentation: https://datawrapper.readthedocs.io/en/latest/
3. Use high-level Pydantic fields only (never `metadata` or `visualize`)
4. Apply config via `create_chart` or `update_chart`

Setting names differ by chart type. For example, number labels are
`value_label_format` on a bar chart but `value_labels_format` on a column chart,
and bar and column charts have no `tooltip_number_format`. The
guides in `guides/` have examples labelled with the chart types they work
for, and `tests/test_docstring_examples.py` checks those labels.

## Common Issues

| Issue | Solution |
|-------|----------|
| Missing API token | Use `make run-with-secrets`, or set the `DATAWRAPPER_ACCESS_TOKEN` environment variable |
| Invalid chart config | Use `get_chart_schema` to see valid options |
| Data format errors | Pass list of dicts, dict of arrays, or JSON string |
| Type errors | Check Pydantic validation messages |
| Mypy errors | Install `pandas-stubs`, use `type[Any]` annotations |

## Dependencies

- `datawrapper>=3.0.0`: Python wrapper with Pydantic models
- `mcp>=2.4.1`: Model Context Protocol SDK
- `pandas>=2.0.0`: Data manipulation

## Releasing

A release goes to PyPI, the MCP Registry, ClawHub and Docker Hub. The Claude
Desktop extension is attached to the GitHub release, and the Claude Code plugin
is read straight from `main`. It takes two commands, described in
[CONTRIBUTING.md](CONTRIBUTING.md#releasing):

```bash
# Set every version number and open a pull request
make release-prepare VERSION=0.5.0

# After it is merged and main passes, publish everywhere (ask first)
make release-publish
```

Publishing can't be undone, so never run `make release-publish` unless the user
asks for that release. It asks a question first; `ARGS=--yes` skips it. Don't
edit version numbers by hand. `make check` fails if they don't match.
