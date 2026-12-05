#!/usr/bin/env python3
"""Test installed Ollama images on the P2000 and migrate only after verified GPU inference."""
import json,os,pathlib,subprocess,time,datetime
BASE=pathlib.Path("/media/SSD-SanDisk/GrevMind")
REPORT={"tests":[]}
if os.geteuid()!=0:raise SystemExit("Run with sudo python3")
if not os.path.ismount("/media/SSD-SanDisk"):raise SystemExit("SSD missing")
def cmd(*args,timeout=30,check=True):
    return subprocess.run(args,capture_output=True,text=True,timeout=timeout,check=check)
def inspect(name):return json.loads(cmd("docker","inspect",name).stdout)[0]
def request(host,path,payload=None,timeout=120):
    # A pure HTTP request from the existing web container. No keys or secrets printed.
    code="""import json,sys,urllib.request
x=json.load(sys.stdin)
r=urllib.request.Request(x['url'],data=json.dumps(x['payload']).encode() if x['payload'] is not None else None,headers={'Content-Type':'application/json'})
with urllib.request.urlopen(r,timeout=x['timeout']) as response:
 print(response.read().decode())
"""
    r=subprocess.run(["docker","exec","-i","grevmind-web","python","-c",code],
        input=json.dumps({"url":"http://"+host+":11434"+path,"payload":payload,"timeout":timeout}),
        text=True,capture_output=True,timeout=timeout+15)
    if r.returncode:raise RuntimeError("HTTP model test failed: "+r.stderr[-1800:])
    return json.loads(r.stdout)
def benchmark(host,label):
    start=time.monotonic()
    result=request(host,"/api/chat",{"model":"grevmind:latest","messages":[{"role":"user","content":"Reply with one short sentence: hello Grev."}],
        "stream":False,"keep_alive":"30s","options":{"num_ctx":2048,"num_predict":32,"temperature":0}},timeout=120)
    models=request(host,"/api/ps").get("models",[])
    match=[m for m in models if m.get("name") in ("grevmind:latest","grevmind") or m.get("model") in ("grevmind:latest","grevmind")]
    vram=max((m.get("size_vram",0) for m in match),default=0)
    count=result.get("eval_count",0);duration=result.get("eval_duration",0)/1e9
    item={"label":label,"elapsed_seconds":round(time.monotonic()-start,2),"vram_bytes":vram,
          "generated_tokens":count,"tokens_per_second":round(count/duration,2) if duration else None,
          "reply":result.get("message",{}).get("content",""),"done":result.get("done")}
    REPORT["tests"].append(item);print(json.dumps(item),flush=True)
    if not result.get("done") or not item["reply"]:raise RuntimeError("Model returned no completed response")
    return vram>0
stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
reportfile=BASE/"logs"/("gpu-repair-"+stamp+".json")
def save():
    fd=os.open(reportfile,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,"w") as f:json.dump(REPORT,f,indent=2)
    os.chown(reportfile,999,1000)
current=inspect("grevmind-ollama")
REPORT["original_image"]=current["Image"]
REPORT["current_runtime"]=current.get("HostConfig",{}).get("Runtime")
REPORT["current_version"]=cmd("docker","exec","grevmind-ollama","ollama","--version").stdout.strip()
REPORT["gpu_inside_container"]=cmd("docker","exec","grevmind-ollama","nvidia-smi","--query-gpu=name,driver_version","--format=csv,noheader",check=False).stdout.strip()
REPORT["libraries"]=cmd("docker","exec","grevmind-ollama","sh","-c","ls -d /usr/lib/ollama/cuda* /usr/lib/ollama/*cuda* 2>/dev/null",check=False).stdout.strip()
print("Checking current model service...",flush=True)
try:
    if benchmark("ollama","current"):
        REPORT["outcome"]="Current service already uses GPU; no deployment change."
        save();print(REPORT["outcome"]);raise SystemExit(0)
except RuntimeError as e:REPORT["baseline_error"]=str(e)
gpu=cmd("nvidia-smi","--query-gpu=uuid","--format=csv,noheader").stdout.strip().splitlines()[0]
candidates=[("current image with explicit NVIDIA runtime",current["Image"])]
try:
    legacy=inspect("ollama")["Image"]
    if legacy!=current["Image"]:candidates.append(("existing app-store image",legacy))
