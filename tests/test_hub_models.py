"""Swapping between models that share one graphics card, and the Chat page."""
import http.server, json, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from hub.server import start

KEY, ADMIN = "tablet-key", "control-centre-key"


class Card(http.server.BaseHTTPRequestHandler):
    """Stands in for the model server: several models, one loaded, and a real one's words for the rest."""
    def log_message(self, *a): pass
    def out(self, status, data, kind="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        c = self.server
        self.out(200, {"data": [{"id": n, "status": {"value": "loaded" if n == c.loaded else "loading" if n == c.coming else "unloaded"}} for n in c.names]} if self.path in ("/models", "/v1/models") else {"status": "ok"})
    def do_POST(self):
        c, b = self.server, json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/models/load":
            if c.coming: return self.out(500, {"error": {"code": 500, "message": "model limit reached, try again later"}})
            c.asked.append(b["model"]); c.loaded = None; c.coming = None if b["model"] in c.broken else b["model"]
            return self.out(200, {"success": True})
        c.seen.append(b)
        if c.names and b["model"] != c.loaded: return self.out(400, {"error": {"code": 400, "message": "model is not loaded"}})
        if b.get("stream"): return self.out(200, b'data: {"choices":[{"delta":{"content":"print(1)"}}]}\n\ndata: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n', "text/event-stream")
        self.out(200, {"choices": [{"message": {"role": "assistant", "content": f"From {b['model'] if c.names else 'the backup'}."}}]})


def card(*names):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Card); s.names, s.loaded, s.coming, s.broken, s.asked, s.seen = names, names[0] if names else None, None, set(), [], []
    threading.Thread(target=s.serve_forever, args=(0.05,), daemon=True).start(); return s


