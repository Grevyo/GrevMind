#!/bin/sh
# First install. MAIN=no leaves the P2000 alone for now: the old model answers until "docker compose up -d main".
# It goes in beside what's running now. Nothing the tablet uses changes until its last step, and that step puts everything back if it doesn't work.
cd "$(dirname "$0")"; . ./common.sh; NEW=$(cd .. && pwd)
[ -d $APP/live ] && { say "It's already installed. Use update.sh."; exit 1; }
for f in $ROOT/config/gm-home-1.key $ROOT/config/dashboard.key $ROOT/code/rework/.env $HOME1/compose.yaml "$NEW/hub/server.py" "$NEW/config.json"; do [ -s "$f" ] || { say "Missing $f"; exit 1; }; done
say "Settings and folders"
umask 077; mkdir -p $ROOT/hub; mkdir -p $APP/live; cp ./*.sh check.py docker-compose.yml $APP/; chmod 755 $APP
grep '^RESEARCH_API_KEY=' $ROOT/code/rework/.env > $ROOT/config/research.env; cp $ROOT/config/research.env $ROOT/config/research.key; grep '^SEARXNG_SECRET=' $ROOT/code/rework/.env > $ROOT/config/search.env
printf 'FORCE_OWNERSHIP=false\nGRANIAN_WORKERS=1\nGRANIAN_BLOCKING_THREADS=2\nSEARXNG_SETTINGS_PATH=/etc/searxng/settings.yml\n' >> $ROOT/config/search.env
put "$NEW"
[ -f $HOME1/compose.yaml.before-hub ] || cp $HOME1/compose.yaml $HOME1/compose.yaml.before-hub
say "The new model, while the old one still answers the tablet"
if [ "${MAIN:-yes}" = yes ]; then docker compose -f $APP/docker-compose.yml up -d main; up grevmind-main 150; fi
docker compose -f $APP/docker-compose.yml up -d search research
say "Moving the tablet's address to GrevMind (the old model stays on as the backup)"
trap 'say "That did not work: putting it back"; sh '$APP'/undo.sh' EXIT
sed 's/^    ports: \["1234:8080"\]$/    networks: [grevmind]/' $HOME1/compose.yaml.before-hub > $HOME1/compose.yaml; printf 'networks:\n  grevmind: {external: true, name: grevmind_default}\n' >> $HOME1/compose.yaml
grep -q 'networks: \[grevmind\]' $HOME1/compose.yaml; ! grep -q '1234:8080' $HOME1/compose.yaml
docker compose -f $HOME1/compose.yaml up -d; up grevmind-home-1 150; docker compose -f $APP/docker-compose.yml up -d hub; up grevmind-hub 90; answers
trap - EXIT; say "Done. Control Centre: http://192.168.1.2:8897"
