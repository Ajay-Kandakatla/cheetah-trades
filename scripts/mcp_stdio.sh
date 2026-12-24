#!/bin/sh
# 🔌 Read-only MCP over stdio (2026-12-24). The ONE entry for Claude Code on this Mac AND the ssh forced command for the
# Ubuntu box (docs/mcp_read_only.md). Ignores SSH_ORIGINAL_COMMAND and every argument. Never builds, never pulls.
# The cap (spec mcp-ctx §3.6): one of MAX_RUNNING lock slots is taken BEFORE the running-server count, on fd 9, which
# the final exec'd compose process inherits, so the slot is held until that process ends. Without /usr/bin/lockf
# (the Ubuntu box) only the count check runs, as before.
set -eu
umask 077
HERE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
DOCKER="${MCP_STDIO_DOCKER:-/usr/local/bin/docker}"
MAX_RUNNING=2
LOCKF=/usr/bin/lockf
"$DOCKER" image inspect cheetah-mcp:latest >/dev/null 2>&1 || { echo "pounce-ro: image cheetah-mcp:latest not built (docs/mcp_read_only.md)" >&2; exit 69; }
if [ -x "$LOCKF" ]; then
  DIR="${MCP_STDIO_LOCK_DIR:-/tmp/pounce-mcp-$(id -u)}"
  [ -e "$DIR" ] || [ -L "$DIR" ] || mkdir -m 700 "$DIR" 2>/dev/null || true
  if [ -L "$DIR" ] || [ ! -d "$DIR" ] || [ ! -O "$DIR" ]; then
    echo "pounce-ro: lock dir is not a directory owned by this user; refused" >&2
    exit 77
  fi
  chmod 700 "$DIR"
  i=0
  GOT=""
  while [ "$i" -lt "$MAX_RUNNING" ]; do
    exec 9>"$DIR/slot$i"
    if "$LOCKF" -s -t 0 9; then
      GOT=1
      break
    fi
    exec 9>&-
    i=$((i+1))
  done
  [ -n "$GOT" ] || { echo "pounce-ro: all $MAX_RUNNING server slots are taken (cap $MAX_RUNNING)" >&2; exit 75; }
fi
N=$("$DOCKER" ps -q --filter label=com.docker.compose.project=cheetah-market-app --filter label=com.docker.compose.service=mcp 2>/dev/null | wc -l | tr -d ' ')
[ "${N:-0}" -lt "$MAX_RUNNING" ] || { echo "pounce-ro: $N servers already running (cap $MAX_RUNNING)" >&2; exit 75; }
exec "$DOCKER" compose -f "$HERE/docker-compose.yml" -p cheetah-market-app --profile mcp run --rm -T --no-deps --pull never mcp
