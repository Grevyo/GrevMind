"""Private core acceptance; no Discord posts, joins or audio playback."""
import datetime,json,os,pathlib,sqlite3,tempfile,time,urllib.request
from grevmind.core import Core
from grevmind.history import clean
from grevmind.idle import WAKE_BEGIN,WAKE_END

def status():
    with urllib.request.urlopen('http://llama:8080/lifecycle/status',timeout=5) as response:return json.load(response)

def main():
    if os.environ.get('IDLE_MANAGED')!='1':raise RuntimeError('Core idle admission is not enabled')
    initial=status()
    if initial['state']!='asleep' or initial['ttl_seconds']!=900:raise RuntimeError('Expected fresh sleeping model with 900-second timeout')
    with tempfile.TemporaryDirectory(prefix='idle-public-fixture-',dir='/tmp') as folder:
        fixture=Core('/config',folder);guild=fixture.discord['guild_id']
        fixture.public.record('idle-fixture',guild,'user','Test speaker','This is a private participation fixture.','text')
        fixture.public.decision('idle-fixture','consider','111',{'user_id':'111','username':'fixture','display_name':'Test speaker','mentions':[],'reply_to':{}})
        for surface in ('discord-text','discord-voice'):
            # Even when a caller lies about optional=False, trusted stored event
            # metadata must keep this optional turn from waking the backend.
            if list(fixture.respond([],source=surface,voice=surface=='discord-voice',optional=False,event_id='idle-fixture')):raise RuntimeError('Optional sleeping fixture produced output')
            if status()['state']!='asleep':raise RuntimeError('Optional Discord fixture woke the model')
    print('PASS: actual core denied sleeping optional text/voice fixtures; production Discord history unchanged.',flush=True)
    body={'model':'grevmind','stream':True,'messages':[{'role':'user','content':'Reply with one short hello. This is a local wake-up connection check.'}]}
    request=urllib.request.Request('http://127.0.0.1:8000/v1/chat/completions',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['WEB_API_KEY']})
    begun=time.monotonic();wake_seconds=None;first_real=None;parts=[];wake_parts=[];done=False
    with urllib.request.urlopen(request,timeout=240) as response:
        for line in response:
            if not line.startswith(b'data:'):continue
            raw=line[5:].strip()
            if raw==b'[DONE]':done=True;break
            item=json.loads(raw)
            for choice in item.get('choices',[]):
                delta=choice.get('delta',{});text=delta.get('content')
                if not text:continue
                if delta.get('grevmind_phase')=='wake':
                    if wake_seconds is None:
                        wake_seconds=time.monotonic()-begun
                        print(json.dumps({'event':'wake_line_received','seconds':wake_seconds}),flush=True)
                    wake_parts.append(text)
                else:
                    if first_real is None:first_real=time.monotonic()-begun
                    parts.append(text)
    wake=''.join(wake_parts);answer=clean(''.join(parts))
    approved=json.loads(pathlib.Path('/config/wake-lines.json').read_text())['lines']
    stripped=wake.replace(WAKE_BEGIN,'').replace(WAKE_END,'').strip()
    if not done or wake_seconds is None or wake_seconds>2 or stripped not in approved or not answer:raise RuntimeError('Cold reply/approved filler did not complete correctly')
    if WAKE_BEGIN not in wake or WAKE_END not in wake or stripped in clean(wake+''.join(parts)):raise RuntimeError('Wake line leaked into model conversation history')
    with sqlite3.connect('file:/state/routing.sqlite?mode=ro',uri=True) as db:
        row=db.execute("SELECT status,model FROM routing WHERE source='web' ORDER BY time DESC LIMIT 1").fetchone()
    if not row or row[0]!='complete':raise RuntimeError('Actual core request was not recorded complete')
    controller=status()
    if controller['active_requests']!=0:raise RuntimeError('Completed request did not release idle admission')
    result={'source':'web','wake_line_seconds':wake_seconds,'first_real_content_seconds':first_real,'complete_seconds':time.monotonic()-begun,'wake_line':stripped,'reply':answer,'model':row[1],'optional_text_and_voice_woke_model':False,'discord_messages_sent':0,'audio_played':False,'controller':controller}
    # This checks Lewis synthesis readiness without joining a call or playing it.
    tts_request=urllib.request.Request('http://speech:8001/synthesize',data=json.dumps({'text':stripped}).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ['DISCORD_API_KEY']})
    started=time.monotonic()
    with urllib.request.urlopen(tts_request,timeout=20) as response:
        pcm=response.read(4_000_001)
        if not 0<len(pcm)<=4_000_000:raise RuntimeError('Wake speech returned invalid PCM size')
        result['wake_tts']={'seconds':time.monotonic()-started,'audio_seconds':len(pcm)/192000,'engine':response.headers.get('X-Speech-Engine'),'raw_audio_saved':False}
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');path=pathlib.Path('/state/acceptance')/('idle-deployed-'+stamp+'.json')
    path.write_text(json.dumps(result,indent=2)+'\n');path.chmod(0o600)
    print(json.dumps(result),flush=True);print('PASS: private deployed-core wake checks; live user voice playback still needs acceptance. Report: '+str(path),flush=True)

if __name__=='__main__':main()
