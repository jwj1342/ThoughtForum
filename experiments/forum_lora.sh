#!/usr/bin/env bash
# 从任意目录启动，保留调用者传入的相对路径。
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
export PYTHONPATH="$root${PYTHONPATH:+:$PYTHONPATH}"
exec "${PYTHON:-python3}" -m training.forum_lora "$@"
