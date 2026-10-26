#!/bin/sh
set -eu
BASE=/media/SSD-SanDisk/GrevMind
test "$(id -u)" = 0 || { echo "Run with sudo sh"; exit 1; }
mountpoint -q /media/SSD-SanDisk || { echo "SSD missing"; exit 1; }
docker network inspect grevmind_default >/dev/null
test ! -e "$BASE/code/voice.compose.yaml" || { echo "Voice deployment already exists; inspect before retrying"; exit 1; }
if docker container inspect grevmind-piper >/dev/null 2>&1; then echo "GrevMind Piper already exists"; exit 1; fi
IMAGE=$(docker inspect big-bear-linuxserver-piper-app-1 --format '{{.Image}}')
install -d -m 700 -o 999 -g 1000 "$BASE/voice" "$BASE/voice/piper" "$BASE/code/vendor-inspect"
cat > "$BASE/code/voice.compose.yaml" <<COMPOSE
name: grevmind-voice
services:
  piper:
    image: $IMAGE
    container_name: grevmind-piper
    restart: unless-stopped
    cpus: 1
    mem_limit: 1g
    environment:
      PUID: "999"
      PGID: "1000"
      TZ: Europe/London
      PIPER_VOICE: en_GB-alan-medium
      PIPER_LENGTH: "1.0"
    volumes:
      - type: bind
        source: $BASE/voice/piper
        target: /config
        bind:
          create_host_path: false
    ports:
      - "127.0.0.1:18871:10200"
    networks:
      - grevmind
    logging:
      driver: local
      options:
        max-size: "5m"
        max-file: "2"
networks:
  grevmind:
    external: true
    name: grevmind_default
COMPOSE
chown 999:1000 "$BASE/code/voice.compose.yaml"
chmod 600 "$BASE/code/voice.compose.yaml"
docker compose -f "$BASE/code/voice.compose.yaml" config -q
docker compose -f "$BASE/code/voice.compose.yaml" up -d
# These are application SOURCE files, not user configuration or credentials.
for item in gateway/platforms/api_server.py gateway/config.py hermes_cli/config.py; do
  dest="$BASE/code/vendor-inspect/$(echo "$item" | tr / _)"
  if docker cp "hermes:/opt/hermes/$item" "$dest"; then
    chown 999:1000 "$dest"
    chmod 600 "$dest"
  else
    echo "Optional source unavailable: $item"
  fi
done
docker compose -f "$BASE/code/voice.compose.yaml" ps
echo "Voice service started; first launch may download its voice model."
echo "Existing Piper and Hermes containers were not changed."
