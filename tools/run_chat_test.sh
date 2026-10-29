#!/bin/sh
# Blind chat test: download the chat candidates, then answer every scenario with each one on the P2000
# (the live main-model GPU), only while the live Gemma is asleep.
set -u
T=/media/SSD-SanDisk/GrevMind/code/rework/tools
cd "$T"
python3 -B fetch_models.py chat || exit 1
for model in gemma4-26b gemma4-26b-qat gemma4-26b-uncensored-balanced qwen3.6-35b; do
  until [ "$(nvidia-smi --id=GPU-1068090e-eccc-46cb-3923-4a81804be3b9 --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 200 ]; do sleep 60; done
  echo "== $model $(date -u +%H:%M)"
  python3 -B chat_blind_test.py generate "$model" p2000
done
echo "== done $(date -u +%H:%M)"
