#!/bin/sh
set -eu
BASE=/media/SSD-SanDisk/GrevMind
mountpoint -q /media/SSD-SanDisk || { echo "SSD missing; stopped"; exit 1; }
test "$(id -u)" = 999 || { echo "Run as GrevZima, without sudo"; exit 1; }
test -d "$BASE/config"
sudo -v
if sudo docker ps -a --format '{{.Names}}' | grep -Eq '^grevmind-(ollama|web)$'; then
  echo "GrevMind containers already exist; stopped to avoid overwriting"; exit 1
fi
test ! -e "$BASE/code/compose.yaml" || { echo "Deployment already exists; stopped"; exit 1; }
# Resolve the exact locally installed image; do not pull or alter the coach.
IMAGE=$(sudo docker inspect grevs-coach-ollama --format '{{.Image}}')
GPU=$(nvidia-smi --query-gpu=uuid --format=csv,noheader | head -n 1)
test -n "$GPU"
command -v od >/dev/null || { echo "Missing od utility"; exit 1; }
umask 077
SECRET=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
printf 'OLLAMA_IMAGE=%s\nGPU_UUID=%s\nWEBUI_SECRET_KEY=%s\n' "$IMAGE" "$GPU" "$SECRET" > "$BASE/code/.env"
cat > "$BASE/code/compose.yaml" <<'COMPOSE'
name: grevmind
services:
  ollama:
    image: ${OLLAMA_IMAGE:?}
    container_name: grevmind-ollama
    restart: unless-stopped
    cpus: 2
    mem_limit: 6g
    environment:
      OLLAMA_NUM_PARALLEL: "1"
      OLLAMA_MAX_LOADED_MODELS: "1"
      OLLAMA_CONTEXT_LENGTH: "2048"
      OLLAMA_KEEP_ALIVE: "30s"
    volumes:
      - type: bind
        source: /media/SSD-SanDisk/GrevMind/models
        target: /root/.ollama
        bind:
          create_host_path: false
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              device_ids: ["${GPU_UUID:?}"]
              capabilities: [gpu]
    logging:
      driver: none
    healthcheck:
      test: ["CMD", "ollama", "list"]
      interval: 15s
      timeout: 10s
      retries: 20
      start_period: 30s
  web:
    image: ghcr.io/open-webui/open-webui:v0.12.4
    container_name: grevmind-web
    restart: unless-stopped
    cpus: 2
    mem_limit: 4g
    ports:
      - "192.168.1.2:8888:8080"
    environment:
      OLLAMA_BASE_URL: http://ollama:11434
      WEBUI_SECRET_KEY: ${WEBUI_SECRET_KEY:?}
      ENABLE_OPENAI_API: "False"
      ENABLE_SIGNUP: "True"
      DEFAULT_MODELS: grevmind
      HF_HOME: /app/backend/data/cache/huggingface
    volumes:
      - type: bind
        source: /media/SSD-SanDisk/GrevMind/memory
        target: /app/backend/data
        bind:
          create_host_path: false
    depends_on:
      ollama:
        condition: service_healthy
    logging:
      driver: none
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=5)"]
      interval: 30s
      timeout: 10s
      retries: 20
      start_period: 120s
COMPOSE
cat > "$BASE/config/Modelfile" <<'MODEL'
FROM qwen2.5:1.5b
PARAMETER num_ctx 2048
PARAMETER temperature 0.7
SYSTEM """
You are GrevMind, Grev's local AI assistant. Speak naturally, directly and warmly. You may disagree and explain why. Match Grev's informal tone without forced swearing. Be honest about uncertainty and your limited capabilities. You currently provide text conversation only. You cannot browse, execute code, inspect the server, or make changes. Never claim to have done those things. Conversation history is provided by the chat app, but may be shortened; do not claim perfect or permanent recall. Future action tools must require approval enforced by the application. Explain proposed work and report actual results without inventing progress.
"""
MODEL
cd "$BASE/code"
sudo docker compose config -q
echo "Downloading chat interface..."
sudo docker compose pull web
echo "Starting separate model service..."
sudo docker compose up -d ollama
READY=0
for attempt in $(seq 1 60); do
  if sudo docker exec grevmind-ollama ollama list >/dev/null 2>&1; then READY=1; break; fi
  sleep 2
done
test "$READY" = 1 || { echo "Model service not ready; stopped"; exit 1; }
echo "Downloading small starting model..."
sudo docker exec grevmind-ollama ollama pull qwen2.5:1.5b
sudo docker cp "$BASE/config/Modelfile" grevmind-ollama:/tmp/GrevMind.Modelfile
sudo docker exec grevmind-ollama ollama create grevmind -f /tmp/GrevMind.Modelfile
echo "Testing model response..."
sudo docker exec grevmind-ollama ollama run grevmind "Say hello to Grev in one short sentence."
sudo docker compose up -d web
sudo docker compose images > "$BASE/logs/deployment-images.txt"
sudo docker compose ps
echo "Open http://192.168.1.2:8888 and create your admin account immediately."
echo "Startup may take several minutes. Then disable new signups in Admin Settings."
