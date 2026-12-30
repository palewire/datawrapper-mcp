#!/usr/bin/env bash
# Download and build the example MCP Apps host that the browser test opens.
#
# The host is examples/basic-host from modelcontextprotocol/ext-apps, which is
# not published to npm. It is built in .cache/mcp-apps-host, and nothing is done
# if that folder already holds a finished build of the commit below.
#
# Usage: make mcp-apps-host
set -euo pipefail

# The v2.2.0 release.
COMMIT=7ddbd2d16feb3ed9150b58e02dbc19bb36f069b0

root="$(cd "$(dirname "$0")/.." && pwd)"
host_dir="$root/.cache/mcp-apps-host"
# Change the last word when the edits below change, so old builds are replaced.
build="$COMMIT with-downloads"

# Written last, so a build that stopped halfway is started again.
if [ "$(cat "$host_dir/.built" 2>/dev/null)" = "$build" ]; then
    echo "MCP Apps host is already built in $host_dir"
    exit 0
fi

rm -rf "$host_dir"
mkdir -p "$host_dir"
cd "$host_dir"
git init --quiet
git fetch --quiet --depth 1 https://github.com/modelcontextprotocol/ext-apps "$COMMIT"
git checkout --quiet FETCH_HEAD

# The host answers "404 Not Found" for its sandbox page when any folder above it
# starts with a dot, as .cache does. Naming the folder separately fixes that.
serve=examples/basic-host/serve.ts
sed 's|res.sendFile(join(DIRECTORY, "sandbox.html"));|res.sendFile("sandbox.html", { root: DIRECTORY });|' \
    "$serve" > "$serve.new"
mv "$serve.new" "$serve"
grep --quiet 'root: DIRECTORY' "$serve"

# The host can't save files for a preview. With "downloads" in its address, make
# it say that it can and save them through the browser.
implementation=examples/basic-host/src/implementation.ts
python3 - "$implementation" <<'PYTHON'
import sys
from pathlib import Path

path = Path(sys.argv[1])
code = path.read_text()
edits = {
    "    openLinks: {},\n": """    openLinks: {},
    ...(new URLSearchParams(location.search).has("downloads") && { downloadFile: {} }),
""",
    "  appBridge.onopenlink = ": """  appBridge.ondownloadfile = async ({ contents }) => {
    for (const item of contents) {
      if (item.type !== "resource" || !("blob" in item.resource)) return { isError: true };
      const link = document.createElement("a");
      link.href = `data:${item.resource.mimeType};base64,${item.resource.blob}`;
      link.download = item.resource.uri.split("/").pop()!;
      link.click();
    }
    return {};
  };

  appBridge.onopenlink = """,
}
for old, new in edits.items():
    if code.count(old) != 1:
        sys.exit(f"Expected exactly one {old!r} in {path}")
    code = code.replace(old, new)
path.write_text(code)
PYTHON

# Install only what the host needs, not every example. This also builds the
# library the host imports, using the copy of bun that npm installs.
npm ci --workspace examples/basic-host --include-workspace-root
npm run build --workspace examples/basic-host

echo "$build" > .built
