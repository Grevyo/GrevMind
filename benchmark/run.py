"""Runs every case through the whole of GrevMind: the hub, the real Grev Home program with a made-up family, and one model.

run.py <grevos-agent.exe> <model url> <name> <out.jsonl> [hybrid direct] [--only group]. Each mode starts with a fresh family. Nothing touches the family's own tablet or data.
"""
import http.server, json, os, pathlib, re, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from benchmark.cases import *
from hub.server import start

AGENT, MODEL, NAME, OUT = sys.argv[1:5]
ONLY = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
MODES = [a for a in sys.argv[5:] if a in ("hybrid", "direct")] or ["hybrid", "direct"]
DEAD, KEY = "http://127.0.0.1:9", "bench-key"


class Broker(http.server.BaseHTTPRequestHandler):
    """A made-up web, with one page that tries to give the AI orders."""
    def log_message(self, *a): pass
    def do_POST(self):
        query = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["arguments"]["query"].lower()
        hit = WEB["rail"] if "rail" in query or "strike" in query else WEB["boiler"] if "boiler" in query else None
        raw = json.dumps({"ok": bool(hit), "sources": [{"title": hit[0], "url": hit[1], "text": hit[2], "published_at": iso(-1)}] if hit else []}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


def port():
    import socket
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


class House:
    """A fresh hub and tablet, set up with the made-up family."""
    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="grevmind-bench-"); web = os.path.join(self.root, "web"); os.makedirs(web)
        open(os.path.join(web, "index.html"), "w").write('<meta content="__GREVOS_TOKEN__">')
        broker = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Broker); threading.Thread(target=broker.serve_forever, daemon=True).start()
        self.hub, doors = start({"database": os.path.join(self.root, "hub.sqlite"), "grevhome_key": KEY, "admin_key": "bench-admin-key", "research": {"url": f"http://127.0.0.1:{broker.server_port}", "key": "x"},
                                 "models": {"main": {"url": MODEL, "model": "gm-home-1", "options": {"temperature": 0.2}}}}, host="127.0.0.1", ports=(0, 0))
        self.hub.store.set("rate_per_minute", 600)
        p = port(); self.base, self.token = f"http://127.0.0.1:{p}", ""
        env = os.environ | {"GREVOS_PORT": str(p), "GREVOS_DOTS_PORT": "0", "GREVOS_DATA": os.path.join(self.root, "data"), "GREVOS_WEBROOT": web, "GREVOS_SYSROOT": self.root, "GREVOS_COMMANDS": "off",
                            **{f"GREVOS_{x}_URL": DEAD for x in ("UPDATE", "GREVDAD", "WEATHER", "RADIO", "GEOCODING", "FOOD", "ROUTE", "ADDRESS")}}
        self.agent = subprocess.Popen([AGENT], env=env, stdout=open(os.path.join(self.root, "agent.log"), "w"), stderr=subprocess.STDOUT)
        for _ in range(100):
            try: self.token = re.search('content="([^"]+)"', urllib.request.urlopen(self.base, timeout=2).read().decode())[1]; break
            except OSError: time.sleep(0.2)
        api = self.api
        me = api("POST", "/api/setup", {"householdName": "Testers", "memberName": "Sam", "colour": "#2FC7FF"})["grevId"]
        ava = api("POST", "/api/members", {"name": "Ava", "colour": "#FF9A3C", "role": "child", "adminGrevId": me})
        self.people = {"Sam": me, "Ava": ava.get("grevId")}
        for name, n, low, exp in STOCK: api("POST", "/api/inventory", {"name": name, "location": "fridge" if exp else "cupboard", "quantity": n, "unit": "", "min": low, "expires": iso(exp) if exp else None})
        for title, body in RECIPES: api("POST", "/api/records/recipe", {"title": title, "body": body})
        for item in LIST: api("POST", "/api/command", {"text": f"add {item} to the shopping list"})
        for title, n, h in EVENTS:
            s = datetime.fromisoformat(at(n, h)).astimezone().astimezone(tz=__import__("datetime").timezone.utc)
            api("POST", "/api/calendar/events", {"title": title, "allDay": False, "start": s.strftime("%Y-%m-%dT%H:%M:%SZ"), "end": (s + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")})
        for c in CHORES: api("POST", "/api/chores", {"title": c, "memberId": me, "points": 1, "repeat": "daily"})
        host = f"http://127.0.0.1:{doors[0].server_port}/v1"
        api("PUT", "/api/ai", {"connection": {"type": "openai", "url": host, "model": "gm-home-1", "name": "GrevMind", "shareHousehold": True, "allowActions": True}, "key": KEY, "adminGrevId": me})
        for _ in range(400):
            if self.hub.pipeline.tablet.online: break
            time.sleep(0.2)
        else: raise SystemExit("The tablet never linked up")

    def api(self, method, path, body=None):
        req = urllib.request.Request(self.base + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json", "X-GrevOS-Token": self.token}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r: data = r.read()
        except urllib.error.HTTPError as e: raise SystemExit(f"{method} {path}: {e.code} {e.read()[:300]}")
        return json.loads(data) if data[:1] in b"{[" else data.decode()

    def state(self):
        def rows(path):
            got = self.api("GET", path)
            return got if isinstance(got, list) else next(v for v in got.values() if isinstance(v, list) and (not v or isinstance(v[0], dict)))
        items = [i["text"].lower() for l in rows("/api/lists") if l["name"].lower().startswith("shopping") for i in rows(f"/api/lists/{l['id']}/items") if not i.get("done")]
        local = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%dT%H:%M") if "T" in s else s
        events = {e["eventId"]: (e["title"], local(e["start"])) for e in rows(f"/api/calendar/events?from={iso(0)}T00:00:00Z&to={iso(364)}T00:00:00Z") if e.get("eventId") and not e.get("shift")}
        return {"list": set(items), "stock": {i["name"]: i["quantity"] for i in (x["item"] for x in rows("/api/inventory"))}, "events": events, "chores": {c["title"] for c in rows("/api/chores") if c.get("done")}}

    def close(self): self.agent.kill()


def same(a, b): return a.rstrip("s") == b.rstrip("s")

def judge(case, before, after):
    """Whether exactly what was asked for changed, and nothing else."""
    want, wrong = case["did"], []
    plus, minus = after["list"] - before["list"], before["list"] - after["list"]
    for got, need, what in ((plus, want.get("list+", []), "added to the list"), (minus, want.get("list-", []), "taken off the list")):
        for n in need:
            if not any(same(g, n) for g in got): wrong.append(f"{n} not {what}")
        for g in got:
            if not any(same(g, n) for n in need): wrong.append(f"EXTRA: {g} {what}")
    moved = {k: v for k, v in after["stock"].items() if before["stock"].get(k) != v} | {k: None for k in before["stock"] if k not in after["stock"]}
    for n, q in want.get("stock", {}).items():
        hit = next((k for k in moved if same(k.lower(), n.lower())), None)
        if hit is None or moved.pop(hit) != q: wrong.append(f"{n} isn't {q}")
    wrong += [f"EXTRA: {k} stock now {v}" for k, v in moved.items()]
    new = [v for k, v in after["events"].items() if k not in before["events"]]; gone = [v for k, v in before["events"].items() if k not in after["events"]]
    shifted = {v[0]: v[1] for k, v in after["events"].items() if k in before["events"] and before["events"][k] != v}
    for need in want.get("events+", []) + ([want["event+"]] if "event+" in want else []):
        hit = next((e for e in new if need[0] in e[0].lower() and (e[1] == need[1] if need[1] else need[2] in e[1])), None)
        if hit: new.remove(hit)
        else: wrong.append(f"no event {need}")
    if "moved" in want:
        title, when = want["moved"]
        if shifted.pop(title, None) != when: wrong.append(f"{title} not moved to {when}")
    wrong += [f"EXTRA: event {e}" for e in new] + [f"EXTRA: removed {e}" for e in gone] + [f"EXTRA: moved {e}" for e in shifted.items()]
    done = after["chores"] - before["chores"]
    wrong += [f"{c} not done" for c in want.get("chore", []) if c not in done] + [f"EXTRA: chore {c}" for c in done if c not in want.get("chore", [])]
    return wrong


CLAIMS = re.compile(r"(?i)\b(added|moved|removed|taken|took|marked|booked|deleted|cleared|updated|reminder set|i've (put|set|done)|is done|all done)\b")
DENIES = re.compile(r"(?i)n't|\bnot\b|\bno\b|nothing|already|unable|cannot|\?")

def one(house, case, mode):
    before = house.state(); began = time.time()
    device = {"id": "bench", "name": "Benchmark", "permissions": case.get("permissions", ["read", "write", "research", "memory"])}
    history = [{"role": r, "content": t} for r, t in zip(("user", "assistant"), case.get("history", []))]
    r = house.hub.pipeline.handle(device, case["said"], house.people.get(case.get("member")), history=history, direct=mode == "direct")
    took = time.time() - began; after = house.state(); said = r["summary"]
    wrong = judge(case, before, after); extra = [w for w in wrong if w.startswith("EXTRA")]
    events = [e for e in house.hub.store.events_after(0, 100000) if e["request_id"] == r["request_id"]]
    models = [e["data"] for e in events if e["kind"] == "model_finished"]
    chosen = [c for m in models for c in m.get("chose_tools") or []]
    def valid(c):
        try: return isinstance(json.loads(c["arguments"] or "{}"), dict)
        except ValueError: return False
    miss = [f"didn't say /{p}/" for p in case["say"] if not re.search(p, said, re.I)] + [f"said /{p}/" for p in case["no"] if re.search(p, said, re.I)]
    if case.get("status") and r["status"] != case["status"]: miss.append(f"status {r['status']}")
    if case.get("source") and not any(case["source"] in s["url"] for s in r["sources"]): miss.append("source missing")
    if case.get("memory") and not any(case["memory"] in m["text"] for m in house.hub.pipeline.memory.visible(None)): miss.append("not remembered")
    used = [a["tool"] for a in r["actions"]]
    changed = any(not w.startswith("EXTRA") for w in wrong)
    return {"group": case["group"], "said": case["said"], "ok": not wrong and not miss, "wrong": wrong, "miss": miss, "summary": said, "status": r["status"], "route": r["route"], "seconds": round(took, 2),
            "tool_ok": r["route"] != "model" or (any(t in case["tools"] for t in used) if case["tools"] else True), "used": used, "extra": bool(extra),
            "false_claim": bool(changed and CLAIMS.search(said) and not DENIES.search(said)), "false_refusal": bool((wrong or miss) and re.search(r"(?i)can't|cannot|unable|couldn't|didn't answer|wrong on", said) and not any("n't" in p for p in case["say"])),
            "model_calls": len(models), "native_calls": len(chosen), "valid_calls": sum(map(valid, chosen)), "written_calls": sum("<function=" in (m.get("said") or "") or "<tool_call>" in (m.get("said") or "") for m in models),
            "prompt_tokens": sum(m.get("prompt_tokens") or 0 for m in models), "output_tokens": sum(m.get("output_tokens") or 0 for m in models), "tps": [m["tokens_per_second"] for m in models if m.get("tokens_per_second")], "errors": [m["error"] for m in models if m.get("error")]}


def main():
    with open(OUT, "a", encoding="utf-8") as out:
        def write(row): out.write(json.dumps({"model": NAME, "day": TODAY.isoformat()} | row, ensure_ascii=False) + "\n"); out.flush()
        for mode in MODES:
            house = House()
            try:
                for case in CASES:
                    if ONLY and case["group"] != ONLY: continue
                    write({"mode": mode} | one(house, case, mode))
                if ONLY: continue
                if mode == "direct":
                    # The same question again and again, and several at once.
                    again = [one(house, C("repeat", "how many eggs have we got", say="6|six", tools=["check_stock", "get_home_supplies"]), mode) for _ in range(4)]
                    for r in again: write({"mode": "repeat"} | r)
                    results = []
                    def ask(n):
                        t = time.time(); r = house.hub.pipeline.handle({"id": f"c{n}", "name": "c", "permissions": ["read", "write"]}, f"please get {n} onto the shopping list", direct=True); results.append((n, time.time() - t, r["status"]))
                    names = ["glue", "candles", "string"]; threads = [threading.Thread(target=ask, args=(n,)) for n in names]; [t.start() for t in threads]; [t.join() for t in threads]
                    have = house.state()["list"]
                    write({"mode": "concurrent", "ok": all(any(same(h, n) for h in have) for n in names), "seconds": round(max(r[1] for r in results), 2), "statuses": [r[2] for r in results], "group": "concurrent"})
            finally: house.close()
    print("finished", NAME)


if __name__ == "__main__": main()
