#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
cd "$ROOT"
exec 9>"$ROOT/logs/server.lock"
flock -n 9 || { echo 'This deployment already has a running server.'; exit 1; }
IFS=',' read -r -a GPU_IDS <<< "$GPU_DEVICES"
[[ "${#GPU_IDS[@]}" == 2 ]] || { echo 'GPU_DEVICES must identify exactly two GPUs.'; exit 1; }
GPU0="${GPU_IDS[0]}"
GPU1="${GPU_IDS[1]}"
for gpu in "$GPU0" "$GPU1"; do
    free_mib=$(nvidia-smi -i "$gpu" --query-gpu=memory.free --format=csv,noheader,nounits)
    if (( free_mib < MIN_FREE_MEMORY_MIB )); then
        echo "$gpu has $free_mib MiB free; at least $MIN_FREE_MEMORY_MIB MiB is needed for this configuration."
        exit 1
    fi
done
GPU_INDEX0=$(nvidia-smi -i "$GPU0" --query-gpu=index --format=csv,noheader,nounits)
GPU_INDEX1=$(nvidia-smi -i "$GPU1" --query-gpu=index --format=csv,noheader,nounits)
[[ "$GPU_INDEX0" != "$GPU_INDEX1" ]] || { echo 'Select two distinct GPUs.'; exit 1; }
export CUDA_DEVICE_ORDER=PCI_BUS_ID
export CUDA_VISIBLE_DEVICES="$GPU_INDEX0,$GPU_INDEX1"
VLLM_API_KEY=$("$ROOT/.venv/bin/python" -c 'import sys; from pathlib import Path; print(Path(sys.argv[1]).read_text().strip())' "$ROOT/api.key")
[[ -n "$VLLM_API_KEY" ]] || { echo 'api.key is empty; refusing to start an unauthenticated API.'; exit 1; }
export VLLM_API_KEY
export HF_HOME="$ROOT/cache/huggingface"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export VLLM_CACHE_ROOT="$ROOT/cache/vllm"
export TORCHINDUCTOR_CACHE_DIR="$ROOT/cache/torch"
export TRITON_CACHE_DIR="$ROOT/cache/triton"
export TMPDIR="$ROOT/tmp"
export PYTHONDONTWRITEBYTECODE=1
export XDG_CACHE_HOME="$ROOT/cache/xdg"
export OMP_NUM_THREADS=8
export VLLM_NO_USAGE_STATS=1
export DO_NOT_TRACK=1
echo $$ > "$ROOT/logs/server.pid"
echo "$(date -Is) GPU_IDS=$GPU0,$GPU1 CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"
exec "$ROOT/.venv/bin/vllm" serve "$ROOT/model" \
    --served-model-name Qwen3.6-35B-A3B \
    --host "$API_HOST" --port "$API_PORT" \
    --dtype bfloat16 --tensor-parallel-size 2 \
    --gpu-memory-utilization "$GPU_MEMORY_UTILIZATION" \
    --max-model-len "$MAX_MODEL_LEN" --max-num-seqs "$MAX_NUM_SEQS" --max-num-batched-tokens "$MAX_NUM_BATCHED_TOKENS" \
    --enforce-eager \
    --reasoning-parser qwen3 \
    --enable-auto-tool-choice --tool-call-parser qwen3_coder \
    --language-model-only
