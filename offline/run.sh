#!/bin/sh
# The whole of home voice on a Docker network with no way out: copies of the speech services, a made-up tablet and Dot, GrevMind, and a model on the P2000.
# The family's own services, tablet and Dots aren't touched. run.sh <folder with agent/, hub/, offline/> <model file>
set -u
export DOCKER_CONFIG=/tmp; W=${1:?folder}; M=${2:?model file}; S=/DATA/AppData/grevdots-speech; NET=gm-offline; P="--label gm-offline --network $NET"; BAD=
chmod +x "$W/agent/grevos-agent"
R=$(mktemp -d /tmp/gm-offline.XXXXXX) || exit 1
clean() { for c in $(docker ps -aq --filter label=gm-offline); do docker rm -f $c >/dev/null; done; docker network rm $NET >/dev/null 2>&1; }
clean; mkdir "$R/state" "$R/hub" "$R/data" "$R/web" "$R/sys"; cp -r $S/openwakeword $S/whisper $S/piper "$R/" 2>/dev/null
echo '<meta content="__GREVOS_TOKEN__">' > $R/web/index.html; echo offline-test-key-0123456789 > $R/state/grevhome.key; echo offline-admin-key-0123456789 > $R/state/admin.key
echo '{"database":"/data/hub.sqlite","grevhome_key_file":"/state/grevhome.key","admin_key_file":"/state/admin.key","models":{"main":{"url":"http://model:8080","model":"gm-home-1"}},"research":{"url":"http://research:8003","key_file":"/state/admin.key"},"version":"offline test"}' > $R/state/hub.json
docker network create --internal $NET >/dev/null || exit 1
docker run -d --name gmo-wake $P --network-alias wake -v $R/openwakeword:/custom rhasspy/wyoming-openwakeword --custom-model-dir /custom --preload-model grevmind >/dev/null
docker run -d --name gmo-stt $P --network-alias stt -v $R/whisper:/data rhasspy/wyoming-whisper --model base-int8 --language en >/dev/null
docker run -d --name gmo-tts $P --network-alias tts -v $R/piper:/data rhasspy/wyoming-piper --voice en_GB-alba-medium >/dev/null
docker run -d --name gmo-model $P --network-alias model --runtime nvidia -e NVIDIA_VISIBLE_DEVICES=GPU-1068090e-eccc-46cb-3923-4a81804be3b9 -e NVIDIA_DRIVER_CAPABILITIES=compute,utility -e LD_LIBRARY_PATH=/opt/llama:/opt/cuda -v $(dirname $M):/models:ro --entrypoint /opt/llama/llama-server grevmind-llama:b11905-cuda12 --model /models/$(basename $M) --alias gm-home-1 --host 0.0.0.0 --port 8080 --ctx-size 8192 --parallel 1 --n-gpu-layers 99 --cache-prompt --jinja --reasoning-budget 0 --no-webui >/dev/null
docker run -d --name gmo-hub $P --network-alias hub -e TZ=Europe/London -e GREVMIND_CONFIG=/state/hub.json -v $W/hub:/app/hub:ro -v $R/state:/state:ro -v $R/hub:/data -w /app python:latest python -B -m hub.server >/dev/null
docker run -d --name gmo-tablet $P --network-alias tablet -e TZ=Europe/London -e GREVOS_PORT=8470 -e GREVOS_DOTS_PORT=8471 -e GREVOS_DATA=/data -e GREVOS_WEBROOT=/web -e GREVOS_SYSROOT=/sys0 -e GREVOS_COMMANDS=off -v $W/agent:/agent:ro -v $R/web:/web:ro -v $R/sys:/sys0 -v $R/data:/data -w /agent python:latest /agent/grevos-agent >/dev/null
dot() { docker run --rm --label gm-offline --network container:gmo-tablet -v $W/offline:/offline:ro -v $R/state:/state python:latest python -B /offline/dot.py "$@" || BAD=1; }
dot setup spoken
docker stop -t 2 gmo-model >/dev/null; sleep 20; dot model_down
docker stop -t 2 gmo-hub >/dev/null; dot hub_down
docker start gmo-model gmo-hub >/dev/null; docker restart -t 5 gmo-tablet >/dev/null; dot back
[ -n "$BAD" ] && for c in hub tablet stt; do echo "--- $c"; docker logs gmo-$c 2>&1 | tail -12; done
clean; echo "Its made-up data is in $R"
[ -z "$BAD" ] && echo "ALL OK" || { echo "SOME FAILED"; exit 1; }
