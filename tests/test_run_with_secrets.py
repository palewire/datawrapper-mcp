"""Check the 1Password launcher with a stand-in `op` and made-up values."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "run-with-secrets.sh"

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="needs a Unix shell")


@pytest.fixture
def launcher(tmp_path):
    """Return a function that runs the script with a stand-in `op` and `uv`."""
    tools = tmp_path / "bin"
    tools.mkdir()
    # Called as: op run --environment ID -- COMMAND...
    (tools / "op").write_text(
        "#!/bin/sh\n"
        'echo "environment=$3 key=${OP_SERVICE_ACCOUNT_TOKEN:-none}"\n'
        "shift 4\n"
        '[ -z "$FAKE_TOKEN" ] || export DATAWRAPPER_ACCESS_TOKEN="$FAKE_TOKEN"\n'
        'exec "$@"\n'
    )
    (tools / "uv").write_text(
        "#!/bin/sh\n"
        'echo "ran=$* token=$DATAWRAPPER_ACCESS_TOKEN '
        'leaked=${OP_SERVICE_ACCOUNT_TOKEN:-no}"\n'
    )
    for tool in tools.iterdir():
        tool.chmod(0o755)
    settings = tmp_path / "config" / "datawrapper-mcp"
    settings.mkdir(parents=True)

    def run(*, environment_id="abc123", key=None, key_mode=0o600, stored="from-op"):
        if environment_id is not None:
            (settings / "personal-environment-id").write_text(f"{environment_id}\n")
        if key is not None:
            (settings / "1password-key").write_text(key)
            (settings / "1password-key").chmod(key_mode)
        return subprocess.run(
            [str(SCRIPT), "datawrapper-mcp"],
            capture_output=True,
            text=True,
            check=False,
            env={
                "PATH": f"{tools}{os.pathsep}/usr/bin{os.pathsep}/bin",
                "HOME": str(tmp_path),
                "XDG_CONFIG_HOME": str(tmp_path / "config"),
                "DATAWRAPPER_ACCESS_TOKEN": "stale-shell-value",
                "FAKE_TOKEN": stored,
            },
        )

    return run


def test_uses_the_1password_token_and_hides_the_key(launcher):
    result = launcher(key="made-up-key")

    assert result.returncode == 0, result.stderr
    assert "environment=abc123 key=made-up-key" in result.stdout
    assert "ran=run --no-env-file datawrapper-mcp token=from-op" in result.stdout
    assert "leaked=no" in result.stdout


def test_works_without_a_saved_key(launcher):
    result = launcher()

    assert result.returncode == 0, result.stderr
    assert "key=none" in result.stdout


def test_ignores_a_shell_token_when_the_environment_has_none(launcher):
    result = launcher(stored="")

    assert result.returncode == 1
    assert "has no DATAWRAPPER_ACCESS_TOKEN" in result.stderr
    assert "stale-shell-value" not in result.stdout


def test_explains_a_missing_environment_id(launcher):
    result = launcher(environment_id=None)

    assert result.returncode == 1
    assert "No 1Password Environment is set" in result.stderr


def test_does_not_repeat_a_key_saved_as_the_id(launcher):
    result = launcher(environment_id="ops_made-up-key")

    assert result.returncode == 1
    assert "does not hold a 1Password Environment ID" in result.stderr
    assert "ops_made-up-key" not in result.stderr


def test_refuses_a_key_other_users_can_read(launcher):
    result = launcher(key="made-up-key", key_mode=0o644)

    assert result.returncode == 1
    assert "Other users can read" in result.stderr
    assert "made-up-key" not in result.stderr
