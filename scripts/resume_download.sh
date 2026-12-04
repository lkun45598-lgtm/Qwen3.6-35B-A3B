#!/usr/bin/env bash
set -uo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
export PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$ROOT/tmp"
export XDG_CACHE_HOME="$ROOT/cache/xdg"
cd "$ROOT"
mkdir -p "$ROOT/logs" "$ROOT/tmp"
if [[ -f "$ROOT/logs/download.exit" ]]; then
    mv -- "$ROOT/logs/download.exit" "$ROOT/logs/download.$(date -u +%Y%m%dT%H%M%SZ).exit"
fi
trap 'rc=$?; printf "%s\n" "$rc" > "$ROOT/logs/download.exit"' EXIT
# The server has repeatedly lost DNS during otherwise progressing downloads.
# Preserve ModelScope's existing completed files and range checkpoints.
for attempt in $(seq 1 12); do
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    log="$ROOT/logs/download.attempt-$stamp.log"
    echo "$(date -Is) Download attempt $attempt/12; retaining existing files."
    "$ROOT/.venv/bin/python" -u "$ROOT/scripts/download.py" > "$log" 2>&1
    rc=$?
    tail -n 8 "$log"
    if [[ "$rc" == 0 ]]; then exit 0; fi
    if ! grep -Eq 'NameResolutionError|Temporary failure in name resolution|RequestTimeoutError|ConnectionError|NetworkError|Connection failed|Read timed out|ConnectTimeout' "$log"; then
        echo "Download exited $rc without a recognized transient network error; inspect $log."
        exit "$rc"
    fi
    if [[ "$attempt" == 12 ]]; then
        echo 'Network recovery attempts exhausted; deployment remains incomplete.'
        exit "$rc"
    fi
    echo "$(date -Is) Transient network error; retrying the interrupted download in 30 seconds."
    sleep 30
done
