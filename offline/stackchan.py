"""A pretend StackChan: a pretend Xiaozhi cloud on this computer, GrevMind's real line to it, and the real Grev Home program with a made-up family. stackchan.py <grevos-agent.exe>
Nothing leaves this computer, and no StackChan was involved."""
import http.server, json, pathlib, sys, threading, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
AGENT = sys.argv[1]; SAID = []

class Model(http.server.BaseHTTPRequestHandler):
    """Says exactly what each step needs, so this tests the line and the home, not a model."""
    def log_message(self, *a): pass
    def out(self, d): raw = json.dumps(d).encode(); self.send_response(200); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self): self.out({"status": "ok", "data": [{"id": "gm-home-1"}]})
    def do_POST(self): self.rfile.read(int(self.headers["Content-Length"])); self.out({"choices": [{"message": SAID.pop(0) if SAID else {"role": "assistant", "content": "I don't know."}}], "usage": {}})
def calls(tool, **args): return {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": tool, "arguments": json.dumps(args)}}]}

model = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); threading.Thread(target=model.serve_forever, daemon=True).start()
sys.argv = ["run.py", AGENT, f"http://127.0.0.1:{model.server_port}", "stackchan", "none", "hybrid"]
from benchmark.run import House
from tests.test_hub_devices import Cloud
OK = []
def check(name, ok, detail=""): OK.append(bool(ok)); print("OK  " if ok else "FAIL", name, f"[{str(detail)[:230]}]", flush=True)
house = House(); hub = house.hub; cloud = Cloud()
try:
    hub.config |= {"bridge_hosts": ["127.0.0.1"], "bridge_plain": True}
    hub.store.add_device("sc", "StackChan", "stackchan", ["read", "write"]); hub.bridge("sc").start(f"ws://127.0.0.1:{cloud.port}/mcp/?token=pretend"); c = cloud.line(); n = iter(range(1, 99))
    def tool(name, **args):
        Cloud.send(c, {"jsonrpc": "2.0", "id": next(n), "method": "tools/call", "params": {"name": name, "arguments": args}}); raw = json.loads(Cloud.read(c)[1]); text = raw["result"]["content"][0]["text"]; assert len(text.encode()) <= 1024, len(text.encode()); return json.loads(text)
    ask = lambda t: tool("ask_home", request=t)
    Cloud.send(c, {"jsonrpc": "2.0", "id": 0, "method": "tools/list"}); check("It's offered only three tools", len(json.loads(Cloud.read(c)[1])["result"]["tools"]) == 3)
    a = ask("add custard to the shopping list"); check("It really adds to the list", "custard" in house.state()["list"] and a["status"] == "done", a["summary"])
    a = ask("how many peppers have we got"); check("It reads the real stock", "3" in a["summary"], a["summary"])
    ask("we've used one pepper"); ask("We've used one pepper"); check("A repeated request is done once", house.state()["stock"]["Peppers"] == 2, house.state()["stock"]["Peppers"])
    a = ask("what's the wifi password"); check("Private things stay home", a["status"] == "refused", a["summary"])
    day = next(v[1][:10] for v in house.state()["events"].values() if v[0] == "Haircut"); SAID.append(calls("remove_calendar_event", title="Haircut", date=day))
    a = ask("take the haircut off the calendar"); there = lambda: any(v[0] == "Haircut" for v in house.state()["events"].values()); check("Removing something waits for a yes", there() and a["needs"], a["summary"])
    b = tool("confirm", request_id=a["request_id"]); check("After a yes it's removed", not there(), b["summary"])
    b = tool("confirm", request_id=a["request_id"]); check("The same yes can't be used twice", b["status"] != "done", b["summary"])
    SAID += [{"role": "assistant", "content": "I've put sprouts in the freezer list."}] * 3; before = house.state(); a = ask("could you sort the sprouts out for me"); check("A made-up success never reaches it", house.state() == before and a["status"] == "failed", a["summary"])
    hub.store.run("UPDATE devices SET permissions='[\"read\"]' WHERE id='sc'"); a = ask("add trifle to the shopping list"); check("Set to look only, it changes nothing", "trifle" not in house.state()["list"] and a["status"] == "refused", a["summary"])
    hub.store.run("UPDATE devices SET permissions='[\"read\",\"write\"]' WHERE id='sc'")
    c.close(); c = cloud.line(2); a = ask("add jelly to the shopping list"); check("It carries on after the line drops", "jelly" in house.state()["list"], a["summary"])
    house.agent.kill(); hub.pipeline.tablet.seen = 0; t = time.time(); a = ask("add biscuits to the shopping list"); check("With the tablet off, it says so", a["status"] in ("unavailable", "failed") and time.time() - t < 40, f"{a['summary']} {time.time() - t:.1f} s")
finally: house.close()
print("ALL OK" if all(OK) else "SOME FAILED"); sys.exit(not all(OK))
