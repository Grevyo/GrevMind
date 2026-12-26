#!/bin/sh
# Puts a new version live. It backs up first, and goes back by itself if the new one doesn't come up. Run it from the new version's own deploy folder.
cd "$(dirname "$0")"; . ./common.sh; NEW=$(cd .. && pwd)
[ -s "$NEW/hub/server.py" ] && [ -s "$NEW/config.json" ] || { say "That folder isn't a whole version."; exit 1; }
backup; rm -rf "${APP:?}/previous"; cp -r $APP/live $APP/previous; cp $APP/docker-compose.yml $APP/previous/
back() { say "Going back to the version before"; cp $APP/previous/docker-compose.yml $APP/; put $APP/previous; docker compose -f $APP/docker-compose.yml up -d; docker restart grevmind-hub >/dev/null; up grevmind-hub 90; }
trap back EXIT
put "$NEW"; cp docker-compose.yml ./*.sh $APP/; docker compose -f $APP/docker-compose.yml up -d; docker restart grevmind-hub >/dev/null; up grevmind-main 150; up grevmind-hub 90; answers
trap - EXIT; say "The new version is live."
