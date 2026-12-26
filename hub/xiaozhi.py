"""StackChan's own AI is Xiaozhi's cloud. It reaches tools through a personal access address that we connect out to; nothing at home is opened to the internet."""
import base64, hashlib, json, os, secrets, socket, ssl, struct, threading, time, urllib.parse

HOSTS = ("xiaozhi.me",)


class Closed(Exception): pass


class Socket:
    """Just enough of a WebSocket: a client, text messages, pings answered."""
    def __init__(self, url, timeout=70):
        u = urllib.parse.urlsplit(url); secure = u.scheme == "wss"
        raw = socket.create_connection((u.hostname, u.port or (443 if secure else 80)), 15)
        self.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname) if secure else raw
        self.lock, self.buffer = threading.Lock(), b""
        key = base64.b64encode(secrets.token_bytes(16)).decode()
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        self.sock.sendall(f"GET {path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        while b"\r\n\r\n" not in self.buffer:
            got = self.sock.recv(4096)
            if not got or len(self.buffer) > 16384: raise Closed("It hung up.")
            self.buffer += got
        head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
        lines = head.decode("latin1").split("\r\n")
        if " 101" not in lines[0]: raise Closed(f"It answered {lines[0].split(' ', 1)[-1][:60]}. Check the access address.")
        if not any(l.lower().startswith("sec-websocket-accept:") and l.split(":", 1)[1].strip() == want for l in lines): raise Closed("That isn't a WebSocket.")
        self.sock.settimeout(timeout)

    def _take(self, n):
        while len(self.buffer) < n:
            got = self.sock.recv(65536)
            if not got: raise Closed("It hung up.")
            self.buffer += got
        out, self.buffer = self.buffer[:n], self.buffer[n:]; return out

    def send(self, data, kind=1):
        data = data.encode() if isinstance(data, str) else data; mask = os.urandom(4); n = len(data)
        size = bytes([128 | n]) if n < 126 else bytes([254]) + struct.pack(">H", n) if n < 65536 else bytes([255]) + struct.pack(">Q", n)
        with self.lock: self.sock.sendall(bytes([128 | kind]) + size + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def receive(self):
        whole = b""
        while True:
            a, b = self._take(2); n = b & 127
            if n == 126: n = struct.unpack(">H", self._take(2))[0]
            elif n == 127: n = struct.unpack(">Q", self._take(8))[0]
            if n + len(whole) > 1_000_000: raise Closed("That message was too big.")
            mask = self._take(4) if b & 128 else None; data = self._take(n); kind = a & 15
            if mask: data = bytes(c ^ mask[i % 4] for i, c in enumerate(data))
            if kind == 8: raise Closed("It closed the connection.")
            if kind == 9: self.send(data, 10); continue
            if kind == 10: continue
            whole += data
            if a & 128: return whole.decode("utf-8", "replace")

    def close(self):
        try: self.sock.close()
        except OSError: pass


class Bridge:
    """Keeps one device's line to Xiaozhi open while it's switched on, and answers its tool calls as that device and nothing more."""
    def __init__(self, hub, device_id, hosts=HOSTS, plain=False):
        self.hub, self.id, self.hosts, self.plain = hub, device_id, hosts, plain
        self.state, self.why, self.since, self.socket, self.stopped = "off", None, None, None, True
        self.lock, self.turn = threading.Lock(), 0

    @staticmethod
    def allowed(url, hosts=HOSTS, plain=False):
        u = urllib.parse.urlsplit(url or "")
        return (u.scheme == "wss" or plain and u.scheme == "ws") and any(u.hostname == h or (u.hostname or "").endswith("." + h) for h in hosts)

    def start(self, url):
        if not self.allowed(url, self.hosts, self.plain): raise ValueError("Paste the whole access address from the Xiaozhi page. It starts with wss:// and is at xiaozhi.me.")
        self.stop()
        with self.lock: self.stopped = False; self.turn += 1; mine = self.turn
        threading.Thread(target=self.run, args=(url, mine), daemon=True).start()

    def stop(self):
        with self.lock: self.stopped = True; self.turn += 1; self.state, self.why = "off", None
        if self.socket: self.socket.close()

    def run(self, url, mine):
        wait = 1
        while self.turn == mine:
            self.state = "connecting"; line = None
            try:
                line = self.socket = Socket(url); self.state, self.why, self.since, wait = "connected", None, time.time(), 1
                while self.turn == mine:
                    message = line.receive()
                    # Each on its own, so a slow question doesn't stop the line's own checks being answered.
                    threading.Thread(target=self.answer, args=(line, message), daemon=True).start()
            except (OSError, Closed, ssl.SSLError) as e:
                if self.turn != mine: return
                # Never the address itself: it holds the key.
                self.state, self.why = "waiting", str(e)[:160] if isinstance(e, Closed) else type(e).__name__
            finally:
                if line: line.close()
            end = time.time() + wait; wait = min(wait * 2, 120)
            while time.time() < end and self.turn == mine: time.sleep(0.05)

    def answer(self, line, message):
        try:
            asked = json.loads(message)
            row = self.hub.store.row("SELECT * FROM devices WHERE id=? AND enabled=1", self.id)
            if not isinstance(asked, dict): return
            if not row: out = {"jsonrpc": "2.0", "id": asked.get("id"), "error": {"code": -32000, "message": "This device is switched off in GrevMind."}} if asked.get("id") is not None else None
            else:
                self.hub.store.run("UPDATE devices SET last_seen=? WHERE id=?", time.time(), self.id)
                out = self.hub.mcp(row | {"permissions": json.loads(row["permissions"])}, asked)
            if out: line.send(json.dumps(out, ensure_ascii=False))
        except (OSError, ValueError, Closed): pass  # gone away: what was done is in the history, and isn't done again
