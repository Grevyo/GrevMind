"""The one way in: every device's request comes through here, is recorded as it goes, and gets a result made of what really happened."""
import collections, json, queue, re, secrets, threading, time, urllib.error, urllib.request
from .memory import FAMILY, Memory, kind_of, words

CALL = r"(?i)^\W*(?:(?:hey|ok|okay)\s+)?(?:grev(?:mind)?[,!]?\s+)?(?:(?:can|could)\s+you\s+)?(?:please\s+)?"
REMEMBER = re.compile(CALL + r"remember\s+(?!to\b|when\b|the\s+time\b)(?:that\s+)?(?P<what>.+)$")
FORGET = re.compile(CALL + r"forget\s+(?:(?:that|about)\s+|(?=(?:my|our)\s+(?:favourite|birthday|nickname|middle name|job|shoe size|bin day)\b))(?P<what>.+)$")
CORRECT = re.compile(r"(?i)^\W*(?:(?:no|actually|sorry|wait)[,.]?\s+)+(?:it['’]?s|it is|make (?:that|it))\s+(?P<value>.+?)(?:\s+now)?[.!]*$")
RECALL = re.compile(CALL + r"what\s+do\s+you\s+(?:remember|know)\s+about\s+(?:me|us)\b")
YES_WITHIN = 120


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
        self.asked = {}  # things waiting for a yes: request id -> (device, until, the exact call)
        self.models = {}  # a model chosen for one request, to compare them
        self.store, self.memory, self.tablet, self.limiter, self.research = store, Memory(store), Tablet(), Limiter(), research

    def handle(self, device, text, member=None, idem=None, history=None, dry=False, direct=False, model=None):
        text = " ".join(str(text or "").split())[:2000]
        if not text: raise ValueError("Say what you'd like.")
        rid, old = self.store.begin(device["id"], text, member, idem, dry)
        if old:
            self.store.event(rid, "repeated", {"note": "The same request again: answered from the first, nothing done twice."})
            for _ in range(200):
                if old["status"] != "working": break
                time.sleep(0.25); old = self.store.row("SELECT * FROM requests WHERE id=?", rid)
            return json.loads(old["result"]) if old["result"] else answer(rid, old["status"], "That request is still being worked on.")
        if model: self.models[rid] = model
        try: result = self.work(rid, device, text, member, history or [], dry, direct)
        except Unavailable as e: result = answer(rid, "unavailable", str(e))
        except Exception as e:
            self.store.event(rid, "error", {"error": f"{type(e).__name__}: {e}"})
            result = answer(rid, "failed", "Something went wrong in GrevMind, so nothing more was done.")
        finally: self.models.pop(rid, None)
        self.store.finish(rid, result["status"], result["route"], result["summary"], result)
        return result

    def work(self, rid, device, text, member, history, dry, direct=False):
        may = set(device["permissions"])
        self.store.event(rid, "authorised", {"permissions": sorted(may)})
        if not self.limiter.ok(device["id"], self.store.setting("rate_per_minute")):
            return answer(rid, "refused", "That's a lot of requests at once. Try again in a minute.")
        if m := REMEMBER.match(text):
            if "memory" not in may: return answer(rid, "refused", "This device isn't allowed to change what I remember.")
            what = m["what"].rstrip(".!")
            kind = kind_of(what)
            if dry: return answer(rid, "planned", f"Would remember: {what}.", route="memory")
            try: mid, outcome = self.memory.add(member or FAMILY, what, kind, source=f"told on {device['name']}")
            except ValueError as e: return answer(rid, "refused", str(e), route="memory")
            self.store.event(rid, "memory", {"outcome": outcome, "id": mid, "kind": kind, "for": member or FAMILY})
            return answer(rid, "done", f"I'll remember that {what}." if outcome != "kept" else "I already remember that.", route="memory", changes=[f"Memory {outcome}"] if outcome != "kept" else [])
        if (f := FORGET.match(text)) or RECALL.match(text):
            if "memory" not in may: return answer(rid, "refused", "This device isn't allowed to see what I remember.")
            return self.forget(rid, f["what"].rstrip(".!?"), member, dry) if f else self.recall(rid, member)
        before = next((str(x.get("content") or "") for x in reversed(history) if isinstance(x, dict) and x.get("role") == "user"), "")
        if "memory" in may and not dry and before and (c := CORRECT.match(text)) and (now := self.memory.correction(member, c["value"], before)):
            self.store.event(rid, "memory", {"outcome": "replaced", "for": member or FAMILY})
            return answer(rid, "done", f"Got it: {now}.", route="memory", changes=["Memory replaced"])
        if "read" not in may: return answer(rid, "refused", "This device isn't allowed to ask about the house.")
        remembered = self.memory.relevant(member, text) if "memory" in may else []
        if remembered: self.store.event(rid, "memories", {"used": [{"id": x["id"], "text": x["text"]} for x in remembered]})
        self.store.event(rid, "sent", {"to": "Grev Home", "read_only": "write" not in may or dry})
        done = self.tablet.ask({"kind": "ask", "request": rid, "text": text, "member": member, "history": history[-8:], "readOnly": "write" not in may or dry, "dry": dry, "direct": direct,
                                "research": "research" in may, "remembered": [x["text"] for x in remembered]}, self.store.setting("tablet_timeout"))
        if "memory" in may and not dry: self.memory.notice(member, text, f"said on {device['name']}")
        return self.settle(rid, device, done)

    def settle(self, rid, device, done):
        """What the tablet said it did, as the result: nothing is added to it."""
        actions = done.get("actions") or []
        for a in actions: self.store.event(rid, "tool", a)
        source, said = done.get("source"), str(done.get("reply") or "")
        status = done["outcome"] if done.get("outcome") in ("refused", "failed", "planned") else "failed" if source == "error" else "needs_answer" if said.rstrip().endswith("?") else "done"
        if (c := done.get("confirm")) and c.get("tool"):
            self.asked = {k: v for k, v in self.asked.items() if v[1] > time.time()}
            self.asked[rid] = (device["id"], time.time() + YES_WITHIN, {"tool": c["tool"], "arguments": c.get("arguments") or {}})
            self.store.event(rid, "needs_confirmation", {"tool": c["tool"], "arguments": c.get("arguments")})
            return answer(rid, "needs_confirmation", said, route="model", actions=actions, changes=done.get("changes") or [], needs="confirmation")
        return answer(rid, status, said, route="no model" if source == "grevos" else "model", actions=actions, changes=done.get("changes") or [],
                      sources=done.get("sources") or [], needs="answer" if status == "needs_answer" else None)

    def confirm(self, device, rid):
        """A yes to one thing that was asked about: that exact call is made, once."""
        device_id, until, call = self.asked.get(rid) or (None, 0, None)
        if device_id != device["id"] or until < time.time() or "write" not in device["permissions"]:
            return answer(rid, "refused", "There's nothing waiting for a yes, or it was too long ago. Nothing was changed.")
        if self.asked.pop(rid, None) is None: return answer(rid, "refused", "That's been done already.")
        self.store.event(rid, "confirmed", {"by": device["id"]})
        try: result = self.settle(rid, device, self.tablet.ask({"kind": "do", "request": rid, **call}, self.store.setting("tablet_timeout")))
        except Unavailable as e: result = answer(rid, "unavailable", str(e))
        self.store.finish(rid, result["status"], result["route"], result["summary"], result)
        return result

    def recall(self, rid, member):
        found = sorted(self.memory.visible(member), key=lambda m: m["updated"], reverse=True)
        said = "; ".join(m["text"] for m in found[:8])
        return answer(rid, "done", f"You've told me: {said}." + (f" And {len(found) - 8} more in the Control Centre." if len(found) > 8 else "") if found else "You haven't asked me to remember anything yet.", route="memory")

    def forget(self, rid, what, member, dry):
        wanted = words(what)
        best = [m for m in self.memory.visible(member) if wanted and len(wanted & words(m["text"])) >= max(1, (len(wanted) + 1) // 2)]
        if not best: return answer(rid, "done", "I don't remember anything like that, so nothing was forgotten.", route="memory")
        exact = [m for m in best if words(m["text"]) == wanted]
        if len(best) > 1 and len(exact) != 1:
            return answer(rid, "needs_answer", "Which one: " + "; or ".join(m["text"] for m in best[:4]) + "?", route="memory", needs="answer")
        one = (exact or best)[0]
        if dry: return answer(rid, "planned", f"Would forget: {one['text']}.", route="memory")
        self.memory.forget(one["id"]); self.store.event(rid, "memory", {"outcome": "forgotten", "id": one["id"]})
        return answer(rid, "done", f"I've forgotten about {re.sub(r'(?i)^my ', 'your ', what)}.", route="memory", changes=["Memory forgotten"])
