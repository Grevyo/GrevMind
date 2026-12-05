#!/usr/bin/env python3
"""Stage GrevMind's isolated memory agent; connect only after live tests pass."""
import datetime,json,os,pathlib,secrets,sqlite3,subprocess,time,urllib.request,urllib.error
B=pathlib.Path("/media/SSD-SanDisk/GrevMind")
if os.geteuid()!=0:raise SystemExit("Run with sudo python3")
if not os.path.ismount("/media/SSD-SanDisk"):raise SystemExit("SSD missing")
state=B/"agent";env=B/"config/agent-api.env";compose=B/"code/agent.compose.json"
report={"connected":False,"tests":[]};key=""
def run(*a,timeout=60,**kw):return subprocess.run(a,check=True,timeout=timeout,**kw)
def save_json(p,d):
    p.write_text(json.dumps(d,indent=2));os.chmod(p,0o600);os.chown(p,999,1000)
def api(path,payload=None,auth=True,timeout=180):
    headers={"Content-Type":"application/json"}
    if auth:headers["Authorization"]="Bearer "+key
    req=urllib.request.Request("http://127.0.0.1:18864"+path,data=json.dumps(payload).encode() if payload is not None else None,headers=headers)
    with urllib.request.urlopen(req,timeout=timeout) as r:return json.load(r)
def ready():
    for _ in range(90):
        try:
            if api("/health",auth=False,timeout=3).get("status")=="ok":return
        except Exception:pass
        time.sleep(2)
    raise RuntimeError("Agent API did not become ready")
