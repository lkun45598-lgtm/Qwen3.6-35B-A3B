#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
if tmux has-session -t '=qwen36-35b' 2>/dev/null; then
    echo 'qwen36-35b already exists. Inspect logs/server.log.'
    exit 0
fi
if [[ -f "$ROOT/logs/server.exit" ]]; then
    mv -- "$ROOT/logs/server.exit" "$ROOT/logs/server.$(date -u +%Y%m%dT%H%M%SZ).exit"
fi
tmux new-session -d -s qwen36-35b "bash '$ROOT/scripts/serve.sh' >>'$ROOT/logs/server.log' 2>&1; rc=\$?; echo \$rc >'$ROOT/logs/server.exit'"
echo 'Started tmux session qwen36-35b; inspect logs/server.log for readiness.'
