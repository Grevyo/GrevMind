import base64, hashlib, json, socket, struct, threading, time, unittest
from hub.robots import Robots
from hub.xiaozhi import Bridge
from tests.test_hub_server import KEY, ServerCase as Base


class Cloud:
    """A pretend Xiaozhi cloud: it takes StackChan's side of the line, as mcp_pipe's server does."""
    def __init__(self):
        self.listen = socket.create_server(("127.0.0.1", 0)); self.port = self.listen.getsockname()[1]; self.lines = []; self.paths = []
        threading.Thread(target=self.run, daemon=True).start()
    def run(self):
        while True:
            try: c, _ = self.listen.accept()
            except OSError: return
            head = b""
            while b"\r\n\r\n" not in head: head += c.recv(4096)
            self.paths.append(head.split()[1].decode()); key = next(l.split(b":")[1].strip() for l in head.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key"))
            c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + base64.b64encode(hashlib.sha1(key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest()) + b"\r\n\r\n")
            c.settimeout(8); self.lines.append(c)
    def line(self, n=1):
        for _ in range(100):
            if len(self.lines) >= n: return self.lines[n - 1]
            time.sleep(0.05)
        raise AssertionError("never connected")
    @staticmethod
    def send(c, data, kind=1):
        data = json.dumps(data).encode() if not isinstance(data, bytes) else data
        c.sendall(bytes([128 | kind]) + (bytes([len(data)]) if len(data) < 126 else bytes([126]) + struct.pack(">H", len(data))) + data)
    @staticmethod
    def read(c):
        take = lambda n: b"".join(c.recv(1) for _ in range(n))
        a, b = take(2); n = b & 127; n = struct.unpack(">H", take(2))[0] if n == 126 else n; mask = take(4); assert b & 128, "a client must mask"
        return a & 15, bytes(x ^ mask[i % 4] for i, x in enumerate(take(n)))
    def ask(self, c, mid, text): self.send(c, {"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": "ask_home", "arguments": {"request": text}}}); return json.loads(json.loads(self.read(c)[1])["result"]["content"][0]["text"])


class StackChanCase(Base):
    def setUp(self):
        super().setUp(); self.cloud = Cloud(); self.hub.config |= {"bridge_hosts": ["127.0.0.1"], "bridge_plain": True}
        self.hub.store.add_device("sc", "SC", "stackchan", ["read", "write"]); self.sign_in(); self.jobs = []; t = self.hub.pipeline.tablet; t.seen = time.time()
        def tablet():
            while True:
                try: job = t.next(1)
                except Exception: return
                if job: self.jobs.append(job); t.done(job["id"], {"reply": f"Did: {job['text']}", "source": "grevos", "changes": ["x"]})
        threading.Thread(target=tablet, daemon=True).start()
    def tearDown(self): self.hub.bridge("sc").stop(); self.cloud.listen.close(); super().tearDown()
    def on(self): return self.call(1, "/api/devices/line", {"id": "sc", "on": True, "address": f"ws://127.0.0.1:{self.cloud.port}/mcp/?token=secret-line-key"})

    def test_a_whole_conversation_over_the_line(self):
        self.assertEqual(200, self.on()[0]); c = self.cloud.line(); self.assertEqual("/mcp/?token=secret-line-key", self.cloud.paths[0])
        Cloud.send(c, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}); self.assertEqual("GrevMind", json.loads(Cloud.read(c)[1])["result"]["serverInfo"]["name"])
        Cloud.send(c, {"jsonrpc": "2.0", "method": "notifications/initialized"}); Cloud.send(c, b"hi", 9); self.assertEqual((10, b"hi"), Cloud.read(c))
        said = self.cloud.ask(c, 2, "add milk"); self.assertEqual(("done", "Did: add milk"), (said["status"], said["summary"])); self.assertNotIn("changes", said)
        # The cloud gave up and asked again in the same words: done once.
        self.assertEqual(said["request_id"], self.cloud.ask(c, 3, "Add  milk")["request_id"]); self.assertEqual(1, len(self.jobs))
        d = next(x for x in self.call(1, "/api/devices")[1] if x["id"] == "sc"); self.assertEqual("connected", d["line"]["state"]); self.assertNotIn("secret-line-key", json.dumps(self.call(1, "/api/devices")[1]))

    def test_it_comes_back_after_the_line_drops_and_stops_when_told(self):
        self.on(); self.cloud.line().close(); c = self.cloud.line(2); self.assertEqual("done", self.cloud.ask(c, 5, "add tea")["status"])
        self.call(1, "/api/devices/line", {"id": "sc", "on": False}); self.assertEqual("off", self.hub.line("sc")["state"]); time.sleep(0.4); self.assertEqual(2, len(self.cloud.lines))

    def test_switched_off_or_not_allowed_means_nothing_is_done(self):
        self.on(); c = self.cloud.line(); self.hub.store.run("UPDATE devices SET permissions='[\"read\"]' WHERE id='sc'"); self.cloud.ask(c, 1, "add jam"); self.assertTrue(self.jobs[0]["readOnly"])
        self.hub.store.run("UPDATE devices SET enabled=0 WHERE id='sc'"); Cloud.send(c, {"jsonrpc": "2.0", "id": 9, "method": "tools/list"}); self.assertIn("error", json.loads(Cloud.read(c)[1])); self.assertEqual(1, len(self.jobs))

    def test_only_xiaozhis_own_address_and_only_encrypted(self):
        for url, ok in (("wss://api.xiaozhi.me/mcp/?token=x", True), ("ws://api.xiaozhi.me/mcp/", False), ("wss://xiaozhi.me.evil.test/", False), ("https://api.xiaozhi.me/", False), ("", False)): self.assertEqual(ok, Bridge.allowed(url), url)

    def test_a_robot_only_gets_what_it_can_do_and_never_late(self):
        r = Robots(); self.assertRaises(ValueError, r.send, "bot", "stop", {}); r.next("bot", ["drive", "stop", "fly"], 0)
        for name, details in (("drive", {"direction": "forward", "seconds": 30}), ("drive", {"direction": "forward"}), ("look", {"yaw": 0, "pitch": 0}), ("fly", {})): self.assertRaises(ValueError, r.send, "bot", name, details)
        r.send("bot", "drive", {"direction": "forward", "seconds": 1}); r.send("bot", "stop", {}); self.assertEqual("stop", r.next("bot", ["drive", "stop"], 1)["command"])
        r.send("bot", "stop", {}); r.known["bot"]["queue"].queue[0]["at"] -= 60; self.assertIsNone(r.next("bot", ["stop"], 0.1))


for name in [n for n in dir(Base) if n.startswith("test")]: setattr(StackChanCase, name, None)  # run once, where they're written
del Base
if __name__ == "__main__": unittest.main()
