"""Tests for scripts/release.py, using throwaway git repositories and no GitHub."""

from __future__ import annotations

import json
import shutil
from typing import TYPE_CHECKING

import pytest
from click import ClickException
from click.testing import CliRunner

from scripts import release
from scripts.release import ROOT, VERSION_FILES, Releaser, main
from scripts.worktree_prune import run_command

if TYPE_CHECKING:
    from pathlib import Path

PASSED = [{"status": "completed", "conclusion": "success", "url": "https://run"}]


class Repo:
    """A checkout with its own origin. Calls to gh are recorded, never made."""

    def __init__(self, folder: Path) -> None:
        self.root = folder / "repo"
        self.gh_calls: list[list[str]] = []
        self.runs = PASSED
        origin = folder / "origin.git"
        run_command(folder, ["git", "init", "--bare", "-b", "main", str(origin)])
        run_command(folder, ["git", "clone", str(origin), str(self.root)])
        for key, value in {
            "user.name": "t",
            "user.email": "t@example.com",
            "core.hooksPath": "/dev/null",
        }.items():
            self.git("config", key, value)
        self.git("checkout", "-b", "main")
        for path in VERSION_FILES:
            (self.root / path).parent.mkdir(exist_ok=True)
            shutil.copy(ROOT / path, self.root / path)
        self.releaser.set_version("0.4.0")
        self.save("start")
        self.git("tag", "0.4.0")
        self.git("push", "origin", "0.4.0")

    @property
    def releaser(self) -> Releaser:
        return Releaser(self.root)

    def git(self, *args: str) -> str:
        return self.releaser.run("git", *args)

    def save(self, message: str) -> None:
        self.git("add", ".")
        self.git("commit", "-m", message)
        self.git("push", "origin", "main")

    def run(self, cwd: Path, argv: list[str], timeout: float | None = None):
        if argv[0] != "gh":
            return run_command(cwd, argv, timeout)
        self.gh_calls.append(argv)
        output = json.dumps(self.runs) if argv[1] == "run" else "https://made"
        return run_command(cwd, ["echo", output])


@pytest.fixture
def repo(tmp_path, monkeypatch):
    made = Repo(tmp_path)
    monkeypatch.setattr(release, "run_command", made.run)
    monkeypatch.setattr(release, "ROOT", made.root)
    return made


def test_prepare_sets_every_version_and_opens_a_pull_request(repo):
    before = (repo.root / "server.json").read_text()

    assert repo.releaser.prepare("0.5.0") == "https://made"

    assert repo.releaser.local_version() == "0.5.0"
    assert repo.git("branch", "--show-current") == "release/0.5.0"
    assert repo.git("status", "--porcelain") == ""
    assert "release/0.5.0" in repo.git("ls-remote", "--heads", "origin")
    # Only the numbers change, so the rest of each file keeps its layout.
    assert (repo.root / "server.json").read_text() == before.replace("0.4.0", "0.5.0")
    assert repo.gh_calls[0][:3] == ["gh", "pr", "create"]


@pytest.mark.parametrize("version", ["v0.5.0", "0.5", "0.5.0rc1", "0.05.0"])
def test_prepare_refuses_a_malformed_version(repo, version):
    with pytest.raises(ClickException, match="not a version number"):
        repo.releaser.prepare(version)


@pytest.mark.parametrize("version", ["0.4.0", "0.3.9"])
def test_prepare_refuses_a_version_that_is_not_new(repo, version):
    with pytest.raises(ClickException, match="must be higher"):
        repo.releaser.prepare(version)


def test_prepare_refuses_uncommitted_changes(repo):
    (repo.root / "notes.txt").write_text("unfinished")
    with pytest.raises(ClickException, match="uncommitted"):
        repo.releaser.prepare("0.5.0")
    assert repo.gh_calls == []


def test_publish_releases_the_commit_on_main(repo):
    repo.releaser.set_version("0.5.0")
    repo.save("release")

    result = CliRunner().invoke(main, ["publish"], input="y\n")

    assert result.exit_code == 0, result.output
    commit = repo.git("rev-parse", "origin/main")
    assert repo.gh_calls[-1][:6] == [
        *("gh", "release", "create", "0.5.0", "--target", commit)
    ]


def test_publish_stops_when_the_answer_is_no(repo):
    repo.releaser.set_version("0.5.0")
    repo.save("release")
    assert CliRunner().invoke(main, ["publish"], input="n\n").exit_code == 1
    assert not any(call[1] == "release" for call in repo.gh_calls)


@pytest.mark.parametrize(
    ("runs", "message"),
    [
        ([], "haven't started"),
        ([PASSED[0] | {"status": "in_progress", "conclusion": ""}], "in_progress"),
        ([PASSED[0] | {"conclusion": "failure"}], "failure"),
    ],
)
def test_publish_waits_for_the_checks(repo, runs, message):
    repo.releaser.set_version("0.5.0")
    repo.save("release")
    repo.runs = runs
    result = CliRunner().invoke(main, ["publish", "--yes"])
    assert result.exit_code == 1
    assert message in result.output
    assert not any(call[1] == "release" for call in repo.gh_calls)


def test_publish_refuses_a_version_already_released(repo):
    result = CliRunner().invoke(main, ["publish", "--yes"])
    assert "must be higher" in result.output


def test_check_finds_versions_that_differ(repo):
    file = repo.root / "openclaw-plugin/package.json"
    file.write_text(file.read_text().replace("0.4.0", "0.2.4"))
    result = CliRunner().invoke(main, ["check"])
    assert result.exit_code == 1
    assert "openclaw-plugin/package.json: 0.2.4" in result.output


def test_check_compares_the_files_with_the_tag(repo):
    assert CliRunner().invoke(main, ["check", "--tag", "0.4.0"]).exit_code == 0
    result = CliRunner().invoke(main, ["check", "--tag", "0.5.0"])
    assert result.exit_code == 1
    assert "This release is 0.5.0, but the files say 0.4.0" in result.output


def test_check_notices_a_missing_version(repo):
    (repo.root / "server.json").write_text('{"version": "0.4.0"}')
    result = CliRunner().invoke(main, ["check"])
    assert "server.json should hold 2 version(s), not 1" in result.output
