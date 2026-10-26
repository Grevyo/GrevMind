"""Screen Hermes 3B on the existing GrevMind runtime; no Discord configuration changes."""
import json,pathlib,subprocess,urllib.request
B=pathlib.Path('/media/SSD-SanDisk/GrevMind');URL='http://172.26.0.2:11434';MODEL='hermes3:3b'
def call(path,data=None,timeout=60):
    req=urllib.request.Request(URL+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
    return urllib.request.urlopen(req,timeout=timeout)
def main():
    import os
    if not os.path.ismount('/media/SSD-SanDisk'):raise SystemExit('SSD missing')
    with call('/api/version') as r:print('Existing GrevMind runtime: '+json.load(r)['version'],flush=True)
    with call('/api/tags') as r:cached=any(m.get('name')==MODEL for m in json.load(r)['models'])
    if not cached:raise SystemExit('Hermes is not registered in this runtime. Downloads are disabled; locate the existing model store first.')
    print('Using already-installed Hermes. Downloads are disabled. No deployment changes.',flush=True)
    print('Testing the full group conversation using CPU inference; no messages sent to Discord.',flush=True)
    try:
        subprocess.run(['python3',str(B/'code/tools/replay-discord-dialogue.py'),'--url',URL,'--model',MODEL,'--policy','discord_chat_control.py','--output',str(B/'logs/conversation-hermes3b-screen.json')],check=True,timeout=1800)
        with call('/api/ps') as r:loaded=json.load(r)['models']
        selected=next((m for m in loaded if m.get('name') in (MODEL,MODEL+':latest')),None)
        if not selected or selected.get('size_vram',0)!=0:raise RuntimeError('Expected candidate to be loaded on CPU only')
        manifest=B/'logs/conversation-hermes3b-manifest.json';manifest.write_text(json.dumps({'name':selected['name'],'digest':selected.get('digest'),'size':selected.get('size'),'size_vram':selected.get('size_vram'),'deployment_changed':False},indent=2));manifest.chmod(0o600)
    finally:
        with call('/api/generate',{'model':MODEL,'keep_alive':0}) as r:r.read()
        print('Candidate unloaded from the test runtime. Discord deployment and separate app-store model unchanged.',flush=True)
if __name__=='__main__':main()

