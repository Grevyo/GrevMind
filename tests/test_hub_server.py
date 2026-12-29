import http.server, json, tempfile, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from hub.server import start

KEY, ADMIN = "tablet-key", "control-centre-key"


class FakeModel(http.server.BaseHTTPRequestHandler):
    seen, replies = [], []
    def log_message(self, *a): pass
    def do_GET(self): self.out(200, {"data": [{"id": "gm-home-1"}], "status": "ok"})
    def do_POST(self):
        FakeModel.seen.append((self.headers.get("Authorization"), json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        reply = FakeModel.replies.pop(0)
        if callable(reply): reply = reply()  # one that takes its time
        try: self.out(*reply)
        except OSError: pass  # nobody waited for it
    def out(self, status, data):
        raw = json.dumps(data).encode(); self.send_response(status); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)


def says(content=None, call=None):
    m = {"role": "assistant", "content": content}
    if call: m["tool_calls"] = [{"id": "1", "type": "function", "function": {"name": call, "arguments": "{}"}}]
    return 200, {"choices": [{"message": m}], "usage": {"prompt_tokens": 9, "completion_tokens": 3}}


class ServerCase(unittest.TestCase):
    def setUp(self):
        FakeModel.seen, FakeModel.replies = [], []
        self.model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeModel); threading.Thread(target=self.model.serve_forever, args=(0.05,), daemon=True).start()
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        config = {"database": str(Path(self.dir.name, "h.sqlite")), "grevhome_key": KEY, "admin_key": ADMIN,
                  "models": {"main": {"url": f"http://127.0.0.1:{self.model.server_port}", "model": "inner", "key": "inner-key"}, "dead": {"url": "http://127.0.0.1:9", "model": "x"}}}
        self.hub, self.doors = start(config, host="127.0.0.1", ports=(0, 0)); self.cookie = ""

    def tearDown(self):
        for s in [*self.doors, self.model]: s.shutdown(); s.server_close()
        self.hub.store.db.close(); self.dir.cleanup()

    def call(self, door, path, body=None, key=None, headers=None, raw=False):
        h = {"Content-Type": "application/json"} | ({"Authorization": "Bearer " + key} if key else {}) | ({"Cookie": self.cookie, "X-GrevMind": "1"} if door else {}) | (headers or {})
        req = urllib.request.Request(f"http://127.0.0.1:{self.doors[door].server_port}{path}", None if body is None else json.dumps(body).encode(), h)
        try: r = urllib.request.urlopen(req, timeout=15)
        except urllib.error.HTTPError as e: r = e
        with r: data = r.read(); self.last = r.headers; return r.status, data if raw else json.loads(data or b"null")

    def sign_in(self): self.assertEqual(200, self.call(1, "/api/login", {"key": ADMIN})[0]); self.cookie = self.last["Set-Cookie"].split(";")[0]

    def test_a_model_that_has_gone_is_noticed_and_nobody_waits_for_it(self):
        self.hub.config["fallback"] = "main"; self.hub.store.set("routes", {"default": "dead"}); self.hub.models.missed = {"dead": 2}
        FakeModel.replies = [says("From the backup.")]; ask = {"model": "gm-home-1", "messages": [{"role": "user", "content": "hello"}]}
        self.assertEqual("From the backup.", self.call(0, "/v1/chat/completions", ask, KEY)[1]["choices"][0]["message"]["content"])
        # The list of models too: the tablet looks for its model there when it reconnects.
        for missed in ({}, {"dead": 2}): self.hub.models.missed = missed; self.assertEqual(200, self.call(0, "/v1/models", key=KEY)[0])
        self.hub.models.missed = {"dead": 2, "main": 2}; self.assertEqual(502, self.call(0, "/v1/models", key=KEY)[0])
        self.hub.models.missed = {"dead": 2, "main": 2}; t = time.time(); self.assertEqual(502, self.call(0, "/v1/chat/completions", ask, KEY)[0]); self.assertLess(time.time() - t, 1)

    def test_the_tablet_carries_on_with_the_key_and_model_it_has(self):
        FakeModel.replies = [says(call="get_calendar"), says("Nothing's on.")]
        ask = [{"role": "system", "content": "s"}, {"role": "user", "content": "[Saturday 26 December 2026, 18:30.]\nWhat's on?"}]
        self.assertEqual(200, self.call(0, "/v1/chat/completions", {"model": "gm-home-1", "messages": ask}, KEY)[0])
        status, out = self.call(0, "/v1/chat/completions", {"model": "gm-home-1", "messages": ask + [{"role": "assistant"}, {"role": "tool", "content": "none"}]}, KEY)
        self.assertEqual("Nothing's on.", out["choices"][0]["message"]["content"])
        self.assertEqual(("Bearer inner-key", "inner"), (FakeModel.seen[0][0], FakeModel.seen[0][1]["model"]))
        # Both model calls are one request, with the question as it was asked.
        rows = self.hub.store.rows("SELECT * FROM requests"); self.assertEqual(["What's on?"], [r["text"] for r in rows])
        self.assertEqual(2, sum(e["kind"] == "model_finished" for e in self.hub.store.events_after(0)))
        self.assertEqual("gm-home-1", self.call(0, "/v1/models", key=KEY)[1]["data"][0]["id"])

    def test_without_the_key_nothing_answers(self):
        for path in ("/v1/chat/completions", "/mcp", "/grevmind/v1/requests", "/grevmind/v1/link/next"): self.assertEqual(401, self.call(0, path, {})[0]); self.assertEqual(401, self.call(0, path, {}, "wrong")[0])
        for path in ("overview", "requests", "memories", "devices", "settings", "live"): self.assertEqual(401, self.call(1, "/api/" + path)[0])

    def test_other_devices_cannot_reach_the_models_or_pretend_to_be_the_tablet(self):
        key = self.hub.store.add_device("sc", "SC", "stackchan", ["read"])
        for path in ("/v1/chat/completions", "/grevmind/v1/link/next", "/grevmind/v1/link/done", "/grevmind/v1/report", "/grevmind/v1/memories"): self.assertEqual(403, self.call(0, path, {}, key)[0])

    def test_a_failed_model_is_recorded_and_the_fallback_used(self):
        self.hub.store.set("routes", {"default": "dead"})
        self.assertEqual(502, self.call(0, "/v1/chat/completions", {"messages": [{"role": "user", "content": "hi"}]}, KEY)[0])
        self.assertEqual("failed", self.hub.store.row("SELECT status FROM requests")["status"])
        self.hub.store.set("routes", {"default": "dead", "fallback": "main"}); FakeModel.replies = [says("Hello.")]
        self.assertEqual(200, self.call(0, "/v1/chat/completions", {"messages": [{"role": "user", "content": "hi again"}]}, KEY)[0])

    def test_stackchan_asks_over_mcp_and_the_linked_tablet_does_it(self):
        key = self.hub.store.add_device("sc", "SC", "stackchan", ["read", "write"])
        self.assertEqual(["ask_home", "confirm", "remember"], [t["name"] for t in self.call(0, "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, key)[1]["result"]["tools"]])
        def tablet():
            for _ in range(3):
                if job := self.call(0, "/grevmind/v1/link/next", {"wait": 5}, KEY)[1]["job"]:
                    return self.call(0, "/grevmind/v1/link/done", {"id": job["id"], "result": {"reply": "Milk: 2 in the fridge.", "source": "grevos"}}, KEY)
        t = threading.Thread(target=tablet); t.start(); time.sleep(0.3)
        out = self.call(0, "/mcp", {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "ask_home", "arguments": {"request": "any milk?"}}}, key)[1]["result"]; t.join()
        said = json.loads(out["content"][0]["text"]); self.assertEqual(("done", "Milk: 2 in the fridge.", False), (said["status"], said["summary"], out["isError"]))

    def test_a_question_with_the_tablets_own_id_is_one_request_with_its_real_ending(self):
        FakeModel.replies = [says(call="add_to_list")]
        self.call(0, "/v1/chat/completions", {"messages": [{"role": "user", "content": "[Saturday 26 December]\nwe need milk and what's on"}]}, KEY, {"X-GrevMind-Request": "abcdef123"})
        done = {"id": "abcdef123", "text": "we need milk and what's on", "source": "agent", "reply": "Added milk.", "changes": ["Milk added"], "actions": [{"tool": "add_to_list", "arguments": {"item": "milk"}, "result": "Added milk.", "changed": True}]}
        self.call(0, "/grevmind/v1/report", done, KEY); self.call(0, "/grevmind/v1/report", done, KEY)
        rows = self.hub.store.rows("SELECT * FROM requests"); self.assertEqual([("Added milk.", "model", "done")], [(r["summary"], r["route"], r["status"]) for r in rows])
        self.assertEqual(["received", "model_started", "model_finished", "finished", "reported", "tool", "finished"], [e["kind"] for e in self.hub.store.events_after(0)])

    def test_with_no_research_set_up_it_says_so(self):
        self.assertIn("can't be searched", self.call(0, "/grevmind/v1/research", {"query": "uk news today"}, KEY)[1]["text"])

    def test_the_control_centre_shows_only_what_was_recorded_and_live(self):
        self.sign_in(); self.assertEqual({}, self.call(1, "/api/overview")[1]["requests"])
        self.call(0, "/grevmind/v1/report", {"id": "a", "text": "any 100% milk?", "reply": "Yes: 2.", "ms": 12}, KEY); self.call(0, "/grevmind/v1/report", {"id": "a", "text": "any 100% milk?"}, KEY)
        rows = self.call(1, "/api/requests?q=100%25")[1]; self.assertEqual([("no model", 12)], [(r["route"], r["ms"]) for r in rows]); self.assertEqual([], self.call(1, "/api/requests?q=1%25milk")[1])
        self.assertEqual("received", self.call(1, "/api/requests/" + rows[0]["id"])[1]["events"][0]["kind"])
        req = urllib.request.Request(f"http://127.0.0.1:{self.doors[1].server_port}/api/live?after=0", headers={"Cookie": self.cookie})
        with urllib.request.urlopen(req, timeout=5) as r: lines = [r.readline() for _ in range(4)]
        self.assertIn(b"received", lines[3])

    def test_the_control_centre_cannot_be_driven_from_another_site_or_guessed(self):
        self.sign_in()
        self.assertEqual(403, self.call(1, "/api/settings", {"retention_days": 1}, headers={"X-GrevMind": "0"})[0]); self.assertEqual(403, self.call(1, "/api/settings", {"retention_days": 1}, headers={"Origin": "http://evil.test"})[0])
        self.assertEqual(400, self.call(1, "/api/settings", {"retention_days": 0})[0]); self.assertEqual(200, self.call(1, "/api/settings", {"retention_days": 30})[0])
        self.assertEqual(400, self.call(1, "/api/devices/change", {"id": "grevhome", "enabled": False})[0]); self.assertEqual(404, self.call(1, "/../store.py")[0])
        self.assertEqual([401] * 8 + [429], [self.call(1, "/api/login", {"key": "no"})[0] for _ in range(9)])

    def test_a_question_from_the_control_centre_never_changes_the_house(self):
        self.sign_in(); jobs = []; t = self.hub.pipeline.tablet; t.seen = time.time()
        def tablet(): job = t.next(5); jobs.append(job); t.done(job["id"], {"reply": "Would add milk.", "source": "grevos"})
        threading.Thread(target=tablet).start(); self.call(1, "/api/ask", {"text": "add milk"}); self.assertTrue(jobs[0]["readOnly"])


if __name__ == "__main__": unittest.main()
