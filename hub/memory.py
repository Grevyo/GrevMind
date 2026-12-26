"""What GrevMind remembers about each person (by GrevID) and the household. Live records (stock, calendars, lists) are never kept here."""
import re, secrets, time
from .store import FAMILY

KINDS = ("preference", "dietary", "routine", "fact", "device", "task")
WORD = re.compile(r"[a-z0-9']+")
COMMON = set("the a an and or of to for in on at is are was be we i you my our me it do does have has got with what how can could would please".split())
# These change by the hour and have an owner already: a remembered copy would only go stale.
LIVE = re.compile(r"(?i)\b(shopping list|in the (fridge|freezer|cupboard)|run out of|we('ve| have) got \d+|appointment (on|at)|calendar)\b")
SENSITIVE = re.compile(r"(?i)\b(password|passcode|pin( number| code)?|card number|sort code|account number|national insurance)\b|\b(?:\d[ -]?){13,19}\b")


def words(text): return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in WORD.findall(text.lower())} - COMMON


class Memory:
    def __init__(self, store): self.store = store

    def add(self, owner, text, kind="fact", subject=None, source="told", confidence=1.0, inferred=False, expires=None):
        """Keeps one thing. The same thing again only refreshes it; something new about the same subject replaces the old."""
        text = " ".join(text.split())
        if not 3 <= len(text) <= 400: raise ValueError("Write between 3 and 400 letters.")
        if kind not in KINDS: raise ValueError("Unknown kind of memory.")
        if SENSITIVE.search(text): raise ValueError("Passwords, PINs and bank details aren't kept.")
        if LIVE.search(text) and kind != "routine": raise ValueError("That's in the lists, supplies or calendar already, which stay the ones to trust.")
        subject = (subject or " ".join(sorted(words(text))[:6])).lower().strip()
        now = time.time()
        for old in self.store.rows("SELECT * FROM memories WHERE owner=? AND replaced_by IS NULL", owner):
            if words(old["text"]) == words(text):
                self.store.run("UPDATE memories SET updated=?, confidence=MAX(confidence,?), inferred=MIN(inferred,?) WHERE id=?", now, confidence, int(inferred), old["id"])
                return old["id"], "kept"
        mid = "m-" + secrets.token_hex(6)
        outcome = "added"
        for old in self.store.rows("SELECT * FROM memories WHERE owner=? AND kind=? AND subject=? AND replaced_by IS NULL", owner, kind, subject):
            # A guess never replaces something a person said.
            if inferred and not old["inferred"]: return old["id"], "kept"
            self.store.run("UPDATE memories SET replaced_by=?, updated=? WHERE id=?", mid, now, old["id"]); outcome = "replaced"
        self.store.run("INSERT INTO memories VALUES(?,?,?,?,?,?,?,?,?,?,NULL,?,NULL)", mid, owner, kind, subject, text, source, confidence, int(inferred), now, now, expires)
        return mid, outcome

    def correct(self, mid, text):
        """Someone put it right: what they say now stands, as something told."""
        old = self.store.row("SELECT * FROM memories WHERE id=? AND replaced_by IS NULL", mid)
        if not old: raise ValueError("That memory has gone.")
        text = " ".join(text.split())
        if not 3 <= len(text) <= 400: raise ValueError("Write between 3 and 400 letters.")
        if SENSITIVE.search(text): raise ValueError("Passwords, PINs and bank details aren't kept.")
        self.store.run("UPDATE memories SET text=?, updated=?, confidence=1, inferred=0, source='corrected in the Control Centre' WHERE id=?", text, time.time(), mid)
        return mid

    def visible(self, member):
        """The household's, and this person's own; never anyone else's."""
        return self.store.rows("SELECT * FROM memories WHERE replaced_by IS NULL AND (expires IS NULL OR expires>?) AND owner IN (?,?)", time.time(), FAMILY, member or FAMILY)

    def relevant(self, member, text, limit=5):
        """Those that fit what's asked. Allergies and diets always come with anything about food."""
        asked, scored = words(text), []
        food = bool(asked & {"cook", "dinner", "tea", "lunch", "breakfast", "supper", "eat", "meal", "recipe", "food", "bake", "snack", "make"})
        for m in self.visible(member):
            score = len(asked & (words(m["text"]) | words(m["subject"]))) + (10 if food and m["kind"] == "dietary" else 0)
            if score: scored.append((score * m["confidence"], m["updated"], m))
        chosen = [m for _, _, m in sorted(scored, key=lambda x: x[:2], reverse=True)[:limit]]
        for m in chosen: self.store.run("UPDATE memories SET last_used=? WHERE id=?", time.time(), m["id"])
        return chosen

    def forget(self, mid): return self.store.run("DELETE FROM memories WHERE id=? OR replaced_by=?", mid, mid) > 0
