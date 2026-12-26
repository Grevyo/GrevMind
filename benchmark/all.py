"""Every model in turn: how it loads and how fast it is, then every case through the whole system. all.py <grevos-agent.exe> <results folder> [models...]"""
import json, pathlib, subprocess, sys, threading, time, urllib.request
HERE = pathlib.Path(__file__).resolve().parent; AGENT, OUT = sys.argv[1], pathlib.Path(sys.argv[2]); OUT.mkdir(exist_ok=True)
SSH = ["ssh", "-i", str(pathlib.Path.home() / ".ssh/grevzima"), "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "GrevZima@192.168.1.2"]; REMOTE = "/media/SSD-SanDisk/GrevMind/benchmarks/vnext"
URL = "http://127.0.0.1:12340"
def ssh(cmd, timeout=300): return subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=timeout).stdout.strip()

def stream(prompt, most=120):
    """First-word time and speed, as a person would feel them."""
    system = "You look after a family's home. " + " ".join(f"Rule {i}: keep the shopping list and the home supplies apart, and never guess a time." for i in range(130))
    body = {"stream": True, "max_tokens": most, "temperature": 0.2, "chat_template_kwargs": {"enable_thinking": False}, "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    t = time.time(); first = None; last = {}
    with urllib.request.urlopen(urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=280) as r:
        for line in r:
            if not line.startswith(b"data: {"): continue
            d = json.loads(line[6:]); last = d.get("timings") or last; delta = (d.get("choices") or [{}])[0].get("delta") or {}
            if first is None and (delta.get("content") or delta.get("reasoning_content")): first = time.time() - t
    return {"first_s": round(first or 0, 2), "total_s": round(time.time() - t, 2), "tps": round(last.get("predicted_per_second", 0), 1), "prompt_tps": round(last.get("prompt_per_second", 0), 1), "prompt_tokens": last.get("prompt_n")}

def start(model, layers):
    got = ssh(f"sh {REMOTE}/model.sh {model} {layers}")
    try: return json.loads(got.splitlines()[-1].replace("e-1", "e-1"))
    except (ValueError, IndexError): return {"error": got[-600:]}

def speeds(model, layers):
    info = start(model, layers)
    if "error" in info: return info
    peak = {"vram": info["vram"], "gpu": 0, "load": 0.0}; stop = threading.Event()
    def watch():
        while not stop.wait(1):
            try: v, g, l = ssh("nvidia-smi -i GPU-1068090e-eccc-46cb-3923-4a81804be3b9 --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits | tr ',' ' '; docker --config /tmp stats --no-stream --format '{{.CPUPerc}}' grevmind-bench-llama").replace("%", "").split()
            except (ValueError, subprocess.SubprocessError): continue
            peak["vram"], peak["gpu"], peak["load"] = max(peak["vram"], int(v)), max(peak["gpu"], int(g)), max(peak["load"], float(l))
    t = threading.Thread(target=watch); t.start()
    try: info["cold"] = stream("Write three sentences about keeping milk fresh."); info["warm"] = stream("Write three sentences about storing bread.")
    except OSError as e: info["error"] = f"{type(e).__name__}: {e}"
    stop.set(); t.join(); info |= {"peak_vram": peak["vram"], "peak_gpu": peak["gpu"], "peak_cpu": peak["load"]}
    return info

subprocess.run(["scp", "-q", "-i", SSH[2], "-o", "BatchMode=yes", str(HERE / "model.sh"), f"GrevZima@192.168.1.2:{REMOTE}/model.sh"], check=True)
for model in sys.argv[3:]:
    name = model.replace(":", "-")
    while model != "base" and f"ok {model} " not in (log := ssh(f"cat {REMOTE}/fetch.log")):
        if "ALLDONE" in log or "STOPPED" in log: break
        time.sleep(60)
    info = {"model": model, "gpu": speeds(model, 99)}; layers = 99
    for fewer in (24, 16, 8) if "error" in info["gpu"] else ():
        info["partial"] = speeds(model, fewer) | {"layers": fewer}; layers = fewer
        if "error" not in info["partial"]: break
    (OUT / f"{name}.json").write_text(json.dumps(info, indent=1)); print(json.dumps(info), flush=True)
    if "error" not in (info["gpu"] if layers == 99 else info["partial"]):
        (OUT / f"{name}.jsonl").unlink(missing_ok=True)
        done = subprocess.run([sys.executable, str(HERE / "run.py"), AGENT, URL, model, str(OUT / f"{name}.jsonl")], capture_output=True, text=True, timeout=5400); print(done.stdout[-200:], done.stderr[-600:], flush=True)
    # Then without the card, to see what it costs.
    info["cpu"] = speeds(model, 0); (OUT / f"{name}.json").write_text(json.dumps(info, indent=1)); print("done", model, time.strftime("%H:%M"), flush=True)
ssh(f"sh {REMOTE}/model.sh stop")
