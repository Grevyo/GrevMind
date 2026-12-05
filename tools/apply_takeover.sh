#!/bin/sh
# Rebuild the core from the staged source and restart only llama + core with the
# tuning in .env. Verifies a real reply; restores the previous image and .env on failure.
# Usage: sudo sh tools/apply_takeover.sh
set -eu
B=/media/SSD-SanDisk/GrevMind; S=$B/code/rework
export DOCKER_CONFIG=$B/config/docker-cli BUILDX_CONFIG=$B/config/docker-cli/buildx
C="docker compose --env-file $S/.env -f $S/compose.yaml -f $S/compose.research.yaml"
cd "$S"
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
cp -p .env "$B/backups/takeover-env-$STAMP.env"
PREV=$(docker inspect -f '{{.Image}}' grevmind-core)
echo "Previous core image: $PREV"

rollback() {
  echo "FAILED - restoring previous core image and .env"
  cp -p "$B/backups/takeover-env-$STAMP.env" .env
  docker tag "$PREV" grevmind-core:rework
  $C up -d --no-deps --pull never llama core || true
  exit 1
}

$C config -q
$C build --pull=false core || rollback
$C up -d --no-deps --pull never llama core || rollback

echo "Waiting for core health..."
i=0; until [ "$(docker inspect -f '{{.State.Health.Status}}' grevmind-core 2>/dev/null)" = healthy ]; do
  i=$((i+1)); [ $i -gt 90 ] && rollback; sleep 2; done

echo "Asking GrevMind a real question (may include a ~30 s wake-up)..."
KEY=$(grep '^WEB_API_KEY=' .env | cut -d= -f2-)
OUT=$(curl -s -m 180 http://127.0.0.1:18884/v1/chat/completions -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"grevmind","stream":false,"messages":[{"role":"user","content":"Alright mate, you awake?"}]}') || rollback
echo "$OUT" | python3 -c 'import json,sys; print("Reply:", json.load(sys.stdin)["choices"][0]["message"]["content"][:300])' || { echo "$OUT"; rollback; }
STATUS=$(python3 -c "import sqlite3; print(sqlite3.connect('file:$B/core/routing.sqlite?mode=ro',uri=True).execute('select status from routing order by time desc limit 1').fetchone()[0])")
echo "Ledger status: $STATUS"
[ "$STATUS" = complete ] || rollback
nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv
docker ps --format '{{.Names}}\t{{.Status}}' | grep grevmind
echo "OK - takeover update applied ($STAMP)"

echo "Dashboard: install it as a ZimaOS app (see zimaos/README.md)"
