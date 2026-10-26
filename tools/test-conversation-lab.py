#!/usr/bin/env python3
"""Temporary CPU-only model comparison. Never changes the live Discord configuration."""
import argparse,json,os,pathlib,shutil,socket,subprocess,time,urllib.request
B=pathlib.Path('/media/SSD-SanDisk/GrevMind');URL='http://127.0.0.1:18883';MODEL='dolphin3:8b'
def run(*args,**kw):return subprocess.run(args,check=True,timeout=kw.pop('timeout',180),**kw)
def call(path,data=None,timeout=60):
    req=urllib.request.Request(URL+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
    return urllib.request.urlopen(req,timeout=timeout)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--minimal-control',action='store_true');args=parser.parse_args()
    policy='discord_chat_control.py' if args.minimal_control else 'discord_chat_candidate.py'
    suffix='-minimal' if args.minimal_control else ''
    if os.geteuid()!=0:raise SystemExit('Run with sudo python3')
    if not os.path.ismount('/media/SSD-SanDisk'):raise SystemExit('SSD missing')
    if shutil.disk_usage(B).free<12*1024**3:raise SystemExit('Need at least 12 GiB free for this isolated test')
    os.umask(0o077)
    state=B/'chat-lab';state.mkdir(mode=0o700,exist_ok=True);os.chown(state,999,1000)
    for name in ('home','models'):
        folder=state/name;folder.mkdir(mode=0o700,exist_ok=True);os.chown(folder,999,1000)
    config=B/'config/docker-cli';config.mkdir(mode=0o700,exist_ok=True)
    os.environ['DOCKER_CONFIG']=str(config);os.environ['BUILDX_CONFIG']=str(config/'buildx')
    existing=subprocess.run(['docker','inspect','grevmind-chat-lab'],capture_output=True,text=True)
    if existing.returncode==0:
        item=json.loads(existing.stdout)[0]
        if item.get('Config',{}).get('Labels',{}).get('com.docker.compose.project')!='grevmind-chat-lab':raise SystemExit('Unexpected container owns lab name; stopped')
        if item['State']['Running']:raise SystemExit('Lab is already running; inspect before restarting')
    # Recently closed HTTP connections can retain TIME_WAIT sockets after the
    # lab stops. Match server socket reuse semantics without sharing listeners.
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        try:probe.bind(('127.0.0.1',18883))
        except OSError as error:raise SystemExit('Lab port is unavailable; no existing service was stopped. '+str(error)) from None
    image=json.loads(subprocess.check_output(['docker','inspect','grevmind-main-cpu']))[0]['Image']
    spec={'name':'grevmind-chat-lab','services':{'lab':{'image':image,'container_name':'grevmind-chat-lab','user':'999:1000','cpus':3,'mem_limit':'8g','read_only':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],'restart':'no','environment':{'HOME':'/home/ollama','OLLAMA_HOST':'0.0.0.0:11434','OLLAMA_MODELS':'/models','CUDA_VISIBLE_DEVICES':'-1','NVIDIA_VISIBLE_DEVICES':'void','OLLAMA_NUM_PARALLEL':'1','OLLAMA_MAX_LOADED_MODELS':'1'},'volumes':[str(state/'home')+':/home/ollama',str(state/'models')+':/models'],'tmpfs':['/tmp:size=128m,mode=1777'],'ports':['127.0.0.1:18883:11434'],'logging':{'driver':'none'}}}}
    compose=B/'code/conversation-lab.compose.json';compose.write_text(json.dumps(spec,indent=2));os.chown(compose,999,1000)
    prefix=['docker','compose','-f',str(compose)]
    run(*prefix,'up','-d','--pull','never')
    try:
        for _ in range(45):
            try:
                with call('/api/version') as r:json.load(r)
                break
            except OSError:time.sleep(1)
        else:raise RuntimeError('Lab did not become ready')
        print('Comparing the same group-chat persona on the currently resident GPU baseline first. No Discord messages are sent.',flush=True)
        baseline=subprocess.run(['python3',str(B/'code/tools/replay-discord-dialogue.py'),'--url','http://127.0.0.1:11434','--model','qwen2.5:3b-instruct','--resident-gpu','--policy',policy,'--output',str(B/('logs/conversation-lab-qwen3b'+suffix+'.json'))],timeout=1200,user=999,group=1000,extra_groups=[1000])
        if baseline.returncode:print('Resident baseline could not be completed; candidate will still be evaluated independently.',flush=True)
        with call('/api/tags') as r:cached=any(m.get('name')==MODEL for m in json.load(r)['models'])
        print('Using cached candidate; no model download needed.' if cached else 'Downloading roughly 4.9 GB into chat-lab/models. Live bot and existing GPU workload are unchanged.',flush=True)
        progress={}
        if not cached:
            with call('/api/pull',{'model':MODEL,'stream':True},timeout=1800) as r:
                for line in r:
                    d=json.loads(line)
                    if d.get('error'):raise RuntimeError('Model download failed')
                    if d.get('total'):
                        key=d.get('digest','model');step=int(d.get('completed',0)/d['total']*4)
                        if progress.get(key)!=step:print('Download layer: '+str(min(step*25,100))+'%',flush=True);progress[key]=step
        print('Replaying the actual sequence of user messages against Dolphin 8B on CPU. No Discord messages will be sent.',flush=True)
        report=B/('logs/conversation-lab-dolphin8b'+suffix+'.json')
        run('python3',str(B/'code/tools/replay-discord-dialogue.py'),'--url',URL,'--model',MODEL,'--policy',policy,'--output',str(report),timeout=2400,user=999,group=1000,extra_groups=[1000])
        with call('/api/ps') as r:loaded=json.load(r)['models']
        if not loaded or any(m.get('size_vram',0)>0 for m in loaded):raise RuntimeError('Expected CPU-only candidate inference')
        manifest=B/'logs/conversation-lab-manifest.json'
        manifest.write_text(json.dumps({'model':MODEL,'models':[{'name':m.get('name'),'digest':m.get('digest'),'size':m.get('size'),'size_vram':m.get('size_vram')} for m in loaded],'cpu_limit':3,'memory_limit':'8g','discord_deployment_changed':False},indent=2));os.chown(manifest,999,1000);os.chmod(manifest,0o600)
        print('Report saved privately: '+str(report)+'. Review quality and timings before any deployment decision.',flush=True)
    finally:
        run(*prefix,'stop')
        print('Stopped the isolated lab. Downloaded candidate files are retained on the SSD. Live Discord configuration was not changed.',flush=True)
if __name__=='__main__':main()

