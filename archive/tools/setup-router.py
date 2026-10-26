#!/usr/bin/env python3
"""Deploy and validate GrevMind's local router before registering its private UI model."""
import ast,json,os,pathlib,secrets,sqlite3,subprocess,time,urllib.request,urllib.error
B=pathlib.Path("/media/SSD-SanDisk/GrevMind")
if os.geteuid()!=0:raise SystemExit("Run with sudo python3")
if not os.path.ismount("/media/SSD-SanDisk"):raise SystemExit("SSD missing")
def run(*a,**kw):return subprocess.run(a,check=True,timeout=kw.pop("timeout",90),**kw)
def private_json(p,value):
 p.write_text(json.dumps(value,indent=2));os.chmod(p,0o600);os.chown(p,999,1000)
with sqlite3.connect(B/"memory/webui.db") as c:
 admins=c.execute("select id from user where role='admin'").fetchall()
 accounts=c.execute("select id,role from user").fetchall()
if len(admins)!=1:raise SystemExit("Expected one administrator; other users are preserved")
owner=admins[0][0];env=B/"config/router.env";compose=B/"code/router.compose.json";state=B/"router"
if compose.exists():raise SystemExit("Router deployment exists; inspect before retrying")
run("/usr/bin/python3",str(B/"code/tools/test_router.py"),user=999,group=1000,extra_groups=[1000])
image=json.loads(subprocess.check_output(["docker","inspect","grevmind-web"]))[0]["Image"]
# Confirm the coding specialist completed its download before creating services.
check="""import json,urllib.request
with urllib.request.urlopen('http://ollama:11434/api/tags',timeout=10) as r:
 models=[x['name'] for x in json.load(r)['models']]
assert 'qwen2.5-coder:3b' in models, 'Coding model download incomplete'
"""
run("docker","exec","grevmind-web","python","-c",check)
state.mkdir(mode=0o700,exist_ok=True);os.chown(state,999,1000)
key=secrets.token_hex(32)
fd=os.open(env,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
with os.fdopen(fd,"w") as f:f.write("ROUTER_API_KEY="+key+"\nPRIMARY_USER_ID="+owner+"\n")
os.chown(env,999,1000)
spec={"name":"grevmind-router","services":{"router":{"image":image,"container_name":"grevmind-router","user":"999:1000",
 "entrypoint":["python","-B","/app/router.py"],"restart":"unless-stopped","cpus":0.75,"mem_limit":"256m",
 "read_only":True,"cap_drop":["ALL"],"security_opt":["no-new-privileges:true"],"pids_limit":64,
 "env_file":[str(env)],"environment":{"GREVMIND_ROOT":"/grevmind","ROUTER_STATE":"/state"},
 "volumes":[
 {"type":"bind","source":str(B/"code/tools/router.py"),"target":"/app/router.py","read_only":True,"bind":{"create_host_path":False}},
 {"type":"bind","source":str(B/"agent"),"target":"/grevmind/agent","read_only":True,"bind":{"create_host_path":False}},
 {"type":"bind","source":str(B/"config/agent-api.env"),"target":"/grevmind/config/agent-api.env","read_only":True,"bind":{"create_host_path":False}},
 {"type":"bind","source":str(state),"target":"/state","bind":{"create_host_path":False}}],
 "ports":["127.0.0.1:18880:8000"],"networks":["grevmind"],
 "healthcheck":{"test":["CMD","python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=5)"],"interval":"30s","timeout":"10s","retries":3},
 "logging":{"driver":"local","options":{"max-size":"5m","max-file":"2"}}}},
 "networks":{"grevmind":{"external":True,"name":"grevmind_default"}}}
private_json(compose,spec)
run("docker","compose","-f",str(compose),"config","-q")
run("docker","compose","-f",str(compose),"up","-d","--pull","never")
def request(path,data=None,auth=True):
 req=urllib.request.Request("http://127.0.0.1:18880"+path,data=json.dumps(data).encode() if data is not None else None,headers={"Content-Type":"application/json",**({"Authorization":"Bearer "+key} if auth else {})})
 return urllib.request.urlopen(req,timeout=300)
for _ in range(30):
 try:
  with request("/health",auth=False):break
 except Exception:time.sleep(1)
report={"tests":[],"connected":False}
try:
 try:
  with request("/v1/models",auth=False):pass
  raise RuntimeError("Unauthenticated router access accepted")
 except urllib.error.HTTPError as e:
  if e.code!=401:raise
 report["tests"].append("unauthenticated router access rejected")
 for question in ("Say hello in one short sentence.","Write a Python function add(a, b) that returns their sum. Return code only.","What GPU does my server have?"):
  started=time.monotonic();first=None;answer=[]
  with request("/v1/chat/completions",{"model":"GrevMind-Auto","messages":[{"role":"user","content":question}],"stream":True}) as response:
   for raw in response:
    if not raw.startswith(b"data: "):continue
    raw=raw[6:].strip()
    if raw==b"[DONE]":break
    event=json.loads(raw);text=event.get("choices",[{}])[0].get("delta",{}).get("content","")
    if text and first is None:first=time.monotonic()-started
    answer.append(text)
  if first is None or first>5:raise RuntimeError("Immediate acknowledgement test failed")
  with request("/v1/tasks") as response:tasks=json.load(response)["tasks"]
  if tasks[0]["status"]!="complete":raise RuntimeError("Live route test failed: "+str(tasks[0].get("error")))
  result={"route":tasks[0]["route"],"acknowledgement_seconds":round(first,3),"total_seconds":round(time.monotonic()-started,2)}
  report["tests"].append(result);print(json.dumps(result),flush=True)
 # Use the installed access-control code, not only database assumptions.
 with sqlite3.connect(B/"memory/webui.db") as c:
  if c.execute("select 1 from model where id='GrevMind-Auto'").fetchone():raise RuntimeError("Router model already registered")
  now=int(time.time());c.execute("insert into model (id,user_id,base_model_id,name,params,meta,updated_at,created_at,is_active) values (?,?,?,?,?,?,?,?,?)",
   ("GrevMind-Auto",owner,None,"GrevMind Auto","{}",json.dumps({"description":"Local automatic model selection with immediate acknowledgement; administrator staging"}),now,now,1))
 test="""import asyncio,json,sys
from fastapi import HTTPException
from open_webui.models.models import Models
from open_webui.models.users import Users
from open_webui.utils.access_control import check_model_access
import open_webui.config as cfg, open_webui.env as env
async def main():
 for mod in (cfg,env):
  for key in ('BYPASS_MODEL_ACCESS_CONTROL','ENABLE_OPENAI_API_PASSTHROUGH'):
   if getattr(mod,key,False):raise RuntimeError('Model access bypass is enabled')
 model=await Models.get_model_by_id('GrevMind-Auto')
 for uid,role in json.load(sys.stdin):
  user=await Users.get_user_by_id(uid)
  try:await check_model_access(user,model);allowed=True
  except HTTPException as e:
   if e.status_code!=403:raise
   allowed=False
  assert allowed==(role=='admin'),'Router model access isolation failed'
 print('PASS: administrator-only router access')
asyncio.run(main())
"""
 run("docker","exec","-i","grevmind-web","python","-c",test,input=json.dumps(accounts),text=True)
 run("/usr/bin/python3",str(B/"code/tools/backup.py"),user=999,group=1000,extra_groups=[1000])
 with sqlite3.connect(B/"memory/webui.db") as c:
  prior={k:json.loads(c.execute("select value from config where key=?",(k,)).fetchone()[0]) for k in ("openai.enable","openai.api_base_urls","openai.api_keys","openai.api_configs")}
 changes=dict(prior);urls=list(prior["openai.api_base_urls"]);keys=list(prior["openai.api_keys"])
 if "http://grevmind-router:8000/v1" in urls:raise RuntimeError("Router connection already exists")
 while len(keys)<len(urls):keys.append("")
 urls.append("http://grevmind-router:8000/v1");keys.append(key)
 changes.update({"openai.enable":True,"openai.api_base_urls":urls,"openai.api_keys":keys})
 private_json(B/"config/router-connection-before.json",prior)
 run("docker","stop","--time","20","grevmind-web")
 try:
  with sqlite3.connect(B/"memory/webui.db") as c:
   for k,v in changes.items():c.execute("update config set value=?,updated_at=? where key=?",(json.dumps(v),int(time.time()),k))
 finally:run("docker","start","grevmind-web")
 report["connected"]=True
 print("GrevMind Auto connected. Refresh and select it. Original models remain available.")
finally:private_json(B/"logs/router-deployment-report.json",report)
