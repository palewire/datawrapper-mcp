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
Deptry dependency checks, Vulture unused code checks, Zizmor workflow audits).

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

# Releasing

Our release process is automated as a [continuous deployment](https://en.wikipedia.org/wiki/Continuous_deployment) via the [GitHub Actions](https://github.com/features/actions) framework. The logic that governs the process is stored in the `workflows` directory.

That means that everything necessary to make a release can be done with a few clicks on the GitHub website. All you need to do is make a [tagged release](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository), then wait for the computers to handle the job.

Before you can begin, you have to do the following one-time configuration:

* Visit PyPI and [create an API key](https://pypi.org/help/#apitoken) with permission to release a package
* Save the key as a secret called `PYPI_API_TOKEN` [in your repository settings](https://docs.github.com/en/codespaces/managing-codespaces-for-your-organization/managing-encrypted-secrets-for-your-repository-and-organization-for-github-codespaces)

Once that is done, you can automatically release new versions. Here’s how to do it, step by step. The screenshots are from a different repository, but the process is the same.

## 1. Go to the releases page

The first step is to visit your repository's homepage and click on the "releases" headline in the right rail.

![Release button](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-releases-button.png)

## 2. Click 'Draft a new release'

Note the number of the latest release. Click the "Draft a new release" button in the upper-right corner. If you don't see this button, you do not have permission to make a release. Only the maintainers of the repository are able to release new code.

![Draft button](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-draft-button.png)

## 3. Create a new tag

Think about how big your changes are and decide if you're a major, minor or patch release.

All version numbers should feature three numbers separated by the periods, like `1.0.1`. If you're making a major release that isn't backwards compatible, the latest release’s first number should go up by one. If you're making a minor release by adding a feature or major a large change, the second number should go up. If you're only fixing bugs or making small changes, the third number should go up.

If you're unsure, review the standards defined at [semver.org](https://semver.org) to help make a decision. In the end don't worry about it too much. Our version numbers don't need to be perfect. They just need to be three numbers separated by periods.

Once you've settled on the number for your new release, click on the "Choose a tag" pull down.

![Tag button](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-tag-button.png)

Enter your version number into the box. Then click the "Create new tag" option that appears.

![Tag dropdown](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-name-tag.png)

## 4. Name the release

Enter the same number into the "Release title" box.

![Name box](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-name-release.png)

## 5. Auto-generate release notes

Click the "Auto-generate release notes" button in the upper right corner of the large description box.

![Auto-generate release notes button](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-changelog-button.png)

That should fill in the box below. What appears will depend on how many pull requests you've merged since the last release.

![Auto-generate release notes results](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-changelog-entered.png)

## 6. Publish the release

Click the green button that says "Publish release" at the bottom of the page.

![Publish button](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-publish-button.png)

## 7. Wait for the Action to finish

GitHub will take you to a page dedicated to your new release and start an automated process that release our new version to the world. Follow its progress by clicking on the Actions tab near the top of the page.

![Release page](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-release-published.png)

That will take you to the Actions monitoring page. The task charged with publishing your release should be at the top.

![Actions page](https://raw.githubusercontent.com/palewire/python-open-source-template/main/.github/images/releasing-actions-start.png)

After a few minutes, the process there should finish and show a green check mark. When it does, visit your package’s page on [PyPI](https://pypi.org/), where you should see the latest version displayed at the top of the page.

If the action fails, something has gone wrong with the deployment process. You can click into its debugging panel to search for the cause or ask the project maintainers for help.

## What else gets published

A single tagged release also publishes this package to the [MCP Registry](https://registry.modelcontextprotocol.io/), [ClawHub](https://clawhub.ai/palewire/plugins/datawrapper-mcp) (for OpenClaw), and Docker Hub, and updates the Docker tar attached to the release. Each of those uses a version number of its own, and they don't all stay in sync automatically:

| File                             | What it's for                          | Bumped by                                                                         |
| --------------------------------- | --------------------------------------- | ---------------------------------------------------------------------------------- |
| (no file — derived from the git tag) | PyPI package version                | Automatic. `setuptools_scm` reads the tag at build time; nothing to edit.          |
| `server.json`                     | MCP Registry listing                    | Automatic, but only in CI's ephemeral checkout — the committed file is expected to lag behind and show an old version. That's fine; it isn't what actually gets published. |
| `openclaw-plugin/package.json`    | ClawHub / OpenClaw plugin                | Same as `server.json` — CI bumps its own ephemeral copy before publishing. The committed value drifting behind the latest release is expected. |
| `.claude-plugin/plugin.json`      | Claude Code plugin marketplace          | **Manual.** Nothing bumps this file automatically, and it's read directly from the repo — a stale version here is a real, user-visible bug, not cosmetic drift. Bump it in the same PR that prepares a release. |

If you forget the last one, CI will fail the `check-claude-plugin-version` job on the tag push, and nothing will go to PyPI, the MCP Registry or ClawHub. Those three wait for every check in that workflow to pass. Docker Hub and the Docker tar don't wait, because separate workflows publish them. To fix it, merge a PR that sets `.claude-plugin/plugin.json`'s `version` field to the next version number, then make a new release with that number. Don't reuse the old number: Docker may already have published it, and one number should never mean two different builds.
