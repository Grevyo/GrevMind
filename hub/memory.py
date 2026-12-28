"""What GrevMind remembers about each person (by GrevID) and the household. Live records (stock, calendars, lists) are never kept here."""
import hashlib, re, secrets, time
from .store import FAMILY

KINDS = ("preference", "dietary", "routine", "fact", "device", "task")
WORD = re.compile(r"[a-z0-9']+")
COMMON = set("the a an and or of to for in on at is are was be we i you my our me it do does have has got with what how can could would please".split())
# These change by the hour and have an owner already: a remembered copy would only go stale.
LIVE = re.compile(r"(?i)\b(shopping list|in the (fridge|freezer|cupboard)|run out of|we('ve| have) got \d+|appointment (on|at)|calendar)\b")
SENSITIVE = re.compile(r"(?i)\b(password|passcode|pin( number| code)?|card number|sort code|account number|national insurance)\b|\b(?:\d[ -]?){13,19}\b")


# What a statement is about, for things with one answer: "my favourite colour is blue" and "…is green" can't both be so.
ABOUT = re.compile(r"(?i)^\s*(?:(?:my|our|the)\s+|(?P<who>[A-Za-z]+)['’]s\s+)(?P<what>favourite\s+[a-z][a-z' -]{1,40}?|(?:[a-z'-]+\s+){0,3}?(?:birthday|name|nickname|job|size|day|age|team))\s+(?:is|are)\s+(?:now\s+)?(?P<value>\S.*)$")
# Said in passing and worth asking about. Only plain statements, kept in the person's own words, so nothing is made up.
PASSING = re.compile(r"(?i)^(?:(?:my|our|[a-z]+['’]s)\s+(?:favourite\s+[a-z ]{2,30}|birthday|middle name|nickname|job|shoe size|bin day)\s+(?:is|are)\s+\S"
                     r"|(?:i|we)(?:\s+(?:really|absolutely|quite))?\s+(?:like|love|hate|prefer|enjoy|can't stand|don't (?:like|eat|drink))\s+\S"
                     r"|(?:i'm|i am|we're|we are|[a-z]+ is|[a-z]+['’]s)\s+(?:allergic to\s+\S|(?:a )?(?:vegetarian|vegan|coeliac)\b)"
                     r"|(?:i|we)\s+(?:always|usually|normally|never)\s+\S)")
PRIVATE = re.compile(r"(?i)\b(pregnan\w+|depress\w+|anxi\w+|medicat\w+|tablets?|diagnos\w+|cancer|therap\w+|salary|wage|debt|loan|owe|divorce\w*|affair|police|sex\w*|religio\w+|vote[ds]?)\b")
DIET = re.compile(r"(?i)\b(allerg\w+|intoleran\w+|vegetarian|vegan|coeliac|gluten|halal|kosher|dairy[- ]free|diabetic|don't (?:eat|drink))\b")
LIKES = re.compile(r"(?i)\b(like|love|hate|prefer|enjoy|favourite|don't like|can't stand)s?\b")
DULL = {"favourite", "like", "love", "hate", "prefer", "enjoy", "always", "usually", "normally", "never", "really", "now"}


def about(text):
    m = ABOUT.match(text)
    return " ".join(filter(None, ((m["who"] or "").lower(), " ".join(m["what"].lower().split())))) if m else None


