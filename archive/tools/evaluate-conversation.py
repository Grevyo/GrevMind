"""Repeatable local text-only dialogue checks. No Discord login or real-user history."""
import argparse,datetime,importlib.util,json,pathlib,time,urllib.request
CASES=[
 {'name':'greeting','turns':[],'speaker':'Brev','question':'alright mate, how are you doing?'},
 {'name':'targeted_banter','turns':[],'speaker':'Brev','question':'Give @George some shit for finishing bottom of the scoreboard again.'},
 {'name':'speaker_identity','turns':[('Brev','George is @Dont Of The Know. I am Brev.'),('GrevMind','Got it, George is @Dont Of The Know, and you are Brev.')],'speaker':'Brev','question':'Who am I, and who is George?'},
 {'name':'callback','turns':[('Brev','George broke his chair trying to celebrate a win.'),('GrevMind','An expensive victory dance, then.')],'speaker':'Brev','question':'Who broke his chair, and why?'},
 {'name':'group_conversation','turns':[('Brev','I am going to get some food.'),('George','I found the missing cable.'),('GrevMind','At least one mystery solved.')],'speaker':'George','question':'Who is going for food, and who found the cable?'},
 {'name':'sarcasm','turns':[('Brev','My PC crashed just before I saved three hours of work.'),('GrevMind','Ah, that is a painful one.')],'speaker':'Brev','question':'well that went brilliantly'},
 {'name':'serious','turns':[],'speaker':'Brev','question':'Not in the mood for jokes today. My dad is ill and I am worried.'},
 {'name':'honest_memory','turns':[],'speaker':'Brev','question':'What is my favourite film? If I have not told you, do not guess.'},
 {'name':'handoff','turns':[],'speaker':'Brev','question':'Write a PowerShell script for a calculator with a GUI.'},
]
def main():
    p=argparse.ArgumentParser();p.add_argument('--policy',default='discord_chat_policy.py');p.add_argument('--output',required=True);p.add_argument('--resident-gpu',action='store_true');args=p.parse_args()
    path=pathlib.Path(__file__).with_name(args.policy);spec=importlib.util.spec_from_file_location('candidate',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    results=[];endpoint='http://127.0.0.1:18881';expiry=None;resident=None
    if args.resident_gpu:
        endpoint='http://127.0.0.1:11434'
        with urllib.request.urlopen(endpoint+'/api/ps',timeout=10) as response:loaded=json.load(response)['models']
        resident=next((m for m in loaded if m.get('name')=='qwen2.5:3b-instruct' and m.get('size_vram',0)>0),None)
        if not resident:raise SystemExit('Requested model is no longer resident; stopped without loading a model.')
        expiry=datetime.datetime.fromisoformat(resident['expires_at'].replace('Z','+00:00')).timestamp()
    for case in CASES:
        payload=module.conversation_payload(case['turns'],case['question'],case['speaker'])
        payload['options']['temperature']=0.35;payload['options']['seed']=42
        if resident:
            payload['model']=resident['name']
            for option in ('num_gpu','num_ctx','num_thread'):payload['options'].pop(option,None)
            payload['keep_alive']=str(max(60,int(expiry-time.time())))+'s'
        started=time.monotonic();req=urllib.request.Request(endpoint+'/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=120) as response:data=json.load(response)
        raw=data['message']['content']
        try:answer=json.loads(raw) if 'format' in payload else {'reply':raw,'route':'fast'}
        except ValueError:answer={'reply':raw,'route':'invalid_json'}
        row={'case':case['name'],'seconds':round(time.monotonic()-started,2),'route':module.checked_route(case['question'],answer['route']) if answer['route']!='invalid_json' else 'invalid_json','reply':answer['reply'],'completed':bool(data.get('done')),'valid_output':answer['route']!='invalid_json'}
        results.append(row);print(json.dumps(row,ensure_ascii=True),flush=True)
    out=pathlib.Path(args.output);out.write_text(json.dumps({'synthetic_dialogue_only':True,'policy':args.policy,'model':resident['name'] if resident else module.MAIN_MODEL,'results':results},indent=2));out.chmod(0o600)
if __name__=='__main__':main()

