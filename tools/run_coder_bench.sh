#!/bin/sh
# Unattended coder comparison: waits for verified downloads, runs every model on both GPUs, grades in the sandbox.
# P2000 runs only start while the main model is asleep, so Gemma's own GPU is free.
set -u
T=/media/SSD-SanDisk/GrevMind/code/rework/tools; G=/media/SSD-SanDisk/GrevMind/models/gguf; O=/media/SSD-SanDisk/GrevMind/benchmarks/coders
cd "$T"
while pgrep -f "generate gemma4-26b-baseline" >/dev/null; do sleep 30; done
[ -f "$O/gemma4-26b-baseline.json" ] && mv "$O/gemma4-26b-baseline.json" "$O/gemma4-26b-baseline@k2200.json"
until [ -f "$G/gpt-oss-120b-F16.verified.json" ]; do
  pgrep -f fetch_coders.py >/dev/null || { echo "download stopped before finishing"; exit 1; }
  sleep 60
done
for gpu in k2200 p2000; do
  for model in qwen3-coder-next gpt-oss-120b; do
    if [ "$gpu" = p2000 ]; then
      until [ "$(nvidia-smi --id=GPU-1068090e-eccc-46cb-3923-4a81804be3b9 --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 200 ]; do sleep 60; done
    fi
    echo "== $model on $gpu $(date -u +%H:%M)"
    python3 -B benchmark_coders.py generate "$model" "$gpu"
  done
done
echo "== grading $(date -u +%H:%M)"
python3 -B benchmark_coders.py grade
echo "== done $(date -u +%H:%M)"
