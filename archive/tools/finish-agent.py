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
    if not state.is_dir() or not env.exists() or not compose.exists():raise RuntimeError("Staged profile missing")
    key=env.read_text().strip().split("=",1)[1]
    with sqlite3.connect(B/"memory/webui.db") as db:
        accounts=db.execute("select id,role from user").fetchall()
    admins=[uid for uid,role in accounts if role=="admin"]
    if len(admins)!=1:raise RuntimeError("Expected one administrator; ordinary user accounts are allowed")
    admin_id=admins[0]
    report["access_scope"]="administrator only during staging; other users require isolated profiles before release"
    # Actual memory writes were already verified through the private API.
    user_memory=state/"memories/USER.md"
    if not user_memory.exists() or "P2000" not in user_memory.read_text():
        raise RuntimeError("Expected verified hardware memory is missing")
    with sqlite3.connect(state/"state.db") as db:
        tool_results=[json.loads(r[0]) for r in db.execute("select content from messages where role='tool' and tool_name='memory'") if r[0]]
    if not any(r.get("success") and any("P2000" in e for e in r.get("entries",[])) for r in tool_results):
        raise RuntimeError("No successful memory-tool result proves the stored hardware fact")
    print("Verified actual memory-tool success. Restarting only the isolated agent...",flush=True)
    dc=["docker","compose","-f",str(compose)]
    run(*dc,"restart","agent")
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
    response=chat("What is your name? Reply with your name only.")
    reply=response.get("choices",[{}])[0].get("message",{}).get("content","")
    report["reply"]=reply
    if "grevmind" not in reply.lower():raise RuntimeError("Agent identity test failed")
    report["tests"].append("GrevMind identity response")
    print("Testing fresh-session hardware recall after restart...",flush=True)
    result=chat("Using my saved hardware profile, what exact GPU and VRAM capacity does my server have? Answer in one short sentence.")
    recalled=result.get("choices",[{}])[0].get("message",{}).get("content","")
    report["recall_reply"]=recalled
    print("Recall response: "+recalled,flush=True)
    if "p2000" not in recalled.lower() or "5" not in recalled:
        raise RuntimeError("Hardware memory recall after restart failed")
    report["tests"].append("successful real memory write, durable file, and fresh-session hardware recall after restart")
    print("Agent tests passed. Backing up chats before connecting...",flush=True)
    run("/usr/bin/python3",str(B/"code/tools/backup.py"),user=999,group=1000,extra_groups=[1000])
    # Register an owner-only model before adding its provider. Other accounts are preserved.
    with sqlite3.connect(B/"memory/webui.db") as db:
        existing=db.execute("select user_id,base_model_id from model where id=?",("GrevMind-Agent",)).fetchone()
        if existing and (existing[0]!=admin_id or existing[1] is not None):
            raise RuntimeError("Existing agent model has unexpected ownership or routing")
        if db.execute("select 1 from access_grant where resource_type='model' and resource_id=?",("GrevMind-Agent",)).fetchone():
            raise RuntimeError("Agent staging model has sharing grants; inspect before proceeding")
        now=int(time.time())
        db.execute("insert or ignore into model (id,user_id,base_model_id,name,params,meta,updated_at,created_at,is_active) values (?,?,?,?,?,?,?,?,?)",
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
        # Leave the authenticated, unconnected private backend available for diagnosis.
        # This does not add a provider or give the model any additional tools.
        if any(reason in str(e) for reason in ("Unexpected enabled tools","API accepted unauthenticated")):
            subprocess.run(["docker","stop","--time","10","grevmind-agent"],capture_output=True,timeout=30)
        logs=subprocess.run(["docker","logs","--tail","100","grevmind-agent"],capture_output=True,text=True,timeout=30)
        text=logs.stdout+logs.stderr
        if key:text=text.replace(key,"[REDACTED]")
        p=B/"logs/agent-stage-diagnostics.txt";p.write_text(text);os.chmod(p,0o600);os.chown(p,999,1000)
    print(report["error"],flush=True)
    raise
finally:
    save_json(B/"logs/agent-stage-report.json",report)
