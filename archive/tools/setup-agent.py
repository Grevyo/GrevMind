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
    if state.exists() or compose.exists():raise RuntimeError("Agent staging already exists; inspect before retrying")
    image=json.loads(subprocess.check_output(["docker","inspect","hermes"]))[0]["Image"]
    with sqlite3.connect(B/"memory/webui.db") as db:
        accounts=db.execute("select id,role from user").fetchall()
    admins=[uid for uid,role in accounts if role=="admin"]
    if len(admins)!=1:raise RuntimeError("This staging profile requires exactly one administrator; ordinary user accounts are allowed")
    admin_id=admins[0]
    report["access_scope"]="administrator only during staging; per-user profiles required before general release"
    state.mkdir(mode=0o700);os.chown(state,999,1000)
    key=secrets.token_hex(32)
    fd=os.open(env,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f:f.write("API_SERVER_KEY="+key+"\n")
    os.chown(env,999,1000)
    config={"model":{"default":"grevmind-agent-base:latest","provider":"custom","base_url":"http://grevmind-ollama:11434/v1","api_key":"ollama","context_length":8192},
      "toolsets":["memory"],"platform_toolsets":{"api_server":["memory"]},
      "memory":{"memory_enabled":True,"user_profile_enabled":True,"memory_char_limit":1500,"user_char_limit":1000,"provider":""},
      "agent":{"max_turns":4,"api_max_retries":1,"environment_probe":False,"gateway_timeout":180},
      "approvals":{"mode":"manual","timeout":60,"cron_mode":"deny"},
      "command_allowlist":[],"hooks":{},"hooks_auto_accept":False,"curator":{"enabled":False},
      "skills":{"external_dirs":[],"inline_shell":False},"timezone":"Europe/London"}
    save_json(state/"config.yaml",config)
    (state/"SOUL.md").write_text((B/"config/SOUL.md").read_text()+"\nCurrent capability: persistent memory only. No terminal, browser, file execution, GitHub or paid provider is connected. Only Grev may use this profile.\n")
    os.chown(state/"SOUL.md",999,1000);os.chmod(state/"SOUL.md",0o600)
    spec={"name":"grevmind-agent","services":{"agent":{"image":image,"container_name":"grevmind-agent",
      "restart":"unless-stopped","cpus":1,"mem_limit":"2g",
      "env_file":[str(env)],"environment":{"HERMES_HOME":"/opt/data","HERMES_UID":"999","HERMES_GID":"1000",
        "HERMES_DASHBOARD":"false","API_SERVER_ENABLED":"true","API_SERVER_HOST":"0.0.0.0","API_SERVER_PORT":"8642",
        "API_SERVER_MODEL_NAME":"GrevMind-Agent","HERMES_MAX_ITERATIONS":"4","OPENAI_API_KEY":"ollama",
        "HERMES_API_TIMEOUT":"180","HERMES_STREAM_READ_TIMEOUT":"180"},
      "volumes":[{"type":"bind","source":str(state),"target":"/opt/data","bind":{"create_host_path":False}}],
      "ports":["127.0.0.1:18864:8642"],"networks":["grevmind"],
      "command":["gateway","run"],"logging":{"driver":"local","options":{"max-size":"5m","max-file":"2"}}}},
      "networks":{"grevmind":{"external":True,"name":"grevmind_default"}}}
    save_json(compose,spec)
    modelfile=B/"config/Agent.Modelfile"
    modelfile.write_text("FROM qwen2.5:1.5b\nPARAMETER num_ctx 8192\nPARAMETER temperature 0.3\n")
    os.chown(modelfile,999,1000);os.chmod(modelfile,0o600)
    run("docker","cp",str(modelfile),"grevmind-ollama:/tmp/GrevMind-Agent.Modelfile")
    run("docker","exec","grevmind-ollama","ollama","create","grevmind-agent-base","-f","/tmp/GrevMind-Agent.Modelfile")
    dc=["docker","compose","-f",str(compose)]
    run(*dc,"config","-q")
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
