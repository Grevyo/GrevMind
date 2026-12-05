#!/bin/sh
# Same model, same settings, each GPU: does chat or the coder gain more from the P2000?
# Runs only while the GPU it uses is idle, so it never fights the live GrevMind model.
set -u
ROOT=/media/SSD-SanDisk/GrevMind
R=$ROOT/runtime/b11905
export LD_LIBRARY_PATH=$(python3 -c "import json;print(json.load(open('$R/manifest.json'))['library_path'])")
BENCH=$R/llama-b11905/llama-bench
OUT=$ROOT/benchmarks/gpu-swap
mkdir -p "$OUT"
P2000=GPU-1068090e-eccc-46cb-3923-4a81804be3b9
K2200=GPU-f3c3308a-1edd-83b1-01f9-ad0692c5ea4b
GEMMA=$ROOT/models/gguf/gemma-4-26B-A4B-it-UD-Q4_K_M.gguf
CODER=$ROOT/models/gguf/Qwen3-Coder-Next-UD-Q6_K_XL-00001-of-00003.gguf

idle() { [ "$(nvidia-smi --id="$1" --query-gpu=memory.used --format=csv,noheader,nounits)" -lt 200 ]; }

run() { # name model gpu-uuid gpu-label
  until idle "$3"; do sleep 30; done
  echo "== $1 on $4 $(date +%H:%M)"
  # pp4096 is a typical agent turn's prompt; pp1024 a Discord one; tg128 is writing speed.
  CUDA_VISIBLE_DEVICES=$3 timeout 1800 "$BENCH" -m "$2" -ngl 99 -ncmoe 99 -fa 1 -ctk q8_0 -ctv q8_0 \
    -t 4 -p 1024,4096 -n 128 -r 2 -o json > "$OUT/$1@$4.json" 2> "$OUT/$1@$4.log"
  echo "   exit $?"
}

run gemma "$GEMMA" $K2200 k2200
run gemma "$GEMMA" $P2000 p2000
run coder "$CODER" $K2200 k2200
run coder "$CODER" $P2000 p2000
echo "== done $(date +%H:%M)"