def kind_of(text): return "dietary" if DIET.search(text) else "preference" if LIKES.search(text) else "fact"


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
        same = None if subject else about(text)
        subject = (subject or same or " ".join(sorted(words(text))[:6])).lower().strip()
        now = time.time()
        for old in self.store.rows("SELECT * FROM memories WHERE owner=? AND replaced_by IS NULL", owner):
            if words(old["text"]) == words(text):
                self.store.run("UPDATE memories SET updated=?, confidence=MAX(confidence,?), inferred=MIN(inferred,?) WHERE id=?", now, confidence, int(inferred), old["id"])
                return old["id"], "kept"
        mid = "m-" + secrets.token_hex(6)
        outcome = "added"
        for old in self.store.rows("SELECT * FROM memories WHERE owner=? AND replaced_by IS NULL", owner):
            if not (old["kind"] == kind and old["subject"] == subject or same and about(old["text"]) == same): continue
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
        now = time.time()
        if text != old["text"]:  # what it said before stays in its history
            self.store.run("INSERT INTO memories SELECT ?,owner,kind,subject,text,source,confidence,inferred,created,updated,last_used,expires,id FROM memories WHERE id=?", "m-" + secrets.token_hex(6), mid)
        self.store.run("UPDATE memories SET text=?, subject=?, updated=?, confidence=1, inferred=0, source='corrected in the Control Centre' WHERE id=?", text, about(text) or old["subject"], now, mid)
        return mid

    # ---- what it said before
    def history(self, mid):
        """Everything this one replaced, newest first."""
        found, look = [], [mid]
        while look:
            older = self.store.rows("SELECT * FROM memories WHERE replaced_by=? ORDER BY updated DESC", look.pop(0))
            found += older; look += [m["id"] for m in older]
        return sorted(found, key=lambda m: m["updated"], reverse=True)

    def restore(self, mid, before):
        """Puts back something it said before. What it says now goes into the history."""
        old = next((m for m in self.history(mid) if m["id"] == before), None)
        if not old: raise ValueError("That version has gone.")
        return self.correct(mid, old["text"])

    def linked(self, m, others):
        """Others that share a telling word with this one, for the same people."""
        mine = words(m["text"]) - DULL
        return [o["id"] for o in others if o["id"] != m["id"] and o["owner"] in (m["owner"], FAMILY) and mine & (words(o["text"]) - DULL)][:6]

    # ---- things said in passing: only kept once someone says yes in the Control Centre
    def notice(self, member, text, source):
        """Puts a plain statement forward to be remembered. Nothing uses it until it's agreed to."""
        text = re.sub(r"(?i)^(?:(?:hey|ok|okay)\s+)?(?:grev(?:mind)?[,!]?\s+)", "", " ".join(text.split())).rstrip(".!")
        if not self.store.setting("memory_learn") or "?" in text or not 3 <= len(text) <= 200 or not PASSING.match(text): return None
        if SENSITIVE.search(text) or PRIVATE.search(text) or LIVE.search(text): return None
        if re.match(r"(?i)(i|i'm|my|we|we're|our)\b", text) and not member: return None  # nobody knows whose it is
        owner = member or FAMILY; mark = self.mark(owner, text)
        if any(words(m["text"]) == words(text) for m in self.visible(member)) or self.store.row("SELECT 1 FROM suggestions_no WHERE mark=?", mark): return None
        if any(s["owner"] == owner and words(s["text"]) == words(text) for s in self.store.rows("SELECT * FROM suggestions")): return None
        sid = "s-" + secrets.token_hex(6)
        self.store.run("INSERT INTO suggestions VALUES(?,?,?,?,?,?)", sid, owner, kind_of(text), text, source, time.time())
        self.store.run("DELETE FROM suggestions WHERE id NOT IN (SELECT id FROM suggestions ORDER BY at DESC LIMIT 100)")
        return sid

    @staticmethod
    def mark(owner, text): return hashlib.sha256((owner + "|" + " ".join(sorted(words(text)))).encode()).hexdigest()

    def waiting(self):
        """What's been put forward, and what each would replace."""
        out = []
        for s in self.store.rows("SELECT * FROM suggestions ORDER BY at DESC"):
            same = about(s["text"])
            out.append(s | {"replaces": next((m["text"] for m in self.store.rows("SELECT text FROM memories WHERE owner=? AND replaced_by IS NULL", s["owner"]) if same and about(m["text"]) == same), None)})
        return out

    def decide(self, sid, yes, text=None):
        s = self.store.row("SELECT * FROM suggestions WHERE id=?", sid)
        if not s: raise ValueError("That one has been dealt with already.")
        out = self.add(s["owner"], text or s["text"], s["kind"], source=s["source"] + ", then agreed to")[1] if yes else "no"
        if not yes: self.store.run("INSERT OR REPLACE INTO suggestions_no VALUES(?,?)", self.mark(s["owner"], s["text"]), time.time())
        self.store.run("DELETE FROM suggestions WHERE id=?", sid)
        return out

    def correction(self, member, value, before):
        """"Actually, it's green now", just after talking about a favourite colour: that memory, with the new value. None when it isn't clear which."""
        spoken = words(before)
        fits = [m for m in self.visible(member) if about(m["text"]) and words(about(m["text"])) <= spoken]
        if len(fits) != 1: return None
        text = fits[0]["text"]; at = ABOUT.match(text).start("value")
        self.add(fits[0]["owner"], text[:at] + value, fits[0]["kind"], source="corrected out loud")
        return text[:at] + value

    def visible(self, member):
        """The household's, and this person's own; never anyone else's."""
        return self.store.rows("SELECT * FROM memories WHERE replaced_by IS NULL AND (expires IS NULL OR expires>?) AND owner IN (?,?)", time.time(), FAMILY, member or FAMILY)

    def relevant(self, member, text, limit=5):
        """Those that fit what's asked. Allergies and diets always come with anything about food."""
        if not self.store.setting("memory_use"): return []
        asked, scored = words(text), []
        food = bool(asked & {"cook", "dinner", "tea", "lunch", "breakfast", "supper", "eat", "meal", "recipe", "food", "bake", "snack", "make"})
        for m in self.visible(member):
            score = len(asked & (words(m["text"]) | words(m["subject"]))) + (10 if food and m["kind"] == "dietary" else 0)
            if score: scored.append((score * m["confidence"], m["updated"], m))
        chosen = [m for _, _, m in sorted(scored, key=lambda x: x[:2], reverse=True)[:limit]]
        for m in chosen: self.store.run("UPDATE memories SET last_used=? WHERE id=?", time.time(), m["id"])
        return chosen

    def forget(self, mid):
        """Gone for good: every earlier version too, and the requests that said it."""
        one = self.store.row("SELECT * FROM memories WHERE id=?", mid)
        if not one: return False
        for m in [one, *self.history(mid)]:
            said = words(m["text"])
            for r in self.store.rows("SELECT id,text,summary FROM requests WHERE status<>'working' AND (member IS NULL OR member=? OR ?=?)", m["owner"], m["owner"], FAMILY):
                if said and said <= words(r["text"] + " " + (r["summary"] or "")):
                    self.store.run("DELETE FROM events WHERE request_id=?", r["id"]); self.store.run("UPDATE requests SET text='(forgotten)', summary='', result=NULL WHERE id=?", r["id"])
            self.store.run("DELETE FROM suggestions WHERE owner=? AND text=?", m["owner"], m["text"]); self.store.run("DELETE FROM memories WHERE id=?", m["id"])
        return True
