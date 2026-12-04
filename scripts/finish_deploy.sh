#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
export TMPDIR="$ROOT/tmp"
export PYTHONDONTWRITEBYTECODE=1
cd "$ROOT"
mkdir -p "$ROOT/logs"
trap 'rc=$?; printf "%s\n" "$rc" > "$ROOT/logs/finish_deploy.exit"' EXIT
echo "$(date -Is) Waiting for dependency installation and verified model download."
for job in install download; do
    while [[ ! -f "$ROOT/logs/$job.exit" ]]; do sleep 10; done
    rc=$(cat "$ROOT/logs/$job.exit")
    [[ "$rc" == 0 ]] || { echo "$job exited $rc; inspect its log. Deployment is incomplete."; exit 1; }
done
test -s "$ROOT/logs/download_report.json"
"$ROOT/.venv/bin/python" -c 'import torch,vllm; assert torch.cuda.is_available(); print("Runtime:",torch.__version__,torch.version.cuda,vllm.__version__)'
echo "$(date -Is) Starting the approved two-GPU service."
bash "$ROOT/scripts/start.sh"
ready=0
for attempt in $(seq 1 200); do
    status=$(curl --max-time 3 -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$API_PORT/health" || true)
    if [[ "$status" == 200 ]]; then ready=1; break; fi
    if [[ -f "$ROOT/logs/server.exit" ]]; then
        echo "Model server exited before readiness; inspect logs/server.log."
        exit 1
    fi
    sleep 3
done
[[ "$ready" == 1 ]] || { echo 'Model server did not become ready in the allowed startup window.'; exit 1; }
bash "$ROOT/scripts/start_relay.sh"
echo "$(date -Is) API verification."
"$ROOT/.venv/bin/python" -u "$ROOT/scripts/smoke_test.py" > "$ROOT/logs/smoke_test.log" 2>&1
if [[ "$RUN_LONG_CONTEXT_CHECK" == 1 ]]; then
    echo "$(date -Is) Long-context verification."
    "$ROOT/.venv/bin/python" -u "$ROOT/scripts/long_context_test.py" > "$ROOT/logs/long_context_test.log" 2>&1
fi
if [[ "$RUN_BENCHMARK_CHECKS" == 1 ]]; then
    : "${BENCHMARK_REPO:?Set BENCHMARK_REPO for the optional native Agent check.}"
    : "${BENCHMARK_CASE_IMAGE:?Set BENCHMARK_CASE_IMAGE to an existing benchmark case image.}"
    export BENCHMARK_REPO BENCHMARK_CASE_IMAGE
    echo "$(date -Is) Native benchmark Agent verification."
    "$BENCHMARK_PYTHON" -u "$ROOT/scripts/native_agent_test.py" > "$ROOT/logs/native_agent_test.log" 2>&1
    "$BENCHMARK_PYTHON" "$ROOT/scripts/run_benchmark.py" --help > "$ROOT/logs/benchmark_launcher_help.log" 2>&1
fi
echo "$(date -Is) All deployment verification commands exited successfully. Inspect JSON reports for tested coverage."
