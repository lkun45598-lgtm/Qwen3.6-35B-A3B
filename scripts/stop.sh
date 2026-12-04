#!/usr/bin/env bash
set -euo pipefail
if tmux has-session -t '=qwen36-35b' 2>/dev/null; then
    tmux send-keys -t '=qwen36-35b' C-c
    echo 'Sent SIGINT to this deployment via tmux qwen36-35b.'
else
    echo 'No qwen36-35b session is running.'
fi
