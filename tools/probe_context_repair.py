"""Replay public history privately in temporary state; never posts or joins Discord."""
import datetime,json,pathlib,sqlite3,tempfile,time
from grevmind.core import Core
from grevmind.history import clean

def probe(config='/config',state='/state',client=None,research_client=None):
    results=[]
    with tempfile.TemporaryDirectory(prefix='context-repair-',dir='/tmp') as folder:
        root=pathlib.Path(folder)
        for surface in ('discord-text','discord-voice'):
            core=Core(config,root/surface,client=client,research_client=research_client)
            with sqlite3.connect((pathlib.Path(state)/'public.sqlite').as_uri()+'?mode=ro',uri=True) as source:
                with core.public.db() as target:source.backup(target)
            with core.public.db() as db:
                event=db.execute("SELECT event FROM turns WHERE role='user' ORDER BY id DESC LIMIT 1").fetchone()
            if not event:raise RuntimeError('No Discord history available for the regression check')
            started=time.monotonic();first=None;pieces=[]
            for piece in core.respond([],source=surface,voice=surface=='discord-voice',event_id=event[0]):
                if first is None:first=time.monotonic()-started
                pieces.append(piece)
            with core.db() as db:status,reason,model=db.execute('SELECT status,reason,model FROM routing ORDER BY time DESC LIMIT 1').fetchone()
            if status!='complete':raise RuntimeError(surface+' isolated history replay failed: '+status)
            results.append({'surface':surface,'status':status,'reason':reason,'model':model,'first_content_seconds':first,'seconds':time.monotonic()-started,'reply':clean(''.join(pieces))})
            print(json.dumps({key:value for key,value in results[-1].items() if key!='reply'}),flush=True)
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report=pathlib.Path(state)/'acceptance'/('context-repair-'+stamp+'.json')
    report.parent.mkdir(exist_ok=True)
    report.write_text(json.dumps({'discord_messages_sent':0,'production_history_modified':False,'cases':results},indent=2)+'\n');report.chmod(0o600)
    print('PASS: isolated Discord text/voice history replay. Report: '+str(report),flush=True)

if __name__=='__main__':probe()
