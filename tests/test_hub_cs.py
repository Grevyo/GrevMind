"""The CS reviews page: passes on to GCSTV's door with its key, only what's asked for, and GrevMind carries on when GCSTV is off."""
import json, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from hub.cs import Reviews


class Door(BaseHTTPRequestHandler):
    seen = []
    def log_message(self, *a): pass
    def answer(self):
        n = int(self.headers.get("Content-Length") or 0); body = json.loads(self.rfile.read(n)) if n else None
        ok = self.headers["Authorization"] == "Bearer k"; Door.seen.append((self.command, self.path, body)); status, out = (401, {"detail": "no"}) if not ok else (404, {"detail": "There's no such match."}) if "0000" in self.path else (200, {"ok": True})
        raw = json.dumps(out).encode(); self.send_response(status); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    do_GET = do_POST = answer


class CsCase(unittest.TestCase):
    def setUp(self):
        Door.seen = []; self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Door); threading.Thread(target=self.srv.serve_forever, args=(0.05,), daemon=True).start(); self.url = f"http://127.0.0.1:{self.srv.server_port}"
    def tearDown(self): self.srv.shutdown(); self.srv.server_close()
    def make(self, **k): return Reviews({"gcstv": {"url": self.url, "key": "k"} | k})
    def test_passes_on_only_what_is_known(self):
        r = self.make(); self.assertEqual(r.read("")[0], 200); self.assertEqual(r.read("match/" + "a" * 16)[0], 200); self.assertEqual(r.change("ask", {"what": "match", "match": "x", "models": ["m"], "depth": "quick", "admin": True})[0], 200); self.assertEqual(r.change("stop", {"id": 7})[0], 200)
        self.assertEqual(Door.seen, [("GET", "/models", None), ("GET", "/matches/" + "a" * 16 + "/reviews", None), ("POST", "/reviews", {"what": "match", "match": "x", "models": ["m"], "depth": "quick"}), ("POST", "/reviews/7/cancel", {})])
        for bad in ("match/../../admin", "match/" + "A" * 16, "other"): self.assertEqual(r.read(bad)[0], 404)
        self.assertEqual([r.change("stop", {"id": "7/../x"})[0], r.change("nope", {})[0]], [404, 404]); self.assertEqual(len(Door.seen), 4)
    def test_says_why_in_words(self): self.assertEqual(self.make().read("match/" + "0" * 16), (400, {"error": "There's no such match."})); self.assertEqual(self.make(key="wrong").read("")[0], 502)
    def test_off_or_never_linked(self):
        self.assertEqual(self.make(url="http://127.0.0.1:9").read("")[0], 503); self.assertEqual(Reviews({}).read("")[0], 503); self.assertEqual(Reviews({"gcstv": {"url": self.url, "key_file": "/nowhere"}}).read("")[0], 503); self.assertEqual(Door.seen, [])


if __name__ == "__main__": unittest.main()
