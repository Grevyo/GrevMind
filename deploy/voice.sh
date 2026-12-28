#!/bin/sh
# The voice service: what the Dots speak with, chosen on the Voice page. It takes over Piper's port, 10200.
#   sh voice.sh        sets it up, or puts it back after "undo". Voices already added are kept.
#   sh voice.sh undo   back to the plain Piper from before, speaking as Alba
cd "$(dirname "$0")"; . ./common.sh; V=$ROOT/voice; OLD=grevdots-tts
back() { say "Going back to the voice from before"; docker rm -f grevmind-voice >/dev/null 2>&1 || true; docker update --restart unless-stopped $OLD >/dev/null; docker start $OLD >/dev/null; }
[ "${1:-}" = undo ] && { back; say "The Dots speak as Alba again."; exit 0; }
[ -s $APP/live/hub/voices.py ] || { say "Update GrevMind first."; exit 1; }
docker inspect $OLD >/dev/null
mkdir -p $V/voices/piper $V/voices/own $V/models $V/lib $V/get
fetch() { # fetch <address> <sha256>: into $V/get, kept only if it's the right file
  f=$V/get/$(basename "$1"); [ -f "$f" ] || curl -fsSL --retry 5 --limit-rate 1500K -o "$f" "$1"; echo "$2  $f" | sha256sum -c - >/dev/null || { rm -f "$f"; say "$(basename "$1") didn't arrive whole. Run this again."; exit 1; }; }
model() { # model <kind> <file> <sha256>
  [ -d $V/models/$1 ] && return 0; say "Getting $2"; fetch https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$2 $3; rm -rf $V/models/$1.new; mkdir $V/models/$1.new; tar xjf $V/get/$2 -C $V/models/$1.new; mv $V/models/$1.new $V/models/$1; rm -f $V/get/$2; }
model pocket sherpa-onnx-pocket-tts-int8-2026-01-26.tar.bz2 f4da7c7bd465f7b91e89191487fe90504396a51d6f0bcf94d0787633e2657293
model kokoro kokoro-multi-lang-v1_0.tar.bz2 554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c
docker tag "$(docker inspect -f '{{.Image}}' $OLD)" grevmind-voice:1
if [ ! -d $V/lib/sherpa_onnx ]; then
  say "Getting sherpa-onnx"; docker run --rm -v $V/get:/w --entrypoint python3 grevmind-voice:1 -m pip download -q --no-deps -d /w sherpa-onnx==2.0.4 sherpa-onnx-core==2.0.4
  (cd $V/get; printf "%s\n" "95bdde099e4dceb73d8579ee4a3840d0493522434345b80408f12cd1e2137079  sherpa_onnx-2.0.4-cp313-cp313-manylinux2014_x86_64.manylinux_2_17_x86_64.whl" "085a997fd0d12f1b0dcc98c72dfeed8127be31d88399fb28122c524cb4585698  sherpa_onnx_core-2.0.4-py3-none-manylinux2014_x86_64.whl" | sha256sum -c - >/dev/null) || { rm -f $V/get/*.whl; say "sherpa-onnx didn't arrive whole. Run this again."; exit 1; }
  docker run --rm -v $V:/v --entrypoint sh grevmind-voice:1 -c 'for w in /v/get/*.whl; do python3 -m zipfile -e $w /v/lib; done; rm /v/get/*.whl'
fi
for e in onnx onnx.json; do [ -s $V/voices/piper/en_GB-alba-medium.$e ] || cp /DATA/AppData/grevdots-speech/piper/en_GB-alba-medium.$e $V/voices/piper/; done
docker run --rm -v $V:/v --entrypoint sh grevmind-voice:1 -c 'chown -R 999:1000 /v/voices; chmod 700 /v/voices /v/voices/own; chmod -R a+rX /v/models /v/lib'
trap back EXIT
say "Taking over from the voice before"
docker rm -f grevmind-voice >/dev/null 2>&1 || true; docker update --restart no $OLD >/dev/null; docker stop $OLD >/dev/null
docker run -d --name grevmind-voice --restart unless-stopped --network grevmind_default -p ${PORT:-10200}:10200 --user 999:1000 --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges --pids-limit 256 \
  --memory 3g --cpus 3 --log-opt max-size=5m -e HOME=/tmp -e PYTHONPATH=/app:/usr/src:/lib-voice -w /app -v $APP/live:/app:ro -v $V/voices:/voices -v $V/models:/models:ro -v $V/lib:/lib-voice:ro \
  --health-cmd "/usr/src/.venv/bin/python3 -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:8010/health',timeout=3)\"" --health-interval 15s --health-start-period 60s --health-start-interval 2s --health-retries 3 \
  --entrypoint /usr/src/.venv/bin/python3 grevmind-voice:1 -B -m hub.voices >/dev/null
up grevmind-voice 90; docker logs grevmind-voice 2>&1 | tail -1
trap - EXIT; say "The Dots' voice is chosen on the Voice page now."
