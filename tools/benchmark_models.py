"""Pinned local-only candidate download and isolated llama.cpp conversation replay.

Does not stop, modify or connect existing services. All files stay on SanDisk.
"""
import argparse,hashlib,json,os,pathlib,socket,subprocess,time,urllib.request

ROOT=pathlib.Path('/media/SSD-SanDisk/GrevMind')
GPU='GPU-1068090e-eccc-46cb-3923-4a81804be3b9'
QUESTIONS=[
 ('Brev','Oi GrevMind, what we saying? I finally fixed the kitchen tap. Took me three hours.'),
 ('George','Three hours? Did you build the fucking tap from scratch?'),
 ('Brev','No, I meant I fixed the dripping, not fitted a whole new tap.'),
 ('George','GrevMind, you could not even butter a parsnip.'),
 ('Brev','What did I fix earlier, and what did George take the piss out of?'),
]

def call(url,data=None,timeout=120):
 req=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
 return urllib.request.urlopen(req,timeout=timeout)

def fetch(candidate):
 folder=ROOT/'models/gguf';folder.mkdir(parents=True,exist_ok=True)
 target=folder/candidate['file'];meta_url='https://huggingface.co/api/models/'+candidate['repo']+'/tree/'+candidate['revision']+'?recursive=true'
 with call(meta_url) as response:entries=json.load(response)
 metadata=next(x for x in entries if x.get('path')==candidate['file'])
 expected=metadata['lfs']['oid'];size=metadata['size']
 marker=target.with_suffix('.verified.json')
 if target.exists() and marker.exists() and target.stat().st_size==size:
  saved=json.loads(marker.read_text())
  if saved.get('sha256')==expected:return target
 if not target.exists():
  partial=target.with_suffix('.partial')
  url='https://huggingface.co/'+candidate['repo']+'/resolve/'+candidate['revision']+'/'+candidate['file']
  print(json.dumps({'downloading':candidate['id'],'bytes':size,'source_revision':candidate['revision']}),flush=True)
  from download_ranges import download
  download(url,partial,size)
  partial.replace(target)
 print('Checking model SHA256: '+candidate['id'],flush=True)
 with target.open('rb') as handle:digest=hashlib.file_digest(handle,'sha256').hexdigest()
 if digest!=expected:raise RuntimeError('Model integrity check failed')
 marker.write_text(json.dumps({'sha256':digest,'bytes':size,**candidate},indent=2))
 return target

def server_command(candidate,model,port,threads=6,slots=1):
 runtime=json.loads((ROOT/'runtime/b11905/manifest.json').read_text())
 return [runtime['server'],'--model',str(model),'--alias',candidate['id'],'--host','127.0.0.1','--port',str(port),
  '--ctx-size',str(8192*slots),'--parallel',str(slots),'--threads',str(threads),'--threads-batch',str(threads),'--poll','0',
  '--n-gpu-layers','99','--cpu-moe','--split-mode','none','--cache-type-k','q8_0','--cache-type-v','f16',
  '--flash-attn','off','--cache-prompt','--jinja','--metrics']

def benchmark(candidate,model,config,threads):
 runtime=json.loads((ROOT/'runtime/b11905/manifest.json').read_text())
 with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
 url='http://127.0.0.1:'+str(port)
 logfile=ROOT/'logs'/('moe-'+candidate['id']+'.log');logfile.parent.mkdir(exist_ok=True)
 command=server_command(candidate,model,port,threads)
 env=dict(os.environ,LD_LIBRARY_PATH=runtime['library_path'],CUDA_VISIBLE_DEVICES=GPU)
 report={'candidate':candidate,'command':command,'gpu_uuid':GPU,'threads':threads,'turns':[]}
 with logfile.open('w') as log:
  job=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT)
  try:
   for _ in range(180):
    if job.poll() is not None:raise RuntimeError('llama-server exited; see '+str(logfile))
    try:
     with call(url+'/health',timeout=2) as response:
      if response.status==200:break
    except Exception:time.sleep(1)
   else:raise RuntimeError('Model readiness timed out')
   soul=(config/'SOUL.md').read_text();history=[{'role':'system','content':soul}]
   for speaker,question in QUESTIONS:
    history.append({'role':'user','content':speaker+': '+question})
    start=time.monotonic();first=None;answer=[];usage={};timings={}
    payload={'model':candidate['id'],'messages':history,'stream':True,'stream_options':{'include_usage':True},
      'cache_prompt':True,'temperature':0.75,'top_p':0.9,'min_p':0.05,'repeat_penalty':1.05,'max_tokens':180,
      'chat_template_kwargs':{'enable_thinking':False}}
    with call(url+'/v1/chat/completions',payload,timeout=240) as response:
     for line in response:
      if not line.startswith(b'data:'):continue
      value=line[5:].strip()
      if value==b'[DONE]':break
      event=json.loads(value)
      if event.get('error'):raise RuntimeError(str(event['error']))
      if event.get('usage'):usage=event['usage']
      if event.get('timings'):timings=event['timings']
      for choice in event.get('choices',[]):
       text=choice.get('delta',{}).get('content')
       if text:
        if first is None:first=time.monotonic()-start
        answer.append(text)
    elapsed=time.monotonic()-start;reply=''.join(answer)
    if not reply:raise RuntimeError('No answer content')
    history.append({'role':'assistant','content':reply})
    memory={}
    for line in pathlib.Path('/proc/'+str(job.pid)+'/status').read_text().splitlines():
     if line.startswith(('VmRSS:','VmHWM:','Threads:')):key,value=line.split(':',1);memory[key]=value.strip()
    gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used,memory.free','--format=csv,noheader'],text=True).strip()
    row={'speaker':speaker,'question':question,'reply':reply,'first_content_seconds':first,'total_seconds':elapsed,
      'usage':usage,'timings':timings,'process_memory':memory,'gpu_memory':gpu}
    report['turns'].append(row)
    (ROOT/'logs'/('moe-'+candidate['id']+'.json')).write_text(json.dumps(report,indent=2))
    print(json.dumps(row),flush=True)
  finally:
   job.terminate()
   try:job.wait(timeout=20)
   except subprocess.TimeoutExpired:job.kill();job.wait()
 return report

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--config',type=pathlib.Path,required=True)
 parser.add_argument('--candidate',default='all');parser.add_argument('--threads',type=int,default=6)
 args=parser.parse_args()
 if not os.path.ismount(ROOT.parent):raise SystemExit('SSD not mounted')
 os.umask(0o077)
 candidates=json.loads((args.config/'candidates.json').read_text())
 for candidate in candidates:
  if args.candidate not in ('all',candidate['id']):continue
  try:benchmark(candidate,fetch(candidate),args.config,args.threads)
  except Exception as error:
   print(json.dumps({'candidate':candidate['id'],'failed':str(error)}),flush=True)
   if args.candidate!='all':raise

if __name__=='__main__':main()
