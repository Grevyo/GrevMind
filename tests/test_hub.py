import json, os, tempfile, threading, time, unittest
from pathlib import Path
from hub.memory import Memory
from hub.pipeline import Pipeline
from hub.store import FAMILY, Store, redact


class HubCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.path = str(Path(self.dir.name, "hub.sqlite"))
        self.store = Store(self.path); self.pipe = Pipeline(self.store); self.jobs = []
        self.key = self.store.add_device("stackchan", "StackChan", "stackchan", ["read", "write", "research", "memory"])
        self.device = self.store.device(self.key)

    def tearDown(self): self.store.db.close(); self.dir.cleanup()

    def tablet(self, reply, delay=0):
        """A pretend tablet that answers every job the same way."""
        self.pipe.tablet.seen = time.time()
        def run():
            while job := self.pipe.tablet.next(2):
                self.jobs.append(job); time.sleep(delay); self.pipe.tablet.done(job["id"], reply)
        threading.Thread(target=run, daemon=True).start()

    def test_a_household_request_is_done_by_the_tablet_and_recorded(self):
        self.tablet({"reply": "Milk: 2 in the fridge.", "source": "grevos", "changes": [], "actions": [{"tool": "check_stock", "ok": True}]})
        r = self.pipe.handle(self.device, "Have we got any milk?", "GH-1")
        self.assertEqual(("done", "no model", "Milk: 2 in the fridge."), (r["status"], r["route"], r["summary"]))
        kinds = [e["kind"] for e in self.store.events_after(0)]
        self.assertEqual(["received", "authorised", "sent", "tool", "finished"], kinds)

    def test_the_same_request_sent_twice_is_done_once(self):
        self.tablet({"reply": "Added.", "source": "grevos", "changes": ["x"]}, delay=0.3)
        out = []
        both = [threading.Thread(target=lambda: out.append(self.pipe.handle(self.device, "add milk", idem="abc"))) for _ in range(2)]
        for t in both: t.start()
        for t in both: t.join()
        self.assertEqual(1, len(self.jobs)); self.assertEqual(out[0], out[1])
        self.pipe.handle(self.device, "add milk", idem="abd"); self.assertEqual(2, len(self.jobs))

    def test_with_the_tablet_off_it_says_so_and_claims_nothing(self):
        r = self.pipe.handle(self.device, "add milk to the list")
        self.assertEqual("unavailable", r["status"]); self.assertEqual([], r["changes"]); self.assertIn("isn't connected", r["summary"])

    def test_a_job_given_up_on_is_never_done_later(self):
        self.store.set("tablet_timeout", 0.2); self.pipe.tablet.seen = time.time()
        self.assertEqual("unavailable", self.pipe.handle(self.device, "add milk")["status"])
        self.assertIsNone(self.pipe.tablet.next(0.2))

    def test_a_device_without_write_is_read_only_and_a_dry_run_is_too(self):
        self.tablet({"reply": "ok", "source": "grevos"})
        looker = self.store.device(self.store.add_device("viewer", "Viewer", "other", ["read"]))
        self.pipe.handle(looker, "add milk"); self.pipe.handle(self.device, "add milk", dry=True); self.pipe.handle(self.device, "add milk")
        self.assertEqual([True, True, False], [j["readOnly"] for j in self.jobs])
        self.assertEqual("refused", self.pipe.handle(looker, "remember that I like tea")["status"])

    def test_keys_are_checked_and_a_switched_off_device_is_refused(self):
        self.assertIsNone(self.store.device("wrong")); self.assertIsNone(self.store.device(""))
        self.store.run("UPDATE devices SET enabled=0 WHERE id='stackchan'"); self.assertIsNone(self.store.device(self.key))
        self.assertNotIn(self.key, json.dumps(self.store.rows("SELECT * FROM devices")))

    def test_too_many_requests_are_refused(self):
        self.store.set("rate_per_minute", 2)
        self.assertEqual(["unavailable", "unavailable", "refused"], [self.pipe.handle(self.device, "hi")["status"] for _ in range(3)])

    def test_a_restart_keeps_history_and_marks_what_was_cut_off(self):
        self.store.begin("stackchan", "half done"); self.store.db.close(); self.store = Store(self.path)
        self.assertEqual("interrupted", self.store.row("SELECT status FROM requests")["status"])
        self.assertIsNotNone(self.store.device(self.key))

    def test_secrets_are_hidden_before_they_are_written(self):
        self.assertEqual({"adminPin": "[hidden]", "a": [{"token": "[hidden]"}], "text": "the password is [hidden]"},
                         redact({"adminPin": "1234", "a": [{"token": "x"}], "text": "the password is hunter2"}))
        self.store.begin("d", "the wifi password is hunter2"); self.assertNotIn("hunter2", json.dumps(self.store.rows("SELECT * FROM requests")))

    def test_token_counts_are_not_secrets(self):
        self.assertEqual({"prompt_tokens": 9, "tokens_per_second": 2, "token": "[hidden]"}, redact({"prompt_tokens": 9, "tokens_per_second": 2, "token": "abc"}))

    def test_backups_are_whole_and_only_the_newest_kept(self):
        self.store.set("x", 1); folder = str(Path(self.dir.name, "b")); name = self.store.backup(folder)
        copy = Store(str(Path(folder, name))); self.assertEqual(1, copy.setting("x")); copy.db.close()
        for i in range(3): Path(folder, f"grevmind-2020010{i + 1}-000000.sqlite").write_bytes(b"")
        self.store.backup(folder, keep=2); self.assertEqual(2, len(Store.backups(folder)))

    def test_backups_from_before_an_update_go_after_a_week_and_nothing_else_does(self):
        folder = Path(self.dir.name, "b"); folder.mkdir(); old = time.time() - 8 * 86400
        for name, at in ("before-change-20260101T000000.sqlite", old), ("before-change-20260108T000000.sqlite", time.time()), ("mine.sqlite", old): (folder / name).write_text("x"); os.utime(folder / name, (at, at))
        self.store.backup(str(folder)); left = {f.name for f in folder.iterdir()}
        self.assertNotIn("before-change-20260101T000000.sqlite", left); self.assertLessEqual({"before-change-20260108T000000.sqlite", "mine.sqlite"}, left)

    def test_old_history_goes_when_it_should(self):
        rid, _ = self.store.begin("d", "old"); self.store.run("UPDATE requests SET at=?", time.time() - 91 * 86400)
        self.assertEqual(1, self.store.tidy())


