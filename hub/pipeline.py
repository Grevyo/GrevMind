"""The one way in: every device's request comes through here, is recorded as it goes, and gets a result made of what really happened."""
import collections, json, queue, re, secrets, threading, time, urllib.error, urllib.request
from .memory import FAMILY, Memory

REMEMBER = re.compile(r"(?i)^\s*(?:please\s+)?remember\s+(?:that\s+)?(?P<what>.+)$")
DIET = re.compile(r"(?i)\b(allerg\w+|intoleran\w+|vegetarian|vegan|coeliac|gluten|halal|kosher|dairy[- ]free|diabetic)\b")
LIKES = re.compile(r"(?i)\b(like|love|hate|prefer|favourite|don't like|can't stand)s?\b")


class Unavailable(Exception): pass


class Tablet:
    """Grev Home, which has the family's data and does the household jobs. It links out to GrevMind and waits for work, so nothing on it is opened to the network."""
    def __init__(self):
        self.jobs, self.waiting, self.lock, self.seen, self.about = queue.Queue(), {}, threading.Lock(), 0.0, {}

    @property
    def online(self): return time.time() - self.seen < 45

    def next(self, wait, about=None):
        self.seen = time.time(); self.about = about or self.about
        end = time.time() + min(wait, 30)
        while (left := end - time.time()) > 0:
            try: job = self.jobs.get(timeout=left)
            except queue.Empty: break
            self.seen = time.time()
            with self.lock:
                # Given up on while it waited: doing it now would surprise someone.
                if job["id"] in self.waiting: return job
        self.seen = time.time()
        return None

    def done(self, jid, result):
        with self.lock: slot = self.waiting.pop(jid, None)
        if slot: slot.put(result)
        return slot is not None

    def ask(self, body, timeout):
        if not self.online: raise Unavailable("The Grev Home tablet isn't connected, so I can't see or change anything in the house.")
        jid, slot = "j-" + secrets.token_hex(6), queue.Queue(1)
        with self.lock: self.waiting[jid] = slot
        self.jobs.put({"id": jid, **body})
        try: return slot.get(timeout=timeout)
        except queue.Empty:
            with self.lock: taken = self.waiting.pop(jid, None) is not None
            raise Unavailable("The Grev Home tablet took too long. Check whether it was done before asking again.")


class Limiter:
    def __init__(self): self.hits, self.lock = collections.defaultdict(collections.deque), threading.Lock()

    def ok(self, who, per_minute):
        with self.lock:
            hits, now = self.hits[who], time.time()
            while hits and now - hits[0] > 60: hits.popleft()
            if len(hits) >= per_minute: return False
            hits.append(now); return True


def answer(rid, status, summary, **more):
    """The same shape for every device. `summary` is short and factual, ready to be spoken."""
    return {"version": 1, "request_id": rid, "status": status, "summary": summary, "route": None, "actions": [], "changes": [], "sources": [],
            "warnings": [], "needs": None} | more


class Pipeline:
    def __init__(self, store, research=None):
        self.store, self.memory, self.tablet, self.limiter, self.research = store, Memory(store), Tablet(), Limiter(), research

    def handle(self, device, text, member=None, idem=None, history=None, dry=False):
        text = " ".join(str(text or "").split())[:2000]
        if not text: raise ValueError("Say what you'd like.")
        rid, old = self.store.begin(device["id"], text, member, idem, dry)
        if old:
            self.store.event(rid, "repeated", {"note": "The same request again: answered from the first, nothing done twice."})
            for _ in range(200):
                if old["status"] != "working": break
                time.sleep(0.25); old = self.store.row("SELECT * FROM requests WHERE id=?", rid)
            return json.loads(old["result"]) if old["result"] else answer(rid, old["status"], "That request is still being worked on.")
        try: result = self.work(rid, device, text, member, history or [], dry)
        except Unavailable as e: result = answer(rid, "unavailable", str(e))
        except Exception as e:
            self.store.event(rid, "error", {"error": f"{type(e).__name__}: {e}"})
            result = answer(rid, "failed", "Something went wrong in GrevMind, so nothing more was done.")
        self.store.finish(rid, result["status"], result["route"], result["summary"], result)
        return result

    def work(self, rid, device, text, member, history, dry):
        may = set(device["permissions"])
        self.store.event(rid, "authorised", {"permissions": sorted(may)})
        if not self.limiter.ok(device["id"], self.store.setting("rate_per_minute")):
            return answer(rid, "refused", "That's a lot of requests at once. Try again in a minute.")
        if m := REMEMBER.match(text):
            if "memory" not in may: return answer(rid, "refused", "This device isn't allowed to change what I remember.")
            what = m["what"].rstrip(".!")
            kind = "dietary" if DIET.search(what) else "preference" if LIKES.search(what) else "fact"
            if dry: return answer(rid, "planned", f"Would remember: {what}.", route="memory")
            try: mid, outcome = self.memory.add(member or FAMILY, what, kind, source=f"told on {device['name']}")
            except ValueError as e: return answer(rid, "refused", str(e), route="memory")
            self.store.event(rid, "memory", {"outcome": outcome, "id": mid, "kind": kind, "for": member or FAMILY})
            return answer(rid, "done", f"I'll remember that {what}." if outcome != "kept" else "I already remember that.", route="memory", changes=[f"Memory {outcome}"] if outcome != "kept" else [])
        if "read" not in may: return answer(rid, "refused", "This device isn't allowed to ask about the house.")
        remembered = self.memory.relevant(member, text) if "memory" in may else []
        if remembered: self.store.event(rid, "memories", {"used": [{"id": x["id"], "text": x["text"]} for x in remembered]})
        self.store.event(rid, "sent", {"to": "Grev Home", "read_only": "write" not in may or dry})
        done = self.tablet.ask({"kind": "ask", "request": rid, "text": text, "member": member, "history": history[-8:], "readOnly": "write" not in may or dry,
                                "research": "research" in may, "remembered": [x["text"] for x in remembered]}, self.store.setting("tablet_timeout"))
        actions = done.get("actions") or []
        for a in actions: self.store.event(rid, "tool", a)
        source, said = done.get("source"), str(done.get("reply") or "")
        status = "failed" if source == "error" else "needs_answer" if said.rstrip().endswith("?") else "done"
        return answer(rid, status, said, route="no model" if source == "grevos" else "model", actions=actions, changes=done.get("changes") or [],
                      sources=done.get("sources") or [], needs="answer" if status == "needs_answer" else None)
