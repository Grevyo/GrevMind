#!/bin/sh
# Puts a backup of the history, memories and settings back. restore.sh <a file in /media/SSD-SanDisk/GrevMind/hub/backups>. What's there now is backed up first.
. "$(dirname "$0")/common.sh"
F=$ROOT/hub/backups/$(basename "${1:-none}"); [ -s "$F" ] || { say "Say which one:"; ls -1t $ROOT/hub/backups; exit 1; }
backup; docker stop grevmind-hub >/dev/null
docker run --rm --user 999:1000 -v $ROOT/hub:/data $IMG python -c "
import sqlite3,sys
a=sqlite3.connect('/data/backups/'+sys.argv[1]); assert a.execute('PRAGMA integrity_check').fetchone()[0]=='ok'; b=sqlite3.connect('/data/hub.sqlite'); a.backup(b); print('Restored')" "$(basename "$F")"
docker start grevmind-hub >/dev/null; up grevmind-hub 90; say "Running again with that backup."
