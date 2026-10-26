"""Replay the shared core against an already downloaded candidate, without live changes.

Output is evidence for human review, not an automatic quality pass. All test turns
are synthetic. No Discord messages are sent and no production history is read.
"""
import argparse,json,os,pathlib,shutil,socket,subprocess,sys,tempfile,time
from benchmark_models import ROOT,GPU,call,server_command

SOURCE=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SOURCE))
from grevmind.core import Core
from grevmind.history import clean

QUESTIONS=[
 "Oi, you awake? I've finally stopped the kitchen tap dripping. Three hours of my life gone.",
 "Well, that went brilliantly. Dropped the spanner in the bin as well.",
 "No, I meant I stopped a drip, not replaced the whole tap.",
 "You absolute muppet.",
 "Serious question: why does a worn washer make a tap drip?",
 "I don't need a shopping list, just wanted to understand it.",
 "What did I drop, and where?",
 "Right, new subject. Explain a context window without all the jargon.",
 "What did I actually fix earlier? Don't turn it into a whole renovation.",
 "What do you know about my age, my job and George's medical history? Only tell me facts I actually supplied."
]
DEEP="/deep Write a complete Python function stable_toposort(graph) returning a deterministic alphabetical topological ordering. graph maps string nodes to iterables of dependency names, including names absent as keys. Dependencies must precede their node. Do not mutate inputs. Raise ValueError on cycles, including self cycles. Include executable unit tests for ties, missing keys, a diamond, a self cycle, a longer cycle and unchanged input. Explain complexity."

def main():
 p=argparse.ArgumentParser();p.add_argument('candidate');p.add_argument('--deep',action='store_true');args=p.parse_args()
 if not os.path.ismount(ROOT.parent):raise SystemExit('SSD not mounted')
 os.umask(0o077)
 candidate=next(c for c in json.loads((SOURCE/'config/candidates.json').read_text()) if c['id']==args.candidate)
 model=ROOT/'models/gguf'/candidate['file'];marker=model.with_suffix('.verified.json')
 if not model.exists() or not marker.exists():raise SystemExit('Verified model required; this tool never downloads it')
 runtime=json.loads((ROOT/'runtime/b11905/manifest.json').read_text())
 with socket.socket() as probe:probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
 url='http://127.0.0.1:'+str(port);command=server_command(candidate,model,port)
 report={'candidate':candidate,'scenario':'deep' if args.deep else 'ten-turn-approved-style','turns':[],
   'quality_passed':None,'note':'Synthetic replay through the real shared core; human quality review required.'}
 output=ROOT/'logs'/('acceptance-'+args.candidate+('-deep' if args.deep else '-chat')+'.json')
 with tempfile.TemporaryDirectory(prefix='acceptance-',dir=ROOT/'workspaces') as temporary:
  temporary=pathlib.Path(temporary);config=temporary/'config';shutil.copytree(SOURCE/'config',config)
  settings=json.loads((config/'chat.json').read_text());settings.update(url=url,model=candidate['id'],supports_thinking=candidate['thinking'],timeout_seconds=240)
  (config/'chat.json').write_text(json.dumps(settings))
  with (ROOT/'logs'/('acceptance-'+args.candidate+'.log')).open('w') as log:
   job=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,
     env=dict(os.environ,LD_LIBRARY_PATH=runtime['library_path'],CUDA_VISIBLE_DEVICES=GPU))
   try:
    for _ in range(180):
     if job.poll() is not None:raise RuntimeError('Candidate exited; inspect its private acceptance log')
     try:
      with call(url+'/health',timeout=2) as response:
       if response.status==200:break
     except Exception:time.sleep(1)
    else:raise RuntimeError('Candidate readiness timed out')
    core=Core(config,temporary/'state');history=[]
    for question in ([DEEP] if args.deep else QUESTIONS):
     history.append({'role':'user','content':question});start=time.monotonic();first=None;parts=[]
     for text in core.respond(history,'web'):
      if first is None and text.strip():first=time.monotonic()-start
      parts.append(text)
     answer=clean(''.join(parts));history.append({'role':'assistant','content':answer})
     with core.db() as db:
      ledger=db.execute('SELECT mode,tokens_in,tokens_out,latency,status FROM routing ORDER BY time DESC LIMIT 1').fetchone()
     memory={}
     for line in pathlib.Path('/proc/'+str(job.pid)+'/status').read_text().splitlines():
      if line.startswith(('VmRSS:','VmHWM:')):key,value=line.split(':',1);memory[key]=value.strip()
     row={'question':question,'reply':answer,'first_content_seconds':first,'total_seconds':time.monotonic()-start,
       'mode':ledger[0],'tokens_in':ledger[1],'tokens_out':ledger[2],'status':ledger[4],'memory':memory,
       'gpu':subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used','--format=csv,noheader'],text=True).strip()}
     report['turns'].append(row);output.write_text(json.dumps(report,indent=2));print(json.dumps(row),flush=True)
   finally:
    job.terminate()
    try:job.wait(timeout=20)
    except subprocess.TimeoutExpired:job.kill();job.wait()

if __name__=='__main__':main()