class MemoryCase(HubCase):
    def setUp(self): super().setUp(); self.memory = Memory(self.store)

    def test_people_only_get_their_own_and_the_households(self):
        self.memory.add("GH-1", "I hate mushrooms", "preference"); self.memory.add("GH-2", "I love mushrooms", "preference"); self.memory.add(FAMILY, "Mushrooms go on pizza night")
        self.assertEqual({"I hate mushrooms", "Mushrooms go on pizza night"}, {m["text"] for m in self.memory.relevant("GH-1", "mushrooms?")})
        self.assertEqual({"Mushrooms go on pizza night"}, {m["text"] for m in self.memory.relevant(None, "mushrooms?")})

    def test_allergies_come_with_any_food_question(self):
        self.memory.add(FAMILY, "Ava is allergic to peanuts", "dietary")
        self.assertEqual(1, len(self.memory.relevant(None, "what's for dinner tonight"))); self.assertEqual([], self.memory.relevant(None, "play some music"))

    def test_the_same_thing_is_kept_once_and_a_correction_replaces_it(self):
        a, first = self.memory.add("GH-1", "I take two sugars", "preference", "sugar"); b, again = self.memory.add("GH-1", "I take two sugars.", "preference", "sugar")
        self.assertEqual((a, "added", "kept"), (b, first, again))
        self.assertEqual("replaced", self.memory.add("GH-1", "I take no sugar", "preference", "sugar")[1])
        self.assertEqual("kept", self.memory.add("GH-1", "I take three sugars", "preference", "sugar", inferred=True)[1])
        self.assertEqual(["I take no sugar"], [m["text"] for m in self.memory.visible("GH-1")])

    def test_live_records_and_secrets_are_not_remembered(self):
        for text in ("there's milk in the fridge", "my pin is 1234", "card number 4111 1111 1111 1111"):
            with self.assertRaises(ValueError): self.memory.add("GH-1", text)

    def test_forgetting_leaves_no_trace_of_older_versions(self):
        self.memory.add("GH-1", "I take two sugars", "preference", "sugar"); new, _ = self.memory.add("GH-1", "I take no sugar", "preference", "sugar")
        self.assertTrue(self.memory.forget(new)); self.assertEqual([], self.store.rows("SELECT * FROM memories"))

    def test_a_yes_does_that_one_thing_once_and_only_for_who_asked(self):
        s, p = self.store, Pipeline(self.store); p.tablet.seen = time.time(); jobs = []
        def ask(body, timeout):
            jobs.append(body)
            return {"reply": "Removed 'Dentist'.", "source": "grevos", "changes": ["gone"]} if body["kind"] == "do" else {"reply": "Shall I?", "source": "agent", "confirm": {"tool": "remove_calendar_event", "arguments": {"title": "Dentist"}}}
        p.tablet.ask = ask; me, other = ({"id": n, "name": n, "permissions": ["read", "write"]} for n in ("a", "b"))
        r = p.handle(me, "delete the dentist"); self.assertEqual(("needs_confirmation", []), (r["status"], r["changes"]))
        self.assertEqual("refused", p.confirm(other, r["request_id"])["status"])
        self.assertEqual("done", p.confirm(me, r["request_id"])["status"]); self.assertEqual("refused", p.confirm(me, r["request_id"])["status"])
        self.assertEqual({"title": "Dentist"}, jobs[-1]["arguments"]); self.assertEqual(2, len(jobs))

    def test_remember_to_is_a_reminder_and_forgetting_asks_which(self):
        p, me = Pipeline(self.store), {"id": "a", "name": "a", "permissions": ["read", "write", "memory"]}
        self.assertEqual("unavailable", p.handle(me, "remember to put the bins out")["status"])  # a job for the tablet, not a memory
        for t in ("remember that Sam likes jazz", "remember Sam likes trains"): self.assertEqual("done", p.handle(me, t)["status"])
        self.assertIn("jazz", p.handle(me, "what do you remember about us?")["summary"])
        self.assertEqual("needs_answer", p.handle(me, "forget that Sam likes")["status"]); self.assertEqual("done", p.handle(me, "forget that Sam likes jazz")["status"])
        self.assertEqual(["Sam likes trains"], [m["text"] for m in p.memory.visible(None)])

    def test_told_through_a_request(self):
        r = self.pipe.handle(self.device, "Remember that Ava is allergic to nuts")
        self.assertEqual(("done", "memory"), (r["status"], r["route"])); self.assertEqual("dietary", self.memory.visible(None)[0]["kind"])

    def test_a_new_answer_takes_the_old_ones_place_and_the_old_one_is_kept_as_history(self):
        self.memory.add("GH-1", "my favourite colour is blue", "preference"); new, how = self.memory.add("GH-1", "my favourite colour is green", "preference")
        self.assertEqual("replaced", how); self.assertEqual(["my favourite colour is green"], [m["text"] for m in self.memory.visible("GH-1")])
        self.memory.correct(new, "my favourite colour is red")
        self.assertEqual({"my favourite colour is green", "my favourite colour is blue"}, {m["text"] for m in self.memory.history(new)})
        blue = next(m for m in self.memory.history(new) if "blue" in m["text"]); self.memory.restore(new, blue["id"])
        self.assertEqual(["my favourite colour is blue"], [m["text"] for m in self.memory.visible("GH-1")])
        self.assertTrue(self.memory.forget(new)); self.assertEqual([], self.store.rows("SELECT * FROM memories"))

    def test_different_facts_about_one_person_are_both_kept(self):
        self.memory.add("GH-1", "my sister is a nurse"); self.memory.add("GH-1", "my sister is allergic to nuts", "dietary"); self.memory.add(FAMILY, "Ava's favourite colour is pink", "preference"); self.memory.add(FAMILY, "Sam's favourite colour is blue", "preference")
        self.assertEqual(4, len(self.memory.visible("GH-1")))

    def test_whats_said_in_passing_waits_for_a_yes(self):
        put = lambda text, who="GH-1": self.memory.notice(who, text, "said at home")
        self.assertTrue(put("Hey GrevMind, I really like jazz")); self.assertIsNone(put("I really like jazz")); self.assertEqual([], self.memory.visible("GH-1")); self.assertEqual([], self.memory.relevant("GH-1", "play some jazz"))
        for text in ("do I like jazz?", "I like the look of my password 1234", "my favourite tablets are the blue ones", "add milk to the shopping list", "I never want to see my therapist"): self.assertIsNone(put(text), text)
        self.assertIsNone(put("my favourite colour is blue", None)); self.assertTrue(put("Ava is allergic to nuts", None))
        jazz = next(s for s in self.memory.waiting() if "jazz" in s["text"]); self.assertEqual("added", self.memory.decide(jazz["id"], True)); self.assertEqual(1, len(self.memory.relevant("GH-1", "play some jazz")))
        nuts = self.memory.waiting()[0]; self.assertEqual("no", self.memory.decide(nuts["id"], False)); self.assertIsNone(put("Ava is allergic to nuts", None)); self.assertEqual([], self.memory.waiting())
        self.store.set("memory_learn", False); self.assertIsNone(put("I love curry"))

    def test_a_suggestion_says_what_it_would_replace(self):
        self.memory.add("GH-1", "my favourite colour is blue", "preference"); self.memory.notice("GH-1", "my favourite colour is green", "said at home")
        self.assertEqual("my favourite colour is blue", self.memory.waiting()[0]["replaces"]); self.assertEqual("my favourite colour is blue", self.memory.visible("GH-1")[0]["text"])

    def test_the_whole_favourite_colour_conversation(self):
        p, me = Pipeline(self.store), {"id": "dot", "name": "Dot", "permissions": ["read", "write", "memory"]}; say = lambda text, *before: p.handle(me, text, "GH-1", history=[{"role": "user", "content": b} for b in before])
        known = lambda: [m["text"] for m in p.memory.relevant("GH-1", "What's my favourite colour?")]
        self.assertEqual("done", say("Remember that my favourite colour is blue.")["status"]); self.assertEqual(["my favourite colour is blue"], known())
        self.assertEqual("Got it: my favourite colour is green.", say("Actually, it's green now.", "What's my favourite colour?")["summary"]); self.assertEqual(["my favourite colour is green"], known())
        self.assertEqual("I've forgotten about your favourite colour.", say("Forget my favourite colour.")["summary"]); self.assertEqual([], known())
        kept = json.dumps(self.store.rows("SELECT * FROM memories") + self.store.rows("SELECT * FROM requests") + self.store.rows("SELECT * FROM events")); self.assertNotIn("blue", kept); self.assertNotIn("green", kept)
        self.assertEqual("unavailable", say("forget my dentist appointment")["status"])  # the calendar's, not a memory

    def test_it_can_be_told_not_to_use_them(self):
        self.memory.add("GH-1", "I hate mushrooms", "preference"); self.store.set("memory_use", False); self.assertEqual([], self.memory.relevant("GH-1", "mushrooms?"))


if __name__ == "__main__": unittest.main()
