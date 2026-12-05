#!/usr/bin/env python3
"""Connect local speech to existing Open WebUI, preserving settings and chat data."""
import importlib.util,json,os,pathlib,sqlite3,subprocess,time
base=pathlib.Path("/media/SSD-SanDisk/GrevMind")
if os.geteuid()!=0:raise SystemExit("Run with sudo python3")
if not os.path.ismount("/media/SSD-SanDisk"):raise SystemExit("SSD missing")
def run(*a,**kw):return subprocess.run(a,check=True,**kw)
run("docker","exec","grevmind-web","python","-c","import faster_whisper",stdout=subprocess.DEVNULL)
key=(base/"config/voice-api.env").read_text().strip().split("=",1)[1]
db=base/"memory/webui.db"
updates={"audio.tts.engine":"openai","audio.tts.openai.api_base_url":"http://grevmind-voice-api:8000/v1",
"audio.tts.openai.api_key":key,"audio.tts.openai.params":{"response_format":"mp3"},
"audio.tts.model":"piper","audio.tts.voice":"alan","audio.stt.engine":"",
"audio.stt.whisper_model":"base.en","audio.realtime.enabled":False}
snapshot=base/"config/audio-settings-before.json"
if snapshot.exists():raise SystemExit("Audio settings snapshot already exists; inspect before retrying")
print("Backing up current conversations...",flush=True)
run("/usr/bin/python3",str(base/"code/tools/backup.py"),user=999,group=1000,extra_groups=[1000])
print("Briefly stopping only GrevMind web to update audio settings...",flush=True)
run("docker","stop","--time","20","grevmind-web",stdout=subprocess.DEVNULL)
try:
    with sqlite3.connect(db) as c:
        prior={}
        for k in updates:
            row=c.execute("select value from config where key=?",(k,)).fetchone()
            if row is None:raise RuntimeError("Installed audio setting missing: "+k)
            prior[k]=json.loads(row[0])
        fd=os.open(snapshot,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"w") as f:json.dump(prior,f,indent=2)
        os.chown(snapshot,999,1000)
        for k,v in updates.items():
            c.execute("update config set value=?,updated_at=? where key=?",(json.dumps(v),int(time.time()),k))
finally:
    run("docker","start","grevmind-web",stdout=subprocess.DEVNULL)
print("Audio settings saved. Testing service access from the web container...",flush=True)
test="""import json,sys,urllib.request
key=sys.stdin.read().strip()
req=urllib.request.Request('http://grevmind-voice-api:8000/v1/audio/speech',data=json.dumps({'model':'piper','voice':'alan','input':'GrevMind can now reach its speech service.'}).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
with urllib.request.urlopen(req,timeout=90) as r:
 data=r.read()
 assert r.status==200 and len(data)>1000
 print('PASS: web container to Piper speech API; MP3 bytes='+str(len(data)))
"""
run("docker","exec","-i","grevmind-web","python","-c",test,input=key,text=True)
print("Testing Faster Whisper on CPU with two threads. First run downloads its small English model...",flush=True)
run("docker","cp",str(base/"logs/voice-test.wav"),"grevmind-web:/tmp/grevmind-voice-test.wav",stdout=subprocess.DEVNULL)
stt="""from faster_whisper import WhisperModel
import pathlib,json,time
start=time.monotonic()
model=WhisperModel('base.en',device='cpu',compute_type='int8',cpu_threads=2,num_workers=1,download_root='/app/backend/data/cache/whisper/models')
segments,info=model.transcribe('/tmp/grevmind-voice-test.wav',language='en',beam_size=1)
text=' '.join(s.text.strip() for s in segments)
if not text.strip():raise RuntimeError('No transcription returned')
result={'transcription':text,'seconds_including_model_load':round(time.monotonic()-start,2),'engine':'faster-whisper','device':'cpu','compute_type':'int8','cpu_threads':2}
pathlib.Path('/app/backend/data/voice-transcription-test.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
pathlib.Path('/tmp/grevmind-voice-test.wav').unlink(missing_ok=True)
"""
run("docker","exec","grevmind-web","python","-c",stt)
print("Local speech settings configured and service tests passed.")
print("Create your own admin account. Full browser voice/session testing is still required.")
