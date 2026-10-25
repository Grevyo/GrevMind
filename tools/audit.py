#!/usr/bin/env python3
"""Read-only metadata audit. Never emits Docker environment values or log lines."""
import json, subprocess
def run(args):
    r = subprocess.run(args, capture_output=True, text=True, timeout=45)
    return r.returncode,r.stdout
names=["hermes","openclaw","big-bear-linuxserver-piper-app-1","grevmind-web","grevmind-ollama","ollama"]
for name in names:
    rc,out=run(["docker","inspect",name])
    if rc:
        print(json.dumps({"name":name,"inspect":"unavailable"})); continue
    d=json.loads(out)[0]; h=d.get("HostConfig",{});c=d.get("Config",{});s=d.get("State",{})
    report={"name":name,"image":c.get("Image"),"image_id":d.get("Image"),
      "status":s.get("Status"),"restarts":d.get("RestartCount"),"health":s.get("Health",{}).get("Status"),
      "user":c.get("User"),"ports":d.get("NetworkSettings",{}).get("Ports"),
      "mounts":[{"source":m.get("Source"),"target":m.get("Destination"),"rw":m.get("RW")} for m in d.get("Mounts",[])],
      "env_keys":[x.split("=",1)[0] for x in c.get("Env",[])],
      "privileged":h.get("Privileged"),"network":h.get("NetworkMode"),
      "devices":h.get("DeviceRequests"),"memory_limit":h.get("Memory"),"nano_cpus":h.get("NanoCpus")}
    print(json.dumps(report))
rc,out=run(["docker","stats","--no-stream","--format","{{.Name}}|{{.CPUPerc}}|{{.MemUsage}}"])
print("RESOURCE_STATS");print(out)
code = r"""
import os,pathlib,json,importlib.util
for key in ('HERMES_HOME','HERMES_UID','HERMES_GID','API_SERVER_ENABLED','API_SERVER_HOST','API_SERVER_PORT','HERMES_MODEL','OPENAI_BASE_URL','OLLAMA_HOST'):
 v=os.environ.get(key)
 if v is not None:
  if '://' in v:
   from urllib.parse import urlsplit
   u=urlsplit(v);v=u.scheme+'://'+str(u.hostname)+(':'+str(u.port) if u.port else '')+u.path
  print(key+'='+v)
print('API_SERVER_KEY_SET='+str(bool(os.environ.get('API_SERVER_KEY'))))
for root in ('/opt/data','/root/.hermes','/home/hermes/.hermes','/opt/hermes'):
 p=pathlib.Path(root)
 if p.exists(): print('FILES '+root+' '+json.dumps([x.name for x in p.iterdir()][:60]))
for root in ('/opt/data','/root/.hermes','/home/hermes/.hermes'):
 p=pathlib.Path(root)/'config.yaml'
 if not p.exists():continue
 try:
  import yaml
  cfg=yaml.safe_load(p.read_text()) or {}
  m=cfg.get('model',{})
  if isinstance(m,dict):
   from urllib.parse import urlsplit
   b=m.get('base_url','');u=urlsplit(b)
   print('MODEL '+json.dumps({'default':m.get('default'),'provider':m.get('provider'),'base_host':u.hostname,'context_length':m.get('context_length')}))
  print('CONFIG_KEYS '+json.dumps(list(cfg)))
 except Exception as e: print('CONFIG_INSPECT_ERROR '+type(e).__name__)
"""
rc,out=run(["docker","exec","hermes","python","-c",code])
print("HERMES_RUNTIME",rc);print(out)
