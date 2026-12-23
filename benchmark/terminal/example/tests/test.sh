#!/bin/bash
# 按原样比较答案，并将分数写到评分目录。
set -eu
mkdir -p /logs/verifier
if printf '42\n' | cmp -s - /app/answer.txt; then
    printf '1\n' > /logs/verifier/reward.txt
else
    printf '0\n' > /logs/verifier/reward.txt
fi