try:
    if not state.is_dir() or not env.is_file() or not compose.is_file():
        raise RuntimeError("Staged agent files missing")
    prior_report=json.loads((B/"logs/agent-stage-report.json").read_text())
    if prior_report.get("connected"):raise RuntimeError("Agent is already connected; do not rerun staging")
    with sqlite3.connect(B/"memory/webui.db") as db:
        accounts=db.execute("select id,role from user").fetchall()
    admins=[uid for uid,role in accounts if role=="admin"]
    if len(admins)!=1:raise RuntimeError("Expected one administrator; ordinary users are allowed")
    admin_id=admins[0]
    report["access_scope"]="administrator only during staging; separate private profiles required for other users"
    key=env.read_text().strip().split("=",1)[1]
    configpath=state/"config.yaml"
    oldconfig=configpath.read_text()
    try:
        config=json.loads(oldconfig)
    except json.JSONDecodeError:
        image=json.loads(compose.read_text())["services"]["agent"]["image"]
        parsed=subprocess.check_output(["docker","run","--rm","-i","--network","none","--entrypoint","python",image,
            "-c","import yaml,json,sys; print(json.dumps(yaml.safe_load(sys.stdin.read())))"],
            input=oldconfig,text=True,timeout=60)
        config=json.loads(parsed)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup=B/"config"/("agent-before-context-fix-"+stamp+".json")
    save_json(backup,config)
    model="qwen3.5:2b-q4_K_M"
    print("Downloading 1.9 GB quantized agent model; current chat model is unchanged...",flush=True)
    run("docker","exec","grevmind-ollama","ollama","pull",model,timeout=1800)
    modelfile=B/"config/Agent64K.Modelfile"
    modelfile.write_text("FROM "+model+"\nPARAMETER num_ctx 65536\nPARAMETER temperature 0.3\nPARAMETER num_predict 1024\n")
    os.chown(modelfile,999,1000);os.chmod(modelfile,0o600)
    # Keep the failed 8K agent model intact for rollback.
    run("docker","cp",str(modelfile),"grevmind-ollama:/tmp/GrevMind-Agent64K.Modelfile")
    run("docker","exec","grevmind-ollama","ollama","create","grevmind-agent-64k","-f","/tmp/GrevMind-Agent64K.Modelfile")
    print("Testing real 64K context, tool capability and GPU use before starting Hermes...",flush=True)
    probe="""import json,urllib.request,time
def call(path,data=None):
 r=urllib.request.Request('http://ollama:11434'+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(r,timeout=240) as response:return json.load(response)
show=call('/api/show',{'model':'grevmind-agent-64k:latest'})
if 'tools' not in show.get('capabilities',[]):raise RuntimeError('Selected model does not advertise tool support')
start=time.monotonic()
reply=call('/api/chat',{'model':'grevmind-agent-64k:latest','messages':[{'role':'user','content':'Reply with: Hello Grev.'}],'stream':False,'think':False,'keep_alive':'30s','options':{'num_ctx':65536,'num_predict':64}})
models=call('/api/ps').get('models',[])
loaded=next((m for m in models if m.get('name')=='grevmind-agent-64k:latest' or m.get('model')=='grevmind-agent-64k:latest'),None)
if not loaded:raise RuntimeError('Agent model is not loaded')
if loaded.get('context_length',0)<64000:raise RuntimeError('Loaded model does not confirm a real 64K context')
if loaded.get('size_vram',0)<=0:raise RuntimeError('Agent model fell back entirely to CPU')
if not reply.get('done') or not reply.get('message',{}).get('content','').strip():raise RuntimeError('No agent-model reply')
print(json.dumps({'context_length':loaded['context_length'],'vram_bytes':loaded['size_vram'],'model_bytes':loaded.get('size'),'test_seconds':round(time.monotonic()-start,2),'tools':True}))
"""
    tested=subprocess.run(["docker","exec","-i","grevmind-web","python","-c",probe],capture_output=True,text=True,timeout=270)
    if tested.returncode:raise RuntimeError("64K model preflight failed: "+tested.stderr[-2200:])
    info=json.loads(tested.stdout);report["model_preflight"]=info
    print(json.dumps(info),flush=True)
    config["model"].update({"default":"grevmind-agent-64k:latest","context_length":65536})
    save_json(configpath,config)
    dc=["docker","compose","-f",str(compose)]
    run(*dc,"up","-d","--pull","never")
    print("Waiting for private agent API...",flush=True);ready()
    try:api("/v1/models",auth=False);raise RuntimeError("API accepted unauthenticated access")
    except urllib.error.HTTPError as e:
        if e.code!=401:raise
    report["tests"].append("unauthenticated access rejected")
    listing=api("/v1/toolsets")
    rows=listing if isinstance(listing,list) else listing.get("toolsets",listing.get("data",[]))
    enabled={tool for row in rows if row.get("enabled") for tool in row.get("tools",[])}
    report["enabled_tools"]=sorted(enabled)
    if not enabled or enabled-{"memory"}:raise RuntimeError("Unexpected enabled tools; agent will not be connected")
    report["tests"].append("only memory tool exposed")
    def chat(text):return api("/v1/chat/completions",{"model":"GrevMind-Agent","messages":[{"role":"user","content":text}],"stream":False})
    print("Testing agent response...",flush=True)
    response=chat("Introduce yourself in one short sentence. What is your name?")
    reply=response.get("choices",[{}])[0].get("message",{}).get("content","")
    report["reply"]=reply
    if "grevmind" not in reply.lower():raise RuntimeError("Agent identity test failed")
    report["tests"].append("GrevMind identity response")
    marker="copper-pine-"+secrets.token_hex(3)
    print("Testing actual memory-tool storage...",flush=True)
    chat("Use your memory tool now to store this temporary validation fact exactly: GrevMind validation marker is "+marker+". This is test data, not a preference. Do not merely say it is saved.")
    memoryfiles=[p for p in state.rglob("*") if p.is_file() and p.name in ("MEMORY.md","USER.md") and "skills" not in p.parts]
    matched=[p for p in memoryfiles if marker in p.read_text(errors="replace")]
    if not matched:raise RuntimeError("Model did not actually store the test fact with its memory tool")
    run(*dc,"restart","agent");ready()
    result=chat("What is the temporary GrevMind validation marker stored in your memory? Return it exactly.")
    reply=result.get("choices",[{}])[0].get("message",{}).get("content","")
    if marker not in reply:raise RuntimeError("Memory recall after restart failed")
    report["tests"].append("memory tool write and recall after agent restart")
    # Remove only our synthetic validation line; retain all other memory.
    for p in matched:
        lines=p.read_text().splitlines(True)
        p.write_text("".join(line for line in lines if marker not in line))
    run(*dc,"restart","agent");ready()
    print("Agent tests passed. Backing up chats before connecting...",flush=True)
    run("/usr/bin/python3",str(B/"code/tools/backup.py"),user=999,group=1000,extra_groups=[1000])
    # Register an owner-only model before adding its provider. Other accounts are preserved.
    with sqlite3.connect(B/"memory/webui.db") as db:
        if db.execute("select 1 from model where id=?",("GrevMind-Agent",)).fetchone():
            raise RuntimeError("Agent model record already exists; inspect before changing")
        now=int(time.time())
        db.execute("insert into model (id,user_id,base_model_id,name,params,meta,updated_at,created_at,is_active) values (?,?,?,?,?,?,?,?,?)",
            ("GrevMind-Agent",admin_id,None,"GrevMind Agent","{}",json.dumps({"description":"Private administrator staging agent; persistent memory only"}),now,now,1))
    # Exercise the INSTALLED access-control code for every existing account.
    access_test="""import asyncio,json,sys
from fastapi import HTTPException
from open_webui.models.models import Models
from open_webui.models.users import Users
from open_webui.utils.access_control import check_model_access
import open_webui.config as cfg
import open_webui.env as env
async def main():
 for module in (cfg,env):
  for setting in ('BYPASS_MODEL_ACCESS_CONTROL','ENABLE_OPENAI_API_PASSTHROUGH'):
   if getattr(module,setting,False):raise RuntimeError('Unsafe access bypass enabled: '+setting)
 model=await Models.get_model_by_id('GrevMind-Agent')
 if model is None:raise RuntimeError('Private agent model missing')
 accounts=json.load(sys.stdin)
 for uid,role in accounts:
  user=await Users.get_user_by_id(uid)
  try:
   await check_model_access(user,model)
   allowed=True
  except HTTPException as e:
   if e.status_code!=403:raise
   allowed=False
  if allowed!=(role=='admin'):raise RuntimeError('Account access isolation failed')
 print('PASS: installed model-access enforcement allows administrator and rejects other accounts')
asyncio.run(main())
"""
    run("docker","exec","-i","grevmind-web","python","-c",access_test,input=json.dumps(accounts),text=True)
    report["tests"].append("installed model access allows administrator and rejects every other existing account")
    changes={"openai.enable":True,"openai.api_base_urls":["http://grevmind-agent:8642/v1"],"openai.api_keys":[key],
       "openai.api_configs":{}}
    prior={}
    with sqlite3.connect(B/"memory/webui.db") as db:
        for k in changes:
            row=db.execute("select value from config where key=?",(k,)).fetchone()
            if row is None:raise RuntimeError("Missing installed configuration key: "+k)
            prior[k]=json.loads(row[0])
        # Avoid overwriting an existing configured model provider.
        urls=prior["openai.api_base_urls"]
        if prior["openai.enable"] and any(u and "api.openai.com" not in u for u in urls):raise RuntimeError("Existing provider requires a merge, not replacement")
    save_json(B/"config/agent-connection-before.json",prior)
    run("docker","stop","--time","20","grevmind-web")
    try:
        with sqlite3.connect(B/"memory/webui.db") as db:
            for k,v in changes.items():db.execute("update config set value=?,updated_at=? where key=?",(json.dumps(v),int(time.time()),k))
    finally:run("docker","start","grevmind-web")
    report["connected"]=True;report["outcome"]="Agent connected. Refresh model picker and select GrevMind-Agent. Original grevmind model remains available."
    print(report["outcome"],flush=True)
except BaseException as e:
    report["error"]=(str(e).replace(key,"[REDACTED]") if key else str(e))[-3000:]
    report["outcome"]="Integration did not complete; original chat remains available."
    if compose.exists():
        if not report["connected"]:subprocess.run(["docker","stop","--time","10","grevmind-agent"],capture_output=True,timeout=30)
        logs=subprocess.run(["docker","logs","--tail","100","grevmind-agent"],capture_output=True,text=True,timeout=30)
        text=logs.stdout+logs.stderr
        if key:text=text.replace(key,"[REDACTED]")
        p=B/"logs/agent-stage-diagnostics.txt";p.write_text(text);os.chmod(p,0o600);os.chown(p,999,1000)
    print(report["error"],flush=True)
    raise
finally:
    save_json(B/"logs/agent-stage-report.json",report)
