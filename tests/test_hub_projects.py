"""Projects: files that can be undone, notes that link up, what the model is given to read, and whose card it is meanwhile."""
import io, json, tempfile, time, unittest, zipfile
from pathlib import Path
from hub.projects import Projects, ROOM, tidy_path
from hub.store import Store
from tests.test_hub_models import Swapping


class Keeping(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.store = Store(str(Path(self.dir.name, "h.sqlite"))); self.p = Projects(self.store); self.id = self.p.save(None, "Shed", "A shed planner", "Keep it simple")

    def tearDown(self): self.store.db.close(); self.dir.cleanup()

    def test_a_file_goes_back_a_step_at_a_time(self):
        for text in ("one", "two", "three"): self.p.write(self.id, "a.py", text)
        self.p.undo(self.id, "a.py"); self.assertEqual("two", self.p.file(self.id, "a.py")["text"])
        self.p.undo(self.id, "a.py", self.p.file(self.id, "a.py")["earlier"][-1]["seq"]); self.assertEqual([], self.p.open(self.id)["files"])  # before it was there
        self.p.undo(self.id, "a.py"); self.assertEqual("two", self.p.file(self.id, "a.py")["text"])

    def test_only_sensible_names_and_text(self):
        self.assertEqual("src/a.py", tidy_path("\\src//a.py"))
        for bad in ("../x", "a/../b", "", "a\nb", "a:b", "x" * 201):
            with self.assertRaises(ValueError, msg=bad): self.p.write(self.id, bad, "x")
        for text in ("a\x00b", "x" * 400_001):
            with self.assertRaises(ValueError): self.p.write(self.id, "a", text)

    def test_the_notes_know_what_links_where(self):
        self.p.write(self.id, "notes/roof.md", "# Roof\nFelt, see [[walls]] and [[doors]]"); self.p.write(self.id, "notes/walls.md", "# Walls\nTimber")
        self.assertEqual([{"page": "roof", "what": "links to [[doors]], which isn't there"}, {"page": "roof", "what": "isn't linked from any other page"}], self.p.check(self.id))
        self.assertIn("- [[walls]] Walls: Timber", self.p.index(self.id))
        names = zipfile.ZipFile(io.BytesIO(self.p.zip(self.id))).namelist(); self.assertEqual({"notes/roof.md", "notes/walls.md", "notes/index.md"}, set(names))

    def test_the_model_is_told_what_it_can_and_cant_see(self):
        self.p.write(self.id, "small.py", "print('hello')"); self.p.write(self.id, "big.py", "".join(f"def step_{i}(): return {i}\n" for i in range(3000)) + "def paint_roof(): return 'red'\n"); self.p.write(self.id, "other.py", "secret_thing = 1"); self.p.write(self.id, "notes/roof.md", "# Roof\nPaint it red")
        messages, given = self.p.ask(self.id, "c-aaaaaa", "change paint_roof to green", ["small.py", "big.py"])
        self.assertEqual({"read": ["notes/roof.md", "small.py"], "part": ["big.py"], "left": []}, given); said = messages[0]["content"]
        self.assertIn("paint_roof", said); self.assertIn("other.py", said); self.assertNotIn("secret_thing", said); self.assertIn("don't give a whole new version", said)
        self.assertLess(sum(len(m["content"]) for m in messages), ROOM + 2500)

    def test_a_long_chat_and_many_files_still_fit(self):
        for i in range(30): self.p.said(self.id, "c-aaaaaa", "user" if i % 2 == 0 else "assistant", "word " * 150)
        for i in range(12): self.p.write(self.id, f"f{i}.py", f"x{i} = 1\n" * 900)
        messages, given = self.p.ask(self.id, "c-aaaaaa", "explain", [f"f{i}.py" for i in range(12)]); self.assertLess(sum(len(m["content"]) for m in messages), ROOM + 2500); self.assertEqual(12, len(given["read"] + given["part"] + given["left"])); self.assertEqual("user", messages[1]["role"])

    def test_removing_a_project_leaves_nothing(self):
        self.p.write(self.id, "a.py", "one"); self.p.write(self.id, "a.py", "two"); self.p.said(self.id, "c-aaaaaa", "user", "hi"); self.p.remove(self.id)
        for t in ("projects", "project_files", "project_history", "project_talk"): self.assertEqual([], self.store.rows(f"SELECT * FROM {t}"))


class Working(Swapping):
    """While a project has the card, the house is answered by the backup, and gets its own model back afterwards."""
    def setUp(self): super().setUp(); self.id = self.call(1, "/api/projects/save", {"name": "Shed", "model": "coder"})[1]["id"]
    def arrive(self): self.card.loaded, self.card.coming = self.card.coming, None; self.look()

    def test_the_project_has_the_card_and_the_backup_has_the_house(self):
        self.assertEqual(200, self.call(1, "/api/projects/start", {"project": self.id})[0]); self.assertEqual(["coder"], self.card.asked)
        began = time.time(); self.assertEqual("From the backup.", self.says()); self.assertLess(time.time() - began, 3); self.arrive()
        code, text = self.call(1, "/api/projects/ask", {"project": self.id, "chat": "c-aaaaaa", "text": "hello", "files": []}, raw=True); self.assertEqual(200, code); self.assertIn("Coder", text); self.assertEqual("coder", self.card.seen[-1]["model"])
        self.assertEqual(["hello", "print(1)"], [t["text"] for t in self.call(1, f"/api/projects/{self.id}/talk?chat=c-aaaaaa")[1]]); self.assertEqual("main", self.call(1, "/api/models")[1]["chosen"])
        self.call(1, "/api/projects/finish", {"project": self.id}); self.assertEqual("gm-home-1", self.card.asked[-1]); self.arrive(); self.assertEqual("From gm-home-1.", self.says())

    def test_left_alone_it_goes_back_by_itself(self):
        self.call(1, "/api/projects/start", {"project": self.id}); self.arrive(); self.hub.models.work["until"] = time.time() - 1; self.look()
        self.assertIsNone(self.hub.models.work); self.assertEqual("gm-home-1", self.card.asked[-1])

    def test_a_project_model_that_wont_load_gives_the_house_its_own_back(self):
        self.card.broken.add("coder"); self.call(1, "/api/projects/start", {"project": self.id})
        for _ in range(6): self.look()
        self.assertIsNone(self.hub.models.work); self.assertIn("wouldn't load", self.hub.models.trouble); self.assertEqual("gm-home-1", self.card.asked[-1]); self.assertEqual("main", self.hub.models.route()[0])

    def test_the_same_model_as_the_house_needs_no_swap(self):
        same = self.call(1, "/api/projects/save", {"name": "B"})[1]["id"]; self.call(1, "/api/projects/start", {"project": same}); self.assertIsNone(self.hub.models.work); self.assertEqual([], self.card.asked)

    def test_projects_need_signing_in(self):
        self.cookie = "x"; self.assertEqual(401, self.call(1, "/api/projects")[0]); self.assertEqual(401, self.call(1, "/api/projects/save", {"name": "x"})[0])


for name in [n for n in dir(Swapping) if n.startswith("test_")]: setattr(Working, name, None)  # those run in their own file
del Swapping

if __name__ == "__main__": unittest.main()
