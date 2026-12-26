"""A pretend GrevDot on a network with no way out. It says things in a synthetic voice and goes through the real wake word, speech to text, tablet, GrevMind, model and voice."""
import array, json, re, socket, sys, time, urllib.request
RESULTS = []
def check(name, ok, detail=""): RESULTS.append(bool(ok)); print(("OK   " if ok else "FAIL ") + name + (f"  [{detail}]" if detail != "" else ""), flush=True)

class Wyoming:
    def __init__(self, host, port): self.s = socket.create_connection((host, port), 60); self.f = self.s.makefile("rb")
    def send(self, kind, data=None, payload=b""): self.s.sendall(json.dumps({"type": kind, "data": data or {}, "payload_length": len(payload)}).encode() + b"\n" + payload)
    def read(self):
        head = json.loads(self.f.readline()); data = head.get("data") or {}
        if head.get("data_length"): data |= json.loads(self.f.read(head["data_length"]))
        return head["type"], data, self.f.read(head.get("payload_length") or 0)
    def audio(self, pcm):
        fmt = {"rate": 16000, "width": 2, "channels": 1}; self.send("audio-start", fmt)
        for i in range(0, len(pcm), 2560): self.send("audio-chunk", fmt, pcm[i:i + 2560])
        self.send("audio-stop")
    def close(self): self.s.close()

def speak(text):
    """Piper's voice, as 16 kHz sound."""
    w = Wyoming("tts", 10200); w.send("synthesize", {"text": text}); raw, rate = b"", 22050
    while True:
        kind, data, payload = w.read()
        if kind == "audio-start": rate = data["rate"]
        if kind == "audio-chunk": raw += payload
        if kind == "audio-stop": break
    w.close(); a = array.array("h", raw); n = int(len(a) * 16000 / rate); step = rate / 16000
    return array.array("h", (int(a[int(i * step)] * (1 - i * step % 1) + a[min(int(i * step) + 1, len(a) - 1)] * (i * step % 1)) for i in range(n))).tobytes()

QUIET = b"\0" * 32000
def wakes(pcm):
    w = Wyoming("wake", 10400); w.send("detect", {"names": ["grevmind"]}); w.audio(QUIET + pcm + QUIET); w.s.settimeout(15)
    try:
        while True:
            kind, _, _ = w.read()
            if kind in ("detection", "not-detected"): return kind == "detection"
    except (OSError, ValueError): return False
    finally: w.close()
def hears(pcm):
    w = Wyoming("stt", 10300); w.send("transcribe", {"language": "en"}); w.audio(pcm + QUIET[:16000])
    while True:
        kind, data, _ = w.read()
        if kind == "transcript": w.close(); return data["text"].strip()

