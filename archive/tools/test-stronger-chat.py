"""Test an already-installed local candidate on CPU. Model downloads are disabled."""
import json,os,subprocess,urllib.request
endpoint='http://172.26.0.2:11434';model='qwen3.5:4b-q4_K_M'
with urllib.request.urlopen(endpoint+'/api/tags',timeout=30) as response:cached=any(m.get('name')==model for m in json.load(response)['models'])
if not cached:raise SystemExit('Candidate is not registered here. Downloads are disabled; locate existing model files first.')
print('Using installed candidate; no download or deployment change.',flush=True)
env=dict(os.environ,TEST_MAIN_MODEL=model,TEST_OLLAMA_URL=endpoint)
try:subprocess.run(['python3',os.path.join(os.path.dirname(__file__),'bench-discord-chat.py')],env=env,check=True,timeout=600)
finally:
    request=urllib.request.Request(endpoint+'/api/generate',data=json.dumps({'model':model,'keep_alive':0}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request,timeout=30) as response:response.read()

