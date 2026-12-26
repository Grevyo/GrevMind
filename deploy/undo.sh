#!/bin/sh
# Back to how it was before GrevMind had a Control Centre: the tablet talks straight to the model again. History, memories and settings are kept.
. "$(dirname "$0")/common.sh"
docker compose -f $APP/docker-compose.yml stop hub research search 2>/dev/null || true; docker rm -f grevmind-hub >/dev/null 2>&1 || true
cp $HOME1/compose.yaml.before-hub $HOME1/compose.yaml; docker compose -f $HOME1/compose.yaml up -d; up grevmind-home-1 150; answers; say "Back to how it was."
