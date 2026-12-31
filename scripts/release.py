"""Prepare a release and publish it, with every version number in step.

A release goes out in two steps::

    make release-prepare VERSION=0.5.0
    make release-publish

The first sets the version number in every file that holds one and opens a pull
request. Once that is merged, the second checks that the files match and that
every check passed on ``main``, then creates the GitHub release. Creating it
starts the workflow that publishes everywhere else.

``check`` confirms that the files match. It runs on every pull request, and on a
release it also compares them with the tag.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import click

from scripts.worktree_prune import run_command

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = "continuous-deployment.yaml"
VERSION_FILES = {
    ".claude-plugin/plugin.json": 1,
    "desktop-extension/manifest.json": 1,
    "openclaw-plugin/package.json": 1,
    # The server's own version, and the version of the PyPI package it runs.
    "server.json": 2,
}
"""Each file that holds our version number, and how many times it does."""

VERSION_LINE = re.compile(r'("version":\s*")([^"]*)(")')
VERSION_NUMBER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def parse_version(text: str) -> tuple[int, int, int]:
    """Turn a version number into numbers that can be compared.

    Args:
        text: The version, such as ``0.5.0``.

    Returns:
        The three parts as whole numbers.

    Raises:
        click.ClickException: If it isn't three numbers separated by periods.

    Examples:
        >>> parse_version("0.10.2") > parse_version("0.9.9")
        True
    """
    match = VERSION_NUMBER.fullmatch(text)
    if not match:
        msg = f"'{text}' is not a version number. Use three numbers, such as 0.5.0."
        raise click.ClickException(msg)
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def find_versions(path: str, text: str) -> list[str]:
    """Find the version numbers in one file.

    Args:
        path: The file's path, as listed in ``VERSION_FILES``.
        text: The file's contents.

    Returns:
        The version numbers, in the order they appear.

    Raises:
        click.ClickException: If the file holds more or fewer than expected.

    Examples:
        >>> find_versions(".claude-plugin/plugin.json", '{"version": "0.5.0"}')
        ['0.5.0']
    """
    found = [match.group(2) for match in VERSION_LINE.finditer(text)]
    if len(found) != VERSION_FILES[path]:
        msg = f"{path} should hold {VERSION_FILES[path]} version(s), not {len(found)}."
        raise click.ClickException(msg)
    return found


def shared_version(texts: dict[str, str]) -> str:
    """Read the one version number that every file should agree on.

    Args:
        texts: The contents of each file in ``VERSION_FILES``, by path.

    Returns:
        The version number.

    Raises:
        click.ClickException: If the files disagree, or the number isn't valid.

    Examples:
        >>> one = '{"version": "0.5.0"}'
        >>> shared_version({".claude-plugin/plugin.json": one})
        '0.5.0'
    """
    versions = {path: find_versions(path, text) for path, text in texts.items()}
    distinct = {version for found in versions.values() for version in found}
    if len(distinct) != 1:
        lines = [f"  {path}: {', '.join(found)}" for path, found in versions.items()]
        msg = "The version numbers don't match:\n" + "\n".join(lines)
        raise click.ClickException(msg)
    version = distinct.pop()
    parse_version(version)
    return version


@dataclass(frozen=True)
class Releaser:
    """Prepares and publishes releases from one checkout.

    Attributes:
        root: The checkout's folder.
    """

    root: Path

    def run(self, *argv: str) -> str:
        """Run a git or gh command and stop if it fails.

        Args:
            *argv: The program name followed by its arguments.

        Returns:
            What the command printed, without surrounding blank space.

        Raises:
            click.ClickException: If the command fails.

        Examples:
            >>> Releaser(ROOT).run("git", "--version").startswith("git version")
            True
        """
        result = run_command(self.root, list(argv))
        if result.returncode != 0:
            details = (result.stderr or result.stdout).strip()
            msg = f"'{' '.join(argv[:3])}' failed:\n{details}"
            raise click.ClickException(msg)
        return result.stdout.strip()

    def local_version(self) -> str:
        """Read the version number from the files in this checkout.

        Returns:
            The version number they share.

        Examples:
            >>> Releaser(ROOT).local_version().count(".")
            2
        """
        return shared_version(
            {path: (self.root / path).read_text("utf-8") for path in VERSION_FILES}
        )

    def set_version(self, version: str) -> None:
        """Write a version number into every file that holds one.

        Args:
            version: The new version number.

        Examples:
            >>> Releaser(ROOT).set_version("0.5.0")  # doctest: +SKIP
        """
        for path in VERSION_FILES:
            file = self.root / path
            text = file.read_text("utf-8")
            find_versions(path, text)
            file.write_text(VERSION_LINE.sub(rf"\g<1>{version}\g<3>", text), "utf-8")

    def released(self) -> list[str]:
        """List the versions already released, from the tags on GitHub.

        Returns:
            The version numbers, oldest first. Other tags are left out.

        Examples:
            >>> "0.4.0" in Releaser(ROOT).released()  # doctest: +SKIP
            True
        """
        lines = self.run("git", "ls-remote", "--tags", "--refs", "origin").splitlines()
        tags = [line.rsplit("/", 1)[-1] for line in lines]
        return sorted(filter(VERSION_NUMBER.fullmatch, tags), key=parse_version)

    def require_new(self, version: str) -> None:
        """Stop unless a version is higher than every release so far.

        Args:
            version: The version to check.

        Raises:
            click.ClickException: If it was released, or is lower than the latest.

        Examples:
            >>> Releaser(ROOT).require_new("0.5.0")  # doctest: +SKIP
        """
        released = self.released()
        if released and parse_version(version) <= parse_version(released[-1]):
            msg = f"{version} must be higher than the latest release, {released[-1]}."
            raise click.ClickException(msg)

    def prepare(self, version: str) -> str:
        """Set the version everywhere and open a pull request.

        Args:
            version: The version to release.

        Returns:
            The pull request's address.

        Raises:
            click.ClickException: If this checkout has uncommitted changes, the
                version isn't new, or a git or gh command fails.

        Examples:
            >>> Releaser(ROOT).prepare("0.5.0")  # doctest: +SKIP
        """
        parse_version(version)
        if self.run("git", "status", "--porcelain"):
            msg = "This checkout has uncommitted changes. Commit them first."
            raise click.ClickException(msg)
        self.require_new(version)
        branch = f"release/{version}"
        self.run("git", "fetch", "origin", "main")
        self.run("git", "switch", "--no-track", "-c", branch, "origin/main")
        self.set_version(version)
        self.run("git", "add", *VERSION_FILES)
        self.run("git", "commit", "-m", f"chore: release {version}")
        self.run("git", "push", "-u", "origin", branch)
        body = (
            f"Sets every version number to {version}.\n\nAfter this is merged and "
            "the checks on `main` pass, run `make release-publish`."
        )
        return self.run(
            *("gh", "pr", "create", "--base", "main", "--head", branch),
            *("--title", f"chore: release {version}", "--body", body),
        )

    def ready(self) -> tuple[str, str]:
        """Confirm that the latest commit on main can be released.

        Returns:
            The version number, and the commit to release.

        Raises:
            click.ClickException: If the version isn't new or doesn't match
                everywhere, or the checks haven't all passed.

        Examples:
            >>> Releaser(ROOT).ready()  # doctest: +SKIP
        """
        self.run("git", "fetch", "origin", "main")
        commit = self.run("git", "rev-parse", "origin/main")
        version = shared_version(
            {
                path: self.run("git", "show", f"{commit}:{path}")
                for path in VERSION_FILES
            }
        )
        self.require_new(version)
        runs = json.loads(
            self.run(
                *("gh", "run", "list", "--workflow", WORKFLOW, "--commit", commit),
                *("--branch", "main", "--event", "push", "--limit", "1"),
                *("--json", "status,conclusion,url"),
            )
        )
        if not runs:
            msg = f"The checks haven't started on {commit[:7]} yet. Try again soon."
            raise click.ClickException(msg)
        if runs[0]["conclusion"] != "success":
            state = runs[0]["conclusion"] or runs[0]["status"]
            msg = f"The checks on main haven't passed ({state}): {runs[0]['url']}"
            raise click.ClickException(msg)
        return version, commit

    def publish(self, version: str, commit: str) -> str:
        """Create the GitHub release, which starts publishing everywhere else.

        Args:
            version: The version to release, used as the tag and the title.
            commit: The commit to release.

        Returns:
            The release's address.

        Examples:
            >>> Releaser(ROOT).publish("0.5.0", "abc1234")  # doctest: +SKIP
        """
        return self.run(
            *("gh", "release", "create", version, "--target", commit),
            *("--title", version, "--generate-notes"),
        )


@click.group()
def main() -> None:
    """Prepare and publish releases.

    Examples:
        >>> from click.testing import CliRunner
        >>> "prepare" in CliRunner().invoke(main, ["--help"]).output
        True
    """


@main.command()
@click.option("--tag", default="", help="Also require this version, on a release.")
def check(tag: str) -> None:
    """Check that every version number matches.

    Args:
        tag: The release's tag, or an empty string when there isn't one.

    Raises:
        click.ClickException: If the numbers differ from each other or the tag.

    Examples:
        >>> from click.testing import CliRunner
        >>> CliRunner().invoke(main, ["check"]).exit_code
        0
    """
    version = Releaser(ROOT).local_version()
    if tag and tag != version:
        msg = (
            f"This release is {tag}, but the files say {version}. Delete the "
            f"release and its tag, then use 'make release-prepare VERSION={tag}'."
        )
        raise click.ClickException(msg)
    click.echo(f"Every version number is {version}.")


@main.command()
@click.argument("version")
def prepare(version: str) -> None:
    """Set VERSION everywhere and open a pull request.

    Args:
        version: The version to release.

    Examples:
        >>> from click.testing import CliRunner
        >>> CliRunner().invoke(main, ["prepare", "v1"]).exit_code
        1
    """
    click.echo(Releaser(ROOT).prepare(version))
    click.echo("Once it is merged and main passes, run 'make release-publish'.")


@main.command()
@click.option("--yes", is_flag=True, help="Skip the question. Checks still run.")
def publish(yes: bool) -> None:
    """Publish the version that is on main.

    Args:
        yes: Skip the question before publishing.

    Examples:
        >>> from click.testing import CliRunner
        >>> CliRunner().invoke(main, ["publish", "--help"]).exit_code
        0
    """
    releaser = Releaser(ROOT)
    version, commit = releaser.ready()
    click.echo(f"{version} is ready to release from {commit[:7]}. Every check passed.")
    if not yes:
        click.confirm("Publish it everywhere? This can't be undone.", abort=True)
    click.echo(releaser.publish(version, commit))


if __name__ == "__main__":
    main()
