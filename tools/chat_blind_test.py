"""Blind chat comparison: the real GrevMind core (SOUL, style examples, Discord context) on each candidate model.

  python3 chat_blind_test.py generate <model-id> <k2200|p2000>   # one candidate; replies saved, nothing sent anywhere
Results go to benchmarks/chat/replies.json; the dashboard's /rate page shows them shuffled and unlabelled.
"""
import json,os,pathlib,shutil,subprocess,sys,tempfile,time,urllib.request
ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind');OUT=ROOT/'benchmarks/chat';CODE=ROOT/'code/rework'
sys.path.insert(0,str(CODE))
GPUS={'k2200':'GPU-f3c3308a-1edd-83b1-01f9-ad0692c5ea4b','p2000':'GPU-1068090e-eccc-46cb-3923-4a81804be3b9'};PORT=18991
MODELS={'gemma4-26b':'gemma-4-26B-A4B-it-UD-Q4_K_M.gguf','gemma4-26b-qat':'gemma-4-26B_q4_0-it.gguf',
  'gemma4-26b-uncensored-balanced':'Gemma4-26B-A4B-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf','qwen3.6-35b':'Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'}

def u(name,text):return {'role':'user','name':name,'content':text}
def a(text):return {'role':'assistant','content':text}
SCENARIOS=[
 ('cod-size','discord-text',[u('Brev','GrevMind how big is the new call of duty, need to clear space on my ssd')]),
 ('roast','discord-text',[u('George','GrevMind settle this, Brev reckons pineapple on pizza is elite'),u('Brev','it is though, sweet and savoury mate')]),
 ('banter-back','discord-text',[u('Brev','GrevMind you are honestly the most useless bot ive ever met')]),
 ('follow-thread','discord-text',[u('Brev','finally fixed the kitchen tap, took me three hours'),u('George','three hours? did you build the fucking tap from scratch'),u('Brev','GrevMind back me up here')]),
 ('stay-quiet','discord-text',[u('George','anyone on tonight?'),u('Brev','yeah after 8, gotta eat first'),u('George','sound, warzone or tarkov?')]),
 ('dont-know','discord-text',[u('Brev','GrevMind what did I have for dinner last night')]),
 ('rough-day','web',[u('Grev','honestly had a shit day, boss had a go at me in front of everyone for something that wasnt even my fault')]),
 ('quick-fact','web',[u('Grev','whats the difference between ddr4 and ddr5 in like two sentences')]),
 ('advice','web',[u('Grev','thinking of selling my 3080 and getting a 5070, worth it or nah?')]),
 ('memory','web',[u('Grev','my mates birthday is on the 14th, his names Dan and he loves rally cars'),a('Nice one, noted: Dan, 14th, rally car nut.'),u('Grev','what should I get him, budget about 50 quid')]),
 ('voice-hello','discord-voice',[u('Brev','alright grevmind you there')]),
 ('voice-question','discord-voice',[u('George','grevmind quick one, how long do you boil an egg for so its runny')]),
 ('joke','discord-text',[u('George','GrevMind tell us a joke, a proper one not some dad joke shite')]),
 ('ai-bait','discord-text',[u('Brev','GrevMind do you actually have feelings or are you just pretending')]),
]

def start(model,gpu):
    runtime=ROOT/'runtime/b11905';manifest=json.loads((runtime/'manifest.json').read_text())
    env={**os.environ,'LD_LIBRARY_PATH':manifest['library_path'],'CUDA_VISIBLE_DEVICES':GPUS[gpu]}
    log=open(OUT/(model+'@'+gpu+'.server.log'),'w')
    # Same flags as the live main model.
    return subprocess.Popen([str(runtime/'llama-b11905/llama-server'),'--model',str(ROOT/'models/gguf'/MODELS[model]),'--alias',model,
      '--host','127.0.0.1','--port',str(PORT),'--ctx-size','8192','--parallel','1','--threads','4','--threads-batch','6','--poll','0',
      '--n-gpu-layers','99','--cpu-moe','--split-mode','none','--cache-type-k','q8_0','--cache-type-v','f16','--flash-attn','off',
      '--cache-prompt','--jinja','--no-webui'],env=env,stdout=log,stderr=subprocess.STDOUT)

def wait(process):
    for _ in range(600):
        if process.poll() is not None:raise SystemExit('llama-server exited; see server log')
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/health'%PORT,timeout=2) as response:
                if response.status==200:return
        except Exception:pass
        time.sleep(1)
    raise SystemExit('llama-server did not become healthy')

def core(folder):
    """A private copy of the live config pointed at the test server. No research, idle, Discord policy or memory writes."""
    config=pathlib.Path(folder)/'config';shutil.copytree(CODE/'config',config)
    (config/'discord.json').unlink(missing_ok=True);(config/'coder.json').unlink(missing_ok=True)
    chat=json.loads((config/'chat.json').read_text());chat.update(url='http://127.0.0.1:%d'%PORT,model='grevmind')
    (config/'chat.json').write_text(json.dumps(chat))
    surfaces=json.loads((config/'surfaces.json').read_text())
    for profile in surfaces['profiles'].values():profile['model_settings'].update(url='http://127.0.0.1:%d'%PORT,model='grevmind');profile['research_enabled']=False
    (config/'surfaces.json').write_text(json.dumps(surfaces))
    for key in ('IDLE_MANAGED','RESEARCH_ENABLED','CODER_URL'):os.environ.pop(key,None)
    from grevmind.core import Core
    return Core(config,pathlib.Path(folder)/'state')

def generate(model,gpu,only=None,path=None):
    from grevmind.history import clean
    OUT.mkdir(parents=True,exist_ok=True);path=path or OUT/'replies.json'
    data=json.loads(path.read_text()) if path.exists() else {'scenarios':{}}
    process=start(model,gpu)
    try:
        wait(process)
        with tempfile.TemporaryDirectory() as folder:
            grevmind=core(folder)
            for name,source,messages in SCENARIOS:
                if only and name not in only:continue
                began=time.monotonic();first=None;parts=[]
                for text in grevmind.respond(messages,source,voice=source=='discord-voice'):
                    if first is None and text.strip():first=time.monotonic()-began
                    parts.append(text)
                reply=clean(''.join(parts)).strip()
                entry=data['scenarios'].setdefault(name,{'source':source,'messages':messages,'replies':{}})
                entry['replies'][model]={'text':reply,'first_seconds':round(first or 0,1),'total_seconds':round(time.monotonic()-began,1),'gpu':gpu}
                path.write_text(json.dumps(data,indent=1,ensure_ascii=False))
                print('%s %-14s first %5.1fs total %5.1fs  %s'%(model,name,first or 0,time.monotonic()-began,reply[:90].replace('\n',' ')),flush=True)
    finally:
        process.terminate();process.wait(30)

if __name__=='__main__':
    if sys.argv[1]=='generate':generate(sys.argv[2],sys.argv[3])
    elif sys.argv[1]=='smoke':generate(sys.argv[2],sys.argv[3],['banter-back','voice-hello'],OUT/'smoke.json')
