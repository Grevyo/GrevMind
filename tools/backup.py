#!/usr/bin/env python3
"""Consistent Open WebUI SQL backup; private archives, no automatic deletion."""
import argparse, datetime, fcntl, hashlib, json, os, pathlib, shutil, sqlite3, tarfile, tempfile

def backup(base):
    base = pathlib.Path(base).resolve()
    if not os.path.ismount("/media/SSD-SanDisk"):
        raise RuntimeError("SSD is not mounted; backup stopped")
    source = base / "memory/webui.db"
    if not source.is_file():
        raise RuntimeError("Conversation database missing")
    out = base / "backups"
    out.mkdir(mode=0o700, exist_ok=True)
    if shutil.disk_usage(out).free < max(source.stat().st_size * 3, 1024**3):
        raise RuntimeError("Insufficient backup space")
    os.umask(0o077)
    with open(out / ".backup.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
        final = out / ("grevmind-" + stamp + ".tar.gz")
        partial = out / (final.name + ".partial")
        with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=out) as tmp:
            tmp = pathlib.Path(tmp)
            snap = tmp / "webui.db"
            # backup() includes committed WAL transactions; no raw live DB copy.
            with sqlite3.connect(source.as_uri()+"?mode=ro", uri=True, timeout=30) as src:
                with sqlite3.connect(snap) as dst:
                    src.backup(dst, pages=256, sleep=0.05)
            with sqlite3.connect(snap) as db:
                if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("Snapshot integrity check failed")
                counts = {}
                for table in ("user", "chat", "memory"):
                    counts[table] = db.execute('SELECT count(*) FROM "'+table+'"').fetchone()[0]
            manifest = {"created_utc": stamp, "counts": counts,
                        "scope": "Open WebUI SQL, GrevMind config, uploads; vector indexes excluded and require rebuilding",
                        "sha256_webui_db": hashlib.sha256(snap.read_bytes()).hexdigest(),
                        "hermes_included": False}
            agent_files = []
            agent = base / "agent"
            if agent.is_dir():
                for source_db in agent.glob("*.db"):
                    target_db = tmp / ("agent-" + source_db.name)
                    with sqlite3.connect(source_db.as_uri()+"?mode=ro", uri=True, timeout=30) as src:
                        with sqlite3.connect(target_db) as dst:
                            src.backup(dst, pages=256, sleep=0.05)
                    with sqlite3.connect(target_db) as check:
                        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                            raise RuntimeError("Agent database backup failed")
                    agent_files.append((target_db, "agent/" + source_db.name))
                for rel in ("SOUL.md", "config.yaml"):
                    source_file = agent / rel
                    if source_file.is_file():
                        agent_files.append((source_file, "agent/" + rel))
                if (agent / "memories").is_dir():
                    for source_file in (agent / "memories").rglob("*.md"):
                        agent_files.append((source_file, "agent/" + str(source_file.relative_to(agent))))
                manifest["hermes_included"] = bool(agent_files)
                manifest["agent_scope"] = "Individually consistent SQL snapshots, curated memory and identity; not one atomic cross-service snapshot"
            task_db = base / "router/tasks.db"
            if task_db.is_file():
                task_snapshot = tmp / "router-tasks.db"
                with sqlite3.connect(task_db.as_uri()+"?mode=ro", uri=True, timeout=30) as src:
                    with sqlite3.connect(task_snapshot) as dst:
                        src.backup(dst, pages=256, sleep=0.05)
                with sqlite3.connect(task_snapshot) as check:
                    if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise RuntimeError("Task database backup failed")
                agent_files.append((task_snapshot, "router/tasks.db"))
                manifest["router_tasks_included"] = True
            for discord_db in (base / 'discord').glob('*.db'):
                target_db=tmp/('discord-'+discord_db.name)
                with sqlite3.connect(discord_db.as_uri()+'?mode=ro',uri=True,timeout=30) as src:
                    with sqlite3.connect(target_db) as dst:src.backup(dst)
                with sqlite3.connect(target_db) as check:
                    if check.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Discord database backup failed')
                agent_files.append((target_db,'discord/'+discord_db.name))
            for relative in ('core', 'discord/shared-core'):
                for source_db in (base / relative).glob('*.sqlite'):
                    target_db=tmp/(relative.replace('/','-')+'-'+source_db.name)
                    with sqlite3.connect(source_db.as_uri()+'?mode=ro',uri=True,timeout=30) as src:
                        with sqlite3.connect(target_db) as dst:src.backup(dst)
                    with sqlite3.connect(target_db) as check:
                        if check.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Shared-core database backup failed')
                    agent_files.append((target_db,relative+'/'+source_db.name))
            (tmp / "manifest.json").write_text(json.dumps(manifest, indent=2))
            try:
                with tarfile.open(partial, "w:gz") as archive:
                    archive.add(snap, arcname="memory/webui.db")
                    archive.add(tmp / "manifest.json", arcname="manifest.json")
                    for source_file, archive_name in agent_files:
                        archive.add(source_file, arcname=archive_name)
                    for rel in ("config", "memory/uploads"):
                        p = base / rel
                        if p.exists():
                            archive.add(p, arcname=rel,filter=lambda entry: None if entry.name=='config/docker-cli' or entry.name.startswith('config/docker-cli/') else entry)
                    for rel in ("code/.env", "code/rework/.env", "code/rework/compose.yaml", "code/compose.yaml", "code/router.compose.json", "code/agent.compose.json", "code/voice.compose.yaml", "code/voice-api.compose.json", "code/main-cpu.compose.json", "code/discord.compose.json"):
                        if (base / rel).is_file():
                            archive.add(base / rel, arcname=rel)
                # Reopen and restore the SQL snapshot in temporary storage before publishing.
                with tarfile.open(partial, "r:gz") as archive:
                    data = archive.extractfile("memory/webui.db").read()
                restored = tmp / "restore-test.db"
                restored.write_bytes(data)
                if hashlib.sha256(data).hexdigest() != manifest["sha256_webui_db"]:
                    raise RuntimeError("Archive verification failed")
                with sqlite3.connect(restored) as db:
                    if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise RuntimeError("Restore verification failed")
                os.replace(partial, final)
            except BaseException:
                partial.unlink(missing_ok=True)
                raise
        status = {"completed_utc": stamp, "archive": final.name, "restore_integrity": "ok", "counts": counts}
        status_tmp = out / ".latest-status.tmp"
        status_tmp.write_text(json.dumps(status, indent=2))
        os.replace(status_tmp, out / "latest-status.json")
        print(json.dumps(status))
        return final

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="/media/SSD-SanDisk/GrevMind")
    args = parser.parse_args()
    backup(args.base)



