#!/bin/sh
# Remove ChatGPT-era GrevMind leftovers and old Ollama images that nothing live uses.
# Usage: sudo sh tools/cleanup_leftovers.sh          (list only)
#        sudo sh tools/cleanup_leftovers.sh --yes    (delete)
# Kept: everything the live stack mounts (config, core, models in use, memory, research, voice, runtime,
# benchmarks, dashboard-data, code/rework), grevmind-web (Open WebUI on 8888), grevmind-voice-api, grevmind-piper.
set -u
B=/media/SSD-SanDisk/GrevMind
export DOCKER_CONFIG=$B/config/docker-cli
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
DO=0; [ "${1:-}" = "--yes" ] && DO=1

CONTAINERS="grevmind-agent grevmind-chat-lab grevmind-discord grevmind-main-cpu grevmind-router grevmind-ollama"
IMAGES="ollama/ollama:0.40.8 ollama/ollama:0.9.5 ghcr.io/open-webui/open-webui:ollama"
PATHS="$B/agent $B/chat-lab $B/discord $B/main-cpu $B/router $B/workspaces
$B/code/agent.compose.json $B/code/conversation-lab.compose.json $B/code/discord.compose.json
$B/code/main-cpu.compose.json $B/code/router.compose.json $B/code/rework-package.tar.gz
$B/code/rework-voice-package.tar.gz $B/code/vendor-inspect $B/code/discord-build $B/code/discord-chat-build
$B/models/gguf/Qwen3-30B-A3B-Instruct-2507-Q4_K_M.gguf $B/models/gguf/Qwen3-30B-A3B-Instruct-2507-Q4_K_M.ranges.json
$B/models/gguf/Qwen3-30B-A3B-Instruct-2507-Q4_K_M.verified.json
/DATA/AppData/open-webui-ollama /DATA/AppData/ollama-nvidia /DATA/AppData/big-bear-ollama-cpu"

echo "== Old containers (stopped ones only; a running container is never touched)"
OLD_IMAGES=""
for c in $CONTAINERS; do
  state=$(docker inspect -f '{{.State.Status}}' "$c" 2>/dev/null) || continue
  image=$(docker inspect -f '{{.Image}}' "$c")
  echo "  $c ($state)"
  if [ "$state" = running ]; then echo "    still running - skipped"; continue; fi
  OLD_IMAGES="$OLD_IMAGES $image"
  [ $DO = 1 ] && docker rm "$c" >/dev/null && echo "    removed"
done

echo "== Images no longer used (docker refuses to remove any image a container still uses)"
for i in $OLD_IMAGES $IMAGES; do
  docker image inspect "$i" >/dev/null 2>&1 || continue
  echo "  $i $(docker image inspect -f '{{.Size}}' "$i" | awk '{printf "%.1f GB", $1/1e9}')"
  [ $DO = 1 ] && { docker rmi "$i" >/dev/null 2>&1 && echo "    removed" || echo "    still in use - kept"; }
done

echo "== Files and folders"
echo "$PATHS" | tr ' ' '\n' | while read -r p; do
  [ -n "$p" ] && [ -e "$p" ] || continue
  echo "  $(du -sh "$p" | cut -f1)  $p"
  [ $DO = 1 ] && rm -rf -- "$p" && echo "    removed"
done

if [ $DO = 0 ]; then echo; echo "Nothing deleted. Run again with --yes to remove the above."; else df -h $B | tail -1; fi
