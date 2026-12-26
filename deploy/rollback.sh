#!/bin/sh
# Back to the version before the last update. History and memories stay as they are.
. "$(dirname "$0")/common.sh"
[ -d $APP/previous ] || { say "There's no version before this one. undo.sh takes GrevMind out altogether."; exit 1; }
backup; cp $APP/previous/docker-compose.yml $APP/; put $APP/previous; docker compose -f $APP/docker-compose.yml up -d; docker restart grevmind-hub >/dev/null; up grevmind-hub 90; answers; say "Back to the version before."
