# Datawrapper

[Datawrapper](https://www.datawrapper.de/) is a tool for creating charts,
maps and tables that look good on any website, used by newsrooms around the world.

This plugin lets your AI assistant build, update and publish Datawrapper charts for you, right from a chat.

> **Status: early and experimental.** Behavior can change between releases.

## What you need

- A Datawrapper account
- An API token from **Settings > API Tokens** in your Datawrapper account
- [uv](https://docs.astral.sh/uv/getting-started/installation/) installed,
  with `uvx` on `PATH`, before you install this plugin — if it's missing,
  the server currently fails with a generic "Connection closed" error
  instead of a clear one

## Configuration

After installing the plugin in the Control UI:

1. Go to **Settings > Secrets** and add a new entry named
   `DATAWRAPPER_ACCESS_TOKEN` with your API token as the value
2. Restart the gateway when prompted
3. Ask your assistant to check the Datawrapper connection

## If it doesn't start

Run this to see the error from the server, if there is one. A missing `uvx` is
the most common cause.

```bash
openclaw doctor --lint --json --only core/doctor/runtime-tool-schemas
```

Versions 0.4.0 and earlier of this plugin could be left out when OpenClaw
started. If you have one of those, update it with
`openclaw plugins update datawrapper-mcp`.

You can also skip the plugin and add the server to your settings by hand. See
[INSTALLATION.md](https://github.com/palewire/datawrapper-mcp/blob/main/INSTALLATION.md#openclaw).
