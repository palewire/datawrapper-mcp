#!/bin/sh
# Run one command with the Datawrapper token from your 1Password Environment.
#
# Call it with: make run-with-secrets ARGS="datawrapper-mcp"
#
# A 1Password Environment is a named set of variables. Two files in your home
# folder say how to open yours, so this works the same in every worktree:
#
#   personal-environment-id  The ID of your Environment. It is not secret.
#   1password-key            Optional. A read-only 1Password key (a service
#                            account token). Without it, 1Password asks you to
#                            approve access in its app.
#
# Nothing is saved in the project, and the command never receives the key.
set -eu

folder="${XDG_CONFIG_HOME:-$HOME/.config}/datawrapper-mcp"
id_file="$folder/personal-environment-id"
key_file="$folder/1password-key"

fail() {
	echo "$1" >&2
	echo "See 'Keeping your token in 1Password' in CONTRIBUTING.md." >&2
	exit 1
}

[ "$#" -gt 0 ] || fail 'Say what to run, for example: make run-with-secrets ARGS="datawrapper-mcp"'
command -v op >/dev/null 2>&1 || fail "The 1Password command-line tool (op) is not installed."
[ -s "$id_file" ] || fail "No 1Password Environment is set. Expected its ID in $id_file."

environment_id="$(tr -d '[:space:]' <"$id_file")"
# The bad value is not repeated, in case someone saved a key here by mistake.
case "$environment_id" in
"" | *[!a-z0-9]*) fail "$id_file does not hold a 1Password Environment ID, which is only lowercase letters and numbers." ;;
esac

if [ -s "$key_file" ]; then
	# Refuse a key that other users of this computer can read. -L checks the real
	# file when this one is a link.
	[ -z "$(find -L "$key_file" \( -perm -040 -o -perm -004 \))" ] || fail "Other users can read $key_file. Fix it with: chmod 600 $key_file"
	OP_SERVICE_ACCOUNT_TOKEN="$(cat "$key_file")"
	export OP_SERVICE_ACCOUNT_TOKEN
fi

# Drop any token left in the shell, so only the one from 1Password is used.
unset DATAWRAPPER_ACCESS_TOKEN

# shellcheck disable=SC2016 # The inner shell expands these, after op sets them.
exec op run --environment "$environment_id" -- \
	env -u OP_SERVICE_ACCOUNT_TOKEN -u UV_ENV_FILE \
	sh -c '[ -n "${DATAWRAPPER_ACCESS_TOKEN:-}" ] || {
		echo "Your 1Password Environment has no DATAWRAPPER_ACCESS_TOKEN." >&2
		exit 1
	}
	exec "$@"' sh "${UV:-uv}" run --no-env-file "$@"
