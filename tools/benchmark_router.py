"""Test an already-installed tiny model on K2200, with no model downloads."""
import argparse,json,os,pathlib,socket,subprocess,time,urllib.request

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')
CASES=[
 ('GrevMind, how is it going?',True,'fast'),
 ('George to Brev: can you pass the salt?',False,'fast'),
 ('GrevMind, think deeply about whether this concurrent transaction protocol is correct.',True,'deep'),
 ('No, I meant the kitchen tap, not a new sink. This is a follow-up to GrevMind.',True,'fast'),
]

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--model',choices=['qwen05','qwen15','lfm12'],default='qwen05');args=parser.parse_args()
 os.umask(0o077)
 paths={'qwen05':'registry.ollama.ai/library/qwen2.5/0.5b','qwen15':'registry.ollama.ai/library/qwen2.5/1.5b','lfm12':'hf.co/LiquidAI/LFM2.5-1.2B-Instruct-GGUF/Q4_K_M'}
 manifest=ROOT/'models/models/manifests'/paths[args.model]
 data=json.loads(manifest.read_text());layer=next(x for x in data['layers'] if x['mediaType']=='application/vnd.ollama.image.model')
 model=ROOT/'models/models/blobs'/layer['digest'].replace(':','-')
 with model.open('rb') as handle:
  if handle.read(4)!=b'GGUF':raise SystemExit('Existing model is not GGUF')
 runtime=json.loads((ROOT/'runtime/b11905/manifest.json').read_text())
 with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
 url='http://127.0.0.1:'+str(port)
 command=[runtime['server'],'-m',str(model),'--host','127.0.0.1','--port',str(port),'--ctx-size','2048',
  '--parallel','1','--threads','2','--poll','0','--n-gpu-layers','99','--split-mode','none','--flash-attn','off','--jinja']
 env=dict(os.environ,LD_LIBRARY_PATH=runtime['library_path'],CUDA_VISIBLE_DEVICES='GPU-f3c3308a-1edd-83b1-01f9-ad0692c5ea4b')
 (ROOT/'logs').mkdir(exist_ok=True);report={'model':args.model,'command':command,'cases':[]}
 with (ROOT/'logs'/('router-k2200-'+args.model+'.log')).open('w') as log:
  job=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT)
  try:
   for _ in range(60):
    if job.poll() is not None:raise RuntimeError('Router probe exited; see log')
    try:
     with urllib.request.urlopen(url+'/health',timeout=2) as response:break
    except Exception:time.sleep(1)
   else:raise RuntimeError('Router probe readiness timeout')
   for text,respond,mode in CASES:
    payload={'model':'tiny-router','messages':[{'role':'system','content':
     'Classify a Discord message. Reply with JSON respond (boolean) and mode (fast or deep). Respond when addressed as GrevMind or on a clear follow-up; otherwise usually stay silent. '
     'Use fast for ordinary conversation, banter, corrections and factual questions. Use deep only for an explicit request for substantial reasoning. Do not answer the message.'},
     {'role':'user','content':text}],'stream':False,'response_format':{'type':'json_object','schema':{'type':'object','properties':{'respond':{'type':'boolean'},'mode':{'type':'string','enum':['fast','deep']}},'required':['respond','mode'],'additionalProperties':False}},'temperature':0,'max_tokens':60}
    started=time.monotonic();request=urllib.request.Request(url+'/v1/chat/completions',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=30) as response:result=json.load(response)
    reply=result['choices'][0]['message']['content'];parsed=json.loads(reply)
    row={'input':text,'expected':{'respond':respond,'mode':mode},'actual':parsed,'seconds':time.monotonic()-started,'usage':result.get('usage')}
    report['cases'].append(row);print(json.dumps(row),flush=True)
   report['gpu_processes']=subprocess.check_output(['nvidia-smi','--query-compute-apps=pid,gpu_uuid,used_memory','--format=csv,noheader'],text=True)
   (ROOT/'logs'/('router-k2200-'+args.model+'.json')).write_text(json.dumps(report,indent=2))
  finally:
   job.terminate()
   try:job.wait(timeout=15)
   except subprocess.TimeoutExpired:job.kill();job.wait()
 print('Router probe stopped. No existing service changed.',flush=True)

if __name__=='__main__':main()
