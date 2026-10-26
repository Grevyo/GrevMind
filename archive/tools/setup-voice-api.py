#!/usr/bin/env python3
"""Deploy only GrevMind's speech adapter and save inspectable Open WebUI source."""
import json,os,pathlib,secrets,subprocess
base=pathlib.Path("/media/SSD-SanDisk/GrevMind")
if os.geteuid()!=0:raise SystemExit("Run with sudo python3")
if not os.path.ismount("/media/SSD-SanDisk"):raise SystemExit("SSD is not mounted")
def run(*args,**kw):return subprocess.run(args,check=True,**kw)
image=json.loads(subprocess.check_output(["docker","inspect","grevmind-web"]))[0]["Image"]
run("docker","exec","grevmind-web","ffmpeg","-version",stdout=subprocess.DEVNULL)
config=base/"config/voice-api.env"
if not config.exists():
    fd=os.open(config,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w") as f:f.write("TTS_API_KEY="+secrets.token_hex(32)+"\n")
    os.chown(config,999,1000)
compose=base/"code/voice-api.compose.json"
if compose.exists():raise SystemExit("Adapter deployment already exists; inspect before changing")
spec={"name":"grevmind-voice-api","services":{"voice-api":{
    "image":image,"container_name":"grevmind-voice-api","user":"999:1000",
    "entrypoint":["python","-B","/grevmind/voice_adapter.py"],"restart":"unless-stopped",
    "cpus":1,"mem_limit":"256m","read_only":True,"cap_drop":["ALL"],
    "security_opt":["no-new-privileges:true"],"pids_limit":64,
    "env_file":[str(config)],"environment":{"PYTHONDONTWRITEBYTECODE":"1"},
    "volumes":[{"type":"bind","source":str(base/"code/tools/voice_adapter.py"),"target":"/grevmind/voice_adapter.py","read_only":True,"bind":{"create_host_path":False}}],
    "ports":["127.0.0.1:18872:8000"],"networks":["grevmind"],
    "healthcheck":{"test":["CMD","python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=5)"],"interval":"30s","timeout":"10s","retries":3},
    "logging":{"driver":"local","options":{"max-size":"5m","max-file":"2"}}
}},"networks":{"grevmind":{"external":True,"name":"grevmind_default"}}}
compose.write_text(json.dumps(spec,indent=2));os.chown(compose,999,1000);os.chmod(compose,0o600)
run("docker","compose","-f",str(compose),"config","-q")
run("docker","compose","-f",str(compose),"up","-d")
# Read actual installed source so configuration does not rely on different releases.
for rel in ("routers/audio.py","config.py"):
    dest=base/"code/vendor-inspect"/("webui_"+rel.replace("/","_"))
    result=subprocess.run(["docker","cp","grevmind-web:/app/backend/open_webui/"+rel,str(dest)],capture_output=True)
    if result.returncode==0:os.chown(dest,999,1000);os.chmod(dest,0o600)
run("docker","compose","-f",str(compose),"ps")
print("Speech adapter started. API key stays private in config/voice-api.env.")
print("No chat configuration or existing container was changed.")
