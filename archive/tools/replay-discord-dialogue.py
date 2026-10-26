"""Replay supplied Discord user turns with generated replies; no Discord connection."""
import argparse,datetime,importlib.util,json,pathlib,time,urllib.request
from discord_chat_candidate import conversation_payload
def main():
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--model',required=True);p.add_argument('--output',required=True);p.add_argument('--resident-gpu',action='store_true');p.add_argument('--cases',default='/media/SSD-SanDisk/GrevMind/config/conversation-replay-cases.json');p.add_argument('--policy',default='discord_chat_candidate.py');a=p.parse_args()
    spec=importlib.util.spec_from_file_location('replay_policy',pathlib.Path(__file__).with_name(a.policy));policy=importlib.util.module_from_spec(spec);spec.loader.exec_module(policy)
    scenarios=json.loads(pathlib.Path(a.cases).read_text())
    expiry=None
    if a.resident_gpu:
        with urllib.request.urlopen(a.url+'/api/ps',timeout=10) as r:loaded=json.load(r)['models']
        item=next((m for m in loaded if m.get('name')==a.model and m.get('size_vram',0)>0),None)
        if not item:raise SystemExit('Baseline model is not resident; stopped without loading it.')
        expiry=datetime.datetime.fromisoformat(item['expires_at'].replace('Z','+00:00')).timestamp()
    rows=[];out=pathlib.Path(a.output)
    for scenario,seed,requests in scenarios:
        turns=list(seed)
        for speaker,question in requests:
            payload=policy.conversation_payload(turns,question,speaker);payload['model']=a.model
            # All these cases are conversation, not agent or routing tests.
            payload.pop('format',None);payload['options'].update({'seed':42,'temperature':0.6,'num_predict':100})
            if a.resident_gpu:
                for option in ('num_gpu','num_ctx','num_thread'):payload['options'].pop(option,None)
                payload['keep_alive']=str(max(60,int(expiry-time.time())))+'s'
            else:payload['options'].update({'num_gpu':0,'num_thread':3,'num_ctx':4096})
            started=time.monotonic();req=urllib.request.Request(a.url+'/api/chat',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
            with urllib.request.urlopen(req,timeout=240) as r:data=json.load(r)
            reply=data['message']['content'].strip()
            row={'scenario':scenario,'speaker':speaker,'question':question,'reply':reply,'seconds':round(time.monotonic()-started,2),'truncated':data.get('done_reason')=='length'}
            rows.append(row);turns.extend([(speaker,question),('GrevMind',reply)])
            # Save each turn so interrupted tests remain reviewable.
            out.write_text(json.dumps({'model':a.model,'policy':a.policy,'discord_messages_sent':0,'rows':rows},indent=2));out.chmod(0o600)
            print(json.dumps(row,ensure_ascii=True),flush=True)
    print('Replay complete. Requires human review for relevance, corrections, tone and truthfulness; no automatic humour PASS.',flush=True)
if __name__=='__main__':main()

