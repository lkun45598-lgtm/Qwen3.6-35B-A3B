#!/usr/bin/env bash
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/config.sh"
mkdir -p "$ROOT/logs" "$ROOT/tmp"
bash "$ROOT/scripts/install.sh"
bash "$ROOT/scripts/resume_download.sh"
bash "$ROOT/scripts/finish_deploy.sh"
