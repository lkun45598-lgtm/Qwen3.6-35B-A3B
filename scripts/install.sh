#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
mkdir -p "$ROOT/logs" "$ROOT/tmp" "$ROOT/cache/uv"
if [[ -f "$ROOT/logs/install.exit" ]]; then
    mv -- "$ROOT/logs/install.exit" "$ROOT/logs/install.$(date -u +%Y%m%dT%H%M%SZ).exit"
fi
trap 'rc=$?; printf "%s\n" "$rc" > "$ROOT/logs/install.exit"' EXIT
export UV_CACHE_DIR="$ROOT/cache/uv"
export TMPDIR="$ROOT/tmp"
export PYTHONDONTWRITEBYTECODE=1
export UV_HTTP_TIMEOUT=120
export UV_CONCURRENT_DOWNLOADS=4
export UV_LINK_MODE=copy
cd "$ROOT"
command -v "$UV_BIN" >/dev/null
if [[ ! -x "$ROOT/.venv/bin/python" ]]; then
    "$UV_BIN" venv --python "$PYTHON_VERSION" "$ROOT/.venv"
fi
"$ROOT/.venv/bin/python" - "$ROOT/api.key" <<'PY'
import os
import secrets
import sys
from pathlib import Path

path = Path(sys.argv[1])
if path.exists():
    if not path.read_text().strip():
        raise SystemExit('api.key exists but is empty; refusing to replace it.')
else:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(secrets.token_urlsafe(32) + '\n')
path.chmod(0o600)
PY
"$UV_BIN" pip install --python "$ROOT/.venv/bin/python" \
    --index-url "$PYPI_INDEX_URL" -r "$ROOT/requirements.lock.txt"
"$ROOT/.venv/bin/python" -c 'import torch,vllm; print("torch",torch.__version__,"cuda",torch.version.cuda,"vllm",vllm.__version__,"cuda_available",torch.cuda.is_available())'
"$UV_BIN" pip freeze --python "$ROOT/.venv/bin/python" > "$ROOT/logs/requirements.installed.txt"
