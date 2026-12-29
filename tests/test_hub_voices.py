import base64, io, json, socket, tempfile, threading, time, unittest, urllib.error, urllib.request, wave
from hashlib import md5
from pathlib import Path
import hub.voices as hv
from hub.server import start
from hub.voices import USUAL, Voices, louder, sentences, sounds


def tone(seconds=8, rate=24000, loud=8000):
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes(b"".join((loud if i // 60 % 2 else -loud).to_bytes(2, "little", signed=True) for i in range(int(seconds * rate)))); w.close(); return b.getvalue()


class SoundsTests(unittest.TestCase):
    def test_no_word_is_left_out(self):
        book = {"the": "ðə", "master": "mˈɑːstə", "here": "hˈɪə", "box": "bˈɒks", "out": "ˈWt", "today": "tədˈA"}; asked = []
        def guess(w): asked.append(w); return "?"
        self.assertEqual("hˈɪəz ðə mˈɑːstəz, ˈWt.", sounds("Here\u2019s the Masters, out.", book, guess)); self.assertEqual([], asked)
        self.assertEqual("bˈɒksɪz", sounds("boxs", book, guess)); self.assertEqual("jˈuː kˈA", sounds("UK", book, guess))
        self.assertEqual("sˈiː ˈɛs ?", sounds("CS2", book, guess)); self.assertEqual("? ? ?", sounds("ZywOo 2027 £749", book, guess)); self.assertEqual(["2", "ZywOo", "2027", "£749"], asked)
        self.assertEqual("ˈWt, ðə", sounds("out \u2014 the", book, guess)); self.assertEqual("ˈWt tədˈA!", sounds("(out-today!)", book, guess)); self.assertEqual("", sounds("... \u2014", book, guess))

    def test_a_quiet_voice_is_brought_up_and_never_past_full(self):
        import numpy as np
        quiet = (np.sin(np.arange(24000) / 20) * 0.1 * 32767).astype("<i2"); quiet[500] = 30000
        got = np.frombuffer(louder(quiet.tobytes()), "<i2") / 32768
        self.assertGreater(float(np.sqrt((got ** 2).mean())), 0.18); self.assertLess(float(np.abs(got).max()), 0.99)
        loud = (np.sin(np.arange(24000) / 20) * 0.5 * 32767).astype("<i2").tobytes(); self.assertEqual(loud, louder(loud)); self.assertEqual(b"", louder(b""))


class Pretend:
    """Stands in for the real voices: Alba at 22050, the rest at 24000, a second of sound a sentence."""
    def __init__(self): self.said, self.bad, self.slow, self.kinds = [], set(), set(), {"kokoro", "pocket"}
    def has(self, kind): return kind in self.kinds
    def say(self, how, text):
        who = how[1] if isinstance(how[1], int) else Path(how[1]).stem; self.said.append((who, text))
        if who in self.slow: time.sleep(1)
        if who in self.bad: raise RuntimeError("broken")
        rate = 22050 if "alba" in str(who) else 24000; return rate, b"\1\0" * rate


ENTRY = lambda k, code="en_GB", n=1: {"key": k, "name": k.split("-")[1], "quality": k.split("-")[2], "num_speakers": n, "language": {"code": code, "country_english": "Great Britain"},
                                     "files": {f"en/{k}.onnx": {"size_bytes": 4, "md5_digest": md5(b"onnx").hexdigest()}, f"en/{k}.onnx.json": {"size_bytes": 2, "md5_digest": md5(b"{}").hexdigest()}}}
LIST = {k: ENTRY(k) for k in ("en_GB-alba-medium", "en_GB-alan-medium", "en_GB-alan-low")} | {"en_GB-vctk-medium": ENTRY("en_GB-vctk-medium", n=109), "de_DE-x-low": ENTRY("de_DE-x-low", "de_DE")}


class VoiceCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.root = Path(self.dir.name); (self.root / "piper").mkdir(); (self.root / "piper/en_GB-alba-medium.onnx").write_text("x")
        self.eng = Pretend(); self.v = self.again(); self.servers = []

    def tearDown(self):
        for s in self.servers: s.shutdown(); s.server_close()
        self.dir.cleanup()

    def again(self): return Voices(self.root, self.eng, LIST, patience=0.4)
    def who(self): return [w for w, _ in self.eng.said]

    def test_text_is_said_a_sentence_at_a_time(self):
        self.assertEqual(["It's 10.30.", "Mr. Bean is on at 8!", "OK?"], sentences("It's 10.30.  Mr. Bean is on at 8! OK? ..."))
        long = sentences("word, " * 100); self.assertTrue(len(long) > 2 and all(len(s) <= 220 for s in long))

    def test_the_chosen_voice_is_used_and_remembered(self):
        self.v.use("kokoro:26"); self.eng.said.clear(); list(self.v.speak("Hello there.")); self.assertEqual([26], self.who())
        self.assertEqual("kokoro:26", self.again().chosen)

    def test_alba_finishes_it_when_a_voice_breaks_at_one_steady_rate(self):
        self.v.use("kokoro:26"); out = self.v.speak("One is fine. Two breaks. Three carries on."); first = next(out); self.eng.bad.add(26); rest = list(out)
        self.assertEqual(24000, first[0]); self.assertEqual({24000}, {r for r, _ in rest}); self.assertEqual([48000, 48000], [len(p) for _, p in rest])
        self.assertEqual(["en_GB-alba-medium"] * 2, self.who()[-2:]); self.assertIn("George didn't work", self.v.all()["trouble"]["why"])

    def test_a_stuck_voice_doesnt_leave_the_dot_silent_or_hold_up_the_next(self):
        self.v.use("kokoro:26"); self.eng.slow.add(26); began = time.time(); self.assertEqual(2, len(list(self.v.speak("One. Two.")))); self.assertLess(time.time() - began, 0.9)
        self.eng.slow.clear(); self.eng.said.clear(); list(self.v.speak("Better.")); self.assertEqual([26], self.who())

    def test_a_voice_that_doesnt_work_isnt_chosen(self):
        self.eng.bad.add(21); self.assertRaises(ValueError, self.v.use, "kokoro:21"); self.assertEqual(USUAL, self.v.chosen); self.assertEqual(USUAL, self.again().chosen)

    def test_one_that_stopped_the_program_while_loading_isnt_tried_again(self):
        self.v.keep("kokoro:26", False); v = self.again(); self.assertEqual(USUAL, v.chosen); self.assertIn("Alba is back", v.trouble["why"])

    def test_the_list_has_one_of_each_and_no_other_languages(self):
        got = {v["id"]: v for v in self.v.all()["voices"] if v["group"] == "piper"}
        self.assertEqual({USUAL, "piper:en_GB-alan-medium"}, set(got)); self.assertTrue(got[USUAL]["ready"]); self.assertFalse(got["piper:en_GB-alan-medium"]["ready"])

    def test_a_download_is_kept_only_if_its_whole(self):
        real, sent = urllib.request.urlopen, {"onnx": b"onnx"}
        hv.urllib.request.urlopen = lambda url, timeout: io.BytesIO(b"{}" if url.endswith(".json") else sent["onnx"])
        try:
            sent["onnx"] = b"onn"; self.v.fetch("en_GB-alan-medium"); self.assertEqual("failed", self.v.getting["en_GB-alan-medium"]); self.assertFalse((self.root / "piper/en_GB-alan-medium.onnx").exists())
            sent["onnx"] = b"onnx"; self.v.fetch("en_GB-alan-medium"); self.assertTrue(self.v.how("piper:en_GB-alan-medium")); self.assertFalse(list((self.root / "piper").glob("*.part")))
        finally: hv.urllib.request.urlopen = real

    def copy(self, name="Sam", data=None):
        data = data or tone(); slug = self.v.new(name, "copy", True); self.v.put(slug, "wav", len(data), io.BytesIO(data).read); self.v.finish(slug); return "own:" + slug

    def test_a_copied_voice_needs_a_yes_and_a_good_recording(self):
        self.assertRaisesRegex(ValueError, "said it's OK", self.v.new, "Sam", "copy", False)
        for bad, why in ((tone(2), "too short"), (tone(8, loud=0), "can't hear"), (b"not sound", "can't read|isn't in a form")): self.assertRaisesRegex(ValueError, why, self.copy, "Sam", bad)
        self.assertFalse(list((self.root / "own").iterdir()))
        vid = self.copy(); self.v.use(vid); self.eng.said.clear(); list(self.v.speak("Hi.")); self.assertEqual(["sam"], self.who())
        self.assertRaisesRegex(ValueError, "another voice first", self.v.remove, vid); self.v.use(USUAL); self.v.remove(vid); self.assertFalse(list((self.root / "own").iterdir()))

    def test_names_never_reach_outside_the_folder(self):
        vid = self.copy("../../etc/passwd"); self.assertEqual("own:etc-passwd", vid); self.assertEqual("own:etc-passwd-2", self.copy("../../etc/passwd"))
        for bad in ("own:../chosen", "piper:../../x", "kokoro:99", "", None): self.assertRaises(ValueError, self.v.how, bad)

    def test_half_added_voices_are_cleared_when_it_starts(self):
        self.v.new("Half", "piper", False); self.again(); self.assertFalse(list((self.root / "own").iterdir()))

    def doors(self):
        self.servers += hv.start(self.v, "127.0.0.1", (0, 0)); return [s.server_address[1] for s in self.servers]

    def test_a_dot_hears_the_chosen_voice(self):
        port = self.doors()[0]; self.v.use("kokoro:26"); s = socket.create_connection(("127.0.0.1", port), 5); f = s.makefile("rwb"); d = json.dumps({"text": "One. Two.", "voice": {"name": "en_GB-alba-medium"}}).encode()
        f.write(json.dumps({"type": "synthesize", "data_length": len(d)}).encode() + b"\n" + d); f.flush(); kinds, size = [], 0
        while not kinds or kinds[-1] != "audio-stop":
            e = json.loads(f.readline()); x = json.loads(f.read(e.get("data_length", 0)) or b"{}"); size += len(f.read(e.get("payload_length", 0))); kinds.append(e["type"])
            if e["type"] == "audio-chunk": self.assertEqual({"rate": 24000, "width": 2, "channels": 1}, x)
        self.assertEqual("audio-start", kinds[0]); self.assertEqual(96000, size)
        f.write(b'{"type":"describe"}\n'); f.flush(); self.assertEqual("info", json.loads(f.readline())["type"]); f.close(); s.close()

    def test_the_control_centre_passes_it_all_on_when_signed_in(self):
        port = self.doors()[1]; hub, two = start({"database": str(self.root / "h.sqlite"), "grevhome_key": "t" * 20, "admin_key": "a" * 20, "models": {}, "voices": f"http://127.0.0.1:{port}"}, host="127.0.0.1", ports=(0, 0)); self.servers += two; at = two[1].server_address[1]; jar = {}
        def call(path, body=None, raw=None):
            r = urllib.request.Request(f"http://127.0.0.1:{at}/api/{path}", raw if raw is not None else None if body is None else json.dumps(body).encode(), {"X-GrevMind": "1"} | jar)
            try: x = urllib.request.urlopen(r, timeout=10)
            except urllib.error.HTTPError as e: x = e
            with x: return x.status, x.read(), x.headers
        try:
            self.assertEqual(401, call("voices")[0]); self.assertEqual(401, call("voices/file?id=x&part=wav", raw=b"x" * 10)[0])
            jar["Cookie"] = call("login", {"key": "a" * 20})[2]["Set-Cookie"].split(";")[0]
            slug = json.loads(call("voices/new", {"name": "Sam", "kind": "copy", "agreed": True})[1])["id"]
            self.assertEqual(200, call(f"voices/file?id={slug}&part=wav", raw=tone())[0]); self.assertEqual(200, call("voices/finish", {"id": slug})[0])
            code, sound, head = call("voices/try", {"id": "own:" + slug, "text": "Hi."}); self.assertEqual((200, "audio/wav", b"RIFF"), (code, head["Content-Type"], sound[:4]))
            self.assertEqual(200, call("voices/use", {"id": "own:" + slug})[0]); self.assertEqual("own:sam", json.loads(call("voices")[1])["chosen"])
            self.assertEqual(400, call("voices/use", {"id": "own:nobody"})[0])
            def tablet(what, body=None, key="t" * 20):
                r = urllib.request.Request(f"http://127.0.0.1:{two[0].server_address[1]}/grevmind/v1/{what}", json.dumps(body or {}).encode(), {"Authorization": "Bearer " + key})
                try:
                    with urllib.request.urlopen(r, timeout=10) as x: return json.loads(x.read())
                except urllib.error.HTTPError as e:
                    with e: return e.code
            self.assertEqual("own:sam", tablet("voices")["chosen"]); self.assertTrue(base64.b64decode(tablet("voices/try", {"id": "kokoro:26", "text": "Hi."})["wav"]).startswith(b"RIFF"))
            self.assertEqual({"ok": True}, tablet("voices/use", {"id": "kokoro:26"})); self.assertEqual("kokoro:26", self.v.chosen)
            self.assertIn("don't know", tablet("voices/use", {"id": "own:nobody"})["error"]); self.assertEqual("Not found", tablet("voices/remove", {"id": "own:sam"})["error"]); self.assertTrue(self.v.own("sam"))
            robot = hub.store.add_device("robot", "Robot", "stackchan", ["read", "write"]); self.assertEqual(403, tablet("voices", key=robot)); self.assertEqual(401, tablet("voices", key="wrong"))
        finally: hub.store.db.close()


if __name__ == "__main__": unittest.main()
