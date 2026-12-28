"""Everything GrevMind keeps: requests and what happened in each, devices, memories and settings. One SQLite file."""
import hashlib, json, os, re, secrets, sqlite3, threading, time

SCHEMA = """
CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, at REAL NOT NULL, device TEXT NOT NULL, member TEXT, text TEXT NOT NULL, status TEXT NOT NULL,
  route TEXT, summary TEXT, ms INTEGER, result TEXT, dry INTEGER NOT NULL DEFAULT 0, idem TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS requests_idem ON requests(device, idem) WHERE idem IS NOT NULL;
CREATE INDEX IF NOT EXISTS requests_at ON requests(at);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT, at REAL NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_request ON events(request_id);
CREATE TABLE IF NOT EXISTS devices(id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, key_hash TEXT UNIQUE, permissions TEXT NOT NULL,
  created REAL NOT NULL, last_seen REAL, enabled INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS memories(id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL, subject TEXT NOT NULL, text TEXT NOT NULL, source TEXT NOT NULL,
  confidence REAL NOT NULL, inferred INTEGER NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, last_used REAL, expires REAL, replaced_by TEXT);
CREATE TABLE IF NOT EXISTS suggestions(id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL, text TEXT NOT NULL, source TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS suggestions_no(mark TEXT PRIMARY KEY, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""
VERSION = 1
FAMILY = "family"
DEFAULTS = {"retention_days": 90, "keep_words": True, "model_timeout": 110, "tablet_timeout": 100, "rate_per_minute": 30, "memory_use": True, "memory_learn": True,
            "routes": {"default": "main"}, "models": {}}
PERMISSIONS = ("read", "write", "research", "memory")

SECRET_KEY = re.compile(r"(?i)^address$|pass(word|code)?|secret|token(?!s)|api_?key|authorization|\bpin\b|adminpin|voice$|embedding")
SECRET_TEXT = re.compile(r"(?i)(\b(?:password|passcode|pin|api key|token)\s*(?:is|:|=)\s*)(\S+)|(bearer\s+)(\S+)")


def redact(value, depth=0):
    """Hides passwords, keys, PINs and voiceprints before anything is written down."""
    if depth > 8: return "…"
    if isinstance(value, dict): return {k: "[hidden]" if SECRET_KEY.search(str(k)) and v not in (None, "", False) else redact(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list): return [redact(v, depth + 1) for v in value[:200]]
    if isinstance(value, str): return SECRET_TEXT.sub(lambda m: (m[1] or m[3]) + "[hidden]", value[:20000])
    return value


def digest(key): return hashlib.sha256(key.encode()).hexdigest()


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.changed = threading.Condition()
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL"); self.db.execute("PRAGMA synchronous=NORMAL")
            have = self.db.execute("PRAGMA user_version").fetchone()[0]
            if have > VERSION: raise SystemExit(f"This database is from a newer GrevMind (version {have}). Use that version, or restore a backup.")
            self.db.executescript(SCHEMA); self.db.execute(f"PRAGMA user_version={VERSION}")
            # Cut off by a restart: never left looking as if they're still going.
            self.db.execute("UPDATE requests SET status='interrupted' WHERE status='working'")

    def rows(self, sql, *args):
        with self.lock: return [dict(r) for r in self.db.execute(sql, args)]

    def row(self, sql, *args): return next(iter(self.rows(sql, *args)), None)

    def run(self, sql, *args):
        with self.lock: return self.db.execute(sql, args).rowcount

    # ---- settings
    def setting(self, key):
        found = self.row("SELECT value FROM settings WHERE key=?", key)
        return json.loads(found["value"]) if found else DEFAULTS.get(key)

    def set(self, key, value): self.run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", key, json.dumps(value))

    # ---- requests and what happened in them
    def begin(self, device, text, member=None, idem=None, dry=False):
        """A new request's id, and None; or, when it's one already had, that id and its row."""
        rid = "r-" + secrets.token_hex(8)
        kept = redact(text) if self.setting("keep_words") else "(words not kept)"
        try: self.run("INSERT INTO requests(id,at,device,member,text,status,dry,idem) VALUES(?,?,?,?,?,'working',?,?)", rid, time.time(), device, member, kept, int(dry), idem)
        except sqlite3.IntegrityError:
            old = self.row("SELECT * FROM requests WHERE device=? AND idem=?", device, idem)
            return old["id"], old
        self.event(rid, "received", {"device": device, "member": member, "dry": dry})
        return rid, None

    def event(self, rid, kind, data):
        with self.lock:
            self.db.execute("INSERT INTO events(request_id,at,kind,data) VALUES(?,?,?,?)", (rid, time.time(), kind, json.dumps(redact(data), ensure_ascii=False)))
        with self.changed: self.changed.notify_all()

    def finish(self, rid, status, route, summary, result, ms=None):
        began = self.row("SELECT at FROM requests WHERE id=?", rid)["at"]
        ms = int((time.time() - began) * 1000) if ms is None else ms
        kept = redact(summary or "") if self.setting("keep_words") else ""
        self.run("UPDATE requests SET status=?,route=?,summary=?,ms=?,result=? WHERE id=?", status, route, kept, ms, json.dumps(redact(result), ensure_ascii=False), rid)
        self.event(rid, "finished", {"status": status, "route": route, "ms": ms})

    def events_after(self, seq, limit=200):
        return [e | {"data": json.loads(e["data"])} for e in self.rows("SELECT * FROM events WHERE seq>? ORDER BY seq LIMIT ?", seq, limit)]

    def tidy(self):
        """Removes what's older than it's meant to be kept."""
        before = time.time() - 86400 * max(1, int(self.setting("retention_days")))
        self.run("DELETE FROM events WHERE at<?", before)
        self.run("DELETE FROM memories WHERE expires IS NOT NULL AND expires<?", time.time())
        return self.run("DELETE FROM requests WHERE at<?", before)

    def backup(self, folder, keep=7):
        """A whole, consistent copy, made while everything carries on. The newest few are kept."""
        os.makedirs(folder, exist_ok=True)
        name = time.strftime("grevmind-%Y%m%d-%H%M%S.sqlite", time.gmtime()); path = os.path.join(folder, name)
        copy = sqlite3.connect(path)
        with self.lock: self.db.backup(copy)
        good = copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"; copy.close()
        if not good: os.remove(path); raise OSError("The backup didn't check out, so it wasn't kept.")
        for old in self.backups(folder)[keep:]: os.remove(os.path.join(folder, old["name"]))
        # The ones made before an update go after a week too, or something forgotten would stay in them for good.
        for n in os.listdir(folder):
            old = os.path.join(folder, n)
            if re.fullmatch(r"before-change-\d{8}T\d{6}\.sqlite", n) and time.time() - os.path.getmtime(old) > 7 * 86400: os.remove(old)
        return name

    @staticmethod
    def backups(folder):
        try: names = sorted((n for n in os.listdir(folder) if re.fullmatch(r"grevmind-\d{8}-\d{6}\.sqlite", n)), reverse=True)
        except OSError: return []
        return [{"name": n, "size": os.path.getsize(os.path.join(folder, n)), "at": os.path.getmtime(os.path.join(folder, n))} for n in names]

    # ---- devices
    def add_device(self, did, name, kind, permissions, key=None):
        key = key or secrets.token_urlsafe(32)
        bad = set(permissions) - set(PERMISSIONS)
        if bad: raise ValueError(f"Unknown permission: {', '.join(sorted(bad))}")
        self.run("INSERT INTO devices(id,name,kind,key_hash,permissions,created) VALUES(?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET key_hash=excluded.key_hash",
                 did, name, kind, digest(key), json.dumps(sorted(permissions)), time.time())
        return key

    def device(self, key):
        found = key and self.row("SELECT * FROM devices WHERE key_hash=? AND enabled=1", digest(key))
        if not found: return None
        if time.time() - (found["last_seen"] or 0) > 20: self.run("UPDATE devices SET last_seen=? WHERE id=?", time.time(), found["id"])
        return found | {"permissions": json.loads(found["permissions"])}
