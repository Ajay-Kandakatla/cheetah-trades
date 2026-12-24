#!/bin/sh
# 🔌 Read-only MCP over stdio (2026-12-24). The ONE entry for Claude Code on this Mac AND the ssh forced command for the
# Ubuntu box (docs/mcp_read_only.md). Ignores SSH_ORIGINAL_COMMAND and every argument. Never builds, never pulls.
set -eu
umask 077
HERE=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)
DOCKER="${MCP_STDIO_DOCKER:-/usr/local/bin/docker}"
MAX_RUNNING=2
"$DOCKER" image inspect cheetah-mcp:latest >/dev/null 2>&1 || { echo "pounce-ro: image cheetah-mcp:latest not built (docs/mcp_read_only.md)" >&2; exit 69; }
N=$("$DOCKER" ps -q --filter label=com.docker.compose.project=cheetah-market-app --filter label=com.docker.compose.service=mcp 2>/dev/null | wc -l | tr -d ' ')
[ "${N:-0}" -lt "$MAX_RUNNING" ] || { echo "pounce-ro: $N servers already running (cap $MAX_RUNNING)" >&2; exit 75; }
exec "$DOCKER" compose -f "$HERE/docker-compose.yml" -p cheetah-market-app --profile mcp run --rm -T --no-deps --pull never mcp
