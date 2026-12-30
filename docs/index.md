# datawrapper-mcp

A Model Context Protocol (MCP) server and app for creating Datawrapper charts using AI assistants.

## Examples

You can provide a data file and simply ask for the chart you want. The draft will soon appear in the panel.

![A chat in Claude that turns a reading list into a Datawrapper area chart](../.github/books.png)

Here's a more complete example showing how to create, publish, update, and display a chart by chatting with the assistant:

| You say                                                                                               | What happens                                                  |
| ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------- |
| Make a line chart of these temperatures: 15.5°C in 2020, 16.0 in 2021, 16.5 in 2022 and 17.0 in 2023. | Creates the chart and gives you its ID.                       |
| Publish it.                                                                                           | Publishes it and gives you the public link.                   |
| Add 2024, at 17.2°C.                                                                                  | Updates the chart with the new data point.                    |
| Make the line dodger blue.                                                                            | Changes the line color.                                       |
| Show me the editor link.                                                                              | Gives you the link to view and edit the chart in Datawrapper. |
| Show me the PNG.                                                                                      | Shows an image of the chart in the conversation.              |
| Suggest five ways to improve the chart.                                                               | See what happens!                                             |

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

| Chart type                                                                             | Description                                                               |
| -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| {external+datawrapper:doc}`Bar <user-guide/charts/bar-charts>`                         | One number compared across categories, as horizontal bars.                |
| {external+datawrapper:doc}`Line <user-guide/charts/line-charts>`                       | How one or more numbers change over time.                                 |
| {external+datawrapper:doc}`Area <user-guide/charts/area-charts>`                       | How a total, or the parts that make it up, change over time.              |
| {external+datawrapper:doc}`Arrow <user-guide/charts/arrow-charts>`                     | How a number moved from one value to another for each item.               |
| {external+datawrapper:doc}`Column <user-guide/charts/column-charts>`                   | One number compared across dates or categories, as vertical columns.      |
| {external+datawrapper:doc}`Multiple column <user-guide/charts/multiple-column-charts>` | One small column chart for each series, side by side.                     |
| {external+datawrapper:doc}`Scatter <user-guide/charts/scatter-plots>`                  | How two numbers relate, with one dot for each row.                        |
| {external+datawrapper:doc}`Stacked bar <user-guide/charts/stacked-bar-charts>`         | How the total of each item splits into parts, as horizontal bars.         |
| {external+datawrapper:doc}`Stacked column <user-guide/charts/stacked-column-charts>`   | How a total and its parts change, as vertical columns.                    |
| {external+datawrapper:doc}`Grouped bar <user-guide/charts/grouped-bar-charts>`         | One cluster of bars for each row of the data.                             |
| {external+datawrapper:doc}`Grouped column <user-guide/charts/grouped-column-charts>`   | Clusters of columns side by side.                                         |
| {external+datawrapper:doc}`Bullet bar <user-guide/charts/bullet-bar-charts>`           | A thin bar drawn inside a wider bar for each row.                         |
| {external+datawrapper:doc}`Split bar <user-guide/charts/split-bar-charts>`             | One panel of bars for each data column, with the rows lined up.           |
| {external+datawrapper:doc}`Pie <user-guide/charts/pie-charts>`                         | How one whole divides into parts, as slices of a circle.                  |
| {external+datawrapper:doc}`Donut <user-guide/charts/donut-charts>`                     | How one whole divides into parts, as slices of a ring.                    |
| {external+datawrapper:doc}`Multiple pie <user-guide/charts/multiple-pie-charts>`       | How several wholes divide into the same parts, one small pie each.        |
| {external+datawrapper:doc}`Multiple donut <user-guide/charts/multiple-donut-charts>`   | How several wholes divide into the same parts, one donut each.            |
| {external+datawrapper:doc}`Election donut <user-guide/charts/election-donut-charts>`   | The seats each party won, as slices of a half ring.                       |
| {external+datawrapper:doc}`Multiple line <user-guide/charts/multiple-line-charts>`     | One small line chart for each series, side by side.                       |
| {external+datawrapper:doc}`Dual axis <user-guide/charts/dual-axis-charts>`             | Two measures with different units, on a left and a right axis.            |
| {external+datawrapper:doc}`Waterfall <user-guide/charts/waterfall-charts>`             | How a starting value grows and shrinks, step by step.                     |
| {external+datawrapper:doc}`Dot plot <user-guide/charts/dot-plots>`                     | Several numbers for each item, as dots along one shared axis.             |
| {external+datawrapper:doc}`Range plot <user-guide/charts/range-plots>`                 | The gap between two numbers for each item, as a line between two dots.    |
| {external+datawrapper:doc}`Table <user-guide/charts/table-charts>`                     | The rows of your data, which readers can search, sort and page through.   |
| {external+datawrapper:doc}`Choropleth map <user-guide/charts/choropleth-maps>`         | Regions, such as states or countries, colored by your data.               |
| {external+datawrapper:doc}`Symbol map <user-guide/charts/symbol-maps>`                 | A symbol, such as a circle, at each place, sized or colored by your data. |
| {external+datawrapper:doc}`Locator map <user-guide/charts/locator-maps>`               | Where something is, with your own markers on a street or world map.       |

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
