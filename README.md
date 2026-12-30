[![PyPI](https://img.shields.io/pypi/v/datawrapper-mcp)](https://pypi.org/project/datawrapper-mcp/)
[![MCP Registry](https://img.shields.io/badge/MCP-Registry-blue)](https://registry.modelcontextprotocol.io/?q=datawrapper)
[![Docker Hub](https://img.shields.io/docker/v/palewire/datawrapper-mcp?label=Docker%20Hub)](https://hub.docker.com/r/palewire/datawrapper-mcp)

**[Read the documentation](https://palewi.re/docs/datawrapper-mcp/)**

A Model Context Protocol (MCP) server and app for creating Datawrapper charts using AI assistants. Built on the [datawrapper Python library](https://github.com/chekos/datawrapper).

<!-- mcp-name: io.github.palewire/datawrapper-mcp -->

> **Status: early and experimental.** This project — including its Claude
> Code/Desktop plugin and marketplace listing — is under active development,
> and behavior can change between releases. In particular, the
> plugin/marketplace install path has known gaps (see
> [issue #78](https://github.com/palewire/datawrapper-mcp/issues/78)) — don't
> treat it yet as a finished, zero-maintenance install path for a wider
> rollout.

## Hosted servers

A server run over HTTP can offer a sign-in page: you add its address to your app,
paste your own Datawrapper token on the page, and you're connected. Whoever runs
the server has to
[turn it on](INSTALLATION.md#turning-on-the-sign-in-page).

## Example Usage

You can provide a data file and simply ask for the chart you want. The draft will soon appear in the panel.

![Books chat chart](.github/books.png)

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

## Tools

| Tool               | Description                                                 |
| ------------------ | ----------------------------------------------------------- |
| `list_chart_types` | List the chart types and the data each one needs            |
| `get_chart_schema` | Show a chart type's sample data and explain its settings    |
| `create_chart`     | Create a new chart with data and configuration              |
| `update_chart`     | Update an existing chart's data or styling                  |
| `publish_chart`    | Publish a chart to make it publicly accessible              |
| `get_chart`        | Retrieve a chart's data, configuration and metadata         |
| `delete_chart`     | Permanently delete a chart                                  |
| `export_chart`     | Export a chart as a PNG image, or an SVG or PDF file        |
| `duplicate_chart`  | Duplicate a chart, optionally with a new title or folder    |
| `list_folders`     | List personal and team folders and their paths              |
| `search_charts`    | Find charts by title, folder or team, drafts included       |
| `create_folder`    | Create a folder, optionally inside another folder (by path) |
| `move_chart`       | Move a chart into a folder (by path)                        |

In apps that can show previews and save files from them, the preview of a new, updated or published chart has buttons to download it as a PNG, SVG or PDF.

## Chart Types

bar, line, area, arrow, column, multiple column, scatter, stacked bar, stacked column, grouped bar, grouped column, bullet bar, split bar, pie, donut, multiple pie, multiple donut, election donut, multiple line, dual axis, waterfall, dot plot, range plot, table, choropleth map, symbol map, locator map

Use `list_chart_types` to see what each type is for and the data it needs, then `get_chart_schema` for a sample table and the settings of any type.

## Getting Started

### Requirements

- A Datawrapper account (sign up at https://datawrapper.de/signup/)
- An MCP client such as [Claude](https://claude.ai/) or [OpenAI Codex](https://openai.com/codex/)
- Python 3.11 or higher

### Get Your API Token

1. Go to https://app.datawrapper.de/account/api-tokens
2. Create a new API token
3. Add it to your MCP configuration as shown in the [installation guide](INSTALLATION.md)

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

For other clients (Claude Desktop, Claude.ai, Cursor, VS Code Copilot, ChatGPT, OpenAI Codex, OpenClaw) and Kubernetes deployment, see the [installation guide](INSTALLATION.md).

> **Installing via a plugin marketplace/directory (Claude Desktop's plugin
> browser, ClawHub, etc.) is still experimental.** These interactive install
> flows currently have no working way to collect required environment
> variables like `DATAWRAPPER_ACCESS_TOKEN` — see
> [issue #78](https://github.com/palewire/datawrapper-mcp/issues/78) for
> details. The manually-edited config shown above (and throughout the
> [installation guide](INSTALLATION.md)) is the reliable path today.

### Using Your Own Token (Hosted Deployments)

When connecting to a hosted instance of the server over HTTP, you need your own
Datawrapper API token. Send it in the `Authorization` header:

```
Authorization: Bearer <your-datawrapper-api-token>
```

This ensures charts are created under your account instead of the server operator's.
The token is read from the header automatically — no need to include it in every
tool call.

You can also pass `access_token` directly as a tool argument, which takes precedence
over the header. When neither is provided, the call is refused: a server reached
over HTTP never uses its operator's `DATAWRAPPER_ACCESS_TOKEN`. It also can't
open files, so send chart data as rows rather than a file path. Both still work
when the server runs on your own computer.

### Custom Instructions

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

### Supported Clients

| Client          | Config file                  | Transport                |
| --------------- | ---------------------------- | ------------------------ |
| [Claude Desktop](INSTALLATION.md#claude-desktop) | `claude_desktop_config.json` | stdio or streamable-http |
| [Claude.ai](INSTALLATION.md#claude-claudeai-desktop-and-mobile-via-a-remote-connector) | Personal or org connector    | streamable-http          |
| [Claude Code](INSTALLATION.md#claude-code) | [Plugin marketplace](https://github.com/palewire/datawrapper-mcp) or `.mcp.json` | stdio |
| [VS Code Copilot](INSTALLATION.md#vs-code-copilot) | `.vscode/mcp.json`           | stdio                    |
| [Cursor](INSTALLATION.md#cursor) | `.cursor/mcp.json`           | stdio or streamable-http |
| [ChatGPT](INSTALLATION.md#chatgpt) | Dev Mode settings            | streamable-http only     |
| [OpenAI Codex](INSTALLATION.md#openai-codex) | `~/.codex/config.toml`       | stdio                    |
| [OpenClaw](INSTALLATION.md#openclaw) | [ClawHub plugin](https://clawhub.ai/palewire/plugins/datawrapper-mcp) or `openclaw.json` | stdio |
