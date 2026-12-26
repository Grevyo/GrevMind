"""Commands for devices that can show or move something (GrevBot, or a StackChan with its own program). A device says what it can do and asks for work; nothing is sent to one that hasn't."""
import queue, secrets, threading, time

FACES = ("neutral", "happy", "thinking", "listening", "sorry", "sleepy", "surprised")
def number(low, high): return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high
COMMANDS = {
    "expression": {"face": lambda v: v in FACES},
    "look": {"yaw": number(-60, 60), "pitch": number(-20, 30)},
    "say": {"text": lambda v: isinstance(v, str) and 0 < len(v) <= 300},
    "drive": {"direction": lambda v: v in ("forward", "back", "left", "right"), "seconds": number(0.1, 2)},  # short, so a lost connection can't leave one moving
    "stop": {},
}
LASTS = 15  # seconds: an old movement is never made late


class Robots:
    def __init__(self): self.known, self.lock = {}, threading.Lock()

    def next(self, device, can, wait):
        can = [c for c in can or [] if c in COMMANDS]
        with self.lock: mine = self.known.setdefault(device, {"queue": queue.Queue(20)}); mine |= {"can": can, "seen": time.time()}
        end = time.time() + min(wait, 25)
        while (left := end - time.time()) > 0:
            try: c = mine["queue"].get(timeout=left)
            except queue.Empty: break
            if time.time() - c["at"] < LASTS: mine["seen"] = time.time(); return c
        mine["seen"] = time.time(); return None

    def send(self, device, name, details):
        mine = self.known.get(device)
        if name not in COMMANDS: raise ValueError("Unknown command.")
        if not mine or time.time() - mine["seen"] > 40: raise ValueError("It isn't connected.")
        if name not in mine["can"]: raise ValueError("It hasn't said it can do that.")
        rules = COMMANDS[name]
        if not isinstance(details, dict) or set(details) != set(rules) or not all(ok(details[k]) for k, ok in rules.items()): raise ValueError("Those details aren't right for that command.")
        if name == "stop":  # nothing waiting may move it after this
            while not mine["queue"].empty():
                try: mine["queue"].get_nowait()
                except queue.Empty: break
        c = {"id": "c-" + secrets.token_hex(5), "command": name, "details": details, "at": time.time()}
        try: mine["queue"].put_nowait(c)
        except queue.Full: raise ValueError("It's still busy with earlier commands.")
        return c["id"]

    def state(self, device):
        mine = self.known.get(device)
        return {"can": mine["can"], "online": time.time() - mine["seen"] < 40} if mine else None
