# Shared by the scripts beside it. Runs on GrevZima.
set -eu
export DOCKER_CONFIG=/tmp
APP=/DATA/AppData/GrevMind-Control; ROOT=/media/SSD-SanDisk/GrevMind; HOME1=$ROOT/home-1; IMG=docker.io/library/python@sha256:aa3a056c21861a1f0ca5b3ec83e026b97c7a4c16797c6a1e37fdb6561c86f0a6
# MAIN=no in front of a script leaves the P2000 alone: the old model answers instead.
start() { if [ "${MAIN:-yes}" = yes ]; then docker compose -f $APP/docker-compose.yml up -d; else docker compose -f $APP/docker-compose.yml up -d hub research search; fi; }
# The voice service runs the same code. A version from before it had one gets the plain Piper back, so the Dots are never left silent.
voice() { docker inspect grevmind-voice >/dev/null 2>&1 || return 0; if [ -s $APP/live/hub/voices.py ]; then docker restart grevmind-voice >/dev/null; sleep 2; up grevmind-voice 90; else sh $APP/voice.sh undo; fi; }
ready() { [ "${MAIN:-yes}" != yes ] || up grevmind-main 150; up grevmind-hub 90; }
# Both read their code when they start.
fresh() { docker restart grevmind-hub grevmind-hub-research >/dev/null; }
say() { echo "$(date +%T) $*"; }
up() { # up <container> <seconds>: waits until it says it's healthy
  i=0; while [ $i -lt "$2" ]; do [ "$(docker inspect -f '{{.State.Health.Status}}' "$1" 2>/dev/null)" = healthy ] && return 0; sleep 1; i=$((i+1)); done; say "$1 isn't healthy after $2 seconds"; return 1; }
# Asks the address the tablet uses, with the tablet's own key, exactly as the tablet does.
answers() { docker run --rm --network host -v $ROOT/config/gm-home-1.key:/key:ro $IMG python -c "
import json,urllib.request
k=open('/key').read().strip(); k=k.split('=',1)[1] if k.startswith('LLAMA') else k
r=urllib.request.Request('http://127.0.0.1:1234/v1/chat/completions',json.dumps({'model':'gm-home-1','max_tokens':8,'messages':[{'role':'user','content':'Say hello.'}]}).encode(),{'Content-Type':'application/json','Authorization':'Bearer '+k})
print('answered:',json.load(urllib.request.urlopen(r,timeout=100))['choices'][0]['message']['content'][:40])"; }
backup() { [ -f $ROOT/hub/hub.sqlite ] || return 0; mkdir -p $ROOT/hub/backups; docker run --rm --user 999:1000 -v $ROOT/hub:/data $IMG python -c "
import sqlite3,time
to='/data/backups/before-change-'+time.strftime('%Y%m%dT%H%M%S')+'.sqlite'; a=sqlite3.connect('/data/hub.sqlite'); b=sqlite3.connect(to); a.backup(b); assert b.execute('PRAGMA integrity_check').fetchone()[0]=='ok'; print('Backed up to',to)"; }
put() { # put <folder>: makes its code live
  rm -rf "${APP:?}/live/hub" "${APP:?}/live/research"; cp -r "$1/hub" $APP/live/hub; [ ! -d "$1/research" ] || cp -r "$1/research" $APP/live/research; cp "$1/config.json" $APP/live/config.json; [ -f "$1/benchmarks.json" ] && cp "$1/benchmarks.json" $APP/live/; find $APP/live -name __pycache__ -prune -exec rm -r {} +; chmod -R u=rwX,go=rX $APP/live; }