except Exception:pass
testname="grevmind-gpu-check"
if cmd("docker","inspect",testname,check=False).returncode==0:
    raise SystemExit("A prior GPU test container exists; inspect it before retrying")
selected=None
try:
    for label,image in candidates:
        # Unload only GrevMind's idle baseline model, never another app's model.
        request("ollama","/api/generate",{"model":"grevmind:latest","keep_alive":0},timeout=30)
        print("Testing "+label+" (no image download)...",flush=True)
        cmd("docker","run","-d","--name",testname,"--network","grevmind_default","--runtime","nvidia",
            "--gpus","device="+gpu,"--cpus","2","--memory","6g",
            "--mount","type=bind,src="+str(BASE/"models")+",dst=/root/.ollama,readonly",
            "-e","OLLAMA_NUM_PARALLEL=1","-e","OLLAMA_MAX_LOADED_MODELS=1",
            "-e","OLLAMA_CONTEXT_LENGTH=2048","-e","OLLAMA_KEEP_ALIVE=30s",image)
        try:
            for attempt in range(30):
                if cmd("docker","exec",testname,"ollama","list",check=False).returncode==0:break
                time.sleep(1)
            if benchmark(testname,label):
                selected=image;REPORT["selected_reason"]=label
                REPORT["gpu_processes"]=cmd("nvidia-smi","--query-compute-apps=process_name,used_memory","--format=csv,noheader",check=False).stdout.strip()
                break
        except (RuntimeError,subprocess.SubprocessError,ValueError) as e:
            REPORT["tests"].append({"label":label,"error":str(e)[-1800:]})
            print("Candidate did not pass; preserving current deployment.",flush=True)
        finally:
            cmd("docker","rm","-f",testname,check=False)
    if not selected:
        REPORT["outcome"]="No installed image passed GPU inference. No deployment changes made."
        save();raise SystemExit(REPORT["outcome"])
    print("GPU inference confirmed. Saving rollback files...",flush=True)
    envpath=BASE/"code/.env";composepath=BASE/"code/compose.yaml"
    env=envpath.read_text();compose=composepath.read_text()
    snapshot=BASE/"config"/("gpu-rollback-"+stamp);snapshot.mkdir(mode=0o700);os.chown(snapshot,999,1000)
    for name,text in ((".env",env),("compose.yaml",compose)):
        p=snapshot/name;p.write_text(text);os.chmod(p,0o600);os.chown(p,999,1000)
    envlines=env.splitlines()
    if not any(x.startswith("OLLAMA_IMAGE=") for x in envlines):raise RuntimeError("Missing image setting")
    updated_env="\n".join("OLLAMA_IMAGE="+selected if x.startswith("OLLAMA_IMAGE=") else x for x in envlines)+"\n"
    marker="    container_name: grevmind-ollama\n"
    if marker not in compose:raise RuntimeError("Unexpected Compose structure")
    if "    runtime: nvidia\n" not in compose:compose=compose.replace(marker,marker+"    runtime: nvidia\n",1)
    REPORT["rollback_directory"]=str(snapshot)
    dc=["docker","compose","--project-directory",str(BASE/"code"),"-f",str(composepath)]
    try:
        envpath.write_text(updated_env);composepath.write_text(compose)
        run=cmd(*dc,"config","-q")
        cmd(*dc,"up","-d","--no-deps","--pull","never","ollama",timeout=90)
        for attempt in range(30):
            if cmd("docker","exec","grevmind-ollama","ollama","list",check=False).returncode==0:break
            time.sleep(1)
        if not benchmark("ollama","deployed GPU verification"):raise RuntimeError("Deployed service did not use GPU")
        REPORT["outcome"]="GPU inference verified on deployed GrevMind model service."
        REPORT["selected_image"]=selected
    except BaseException:
        envpath.write_text(env);composepath.write_text((snapshot/"compose.yaml").read_text())
        cmd(*dc,"up","-d","--no-deps","--pull","never","ollama",timeout=90,check=False)
        REPORT["outcome"]="Deployment verification failed; original files restored and rollback requested."
        raise
finally:
    save()
print(REPORT["outcome"],flush=True)
print("Report saved privately: "+str(reportfile))
