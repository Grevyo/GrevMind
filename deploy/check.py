"""Checks the running GrevMind from the outside, as devices and a browser would. Run on GrevZima by check.sh; prints no keys. Changes nothing that lasts."""
import json, time, urllib.error, urllib.request
read = lambda p: (lambda t: t.split("=", 1)[1] if t.split("=", 1)[0].isupper() and "=" in t else t)(open(p).read().strip())
TABLET, ADMIN = read("/k/tablet"), read("/k/admin"); BAD = []
def call(port, path, body=None, **h):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", "X-GrevMind": "1"} | {k.replace("_", "-"): v for k, v in h.items()})
    try: r = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as e: r = e
    with r: raw = r.read(); return r.status, (json.loads(raw) if "json" in (r.headers["Content-Type"] or "") else raw), r.headers
def check(name, ok, detail=""):
    print("OK  " if ok else "FAIL", name, f"[{str(detail)[:260]}]", flush=True)
    if not ok: BAD.append(name)
key = {"Authorization": "Bearer " + TABLET}
check("A wrong key is refused", call(1234, "/v1/models", Authorization="Bearer nope")[0] == 401)
s, m, _ = call(1234, "/v1/models", **key); check("The tablet's key and model name still work", s == 200 and "gm-home-1" in json.dumps(m))
check("The Control Centre needs signing in to", call(8897, "/api/overview")[0] == 401 and call(8897, "/api/requests")[0] == 401)
s, _, h = call(8897, "/api/login", {"key": ADMIN}); cookie = {"Cookie": (h["Set-Cookie"] or "").split(";")[0]}; check("It opens with the dashboard key", s == 200 and "HttpOnly" in h["Set-Cookie"])
s, o, _ = call(8897, "/api/overview", **cookie); check("Overview", s == 200, {"tablet linked": o["tablet"]["online"], "models": [(x["where"], x["running"]) for x in o["models"]], "services": {x["name"]: x["running"] for x in o["services"]}, "gpus": [g["name"] for g in o["machine"].get("gpus", [])]})
for p in ("/", "/app.js", "/app.css", "/icon.png"): check("Page " + p, call(8897, p)[0] == 200)
s, r, _ = call(1234, "/grevmind/v1/research", {"query": "Met Office UK weather warnings today"}, **key); check("A real web search, with sources", s == 200 and r["sources"], [x["url"] for x in r.get("sources", [])][:3])
s, r, _ = call(8897, "/api/memories/add", {"text": "Test memory from the install check", "owner": None, "kind": "fact"}, **cookie); mid = r.get("id") or (r.get("memory") or {}).get("id")
s, all_, _ = call(8897, "/api/memories", **cookie); rows = all_ if isinstance(all_, list) else all_["memories"]; mine = [x for x in rows if x["text"] == "Test memory from the install check"]; check("Memory is kept", len(mine) == 1)
for x in mine: call(8897, "/api/memories/forget", {"id": x["id"]}, **cookie)
s, all_, _ = call(8897, "/api/memories", **cookie); rows = all_ if isinstance(all_, list) else all_["memories"]; check("And forgotten", not [x for x in rows if x["text"] == "Test memory from the install check"])
s, r, _ = call(8897, "/api/ask", {"text": "how many eggs have we got"}, **cookie); check("A question is answered, or says the tablet is off", s == 200 and (o["tablet"]["online"] or "isn't connected" in r["summary"]), r.get("summary"))
s, r, _ = call(8897, "/api/backups/make", {}, **cookie); check("A backup is made and checked", s == 200, r)
print("ALL OK" if not BAD else f"FAILED: {BAD}"); raise SystemExit(bool(BAD))
