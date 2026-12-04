#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
mkdir -p "$ROOT/logs"
BRIDGE_IP=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
EXPECTED_ENDPOINT="$BRIDGE_IP:$RELAY_PORT -> 127.0.0.1:$API_PORT"
if tmux has-session -t '=qwen36-relay' 2>/dev/null; then
    if [[ ! -f "$ROOT/logs/relay.endpoint" ]] || [[ "$(cat "$ROOT/logs/relay.endpoint")" != "$EXPECTED_ENDPOINT" ]]; then
        echo 'qwen36-relay exists with different or unknown endpoint settings; inspect that session before restarting it.'
        exit 1
    fi
    "$ROOT/.venv/bin/python" "$ROOT/scripts/check_relay.py"
    exit 0
fi
printf '%s\n' "$BRIDGE_IP" > "$ROOT/docker-bridge.ip"
printf '%s\n' "$EXPECTED_ENDPOINT" > "$ROOT/logs/relay.endpoint"
tmux new-session -d -s qwen36-relay "exec /usr/bin/systemd-socket-activate -l '$BRIDGE_IP:$RELAY_PORT' /lib/systemd/systemd-socket-proxyd 127.0.0.1:$API_PORT >>'$ROOT/logs/relay.log' 2>&1"
"$ROOT/.venv/bin/python" "$ROOT/scripts/check_relay.py"
echo "Docker relay listening at $BRIDGE_IP:$RELAY_PORT."
