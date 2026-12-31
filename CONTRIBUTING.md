# Contributing

Clone the repository. Move into the directory on your terminal.

Prepare the checkout and install all dependency groups.

```sh
make bootstrap
```

The command can be run in either the primary checkout or a linked worktree
(e.g. `git worktree add`). See `scripts/worktree_bootstrap.py` for its
environment-file behavior.

Install pre-commit to run a battery of automatic quick fixes against your work.

```sh
uv run pre-commit install
```

Run the fast, non-mutating checks (Ruff lint/format, `ty` static typing,
Deptry dependency checks, Vulture unused code checks, Zizmor workflow audits, matching version numbers).

```sh
make check
```

Run the complete local verification suite, including tests, the manifest
check, and a package build, before opening a pull request.

```sh
make verify
```

Run just the tests.

```sh
make test
```

See `make help` for the full list of available commands.

`make test` includes a golden-snapshot test (`tests/test_schema_snapshot.py`)
that compares the live MCP tool/resource schema against
`tests/snapshots/mcp_schema.json`, to catch wire-format drift from FastMCP or
MCP SDK upgrades. If a diff there is expected — a deliberate tool/resource
change, or a dependency upgrade that legitimately changes the schema —
regenerate it with `make update-schema-snapshot` and review the diff before
committing it.

Before you release your package, be sure to customize the `setup.py` file to fit your project.

### Browser test

One test checks that the chart preview from `create_chart` really shows up in an
MCP Apps host, the kind of app that draws the preview inside a chat. It opens
the [example host](https://github.com/modelcontextprotocol/ext-apps/tree/main/examples/basic-host)
in Chromium, calls the tool and looks for the chart image. Datawrapper itself is
faked, so no token is needed. You do need Node.js, an internet connection and
port 8081 free.

```sh
make browser-test
```

The first run downloads and builds the host in `.cache/mcp-apps-host`. To update
it, change the commit in `scripts/build_mcp_apps_host.sh`. Each run saves a
picture of the page to `browser-screenshots/`. `make test` leaves this test out.

### Keeping your token in 1Password

The tests never need a Datawrapper token. To try your changes against the real
Datawrapper, keep your token in a 1Password Environment (a named set of
variables) and run:

```bash
make run-with-secrets ARGS="datawrapper-mcp"
```

Set up each computer once:

1. Follow steps 1 to 3 of [the installation guide](INSTALLATION.md#keeping-your-token-in-1password)
   to make an Environment and copy its ID.
2. Save the ID, with yours in place of `YOUR_ID`:

   ```bash
   mkdir -p ~/.config/datawrapper-mcp && echo YOUR_ID > ~/.config/datawrapper-mcp/personal-environment-id
   ```

3. Optional: to skip the 1Password approval prompt, or to work over ssh, make a
   [service account](https://www.1password.dev/service-accounts/get-started) (a
   read-only key) that can open only that Environment. Copy the key, then save it:

   ```bash
   (umask 077; mkdir -p ~/.config/datawrapper-mcp; pbpaste > ~/.config/datawrapper-mcp/1password-key)
   ```

Any program that runs under your login can read a saved key, and so everything in
the Environment it opens.

## Releasing

A release is two commands with a pull request in between. Only the maintainers can make one. You need the [`gh` tool](https://cli.github.com/), signed in to an account that can write to this repository.

### 1. Choose a number

Use three numbers separated by periods, like `1.0.1`. Raise the first for a major release that breaks how people use the package, the second for new features, and the third for fixes and small changes. If you're unsure, see [semver.org](https://semver.org), but don't worry about it too much.

### 2. Prepare it

From a checkout with no uncommitted changes:

```bash
make release-prepare VERSION=0.5.0
```

This makes a branch from the latest `main`, sets the version number in every file that holds one, and opens a pull request. Review and merge it like any other.

### 3. Publish it

Once the checks on `main` pass:

```bash
make release-publish
```

This stops if a number doesn't match, if the version was already released, or if any check on `main` hasn't passed. Otherwise it asks you to confirm, then creates the GitHub release with notes drawn from the merged pull requests.

### 4. Wait for it to go out

Creating the release starts the [Continuous deployment](https://github.com/palewire/datawrapper-mcp/actions/workflows/continuous-deployment.yaml) workflow. It runs every check again. Only if they all pass does it publish to PyPI, and then to the rest.

If one of the later steps fails, open the run and choose "Re-run failed jobs". What already went out is left alone.

## What gets published

| Where | What it uses for a version |
| ----- | -------------------------- |
| [PyPI](https://pypi.org/project/datawrapper-mcp/) | The git tag, read when the package is built |
| [MCP Registry](https://registry.modelcontextprotocol.io/) | `server.json`, in two places |
| [ClawHub](https://clawhub.ai/palewire/plugins/datawrapper-mcp), for OpenClaw | `openclaw-plugin/package.json` |
| [Docker Hub](https://hub.docker.com/r/palewire/datawrapper-mcp) and the Docker file attached to the release | The git tag, passed in when the image is built |
| Claude Desktop extension, attached to the release as `datawrapper-mcp.mcpb` | `desktop-extension/manifest.json` |
| Claude Code plugin | `.claude-plugin/plugin.json`, read straight from `main` as soon as the pull request is merged |

Don't edit these numbers by hand. Every pull request checks that they match each other, and a release checks that they match its tag. If you make a release on the GitHub website with a number the files don't have, nothing is published. Delete the release and its tag, then start from step 2.