TABLET, DOTS = "http://127.0.0.1:8470", "http://127.0.0.1:8471"  # it shares the tablet's own network space: the screen's side only answers there
def call(base, method, path, body=None, headers=None, timeout=130):
    req = urllib.request.Request(base + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"} | (headers or {}), method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r: raw = r.read(); return json.loads(raw) if raw[:1] in b"{[" else raw.decode()
def until(what, seconds=90):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if (got := what()): return got
        except (OSError, ValueError, TypeError): pass
        time.sleep(0.5)
    return None

STATE = "/state/dot.json"
def token(): return re.search('content="([^"]+)"', call(TABLET, "GET", "/"))[1]
def api(method, path, body=None): return call(TABLET, method, path, body, {"X-GrevOS-Token": token()})
def shopping(): return [i["text"].lower() for l in api("GET", "/api/lists") if l["name"].lower().startswith("shopping") for i in (lambda g: g if isinstance(g, list) else g["items"])(api("GET", f"/api/lists/{l['id']}/items")) if not i.get("done")]
def ask(text):
    """What a Dot does: if it's asked who's talking, someone says."""
    say = lambda t: call(DOTS, "POST", "/dots/me/ask", {"text": t}, {"X-GrevDot-Key": json.load(open(STATE))["key"]})
    got = say(text)
    return say("Sam") if re.match(r"who", got.get("say") or "", re.I) else got
def linked():
    """What the Control Centre says."""
    def look():
        req = urllib.request.Request("http://hub:8090/api/login", json.dumps({"key": open("/state/admin.key").read().strip()}).encode(), {"Content-Type": "application/json", "X-GrevMind": "1"})
        with urllib.request.urlopen(req, timeout=5) as r: cookie = r.headers["Set-Cookie"].split(";")[0]
        return call("http://hub:8090", "GET", "/api/overview", headers={"Cookie": cookie, "X-GrevMind": "1"})["tablet"]["online"]
    return until(look, 60)
def no_way_out():
    for host, port in (("1.1.1.1", 443), ("192.168.1.1", 80)):
        try: socket.create_connection((host, port), 4).close(); return False
        except OSError: pass
    return True

def setup():
    check("Nothing outside can be reached", no_way_out())
    check("The tablet starts with no internet", until(token))
    me = api("POST", "/api/setup", {"householdName": "Testers", "memberName": "Sam", "colour": "#2FC7FF", "pin": "4321"})["grevId"]
    api("PUT", "/api/ai", {"connection": {"type": "openai", "url": "http://hub:8080/v1", "model": "gm-home-1", "name": "GrevMind", "shareHousehold": True, "allowActions": True}, "key": open("/state/grevhome.key").read().strip(), "adminGrevId": me, "adminPin": "4321"})
    api("POST", "/api/inventory", {"name": "Eggs", "location": "fridge", "quantity": 5, "unit": "", "min": None, "expires": None})
    hello = call(DOTS, "POST", "/dots/pair", {"model": "Echo Dot (2nd gen)", "version": "test"})
    api("POST", "/api/dots/pair", {"code": hello["code"], "name": "Kitchen Dot", "room": "Kitchen", "adminGrevId": me, "adminPin": "4321"})
    json.dump({"key": call(DOTS, "POST", "/dots/pair/check", {"pairing": hello["pairing"]})["key"]}, open(STATE, "w"))
    check("A Dot is added with no internet", True)
    check("The tablet links to GrevMind", linked())

def spoken():
    check("The model loads with no internet", until(lambda: call("http://model:8080", "GET", "/health", timeout=5).get("status") == "ok", 150)); time.sleep(10)
    until(lambda: speak("Hello."), 120)
    check("The wake word is heard", wakes(speak("GrevMind.")) or wakes(speak("Grev Mind, what's the time?")))
    check("Ordinary talk doesn't wake it", not wakes(speak("Shall we have pasta for tea tonight?")))
    until(lambda: hears(speak("Hello there.")), 120)
    for said, want in (("Add milk to the shopping list.", "milk"), ("How many eggs have we got?", "5|five"), ("What is the capital of France?", "paris")):
        t = time.time(); heard = hears(speak(said)); a = time.time(); answer = ask(heard)["say"]; b = time.time(); sound = speak(answer or "?"); c = time.time()
        check(f"Said: {said}", re.search(want, answer or "", re.I) and len(sound) > 8000, f"heard '{heard}', answered '{answer}'; hearing {a - t:.1f} s, answering {b - a:.1f} s, speaking {c - b:.1f} s")
    check("The milk is really on the list, once", shopping().count("milk") == 1, shopping())
    answer = ask("search the web for the latest news about trains")["say"]
    check("A web question is owned up to, not made up", re.search(r"n't|not|unable|offline|cannot", answer or "", re.I), answer)

def model_down():
    answer = ask("add bread to the shopping list")["say"]; check("With the AI down, commands still work", "bread" in shopping(), answer)
    t = time.time(); answer = ask("why is the sky blue")["say"]; check("With the AI down, it says so in seconds, in words", time.time() - t < 4 and "{" not in answer and re.search(r"n't|not|unable|trouble|cannot", answer or "", re.I), f"{answer} ({time.time() - t:.1f} s)")
def hub_down():
    answer = ask("add butter to the shopping list")["say"]; check("With GrevMind down, commands still work", "butter" in shopping(), answer)
def back():
    check("It links up again by itself", linked())
    check("The Dot needs no new pairing, and the AI answers", until(lambda: re.search("paris", ask("what is the capital of France")["say"] or "", re.I), 120))
    got = shopping(); check("Nothing was lost or done twice", sorted(got) == ["bread", "butter", "milk"], got)

for step in sys.argv[1:]: globals()[step]()
sys.exit(0 if all(RESULTS) else 1)
