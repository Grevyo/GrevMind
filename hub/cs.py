"""The CS review models, which belong to GCSTV. The Control Centre only looks through GCSTV's own door and passes on what someone asks there.
Nothing here touches GrevMind's models, the tablet or the Dots: if GCSTV is off, only this page says so."""
import http.client, json, pathlib, re, urllib.parse


class Reviews:
    def __init__(self, config): self.at = config.get("gcstv") or {}

    def key(self):
        if self.at.get("key"): return self.at["key"]
        try: return pathlib.Path(self.at["key_file"]).read_text(encoding="utf-8").strip()
        except (OSError, KeyError): return None

    def ask(self, method, path, body=None):
        """(status, what it answered). Never waits long and never raises: the rest of GrevMind doesn't depend on it."""
        key = self.key()
        if not self.at.get("url") or not key: return 503, {"error": "GCSTV isn't linked to GrevMind."}
        url = urllib.parse.urlsplit(self.at["url"]); conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=10)
        try:
            conn.request(method, path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + key})
            r = conn.getresponse(); got = json.loads(r.read())
            if r.status == 200: return 200, got
            detail = got.get("detail") if isinstance(got, dict) else None
            return (400 if r.status < 500 and r.status != 401 else 502), {"error": detail if isinstance(detail, str) and r.status != 401 else "GCSTV didn't accept that."}
        except (OSError, http.client.HTTPException, ValueError): return 503, {"error": "GCSTV isn't answering. GrevMind itself is fine."}
        finally: conn.close()

    def read(self, what):
        if not what: return self.ask("GET", "/models")
        if re.fullmatch(r"match/[0-9a-f]{16}", what): return self.ask("GET", f"/matches/{what[6:]}/reviews")
        return 404, {"error": "Not found."}

    def change(self, what, b):
        if what == "ask": return self.ask("POST", "/reviews", {k: b[k] for k in ("what", "match", "player", "models", "depth") if k in b})
        if what == "stop" and str(b.get("id")).isdigit(): return self.ask("POST", f"/reviews/{b['id']}/cancel", {})
        return 404, {"error": "Not found."}
