#!/bin/sh
# Back to the version before the last update. History and memories stay as they are.
. "$(dirname "$0")/common.sh"
[ -d $APP/previous ] || { say "There's no version before this one. undo.sh takes GrevMind out altogether."; exit 1; }
backup; cp $APP/previous/docker-compose.yml $APP/; put $APP/previous; start; docker restart grevmind-hub >/dev/null; voice; ready; answers; say "Back to the version before."
