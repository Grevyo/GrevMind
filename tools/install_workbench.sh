#!/bin/sh
# Puts Node and the coding agent CLIs on the SSD for the GrevMind workbench.
# Runs as GrevZima, needs no Docker or sudo. Versions are pinned and were at
# least two weeks old when chosen; install scripts are skipped (OpenCode's
# misreads ZimaOS, so its Linux build is listed directly); Node is checked against its published SHA256.
set -eu

ROOT=/media/SSD-SanDisk/GrevMind
NODE_VERSION=v24.21.0
CODEX=0.162.1
CLAUDE=2.1.296
OPENCODE=1.19.0

NODE_DIR=$ROOT/runtime/node-$NODE_VERSION
TOOLS=$ROOT/workbench/tools
export PATH=$NODE_DIR/bin:$PATH
export npm_config_cache=$ROOT/workbench/npm-cache npm_config_update_notifier=false

mkdir -p "$ROOT/runtime" "$TOOLS" "$ROOT/workbench/home" "$ROOT/workspaces"
chmod 700 "$ROOT/workbench/home"

if [ ! -x "$NODE_DIR/bin/node" ]; then
  tmp=$(mktemp -d)
  name=node-$NODE_VERSION-linux-x64.tar.xz
  curl -fsSL -o "$tmp/$name" "https://nodejs.org/dist/$NODE_VERSION/$name"
  curl -fsSL -o "$tmp/SHASUMS256.txt" "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt"
  (cd "$tmp" && grep " $name\$" SHASUMS256.txt | sha256sum -c -)
  mkdir -p "$NODE_DIR"
  tar -xJf "$tmp/$name" -C "$NODE_DIR" --strip-components=1
  rm -rf "$tmp"
fi

cat > "$TOOLS/package.json" <<EOF
{"name":"grevmind-workbench-tools","private":true,
 "dependencies":{"@openai/codex":"$CODEX","@anthropic-ai/claude-code":"$CLAUDE","opencode-ai":"$OPENCODE","opencode-linux-x64":"$OPENCODE"}}
EOF
(cd "$TOOLS" && npm install --no-fund --no-audit --save-exact --ignore-scripts)

# Stable names for the workbench, whatever the packages call their binaries.
mkdir -p "$TOOLS/bin"
ln -sfn ../node_modules/.bin/codex "$TOOLS/bin/codex"
ln -sfn ../node_modules/@anthropic-ai/claude-code-linux-x64/claude "$TOOLS/bin/claude"
ln -sfn ../node_modules/opencode-linux-x64/bin/opencode "$TOOLS/bin/opencode"

# The container runs as GrevZima (999:1000); tools that look up their user need these.
printf 'root:x:0:0::/root:/bin/sh
agent:x:999:1000:GrevMind agents:/home/agent:/bin/bash
' > "$ROOT/workbench/passwd"
printf 'root:x:0:
agent:x:1000:
' > "$ROOT/workbench/group"

# Shared secret between the dashboard and the workbench.
if [ ! -s "$ROOT/config/workbench.token" ]; then
  umask 077; python3 -c 'import secrets;print(secrets.token_urlsafe(48))' > "$ROOT/config/workbench.token"
fi

echo "node $(node --version)"
export HOME=$ROOT/workbench/home
for c in codex claude opencode; do echo "$c $("$TOOLS/bin/$c" --version 2>&1 | head -1)"; done
