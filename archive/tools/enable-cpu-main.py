#!/usr/bin/env python3
"""Isolate GrevMind's main conversational model on CPU; preserve other GPU workloads."""
import json,os,pathlib,sqlite3,subprocess,time,urllib.request
B=pathlib.Path("/media/SSD-SanDisk/GrevMind")
if os.geteuid()!=0:raise SystemExit("Run with sudo python3")
if not os.path.ismount("/media/SSD-SanDisk"):raise SystemExit("SSD missing")
def run(*a,**kw):return subprocess.run(a,check=True,timeout=kw.pop("timeout",180),**kw)
def save(p,d):p.write_text(json.dumps(d,indent=2));os.chmod(p,0o600);os.chown(p,999,1000)
cpu_compose=B/"code/main-cpu.compose.json";router_compose=B/"code/router.compose.json"
if cpu_compose.exists():raise SystemExit("CPU main deployment already exists; inspect before retrying")
with sqlite3.connect(B/"router/tasks.db") as c:
 if c.execute("select count(*) from task where status in ('running','responding','queued')").fetchone()[0]:
  raise SystemExit("Wait for active GrevMind requests to finish before applying this change.")
run("/usr/bin/python3",str(B/"code/tools/test_router.py"),user=999,group=1000,extra_groups=[1000])
run("/usr/bin/python3",str(B/"code/tools/backup.py"),user=999,group=1000,extra_groups=[1000])
image=json.loads(subprocess.check_output(["docker","inspect","grevmind-ollama"]))[0]["Image"]
state=B/"main-cpu";state.mkdir(mode=0o700,exist_ok=True);os.chown(state,999,1000)
spec={"name":"grevmind-main-cpu","services":{"main":{"image":image,"container_name":"grevmind-main-cpu","user":"999:1000",
 "restart":"unless-stopped","cpus":2,"mem_limit":"3g","cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],
 "environment":{"HOME":"/home/ollama","OLLAMA_HOST":"0.0.0.0:11434","OLLAMA_MODELS":"/models","CUDA_VISIBLE_DEVICES":"-1",
 "NVIDIA_VISIBLE_DEVICES":"void","OLLAMA_NUM_PARALLEL":"1","OLLAMA_MAX_LOADED_MODELS":"1","OLLAMA_KEEP_ALIVE":"30m"},
 "volumes":[{"type":"bind","source":str(B/"models/models"),"target":"/models","read_only":True,"bind":{"create_host_path":False}},
 {"type":"bind","source":str(state),"target":"/home/ollama","bind":{"create_host_path":False}}],
 "ports":["127.0.0.1:18881:11434"],"networks":["grevmind"],
 "healthcheck":{"test":["CMD","ollama","list"],"interval":"30s","timeout":"10s","retries":5},
 "logging":{"driver":"local","options":{"max-size":"5m","max-file":"2"}}}},
 "networks":{"grevmind":{"external":True,"name":"grevmind_default"}}}
save(cpu_compose,spec)
run("docker","compose","-f",str(cpu_compose),"config","-q")
run("docker","compose","-f",str(cpu_compose),"up","-d","--pull","never")
def call(url,payload=None,headers=None,timeout=180):
 req=urllib.request.Request(url,data=json.dumps(payload).encode() if payload is not None else None,headers={"Content-Type":"application/json",**(headers or {})})
 return urllib.request.urlopen(req,timeout=timeout)
for _ in range(45):
 try:
  with call("http://127.0.0.1:18881/api/tags",timeout=3):break
 except Exception:time.sleep(1)
print("Warming dedicated CPU main model...",flush=True)
with call("http://127.0.0.1:18881/api/chat",{"model":"qwen2.5:1.5b","messages":[{"role":"user","content":"Say ready."}],"stream":False,"options":{"num_gpu":0,"num_thread":2,"num_ctx":2048,"num_predict":8},"keep_alive":"30m"}) as r:json.load(r)
with call("http://127.0.0.1:18881/api/ps") as r:models=json.load(r)["models"]
if not models or any(m.get("size_vram",0)>0 for m in models):raise SystemExit("CPU-only verification failed")
print("PASS: main model is loaded in system RAM, with zero GPU allocation.",flush=True)
old=json.loads(router_compose.read_text());save(B/"config/router-before-cpu-main.json",old)
new=json.loads(json.dumps(old));new["services"]["router"].setdefault("environment",{}).update({
 "MAIN_OLLAMA_URL":"http://grevmind-main-cpu:11434","MAIN_MODEL_CPU":"true","MAIN_MODEL":"qwen2.5:1.5b",
 "MAIN_MODEL_LABEL":"Qwen2.5 1.5B"})
save(router_compose,new)
try:
 run("docker","compose","-f",str(router_compose),"up","-d","--pull","never")
 with sqlite3.connect(B/"memory/webui.db") as c:
  row=c.execute("select params from model where id='GrevMind-Auto'").fetchone()
  params=json.loads(row[0] or "{}");save(B/"config/model-params-before-cpu-main.json",params)
  params.update({"stream_response":True,"stream_delta_chunk_size":1})
  c.execute("update model set params=?,updated_at=? where id='GrevMind-Auto'",(json.dumps(params),int(time.time())))
 run("docker","restart","grevmind-web")
 env=dict(x.split("=",1) for x in (B/"config/router.env").read_text().splitlines() if "=" in x)
 report={"cpu_only":True,"tests":[]}
 for question in ("hello","Write a Python function add(a,b) that returns their sum."):
  started=time.monotonic();first_reply=None;parts=[];task_id=None
  for _ in range(30):
   try:
    with call("http://127.0.0.1:18880/health",timeout=3):break
   except Exception:time.sleep(1)
  with call("http://127.0.0.1:18880/v1/chat/completions",{"model":"GrevMind-Auto","messages":[{"role":"user","content":question}],"stream":True},{"Authorization":"Bearer "+env["ROUTER_API_KEY"]},timeout=300) as response:
   for raw in response:
    if not raw.startswith(b"data: "):continue
    raw=raw[6:].strip()
    if raw==b"[DONE]":break
    event=json.loads(raw);task_id=event.get("id","").removeprefix("chatcmpl-");text=event.get("choices",[{}])[0].get("delta",{}).get("content","")
    if text and not text.startswith("Model:") and first_reply is None:first_reply=round(time.monotonic()-started,2)
    parts.append(text)
  if first_reply is None:raise RuntimeError("No main model reply received")
  with call("http://127.0.0.1:18880/v1/tasks",headers={"Authorization":"Bearer "+env["ROUTER_API_KEY"]}) as response:
   task=next((t for t in json.load(response)["tasks"] if t["id"]==task_id),None)
  if not task or task["status"]!="complete":raise RuntimeError("Live main-first route did not complete successfully")
  result={"first_personal_reply_seconds":first_reply,"total_seconds":round(time.monotonic()-started,2)}
  report["tests"].append(result);print(json.dumps(result),flush=True)
 save(B/"logs/cpu-main-deployment-report.json",report)
except BaseException:
 save(router_compose,old);run("docker","compose","-f",str(router_compose),"up","-d","--pull","never")
 print("Router configuration restored after failed verification.",flush=True)
 raise
print("CPU main-model-first flow enabled. Existing app-store Ollama was not stopped or unloaded.")


