"""The voice the Dots speak with. It answers on Piper's port (Wyoming), in whichever voice is chosen in the Control Centre.
Runs in its own container, so the Dots can speak while the rest of GrevMind restarts. If a voice fails, Alba says it instead."""
import io, json, os, re, socketserver, sys, threading, time, urllib.parse, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
from hashlib import md5
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

USUAL = "piper:en_GB-alba-medium"
KOKORO = {20: "Alice", 21: "Emma", 22: "Isabella", 23: "Lily", 24: "Daniel", 25: "Fable", 26: "George", 27: "Lewis"}
FROM = "https://huggingface.co/rhasspy/piper-voices/resolve/main/"
TEST = "Hello. It's ten past three."
PARTS = {"copy": {"wav": 6_000_000}, "piper": {"json": 200_000, "onnx": 150_000_000}}


def sentences(text, most=220):
    """Said one at a time, so the first is heard while the next is made."""
    text = " ".join(str(text).split()); out = []
    for s in re.split(r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bDr\.)(?<!\bSt\.)(?<=[.!?])\s+", text):
        while len(s) > most:
            cut = max(s.rfind(c, 40, most) for c in (", ", "; ", ": ")); cut = cut + 1 if cut > 0 else s.rfind(" ", 40, most)
            if cut <= 0: cut = most
            out.append(s[:cut].strip()); s = s[cut:].strip()
        if re.search(r"\w", s): out.append(s)
    return out


