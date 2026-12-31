[![PyPI](https://img.shields.io/pypi/v/datawrapper-mcp)](https://pypi.org/project/datawrapper-mcp/)
[![Docker Hub](https://img.shields.io/docker/v/palewire/datawrapper-mcp?label=Docker%20Hub)](https://hub.docker.com/r/palewire/datawrapper-mcp)

> **Datawrapper now has an official MCP server.** It makes this independent project
> obsolete. To get the official version, follow
> [Datawrapper's guide](https://www.datawrapper.de/docs/connecting-datawrapper-to-ai-assistants).

**[Read the documentation](https://palewi.re/docs/datawrapper-mcp/)**

A Model Context Protocol (MCP) server and app for creating Datawrapper charts using AI assistants. Built on the [datawrapper Python library](https://github.com/chekos/datawrapper).

![A chat in Claude that turns a reading list into a Datawrapper area chart](https://raw.githubusercontent.com/palewire/datawrapper-mcp/main/.github/books.png)

## Quick start

Get a [Datawrapper API token](https://app.datawrapper.de/account/api-tokens), then add this to `.mcp.json` for Claude Code:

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

For other apps and hosted servers, see the [installation guide](INSTALLATION.md).
Examples, tools and chart types are in the
[documentation](https://palewi.re/docs/datawrapper-mcp/).
