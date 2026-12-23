#!/usr/bin/env bash
# 从任意目录调用，输入输出路径相对于当前目录。
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
export PYTHONPATH="$root${PYTHONPATH:+:$PYTHONPATH}"
exec python -P -m forum.terminal "$@"
