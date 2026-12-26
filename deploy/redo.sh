#!/bin/sh
# Puts GrevMind back in front after undo.sh.
. "$(dirname "$0")/common.sh"
sed 's/^    ports: \["1234:8080"\]$/    networks: [grevmind]/' $HOME1/compose.yaml.before-hub > $HOME1/compose.yaml; printf 'networks:\n  grevmind: {external: true, name: grevmind_default}\n' >> $HOME1/compose.yaml
docker compose -f $HOME1/compose.yaml up -d; docker compose -f $APP/docker-compose.yml up -d; up grevmind-hub 90; answers
