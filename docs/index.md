# datawrapper-mcp

A Model Context Protocol (MCP) server and app for creating Datawrapper charts using AI assistants.

## Examples

You can provide a data file and simply ask for the chart you want. The draft will soon appear in the panel.

![A chat in Claude that turns a reading list into a Datawrapper area chart](../.github/books.png)

Here's a more complete example showing how to create, publish, update, and display a chart by chatting with the assistant:

```
"Create a datawrapper line chart showing temperature trends with this data:
2020, 15.5
2021, 16.0
2022, 16.5
2023, 17.0"
# The assistant creates the chart and returns the chart ID, e.g., "abc123"

"Publish it."
# The assistant publishes it and returns the public URL

"Update chart with new data for 2024: 17.2°C"
# The assistant updates the chart with the new data point

"Make the line color dodger blue."
# The assistant updates the chart configuration to set the line color

"Show me the editor URL."
# The assistant returns the Datawrapper editor URL where you can view/edit the chart

"Show me the PNG."
# The assistant embeds the PNG image of the chart in its contained response.

"Suggest five ways to improve the chart."
# See what happens!
```

## Getting started

### Requirements

- A Datawrapper account (sign up at https://datawrapper.de/signup/)
- An MCP client such as [Claude](https://claude.ai/) or [OpenAI Codex](https://openai.com/codex/)
- Python 3.11 or higher

### Get Your API Token

1. Go to https://app.datawrapper.de/account/api-tokens
2. Create a new API token
3. Add it to your MCP configuration as shown in the [installation guide](installation.md)

### Quick Start (Claude Code)

```json
{
  "mcpServers": {
    "datawrapper": {
      "command": "uvx",
      "args": ["datawrapper-mcp"],
      "env": {
        "DATAWRAPPER_ACCESS_TOKEN": "your-token-here"
      }
    }
  }
}
```

For other clients (Claude Desktop, Claude.ai, Cursor, VS Code Copilot, ChatGPT, OpenAI Codex, OpenClaw) and Kubernetes deployment, see the [installation guide](installation.md).

### Supported clients

| Client          | Config file                  | Transport                |
| --------------- | ---------------------------- | ------------------------ |
| [Claude Desktop](installation.md#claude-desktop) | `claude_desktop_config.json` | stdio or streamable-http |
| [Claude.ai](installation.md#claude-claudeai-desktop-and-mobile-via-a-remote-connector) | Personal or org connector    | streamable-http          |
| [Claude Code](installation.md#claude-code) | [Plugin marketplace](https://github.com/palewire/datawrapper-mcp) or `.mcp.json` | stdio |
| [VS Code Copilot](installation.md#vs-code-copilot) | `.vscode/mcp.json`           | stdio                    |
| [Cursor](installation.md#cursor) | `.cursor/mcp.json`           | stdio or streamable-http |
| [ChatGPT](installation.md#chatgpt) | Dev Mode settings            | streamable-http only     |
| [OpenAI Codex](installation.md#openai-codex) | `~/.codex/config.toml`       | stdio                    |
| [OpenClaw](installation.md#openclaw) | [ClawHub plugin](https://clawhub.ai/palewire/plugins/datawrapper-mcp) or `openclaw.json` | stdio |

## Custom instructions

Set `DATAWRAPPER_MCP_INSTRUCTIONS` to have the server hand your own free-text
guidance to connecting MCP clients (many, including Claude, fold this into
the model's context). Use it for house style rules — required fields, naming
conventions, and the like — without forking the server:

```json
"env": {
  "DATAWRAPPER_ACCESS_TOKEN": "your-token-here",
  "DATAWRAPPER_MCP_INSTRUCTIONS": "Every chart needs alt text and a CMS slug in its notes field."
}
```

## Tools

| Tool                                                                           | Description                                                 |
| ------------------------------------------------------------------------------ | ----------------------------------------------------------- |
| {py:func}`list_chart_types <datawrapper_mcp.tools.discovery.list_chart_types>` | List the chart types and the data each one needs            |
| {py:func}`get_chart_schema <datawrapper_mcp.tools.discovery.get_chart_schema>` | Show a chart type's sample data and explain its settings    |
| {py:func}`create_chart <datawrapper_mcp.tools.charts.create_chart>`            | Create a new chart with data and configuration              |
| {py:func}`update_chart <datawrapper_mcp.tools.charts.update_chart>`            | Update an existing chart's data or styling                  |
| {py:func}`publish_chart <datawrapper_mcp.tools.charts.publish_chart>`          | Publish a chart to make it publicly accessible              |
| {py:func}`get_chart <datawrapper_mcp.tools.charts.get_chart>`                  | Retrieve a chart's data, configuration and metadata         |
| {py:func}`delete_chart <datawrapper_mcp.tools.charts.delete_chart>`            | Permanently delete a chart                                  |
| {py:func}`export_chart <datawrapper_mcp.tools.charts.export_chart>`            | Export a chart as a PNG image, or an SVG or PDF file        |
| {py:func}`duplicate_chart <datawrapper_mcp.tools.charts.duplicate_chart>`      | Duplicate a chart, optionally with a new title or folder    |
| {py:func}`list_folders <datawrapper_mcp.tools.folders.list_folders>`           | List personal and team folders and their paths              |
| {py:func}`search_charts <datawrapper_mcp.tools.folders.search_charts>`         | Find charts by title, folder or team, drafts included       |
| {py:func}`create_folder <datawrapper_mcp.tools.folders.create_folder>`         | Create a folder, optionally inside another folder (by path) |
| {py:func}`move_chart <datawrapper_mcp.tools.folders.move_chart>`               | Move a chart into a folder (by path)                        |

In apps that can show previews and save files from them, the preview of a new, updated or published chart has buttons to download it as a PNG, SVG or PDF.

## Chart types

bar, line, area, arrow, column, multiple column, scatter, stacked bar, stacked column, grouped bar, grouped column, bullet bar, split bar, pie, donut, multiple pie, multiple donut, election donut, multiple line, dual axis, waterfall, dot plot, range plot, table, choropleth map, symbol map, locator map

Use `list_chart_types` to see what each type is for and the data it needs, then `get_chart_schema` for a sample table and the settings of any type.

## Links

- [Installation guide](installation.md)
- [API reference](api.md)
- [Source code](https://github.com/palewire/datawrapper-mcp)
- [Issue tracker](https://github.com/palewire/datawrapper-mcp/issues)
- [PyPI](https://pypi.org/project/datawrapper-mcp/)

```{toctree}
:hidden:

installation
api
```