class Swapping(unittest.TestCase):
    def setUp(self):
        self.card, self.spare, self.dir = card("gm-home-1", "coder"), card(), tempfile.TemporaryDirectory(ignore_cleanup_errors=True); url = lambda s: f"http://127.0.0.1:{s.server_port}"
        self.hub, self.doors = start({"database": str(Path(self.dir.name, "h.sqlite")), "grevhome_key": KEY, "admin_key": ADMIN, "fallback": "backup", "models": {
            "main": {"url": url(self.card), "model": "gm-home-1", "swap": True, "label": "Usual"}, "coder": {"url": url(self.card), "model": "coder", "swap": True, "label": "Coder"}, "backup": {"url": url(self.spare), "model": "gm-home-1", "label": "Backup"}}}, host="127.0.0.1", ports=(0, 0))
        self.look(); self.cookie = ""; self.cookie = self.call(1, "/api/login", {"key": ADMIN}, head=True)["Set-Cookie"].split(";")[0]

    def tearDown(self):
        for s in [*self.doors, self.card, self.spare]: s.shutdown(); s.server_close()
        self.hub.store.db.close(); self.dir.cleanup()

    def look(self):
        """What the hub does every few seconds, done now."""
        for n, up in self.hub.models.health().items(): self.hub.models.missed[n] = 0 if up else 2
        self.hub.models.keep()

    def call(self, door, path, body=None, head=False, raw=False):
        req = urllib.request.Request(f"http://127.0.0.1:{self.doors[door].server_port}{path}", None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"} | ({"Cookie": self.cookie, "X-GrevMind": "1"} if door else {"Authorization": "Bearer " + KEY}))
        try: r = urllib.request.urlopen(req, timeout=15)
        except urllib.error.HTTPError as e: r = e
        with r: data = r.read(); return r.headers if head else (r.status, data.decode() if raw else json.loads(data))

    def says(self): return self.call(0, "/v1/chat/completions", {"model": "gm-home-1", "messages": [{"role": "user", "content": "hello"}]})[1]["choices"][0]["message"]["content"]
    def models(self): return {m["name"]: m for m in self.call(1, "/api/models")[1]["models"]}

    def test_a_request_during_a_swap_waits_for_the_new_model_and_leaves_the_backup_asleep(self):
        self.assertEqual("From gm-home-1.", self.says())
        self.assertEqual(200, self.call(1, "/api/routes", {"default": "coder", "fallback": "backup"})[0])
        self.assertEqual("loading", self.models()["coder"]["state"])
        def arrive(): self.card.loaded, self.card.coming = "coder", None; self.look()
        threading.Timer(0.6, arrive).start(); began = time.time()
        self.assertEqual("From coder.", self.says()); self.assertGreater(time.time() - began, 0.4); self.assertEqual(["coder"], self.card.asked); self.assertEqual([], self.spare.seen)
        self.assertEqual("coder", self.call(1, "/api/models")[1]["chosen"]); self.assertFalse(self.models()["main"]["running"])

    def test_a_swap_nobody_noticed_still_gets_an_answer(self):
        self.card.loaded = None; self.assertEqual("From the backup.", self.says())

    def test_changing_your_mind_while_one_is_loading_still_gets_the_new_one(self):
        self.card.loaded, self.card.coming = None, "gm-home-1"; self.look()
        self.call(1, "/api/routes", {"default": "coder", "fallback": "backup"})
        for _ in range(6): self.look()
        self.assertEqual("coder", self.call(1, "/api/models")[1]["chosen"]); self.assertEqual([], self.card.asked)
        self.card.loaded, self.card.coming = "gm-home-1", None; self.look(); self.assertEqual(["coder"], self.card.asked)

    def test_the_chosen_model_comes_back_after_a_restart(self):
        self.card.loaded = None; self.look(); self.assertEqual(["gm-home-1"], self.card.asked)

    def test_one_that_wont_load_gives_way_to_the_usual_one(self):
        self.card.broken.add("coder"); self.call(1, "/api/routes", {"default": "coder", "fallback": "backup"})
        for _ in range(4): self.look()
        self.assertEqual("gm-home-1", self.card.asked[-1]); now = self.call(1, "/api/models")[1]
        self.assertEqual("main", now["chosen"]); self.assertIn("Coder wouldn't load", now["trouble"]); self.assertEqual("backup", now["routes"]["fallback"])

    def test_the_backup_steps_in_when_nothing_is_coming(self):
        self.card.names = (); self.card.loaded = None; self.look(); began = time.time(); self.assertEqual("From the backup.", self.says()); self.assertLess(time.time() - began, 3)

    def test_a_model_that_swaps_cant_be_the_backup(self):
        self.assertEqual(400, self.call(1, "/api/routes", {"default": "main", "fallback": "coder"})[0]); self.assertEqual([], self.card.asked)

    def test_chat_goes_straight_to_the_model_and_isnt_kept(self):
        code = "def f():\n    return 1"
        status, out = self.call(1, "/api/chat", {"messages": [{"role": "user", "content": "x" * 14000}, {"role": "assistant", "content": "y" * 5000}, {"role": "user", "content": code}]}, raw=True)
        self.assertEqual(200, status); self.assertIn('"by": "Usual"', out); self.assertIn("print(1)", out)
        sent = self.card.seen[-1]; self.assertEqual(["system", "user"], [m["role"] for m in sent["messages"]]); self.assertEqual(code, sent["messages"][1]["content"]); self.assertNotIn("tools", sent)
        self.assertEqual([], self.call(1, "/api/requests")[1])

    def test_chat_needs_signing_in_and_something_to_say(self):
        for bad in ({}, {"messages": []}, {"messages": [{"role": "system", "content": "x"}]}, {"messages": [{"role": "user", "content": "x" * 20000}]}): self.assertEqual(400, self.call(1, "/api/chat", bad)[0], bad)
        self.cookie = ""; self.assertEqual(401, self.call(1, "/api/chat", {"messages": [{"role": "user", "content": "hi"}]})[0])


if __name__ == "__main__": unittest.main()
