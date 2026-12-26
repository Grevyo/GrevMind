#!/bin/sh
# Checks the running GrevMind. Changes nothing that lasts.
. "$(dirname "$0")/common.sh"
docker run --rm --network host -v $ROOT/config/gm-home-1.key:/k/tablet:ro -v $ROOT/config/dashboard.key:/k/admin:ro -v "$(cd "$(dirname "$0")" && pwd)/check.py:/check.py:ro" $IMG python -B /check.py
