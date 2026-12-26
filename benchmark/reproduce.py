"""Runs the real Grev Home agent with a made-up family against a test model, and records every model call.

Nothing here touches the family's tablet or the live model. Usage: reproduce.py <grevos-agent.exe> <model base url> <out.jsonl>
"""
import http.server, json, os, re, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from datetime import date, timedelta

AGENT, MODEL, OUT = sys.argv[1:4]
PORT, PROXY = 18470, 18471
calls: list[dict] = []


class Recorder(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def forward(self, body):
        started = time.time()
        req = urllib.request.Request(MODEL + self.path, body, {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r: status, data = r.status, r.read()
        except urllib.error.HTTPError as e: status, data = e.code, e.read()
        if body:
            sent, got = json.loads(body), json.loads(data)
            msg = (got.get("choices") or [{}])[0].get("message", {})
            calls.append({"status": status, "seconds": round(time.time() - started, 2), "tools_offered": len(sent.get("tools", [])),
                          "usage": got.get("usage"), "error": got.get("error"), "content": msg.get("content"),
                          "tool_calls": [c["function"] for c in msg.get("tool_calls") or []],
                          "last_tool_result": next((m["content"] for m in reversed(sent["messages"]) if m["role"] == "tool"), None)})
        self.send_response(status); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self): self.forward(None)
    def do_POST(self): self.forward(self.rfile.read(int(self.headers["Content-Length"])))


root = tempfile.mkdtemp(prefix="grevmind-repro-")
web = os.path.join(root, "web"); os.makedirs(web)
open(os.path.join(web, "index.html"), "w").write('<meta content="__GREVOS_TOKEN__">')
dead = "http://127.0.0.1:9"
env = os.environ | {"GREVOS_PORT": str(PORT), "GREVOS_DOTS_PORT": "0", "GREVOS_DATA": os.path.join(root, "data"), "GREVOS_WEBROOT": web,
                    "GREVOS_SYSROOT": root, "GREVOS_COMMANDS": "off", "GREVOS_UPDATE_URL": dead, "GREVOS_GREVDAD_URL": dead, "GREVOS_WEATHER_URL": dead}
threading.Thread(target=http.server.ThreadingHTTPServer(("127.0.0.1", PROXY), Recorder).serve_forever, daemon=True).start()
agent = subprocess.Popen([AGENT], env=env, stdout=open(os.path.join(root, "agent.log"), "w"), stderr=subprocess.STDOUT)
base, token = f"http://127.0.0.1:{PORT}", ""


def api(method, path, body=None):
    req = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(),
                                 {"Content-Type": "application/json", "X-GrevOS-Token": token}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=130) as r: data = r.read()
    except urllib.error.HTTPError as e: raise SystemExit(f"{method} {path}: {e.code} {e.read()[:300]}")
    return json.loads(data) if data[:1] in b"{[" else data.decode()


try:
    for _ in range(60):
        try: token = re.search('content="([^"]+)"', urllib.request.urlopen(base, timeout=2).read().decode())[1]; break
        except OSError: time.sleep(0.3)
    me = api("POST", "/api/setup", {"householdName": "Testers", "memberName": "Sam", "colour": "#2FC7FF"})["grevId"]
    api("POST", "/api/members", {"name": "Ava", "colour": "#FF9A3C", "role": "child", "adminGrevId": me})
    day = lambda n: (date.today() + timedelta(n)).isoformat()
    for name, place, n, low, exp in [("Milk", "fridge", 2, 1, day(2)), ("Eggs", "fridge", 6, 2, day(6)), ("Chicken breast", "fridge", 2, None, day(1)),
                                     ("Rice", "cupboard", 1, None, None), ("Butter", "fridge", 0, 1, None), ("Peppers", "fridge", 3, None, day(3))]:
        api("POST", "/api/inventory", {"name": name, "location": place, "quantity": n, "unit": "", "min": low, "expires": exp})
    api("POST", "/api/calendar/events", {"title": "Dentist", "allDay": False, "start": day(3) + "T14:00:00Z", "end": day(3) + "T15:00:00Z", "memberId": me})
    api("POST", "/api/chores", {"title": "Empty the dishwasher", "memberId": me, "points": 1, "repeat": "daily"})
    api("PUT", "/api/ai", {"connection": {"type": "openai", "url": f"http://127.0.0.1:{PROXY}/v1", "model": "gm-home-1", "name": "GrevMind",
                                         "shareHousehold": True, "allowActions": True}, "key": "", "adminGrevId": me})
    asks = sys.argv[4:] or [
        "Have we got any milk left?", "How many eggs have we got", "Add a dentist appointment next Friday at 3pm",
        "stick washing up liquid on the shopping list and tell me what's on tomorrow", "What's going off soon?",
        "What can I make for dinner with what we've got in?", "Move my dentist appointment to 4pm", "Take milk off the shopping list",
        "Set a timer for 10 minutes", "Remind me to ring mum tomorrow at 6", "What's the capital of Australia?",
        "How long do I boil an egg for?", "Mark the dishwasher as done", "What's the weather like tomorrow?"]
    with open(OUT, "w", encoding="utf-8") as out:
        for ask in asks:
            calls.clear(); started = time.time()
            reply = api("POST", "/api/ai/ask", {"message": ask, "history": [], "memberId": me})
            out.write(json.dumps({"ask": ask, "seconds": round(time.time() - started, 1), "reply": reply["reply"], "source": reply["source"],
                                  "changes": reply["changes"], "calls": list(calls)}, ensure_ascii=False) + "\n"); out.flush()
    print("finished", len(asks))
finally:
    agent.kill()
