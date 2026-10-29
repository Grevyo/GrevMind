"""Head-to-head coder benchmark on the spare GPU (K2200), experts in RAM. Leaves Gemma alone.

  python3 benchmark_coders.py generate <model-id> <k2200|p2000> [task,task]   # runs the model, saves its answers (no code is executed)
  python3 benchmark_coders.py grade                 # runs saved answers + tests in sandbox_run (needs Grev's OK)
"""
import json,os,pathlib,re,subprocess,sys,time,urllib.request
sys.path.insert(0,str(pathlib.Path(__file__).parent))
from coder_tasks import TASKS

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind');OUT=ROOT/'benchmarks/coders'
GPUS={'k2200':'GPU-f3c3308a-1edd-83b1-01f9-ad0692c5ea4b','p2000':'GPU-1068090e-eccc-46cb-3923-4a81804be3b9'};PORT=18990
MODELS={
 'gemma4-26b-baseline':{'file':'gemma-4-26B-A4B-it-UD-Q4_K_M.gguf','sampling':{'temperature':1.0,'top_p':0.95,'top_k':64}},
 'qwen3-coder-next':{'file':'Qwen3-Coder-Next-UD-Q6_K_XL-00001-of-00003.gguf','sampling':{'temperature':1.0,'top_p':0.95,'top_k':40,'min_p':0.01}},
 'gpt-oss-120b':{'file':'gpt-oss-120b-F16.gguf','sampling':{'temperature':1.0,'top_p':1.0,'top_k':0},
   'extra':{'chat_template_kwargs':{'reasoning_effort':'high'}}},
}
SYSTEM='You are an expert Python 3 engineer. Reply with one complete ```python code block containing only the requested definitions and any imports they need. No tests, no example usage.'

def start(model,gpu):
    runtime=ROOT/'runtime/b11905';manifest=json.loads((runtime/'manifest.json').read_text())
    env={**os.environ,'LD_LIBRARY_PATH':manifest['library_path'],'CUDA_VISIBLE_DEVICES':GPUS[gpu]}
    log=open(OUT/(model+'@'+gpu+'.server.log'),'w')
    return subprocess.Popen([str(runtime/'llama-b11905/llama-server'),'--model',str(ROOT/'models/gguf'/MODELS[model]['file']),
      '--host','127.0.0.1','--port',str(PORT),'--ctx-size',os.environ.get('CODER_CTX','32768'),'--parallel','1',
      '--threads','4','--threads-batch','4','--n-gpu-layers','99','--cpu-moe','--cache-type-k','q8_0','--cache-type-v','q8_0',
      '--flash-attn','on','--jinja','--no-webui'],env=env,stdout=log,stderr=subprocess.STDOUT)

def post(path,body,timeout=3600):
    request=urllib.request.Request('http://127.0.0.1:%d%s'%(PORT,path),json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=timeout) as response:return json.load(response)

def wait(process):
    for _ in range(600):
        if process.poll() is not None:raise SystemExit('llama-server exited; see server log')
        try:
            with urllib.request.urlopen('http://127.0.0.1:%d/health'%PORT,timeout=2) as response:
                if response.status==200:return
        except Exception:pass
        time.sleep(1)
    raise SystemExit('llama-server did not become healthy')

def extract(text):
    blocks=re.findall(r'```(?:python|py)?\s*\n(.*?)```',text,re.S)
    return max(blocks,key=len) if blocks else text

def generate(model,gpu,only=None):
    OUT.mkdir(parents=True,exist_ok=True);path=OUT/(model+'@'+gpu+'.json')
    results=json.loads(path.read_text()) if path.exists() else {}
    process=start(model,gpu)
    try:
        wait(process)
        for name,prompt,_ in TASKS:
            if name in results or (only and name not in only):continue
            began=time.time()
            reply=post('/v1/chat/completions',{'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':prompt}],
              'max_tokens':12000,**MODELS[model]['sampling'],**MODELS[model].get('extra',{})})
            message=reply['choices'][0]['message'];timings=reply.get('timings',{})
            results[name]={'code':extract(message.get('content') or ''),'seconds':round(time.time()-began,1),
              'tokens':reply['usage']['completion_tokens'],'tok_s':round(timings.get('predicted_per_second',0),2),
              'prompt_tok_s':round(timings.get('prompt_per_second',0),2),'finish':reply['choices'][0]['finish_reason']}
            path.write_text(json.dumps(results,indent=1))
            print('%s@%s %-10s %6.1fs %5d tok %5.2f tok/s'%(model,gpu,name,results[name]['seconds'],results[name]['tokens'],results[name]['tok_s']),flush=True)
    finally:
        process.terminate();process.wait(30)

def grade():
    from sandbox_run import run
    tests={name:test for name,_,test in TASKS};table={}
    for path in sorted(OUT.glob('*@*.json')):
        model=path.stem;table[model]={}
        for name,answer in json.loads(path.read_text()).items():
            code,out,err=run(answer['code']+'\n\n'+tests[name]+"\nprint('PASS')",20)
            table[model][name]={'pass':code==0 and out.rstrip().endswith('PASS'),'error':err.strip().splitlines()[-1:] if err.strip() else []}
            print('%-18s %-10s %s %s'%(model,name,'PASS' if table[model][name]['pass'] else 'FAIL',' '.join(table[model][name]['error'])[:160]),flush=True)
        print('%s: %d/%d'%(model,sum(v['pass'] for v in table[model].values()),len(table[model])),flush=True)
    (OUT/'grades.json').write_text(json.dumps(table,indent=1))

if __name__=='__main__':
    if sys.argv[1]=='generate':generate(sys.argv[2],sys.argv[3],sys.argv[4].split(',') if len(sys.argv)>4 else None)
    elif sys.argv[1]=='grade':grade()
