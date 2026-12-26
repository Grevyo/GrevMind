#!/bin/sh
# Starts one model on the P2000 (or the processor) for testing, in its own container, on this machine only. model.sh <ollama tag | base> <gpu layers> | stop
export DOCKER_CONFIG=/tmp; N=grevmind-bench-llama; R=/media/SSD-SanDisk/GrevMind; O=$R/benchmarks/vnext/ollama/models; P2=GPU-1068090e-eccc-46cb-3923-4a81804be3b9
docker rm -f $N >/dev/null 2>&1; [ "$1" = stop ] && exit 0
if [ "$1" = base ]; then D=$R/models/gguf/home; F=Qwen3.5-4B-Q4_K_M.gguf
else D=$O/blobs; M=$O/manifests/registry.ollama.ai/library/${1%%:*}/${1##*:}; F=sha256-$(python3 -c "import json,sys;print(next(l['digest'] for l in json.load(open(sys.argv[1]))['layers'] if l['mediaType'].endswith('image.model'))[7:])" $M 2>/dev/null || tr '{' '\n' < $M | grep 'image.model"' | grep -oE '[0-9a-f]{64}' | head -1); [ -f $D/$F ] || { echo "NOFILE $F"; exit 1; }; fi
s=$(date +%s%N)
docker run -d --name $N --runtime nvidia -e NVIDIA_VISIBLE_DEVICES=$P2 -e NVIDIA_DRIVER_CAPABILITIES=compute,utility -e LD_LIBRARY_PATH=/opt/llama:/opt/cuda -p 127.0.0.1:12340:8080 -v $D:/models:ro --entrypoint /opt/llama/llama-server grevmind-llama:b11905-cuda12 \
 --model /models/$F --alias gm-home-1 --host 0.0.0.0 --port 8080 --ctx-size 8192 --parallel 1 --n-gpu-layers $2 --cache-prompt --jinja --reasoning-budget 0 --no-webui $3 >/dev/null || exit 1
i=0; while [ $i -lt 240 ]; do curl -sf -m 2 http://127.0.0.1:12340/health >/dev/null && break; [ "$(docker inspect -f '{{.State.Running}}' $N)" = true ] || { echo DIED; docker logs $N 2>&1 | grep -iE 'error|fail|unknown' | tail -4; exit 1; }; sleep 0.5; i=$((i+1)); done
[ $i -lt 240 ] || { echo SLOW; exit 1; }
echo "{\"load_s\": $(( ($(date +%s%N)-s)/100000000 ))e-1, \"vram\": $(nvidia-smi -i $P2 --query-gpu=memory.used --format=csv,noheader,nounits), \"ram\": \"$(docker stats --no-stream --format '{{.MemUsage}}' $N | cut -d/ -f1 | tr -d ' ')\", \"size\": $(stat -c %s $D/$F)}"