def sound(raw):
    """A recording, as (rate, mono samples). ValueError says what's wrong with it, in words for the page."""
    import numpy as np
    try:
        with wave.open(io.BytesIO(raw)) as w:
            if w.getsampwidth() != 2: raise ValueError("That recording isn't in a form I can read.")
            rate, x = w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()).mean(1).astype("float32") / 32768
    except (wave.Error, EOFError): raise ValueError("That recording isn't in a form I can read.")
    loud = np.flatnonzero(np.abs(x) > 0.02)
    if not len(loud): raise ValueError("I can't hear anything in that recording.")
    x = x[max(0, loud[0] - rate // 10):loud[-1] + rate // 10][:30 * rate]
    if len(x) < 5 * rate: raise ValueError("That's too short. 15 to 30 seconds of talking works best.")
    return rate, x / np.abs(x).max() * 0.9


def louder(pcm, want=0.22):
    """Brought up to the loudness of the loudest voices, as some are half as loud. Peaks are rounded off, not cut."""
    import numpy as np
    x = np.frombuffer(pcm, "<i2").astype("float32") / 32768; heard = x[np.abs(x) > 0.01]
    gain = min(4.0, want / float(np.sqrt((heard ** 2).mean()))) if len(heard) else 1.0
    if gain <= 1.05: return pcm
    x = x * gain; over = np.abs(x) > 0.6
    x[over] = np.sign(x[over]) * (0.6 + 0.38 * np.tanh((np.abs(x[over]) - 0.6) / 0.38))
    return (x * 32767).astype("<i2").tobytes()


LETTERS = dict(zip("abcdefghijklmnopqrstuvwxyz", "ˈA|bˈiː|sˈiː|dˈiː|ˈiː|ˈɛf|ʤˈiː|ˈAʧ|ˈI|ʤˈA|kˈA|ˈɛl|ˈɛm|ˈɛn|ˈQ|pˈiː|kjˈuː|ˈɑː|ˈɛs|tˈiː|jˈuː|vˈiː|dˈʌbᵊljuː|ˈɛks|wˈI|zˈɛd".split("|")))
# What espeak writes, in the sounds Kokoro knows.
SOUNDS = (("aɪ", "I"), ("aʊ", "W"), ("eɪ", "A"), ("ɔɪ", "Y"), ("əʊ", "Q"), ("oʊ", "Q"), ("dʒ", "ʤ"), ("tʃ", "ʧ"), ("eə", "ɛː"), ("iə", "ɪə"), ("əl", "ᵊl"), ("ɚ", "əɹ"), ("ɐ", "ə"), ("r", "ɹ"), ("x", "k"), ("ç", "k"), ("ʲ", ""), ("g", "ɡ"))


def sounds(text, book, guess):
    """Text as Kokoro's sounds. Its own word list first; a word that isn't on it is worked out, never left out."""
    def word(w):
        low = w.lower()
        letters = re.fullmatch(r"([A-Z]{2,3}|[B-DF-HJ-NP-TV-XZ]{4,5})(s|'s)?|([A-Z]{2,4})(\d+)", w)
        if letters:
            said = " ".join(LETTERS[c.lower()] for c in letters[1] or letters[3])
            return said + ("z" if letters[2] else " " + guess(letters[4]) if letters[4] else "")
        if low in book: return book[low]
        ending = re.fullmatch(r"([a-z]+?)('s|s)", low)
        if ending and ending[1] in book:
            base = book[ending[1]]; return base + ("ɪz" if base[-1] in "szʃʒʧʤ" else "s" if base[-1] in "ptkfθ" else "z")
        return guess(w)
    out = []
    for bit in text.replace("\u2019", "'").replace("\u2018", "'").split():
        # A joined word is said as its parts, unless there's a number in it.
        for part in ([bit] if re.search(r"\d", bit) else re.split(r"(?<=\w)[-/\u2013](?=\w)", bit)):
            before, w, after = re.fullmatch(r"([^\w£$€]*)(.*?)([^\w%]*)", part, re.S).groups()
            mark = "".join(c for c in after if c in ".,!?;:…")[:1]
            if w: out.append(word(w) + mark)
            elif mark and out and out[-1][-1] not in ".,!?;:…": out[-1] += mark
            elif re.search("[-\u2013\u2014]", part) and out and out[-1][-1] not in ".,!?;:…": out[-1] += ","
    return " ".join(out)


class Kokoro:
    """Kokoro run directly, as sherpa-onnx leaves out every word that isn't on its list: names, "here's", "2027"."""
    def __init__(self, folder, threads):
        import numpy as np, onnxruntime as ort
        from piper_tts.phonemize_espeak import EspeakPhonemizer
        o = ort.SessionOptions(); o.intra_op_num_threads = threads
        self.run = ort.InferenceSession(str(folder / "model.onnx"), o, providers=["CPUExecutionProvider"])
        self.styles = np.fromfile(folder / "voices.bin", "float32").reshape(-1, 510, 1, 256)
        self.ids = {line[0]: int(line[2:]) for line in (folder / "tokens.txt").read_text(encoding="utf-8").split("\n") if len(line) > 2}
        self.book = {w: said.replace(" ", "") for w, _, said in (line.partition(" ") for line in (folder / "lexicon-gb-en.txt").read_text(encoding="utf-8").split("\n")) if said}
        self.espeak = EspeakPhonemizer()

    def guess(self, w):
        said = "".join(c for part in self.espeak.phonemize("en-gb-x-rp", w) for c in part)
        for a, b in SOUNDS: said = said.replace(a, b)
        return said.strip(" .") or " ".join(LETTERS.get(c, "") for c in w.lower())

    def generate(self, text, sid):
        import numpy as np
        ids = [self.ids[c] for c in sounds(text, self.book, self.guess) if c in self.ids][:508]
        if not ids: raise ValueError("Nothing to say.")
        return 24000, self.run.run(["audio"], {"tokens": np.array([[0, *ids, 0]], "int64"), "style": self.styles[sid][len(ids)], "speed": np.array([1.0], "float32")})[0]


class Engines:
    """What really makes the sound. Each voice is loaded once and the last one is kept; Alba always is."""
    def __init__(self, models, threads=3): self.models, self.threads, self.alba, self.one, self.big = Path(models), threads, None, (None, None), {}

    def has(self, kind): return bool(list((self.models / kind).glob("*/tokens.txt" if kind == "kokoro" else "*/vocab.json")))

    def piper(self, path):
        from piper_tts import PiperVoice
        return PiperVoice.load(str(path), str(path) + ".json")

    def sherpa(self, kind):
        if kind not in self.big:
            import sherpa_onnx as so
            self.big.clear()  # they're large, and only one is ever in use
            p = next((self.models / kind).glob("*/")); find = lambda n: str(next(p.glob(n + "*.onnx")))
            if kind == "kokoro": m = {"kokoro": so.OfflineTtsKokoroModelConfig(model=find("model"), voices=f"{p}/voices.bin", tokens=f"{p}/tokens.txt", data_dir=f"{p}/espeak-ng-data", lexicon=f"{p}/lexicon-gb-en.txt")}
            else: m = {"pocket": so.OfflineTtsPocketModelConfig(lm_flow=find("lm_flow"), lm_main=find("lm_main"), encoder=find("encoder"), decoder=find("decoder"), text_conditioner=find("text_conditioner"), vocab_json=f"{p}/vocab.json", token_scores_json=f"{p}/token_scores.json")}
            self.big[kind] = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(num_threads=self.threads, provider="cpu", **m)))
        return self.big[kind]

    def kokoro(self):
        if "direct" not in self.big: self.big.clear(); self.big["direct"] = Kokoro(next((self.models / "kokoro").glob("*/")), self.threads)
        return self.big["direct"]

    def say(self, how, text):
        """One sentence, as (rate, 16-bit mono sound)."""
        import numpy as np
        kind, what = how
        if kind == "piper":
            if str(what).endswith(USUAL.split(":")[1] + ".onnx"): v = self.alba = self.alba or self.piper(what)
            else:
                if self.one[0] != what: self.one = (what, self.piper(what))
                v = self.one[1]
            got = list(v.synthesize(text)); return got[0].sample_rate, b"".join(c.audio_int16_bytes for c in got)
        if kind == "kokoro":
            try: rate, x = self.kokoro().generate(text, what); return rate, (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
            except Exception as e: print("Kokoro, the plain way:", repr(e), file=sys.stderr, flush=True)
            a = self.sherpa(kind).generate(text, sid=what, speed=1.0)
        else:
            import sherpa_onnx as so
            g = so.GenerationConfig(); g.reference_sample_rate, x = sound(Path(what).read_bytes()); g.reference_audio = x; g.num_steps = 5
            a = self.sherpa("pocket").generate(text, g)
        return a.sample_rate, (np.clip(np.array(a.samples, "float32"), -1, 1) * 32767).astype("<i2").tobytes()


class Voices:
    def __init__(self, root, engines, catalogue=None, patience=20):
        self.root, self.engines, self.patience, self.lock = Path(root), engines, patience, threading.RLock()
        for d in ("piper", "own"): (self.root / d).mkdir(parents=True, exist_ok=True)
        self.catalogue = {k: v for k, v in (catalogue or {}).items() if k.startswith("en_") and v["num_speakers"] == 1}
        self.getting, self.trouble, self.hands, self.spare = {}, None, ThreadPoolExecutor(1), ThreadPoolExecutor(1)
        for p in (self.root / "own").glob("*.part"): p.unlink()
        for f in (self.root / "own").glob("*.json"):
            if not f.name.endswith(".onnx.json") and not json.loads(f.read_text()).get("ready"): self.wipe(f.stem)
        try: c = json.loads((self.root / "chosen.json").read_text())
        except (OSError, ValueError): c = {"id": USUAL, "proved": True}
        self.chosen = c["id"] if c.get("proved") else USUAL  # one that stopped the program while loading isn't tried again
        if not c.get("proved"): self.trouble = {"at": time.time(), "why": "The last voice chosen wouldn't load, so Alba is back."}; self.keep(USUAL, True)

    def keep(self, vid, proved):
        t = self.root / "chosen.tmp"; t.write_text(json.dumps({"id": vid, "proved": proved})); os.replace(t, self.root / "chosen.json")

    def own(self, slug):
        if not re.fullmatch(r"[a-z0-9-]{1,50}", slug or ""): raise ValueError("I don't know that voice.")
        try: return json.loads((self.root / "own" / f"{slug}.json").read_text())
        except OSError: raise ValueError("I don't know that voice.")

    def how(self, vid):
        """Where a voice is, for the engines."""
        kind, _, name = str(vid).partition(":")
        if kind == "own": return ("piper", self.root / "own" / f"{name}.onnx") if self.own(name)["kind"] == "piper" else ("pocket", self.root / "own" / f"{name}.wav")
        if kind == "kokoro" and name.isdigit() and int(name) in KOKORO and self.engines.has("kokoro"): return "kokoro", int(name)
        if kind == "piper" and (name in self.catalogue or vid == USUAL):
            if not (self.root / "piper" / f"{name}.onnx").exists(): raise ValueError("Get that voice first.")
            return "piper", self.root / "piper" / f"{name}.onnx"
        raise ValueError("I don't know that voice.")

    def all(self):
        out = []
        for f in sorted((self.root / "own").glob("*.json")):
            if f.name.endswith(".onnx.json"): continue
            o = json.loads(f.read_text())
            if o.get("ready"): out.append({"id": "own:" + f.stem, "name": o["name"], "group": "own", "about": "Copied from a recording" if o["kind"] == "copy" else "Your own Piper voice", "ready": True, "added": o["added"]})
        if self.engines.has("kokoro"): out += [{"id": f"kokoro:{n}", "name": name, "group": "kokoro", "about": "British " + ("woman" if n < 24 else "man"), "ready": True} for n, name in KOKORO.items()]
        best = {}
        for k, v in self.catalogue.items():
            rank = {"high": 0, "medium": 1, "low": 2, "x_low": 3}[v["quality"]]
            key = (v["language"]["code"], v["name"])
            if key not in best or rank < best[key][0] or "piper:" + k == USUAL: best[key] = (-1 if "piper:" + k == USUAL else rank, k)
        for (code, name), (_, k) in sorted(best.items(), key=lambda b: (b[0][0] != "en_GB", b[0][1])):
            v = self.catalogue[k]
            out.append({"id": "piper:" + k, "name": name.replace("_", " ").capitalize(), "group": "piper", "about": v["language"]["country_english"], "ready": (self.root / "piper" / f"{k}.onnx").exists(), "getting": self.getting.get(k), "size": sum(f["size_bytes"] for f in v["files"].values())})
        return {"chosen": self.chosen, "usual": USUAL, "voices": out, "copying": self.engines.has("pocket"), "trouble": self.trouble}

    # ---- speaking
    def one(self, how, text):
        """One sentence from the chosen voice. A failure, a stall or an odd length raises."""
        try: rate, pcm = self.hands.submit(self.engines.say, how, text).result(self.patience)
        except TimeoutError: self.hands.shutdown(wait=False); self.hands = ThreadPoolExecutor(1); raise  # a stuck voice would hold up everything after it
        long = len(pcm) / 2 / rate
        if long < 0.1 or long > 4 + len(text) * 0.25: raise OSError("it came out wrong")
        return rate, pcm

    def speak(self, text, vid=None, strict=False):
        """Yields (rate, sound) a sentence at a time, all at one rate. Alba takes over if the voice lets us down, unless it's only being tried."""
        vid, first, how = vid or self.chosen, None, None
        try: how = self.how(vid)
        except ValueError as e:
            if strict: raise
            self.failed(vid, e)
        for s in sentences(text):
            got = None
            if how:
                try: got = self.one(how, s)
                except Exception as e:
                    if strict: raise ValueError("That voice didn't work: " + (str(e) or "it took too long") + ".")
                    self.failed(vid, e); how = None
            if not got: got = self.spare.submit(self.engines.say, self.how(USUAL), s).result(30)
            first = first or got[0]; yield first, self.at(first, *got)

    def failed(self, vid, e):
        self.trouble = {"at": time.time(), "why": f"{self.name(vid)} didn't work, so Alba answered. ({str(e) or 'It took too long.'})"}; print(self.trouble["why"], file=sys.stderr, flush=True)

    def name(self, vid): return next((v["name"] for v in self.all()["voices"] if v["id"] == vid), "That voice")

    @staticmethod
    def at(want, rate, pcm):
        if rate == want: return pcm
        import numpy as np
        x = np.frombuffer(pcm, "<i2"); n = int(len(x) * want / rate); return np.interp(np.arange(n) * rate / want, np.arange(len(x)), x).astype("<i2").tobytes()

    def wav(self, vid, text):
        got = list(self.speak(text[:300] or TEST, vid, strict=True))
        if not got: raise ValueError("Type something to say.")
        b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(got[0][0]); w.writeframes(louder(b"".join(p for _, p in got))); w.close(); return b.getvalue()

    # ---- choosing and adding
    def use(self, vid):
        with self.lock:
            self.how(vid); self.keep(vid, False)
            try: self.wav(vid, TEST)
            except BaseException: self.keep(self.chosen, True); raise
            self.chosen, self.trouble = vid, None; self.keep(vid, True)

    def get(self, vid):
        k = str(vid).removeprefix("piper:")
        if k not in self.catalogue: raise ValueError("I don't know that voice.")
        with self.lock:
            if self.getting.get(k) == "getting": return
            self.getting[k] = "getting"
        threading.Thread(target=self.fetch, args=(k,), daemon=True).start()

    def fetch(self, k):
        """Kept only if it's exactly what Piper's list says it should be."""
        part = None
        try:
            for path, f in sorted(self.catalogue[k]["files"].items(), key=lambda x: not x[0].endswith(".json")):
                if path.endswith("MODEL_CARD"): continue
                part, sum_ = self.root / "piper" / (Path(path).name + ".part"), md5(usedforsecurity=False)
                with urllib.request.urlopen(FROM + urllib.parse.quote(path), timeout=30) as r, open(part, "wb") as out:
                    while b := r.read(1 << 18): out.write(b); sum_.update(b)
                if sum_.hexdigest() != f["md5_digest"]: raise OSError("it didn't arrive whole")
                os.replace(part, str(part)[:-5])
            self.getting.pop(k, None)
        except Exception as e:
            print("getting", k, e, file=sys.stderr, flush=True); self.getting[k] = "failed"
            if part: Path(part).unlink(missing_ok=True)

    def new(self, name, kind, agreed):
        name = " ".join(str(name or "").split())[:40]
        if not name: raise ValueError("Give the voice a name.")
        if kind not in PARTS: raise ValueError("That isn't a kind of voice I know.")
        if kind == "copy" and not self.engines.has("pocket"): raise ValueError("Copying voices isn't set up.")
        if kind == "copy" and agreed is not True: raise ValueError("Only add someone's voice if they've said it's OK.")
        with self.lock:
            base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "voice"; slug, n = base, 2
            while (self.root / "own" / f"{slug}.json").exists(): slug, n = f"{base}-{n}", n + 1
            (self.root / "own" / f"{slug}.json").write_text(json.dumps({"name": name, "kind": kind, "added": time.time(), "agreed": agreed is True, "ready": False}))
        return slug

    def put(self, slug, part, size, read):
        """One file of a new voice, straight to disk."""
        most = PARTS[self.own(slug)["kind"]].get(part)
        if self.own(slug)["ready"] or not most: raise ValueError("That doesn't belong to this voice.")
        if not 0 < size <= most: raise ValueError("That file's too big.")
        to = self.root / "own" / (slug + {"wav": ".wav", "json": ".onnx.json", "onnx": ".onnx"}[part]); tmp = Path(str(to) + ".part")
        with open(tmp, "wb") as out:
            while size:
                b = read(min(size, 1 << 18))
                if not b: break
                out.write(b); size -= len(b)
        if size: tmp.unlink(); raise ValueError("That didn't arrive whole. Try again.")
        os.replace(tmp, to)

    def finish(self, slug):
        """Tries the new voice before it's offered. One that doesn't work isn't kept."""
        o = self.own(slug)
        try:
            if o["kind"] == "copy": sound((self.root / "own" / f"{slug}.wav").read_bytes())
            self.wav("own:" + slug, TEST)
        except FileNotFoundError: self.wipe(slug); raise ValueError("Part of that voice is missing.")
        except ValueError: self.wipe(slug); raise
        t = self.root / "own" / f"{slug}.tmp"; t.write_text(json.dumps(o | {"ready": True})); os.replace(t, self.root / "own" / f"{slug}.json")

    def wipe(self, slug):
        for end in (".wav", ".onnx", ".onnx.json", ".json"): (self.root / "own" / (slug + end)).unlink(missing_ok=True)

    def remove(self, vid):
        with self.lock:
            if vid == USUAL: raise ValueError("Alba stays, for when another voice doesn't work.")
            if vid == self.chosen: raise ValueError("Choose another voice first.")
            kind, _, name = str(vid).partition(":")
            if kind == "own": self.own(name); self.wipe(name)
            elif kind == "piper" and name in self.catalogue: [(self.root / "piper" / (name + e)).unlink(missing_ok=True) for e in (".onnx", ".onnx.json")]
            else: raise ValueError("That one can't be removed.")


class Wyoming(socketserver.StreamRequestHandler):
    """What a Dot talks to: one line of JSON for each event, then its data and its sound."""
    timeout = 120

    def event(self, kind, data=None, sound=b""):
        d = json.dumps(data).encode() if data else b""; head = {"type": kind, "version": "1.5.0"}
        if d: head["data_length"] = len(d)
        if sound: head["payload_length"] = len(sound)
        self.wfile.write(json.dumps(head).encode() + b"\n" + d + sound)

    def handle(self):
        voices = self.server.voices
        try:
            while line := self.rfile.readline(65536):
                e = json.loads(line); data = dict(e.get("data") or {}); size, extra = int(e.get("data_length") or 0), int(e.get("payload_length") or 0)
                if not (0 <= size <= 200_000 and 0 <= extra <= 200_000): return
                if size: data.update(json.loads(self.rfile.read(size)))
                if extra: self.rfile.read(extra)
                if e.get("type") == "describe":
                    by = {"name": "GrevMind", "url": ""}
                    self.event("info", {"tts": [{"name": "piper", "attribution": by, "installed": True, "description": "The voice chosen in GrevMind", "version": "1", "voices": [{"name": "grevmind", "attribution": by, "installed": True, "description": "The chosen voice", "version": "1", "languages": ["en_GB"]}]}]})
                elif e.get("type") == "synthesize":
                    f = None
                    try:
                        for rate, pcm in voices.speak(str(data.get("text") or "")[:5000]):
                            if not f: f = {"rate": rate, "width": 2, "channels": 1}; self.event("audio-start", f)
                            for i in range(0, len(pcm), 8192): self.event("audio-chunk", f, pcm[i:i + 8192])
                    except OSError: raise
                    except Exception as x: print("speaking:", repr(x), file=sys.stderr, flush=True); self.event("error", {"text": "I couldn't say that."}); continue
                    if not f: self.event("audio-start", {"rate": 22050, "width": 2, "channels": 1})
                    self.event("audio-stop")
        except (OSError, ValueError): pass  # it hung up, or isn't a Dot


class Door(BaseHTTPRequestHandler):
    """For the Control Centre only: this port isn't published."""
    def log_message(self, *a): pass

    def out(self, status, data, kind="application/json"):
        b = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self): self.out(200, self.server.voices.all()) if self.path == "/voices" else self.out(200, {"status": "ok"}) if self.path == "/health" else self.out(404, {"error": "Not found"})

    def do_POST(self):
        v, url, size = self.server.voices, urllib.parse.urlsplit(self.path), int(self.headers.get("Content-Length") or 0)
        try:
            if url.path == "/file":
                q = dict(urllib.parse.parse_qsl(url.query)); self.close_connection = True; v.put(q.get("id"), q.get("part"), size, self.rfile.read); return self.out(200, {"ok": True})
            if not 0 <= size <= 100_000: raise ValueError("That's too long.")
            b = json.loads(self.rfile.read(size) or b"{}"); vid = b.get("id")
            if url.path == "/try": return self.out(200, v.wav(vid, str(b.get("text") or "")), "audio/wav")
            if url.path == "/new": return self.out(200, {"id": v.new(b.get("name"), b.get("kind"), b.get("agreed"))})
            do = {"/use": v.use, "/get": v.get, "/finish": v.finish, "/remove": v.remove}.get(url.path)
            if not do: return self.out(404, {"error": "Not found"})
            do(vid); self.out(200, {"ok": True})
        except ValueError as e: self.out(400, {"error": str(e)})
        except OSError as e: print(url.path, repr(e), file=sys.stderr, flush=True); self.out(500, {"error": "That didn't work."})


class Speaker(socketserver.ThreadingTCPServer): allow_reuse_address = daemon_threads = True


def start(voices, host="0.0.0.0", ports=(10200, 8010)):
    made = Speaker((host, ports[0]), Wyoming), ThreadingHTTPServer((host, ports[1]), Door)
    for s in made: s.voices = voices; threading.Thread(target=s.serve_forever, daemon=True).start()
    return made


def main():
    import wyoming_piper
    names = json.loads((Path(wyoming_piper.__file__).parent / "voices.json").read_text(encoding="utf-8"))
    v = Voices(os.environ.get("VOICES", "/voices"), Engines(os.environ.get("VOICE_MODELS", "/models")), names)
    v.engines.say(v.how(USUAL), TEST); start(v); print("speaking as", v.chosen, flush=True)
    if v.chosen != USUAL: v.keep(v.chosen, False); list(v.speak(TEST)); v.keep(v.chosen, True)
    threading.Event().wait()


if __name__ == "__main__": main()
