# Installation Guide

Detailed setup instructions for each supported MCP client, plus Docker and Kubernetes deployment.

## Connecting without a token in your settings (new)

From version 0.5.0, you can leave the token out when the server runs on your own
computer. Add the server with no `DATAWRAPPER_ACCESS_TOKEN`. In Claude Code:

```bash
claude mcp add datawrapper --scope user -- uvx datawrapper-mcp
```

The first time you ask for something that needs Datawrapper, you get a link to a
page that runs on your own computer. Paste your
[Datawrapper API token](https://app.datawrapper.de/account/api-tokens) there, not
in the chat. Some apps, such as Claude Code, show a prompt that opens the link.
Others show it in the chat. The link works once and lasts 10 minutes.

The token is saved in your computer's keychain, so you aren't asked again. If the
keychain can't be used, the token lasts until the server stops. A token in your
settings is always used first. To remove the saved token on a Mac:

```bash
security delete-generic-password -s datawrapper-mcp
```

This is new. If it doesn't work for you, please say so on
[issue #78](https://github.com/palewire/datawrapper-mcp/issues/78).

## Keeping your token in 1Password

The examples in this guide put your Datawrapper token in a settings file. If you
use 1Password, you can keep it in a 1Password Environment (a named set of
variables) instead, and the settings file never holds the token.

1. Install the [1Password command-line tool](https://www.1password.dev/cli/get-started),
   version 2.41 or later, and turn on its connection to the 1Password app.
2. In the 1Password app, open **Developer > View Environments** and create an
   Environment. Add a variable named `DATAWRAPPER_ACCESS_TOKEN` that holds your
   [Datawrapper token](https://app.datawrapper.de/account/api-tokens).
3. Choose **Manage environment > Copy environment ID**. The ID is not secret.
4. Start the server through `op`, with your ID in place of `YOUR_ENVIRONMENT_ID`:

```json
{
  "mcpServers": {
    "datawrapper": {
      "command": "op",
      "args": ["run", "--environment", "YOUR_ENVIRONMENT_ID", "--", "uvx", "datawrapper-mcp"]
    }
  }
}
```

In Claude Code, one command does the same:

```bash
claude mcp add datawrapper --scope user \
  -- op run --environment YOUR_ENVIRONMENT_ID -- uvx datawrapper-mcp
```

The server receives every variable in the Environment, so it is best to keep
unrelated passwords out of it. 1Password may ask you to approve access when the
server starts. If your app can't find `op`, use its full path, which `which op`
shows. The Claude Code and OpenClaw plugins start the server directly, so they
can't use this.

## Signing in on a hosted server

If whoever runs your server has turned its [sign-in page](#turning-on-the-sign-in-page)
on, you only need its address, which ends in `/mcp`. Your app opens a page that
says which app is asking. Paste your own
[Datawrapper API token](https://app.datawrapper.de/account/api-tokens) there,
with the scopes the page lists, and you are connected. The server does not save
the token. To cut off access, delete the token in Datawrapper.

Replace `https://your-domain.example` with your server's address below.

- **Claude (web, desktop and mobile):** go to **Customize > Connectors**, click
  **Add custom connector**, enter `https://your-domain.example/mcp`, then click
  **Connect** and follow the page.
- **Claude Code:** run
  `claude mcp add --transport http datawrapper https://your-domain.example/mcp`,
  then type `/mcp` and choose to sign in.
- **ChatGPT:** turn on **Developer mode**, add a connector with
  `https://your-domain.example/mcp` and choose **OAuth**. See
  [ChatGPT](#chatgpt).
- **Cursor:** add this to `.cursor/mcp.json`, then choose to log in when Cursor
  asks:

  ```json
  {
    "mcpServers": {
      "datawrapper": { "url": "https://your-domain.example/mcp" }
    }
  }
  ```

- **VS Code:** add this to `.vscode/mcp.json` and allow the sign-in when VS Code
  asks:

  ```json
  {
    "servers": {
      "datawrapper": {
        "type": "http",
        "url": "https://your-domain.example/mcp"
      }
    }
  }
  ```

A token sent in the header `Authorization: Bearer <token>` keeps working, with
or without the sign-in page.

## Claude Desktop

- **Just for you:** install the extension, or edit the settings file. Both are
  described below.
- **For a team:** run one server for everyone. See
  [Setting up a team](#setting-up-a-team-on-claude-desktop).

Don't install the [Claude Code plugin](#claude-code) for this. Claude Desktop's
Chat ignores plugins that start a program on your computer, as this one does,
and Cowork can't ask you for your Datawrapper token
([what works where](https://claude.com/docs/plugins/platform-support)). The
plugin is for Claude Code, including the Code tab in Claude Desktop.

**Using the extension (new)**

The extension asks for your Datawrapper token when you install it, so there is no
settings file to edit. It comes with version 0.5.0 and later.

1. Download `datawrapper-mcp.mcpb` from the
   [latest release](https://github.com/palewire/datawrapper-mcp/releases/latest).
2. In Claude Desktop, open **Settings > Desktop app** and click **Manage** next to
   **Extensions**. If your settings have an **Extensions** row, click that instead.
3. Drag the file onto the page and click **Install**. Claude warns you that it
   hasn't checked who made the extension.
4. Paste your [Datawrapper API token](https://app.datawrapper.de/account/api-tokens)
   when asked.

Things to know:

- We have tested that the extension starts and offers every tool, but not yet
  inside Claude Desktop. If you try it, please
  [tell us how it went](https://github.com/palewire/datawrapper-mcp/issues/78).
- It downloads about 220 MB of packages the first time it starts.
- If **Install** is grayed out, your organization may only allow extensions it has
  approved. Ask an administrator, or see
  [Setting up a team](#setting-up-a-team-on-claude-desktop).
- Claude Desktop [may show your token](https://github.com/modelcontextprotocol/mcpb/issues/244)
  on the extension's settings page.
- If you change the token later, quit and reopen Claude Desktop.
- To update, download the file from the newest release and install it again.

See [`desktop-extension/`](desktop-extension/) in this repository for what gets
installed.

**Using uvx**

Open Settings > Developer > Edit Config, which opens (or creates) `claude_desktop_config.json`:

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

**Using pip**

First install the package:

```bash
pip install datawrapper-mcp
```

Then add this to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "datawrapper": {
      "command": "datawrapper-mcp",
      "env": {
        "DATAWRAPPER_ACCESS_TOKEN": "your-token-here"
      }
    }
  }
}
```

Restart Claude Desktop after editing the file.

### Setting up a team on Claude Desktop

With a server that your organization runs, nobody has to edit a file, set an
environment variable or install anything. The same connection works in Chat,
Cowork, Claude Code, the web and the mobile apps.

1. Run the server somewhere your organization controls. See
   [Kubernetes Deployment](#kubernetes-deployment). Everyone's Datawrapper
   tokens and unpublished charts pass through it, so don't use a server run by
   someone you don't know.
2. [Turn on the sign-in page](#turning-on-the-sign-in-page), so each person
   works in their own Datawrapper account.
3. If you have house style rules, set `DATAWRAPPER_MCP_INSTRUCTIONS` on the
   server. See
   [Custom instructions](https://palewi.re/docs/datawrapper-mcp/#custom-instructions).
4. On a Team or Enterprise plan, an admin adds the server's `/mcp` address in
   **Organization Settings > Connectors**, without a header. On other plans, each
   person adds it in **Customize > Connectors**.
5. Each person clicks **Connect** and pastes their own token into the page that
   opens. See [Signing in on a hosted server](#signing-in-on-a-hosted-server).

## Claude (Claude.ai, Desktop, and mobile via a remote connector)

Adding this as a **remote connector** (rather than the local `claude_desktop_config.json`
method above) works identically across Claude.ai, Claude Desktop, and Claude
mobile — they share the same connector infrastructure and account settings. It
requires a running streamable-http deployment (see
[Kubernetes Deployment](#kubernetes-deployment) below, or run `deployment/app.py`
behind any HTTPS-capable host).

**Personal connector, your own Datawrapper account (works today, no admin needed)**

This is the option to reach for when you want each person to create charts
under *their own* Datawrapper account rather than one shared credential, and
you're not relying on an organization admin to provision a single connector for
everyone. Each person does this once, for their own account:

1. Go to **Customize > Connectors** (this is a personal setting, separate from
   anything an organization admin may have already added for you)
2. Click **Add custom connector**
3. Enter a name and your server's `/mcp` URL, e.g. `https://your-domain.example/mcp`
4. Continue to the authentication step and choose **No sign-in**
5. Under **Request headers**, add a header named `Authorization` with the value
   `Bearer <your-datawrapper-api-token>` (get a token from
   [app.datawrapper.de/account/api-tokens](https://app.datawrapper.de/account/api-tokens)) —
   include the word `Bearer` and the space; Claude sends the value exactly as entered
6. Mark the header **Required**, then click **Add**
7. In a chat, click **+** > **Connectors**, and enable it

The server never lends out a token of its own. If the header is missing or
misspelled, chart tools answer that they need your Datawrapper token.

Claude stores the header value securely and never displays it again. Note: the
**Request headers** option is currently in beta and may not be visible to every
account yet — if you don't see it, only the shared-credential option below is
available to you for now.

**Shared connector, everyone uses the same credential (admin-provisioned)**

If an organization admin is adding this once for the whole org (Team/Enterprise
**Organization Settings > Connectors**), the same **No sign-in** + **Request
headers** flow above works there too — but the credential is shared by
everyone who uses that connector, not per-person. Claude has no way to attach
a different header value per user to a single connector. If each person needs
their own Datawrapper account on an org-wide connector, turn on the server's
[sign-in page](#turning-on-the-sign-in-page) and add the connector without a
header, so each person signs in with their own token.

## Claude Code

This also covers the Code tab in Claude Desktop. For Chat and Cowork, see
[Claude Desktop](#claude-desktop).

**Using the plugin marketplace (recommended)**

```bash
claude plugin marketplace add palewire/datawrapper-mcp
claude plugin install datawrapper-mcp@datawrapper-mcp
```

From version 0.5.0, the server
[asks for your token](#connecting-without-a-token-in-your-settings-new) the first
time it needs it. Or set `DATAWRAPPER_ACCESS_TOKEN` in your environment before
starting Claude Code. On macOS, a GUI-launched app (not started from a terminal) won't see
a variable set in your shell profile — run `launchctl setenv
DATAWRAPPER_ACCESS_TOKEN your-token-here` once, then fully quit and
relaunch the app. See [`.claude-plugin/`](.claude-plugin/) in this
repository for what gets installed.

If you'd rather avoid environment variables entirely, skip the plugin and
use the plain `.mcp.json` method in the "Using uvx" section below, which
accepts a literal token value with no environment variable required.

**Using uvx**

Add this to `.mcp.json` in your project root:

```json
{
  "mcpServers": {
    "datawrapper": {
      "type": "stdio",
      "command": "uvx",
      "args": ["datawrapper-mcp"],
      "env": {
        "DATAWRAPPER_ACCESS_TOKEN": "your-token-here"
      }
    }
  }
}
```

**Using pip**

First install the package:

```bash
pip install datawrapper-mcp
```

Then add this to `.mcp.json`:

```json
{
  "mcpServers": {
    "datawrapper": {
      "type": "stdio",
      "command": "datawrapper-mcp",
      "env": {
        "DATAWRAPPER_ACCESS_TOKEN": "your-token-here"
      }
    }
  }
}
```

**Secure secrets**

Claude Code expands `${VAR}` in `.mcp.json`, so you can reference an environment
variable already set in your shell instead of writing the token into a file that
might get committed:

```json
{
  "mcpServers": {
    "datawrapper": {
      "type": "stdio",
      "command": "uvx",
      "args": ["datawrapper-mcp"],
      "env": {
        "DATAWRAPPER_ACCESS_TOKEN": "${DATAWRAPPER_ACCESS_TOKEN}"
      }
    }
  }
}
```

Verify with `claude mcp list` after adding the server; the first use requires
interactive approval.

## VS Code Copilot

Add this to `.vscode/mcp.json` in your workspace (or run **MCP: Open User
Configuration** to add it for every workspace):

```json
{
  "inputs": [
    {
      "type": "promptString",
      "id": "datawrapper-token",
      "description": "Datawrapper API token",
      "password": true
    }
  ],
  "servers": {
    "datawrapper": {
      "type": "stdio",
      "command": "uvx",
      "args": ["datawrapper-mcp"],
      "env": {
        "DATAWRAPPER_ACCESS_TOKEN": "${input:datawrapper-token}"
      }
    }
  }
}
```

The `inputs` block prompts for your token the first time the server starts and
keeps it out of version control instead of hardcoding it in `env`.

## Cursor

Add this to `.cursor/mcp.json`:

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

Cursor doesn't expand environment variables in `mcp.json`, so the token has to be
a literal value here — consider adding `.cursor/mcp.json` to `.gitignore` if the
file will hold a real token.

## ChatGPT

ChatGPT's MCP support (Developer Mode) only speaks HTTP, not stdio, so this
requires a running streamable-http deployment (see
[Kubernetes Deployment](#kubernetes-deployment) below).

1. Go to Settings > Apps & Connectors > Advanced Settings and toggle **Developer mode** on
2. Go to Settings > Connectors, click **Add custom connector**
3. Enter a name, description, and your server's `/mcp` URL, e.g. `https://your-domain.example/mcp`
4. Choose an auth method (OAuth, API key, or none) and click **Save**
5. In a chat, click **+** > **More** > **Developer Mode** and select the connector

The server needs your own Datawrapper token, either through its
[sign-in page](#signing-in-on-a-hosted-server) (choose **OAuth**) or in the header
`Authorization: Bearer <token>`. Chart tools refuse calls that arrive without it.

## OpenAI Codex

**CLI with uvx**

Add this to `~/.codex/config.toml`:

```toml
[mcp_servers.datawrapper]
args = ["datawrapper-mcp"]
command = "uvx"
startup_timeout_sec = 30

[mcp_servers.datawrapper.env]
DATAWRAPPER_ACCESS_TOKEN = "your-token-here"
```

**CLI with pip**

First install the package:

```bash
pip install datawrapper-mcp
```

Then add this to `~/.codex/config.toml`:

```toml
[mcp_servers.datawrapper]
command = "datawrapper-mcp"
startup_timeout_sec = 30

[mcp_servers.datawrapper.env]
DATAWRAPPER_ACCESS_TOKEN = "your-token-here"
```

**Secure secrets**

For enhanced security, you can configure a pass-through environment variable by ensuring that `DATAWRAPPER_ACCESS_TOKEN` is set in your environment, and replacing this in your `config.toml`:

```toml
[mcp_servers.datawrapper.env]
DATAWRAPPER_ACCESS_TOKEN = "your-token-here"
```

With this:

```toml
env_vars = ["DATAWRAPPER_ACCESS_TOKEN"]
```

This ensures that the value set for `DATAWRAPPER_ACCESS_TOKEN` in your environment is passed through to Codex without having to store the secret as text in a config file.

**Desktop application**

If you're using the [Codex Desktop Application](https://openai.com/codex/), you can set up the MCP in your settings under `MCP servers`:

1. Under Custom servers, click `Add server`
2. Under Name, enter `datawrapper-mcp`
3. Select STDIO
4. Under Command to launch, type `uvx` ([you must have uv installed](https://docs.astral.sh/uv/getting-started/installation/))
5. Under Arguments, add `datawrapper-mcp`
6. Under Environment variables, add `DATAWRAPPER_ACCESS_TOKEN` as the key and your token as the value
7. Click Save

## OpenClaw

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first, and
make sure `uvx` is on `PATH`. Without it the server can't start.

**Using the ClawHub plugin**

```bash
openclaw plugins install clawhub:datawrapper-mcp
```

Set `DATAWRAPPER_ACCESS_TOKEN` in your environment before starting the
gateway, then run `openclaw gateway restart`. See
[`openclaw-plugin/`](openclaw-plugin/) in this repository for what gets
installed.

Versions 0.4.0 and earlier of the plugin could be left out when OpenClaw
started, with no error
([issue #72](https://github.com/palewire/datawrapper-mcp/issues/72)). Use a
later version, or the manual configuration below.

**Manual configuration**

Add this to `openclaw.json`:

```json
{
  "mcp": {
    "servers": {
      "datawrapper": {
        "command": "uvx",
        "args": ["datawrapper-mcp"],
        "env": {
          "DATAWRAPPER_ACCESS_TOKEN": "your-token-here"
        }
      }
    }
  }
}
```

Then confirm that it connects. OpenClaw only allows this check while the gateway
is stopped:

```bash
openclaw gateway stop
openclaw mcp probe
openclaw gateway start
```

## Kubernetes Deployment

For enterprise deployments, this server can be deployed to Kubernetes using HTTP transport.

### Building the Docker Image

```bash
docker build -t datawrapper-mcp:latest .
```

### Running with Docker

```bash
docker run -p 8501:8501 \
  -e MCP_SERVER_HOST=0.0.0.0 \
  -e MCP_SERVER_PORT=8501 \
  datawrapper-mcp:latest
```

The server needs no Datawrapper token of its own. Each person who connects sends
theirs in the header `Authorization: Bearer <token>`. Over HTTP the server never
uses a token from its own settings and never opens files on its disk. Serve it
over HTTPS so tokens are protected on the way.

### Environment Variables

- `MCP_SERVER_HOST`: Server host (default: `0.0.0.0`)
- `MCP_SERVER_PORT`: Server port (default: `8501`)
- `MCP_SERVER_NAME`: Server name (default: `datawrapper-mcp`)
- `SIGN_IN_SECRET`, `PUBLIC_URL`, `SIGN_IN_EXTRA_APPS`: see below

### Turning on the sign-in page

The sign-in page lets people connect by adding your server's address, without
setting up a header. It is off until you set `SIGN_IN_SECRET`.

| Setting | What it is |
| --- | --- |
| `SIGN_IN_SECRET` | The key that encrypts everything the server hands out. At least 32 characters. Keep it private. |
| `PUBLIC_URL` | The https address people reach the server at, with nothing after the host name. |
| `SIGN_IN_EXTRA_APPS` | Optional. More return addresses to allow, separated by commas. `*` is a wildcard. |

Make a secret with:

```bash
openssl rand -base64 32
```

The server stops at startup if a setting is wrong.

Only known apps may use the page: Claude, ChatGPT, VS Code, Cursor and apps
running on the person's own computer. Add others with `SIGN_IN_EXTRA_APPS`.
While the page is on, every MCP request needs a token, including ones for tools
that don't touch Datawrapper. A token given only as the `access_token` tool
argument is no longer enough.

An access token lasts an hour and is renewed automatically. A connection ends
after 30 days without use, and after 180 days in any case.

Limits to know about:

- The server saves no tokens, so it can't end one person's connection. They do
  that by deleting the token in Datawrapper.
- Whoever holds the secret can read the Datawrapper token inside any encrypted
  value they get hold of.
- Changing the secret signs everyone out.
- Run one copy of the server. It remembers in memory which one-time codes and
  refresh tokens have been used, so a second copy would not know, and a restart
  forgets them.

### Health Check Endpoint

The HTTP server includes a `/healthz` endpoint for Kubernetes liveness and readiness probes:

```bash
curl http://localhost:8501/healthz
# Returns: {"status": "healthy", "service": "datawrapper-mcp"}
```

### Discovery Endpoint

The HTTP server serves a `/.well-known/mcp.json` endpoint for MCP client auto-discovery:

```bash
curl http://localhost:8501/.well-known/mcp.json
```

### Kubernetes Configuration Example

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: datawrapper-mcp
spec:
  replicas: 1
  selector:
    matchLabels:
      app: datawrapper-mcp
  template:
    metadata:
      labels:
        app: datawrapper-mcp
    spec:
      containers:
        - name: datawrapper-mcp
          image: datawrapper-mcp:latest
          ports:
            - containerPort: 8501
          livenessProbe:
            httpGet:
              path: /healthz
              port: 8501
            initialDelaySeconds: 5
            periodSeconds: 30
          readinessProbe:
            httpGet:
              path: /healthz
              port: 8501
            initialDelaySeconds: 5
            periodSeconds: 10
---
apiVersion: v1
kind: Service
metadata:
  name: datawrapper-mcp
spec:
  selector:
    app: datawrapper-mcp
  ports:
    - protocol: TCP
      port: 8501
      targetPort: 8501
```
