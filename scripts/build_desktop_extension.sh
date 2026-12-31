#!/usr/bin/env bash
# Build the Claude Desktop extension from desktop-extension/ and this checkout.
#
# The finished file is build/datawrapper-mcp.mcpb. It holds the server and a list
# of the exact packages it needs. Claude Desktop downloads those at install time.
#
# Usage: make desktop-extension
set -euo pipefail

MCPB=@anthropic-ai/mcpb@2.1.2

root="$(cd "$(dirname "$0")/.." && pwd)"
uv="${UV:-uv}"
folder="$root/build/desktop-extension"
constraints="$root/build/desktop-extension-constraints.txt"
bundle="$root/build/datawrapper-mcp.mcpb"

rm -rf "$folder" "$bundle"
mkdir -p "$folder"
cp -R "$root/desktop-extension/." "$folder"
cd "$folder"

"$uv" build --quiet --wheel --out-dir "$folder" "$root"

# Keep to the versions in our own uv.lock, which are the ones the tests use.
"$uv" export --quiet --project "$root" --locked --no-default-groups \
    --no-emit-project --no-hashes --output-file "$constraints"
"$uv" add --quiet --no-sync --constraints "$constraints" ./datawrapper_mcp-*.whl

npx --yes "$MCPB" pack "$folder" "$bundle"
