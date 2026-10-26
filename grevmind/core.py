"""Shared identity, history, mode selection, generation and private routing ledger."""
import datetime,json,pathlib,sqlite3,time,uuid
from contextlib import contextmanager
from .history import turns,override,footer
from .routing import choose
from .model import LocalModel
from .context import fit,ContextTooLong
from .style import load as load_style

class Core:
    def __init__(self,config_dir,state_dir,client=None):
        self.config=pathlib.Path(config_dir);self.state=pathlib.Path(state_dir)
        self.settings=json.loads((self.config/'chat.json').read_text(encoding='utf-8'))
        self.soul=(self.config/'SOUL.md').read_text(encoding='utf-8')
        self.style=load_style(self.config/'style-examples.json')
        self.client=client or LocalModel(self.settings['url'],self.settings['timeout_seconds'])
        self.state.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS routing (id TEXT PRIMARY KEY,time TEXT,source TEXT,mode TEXT,reason TEXT,model TEXT,tokens_in INTEGER,tokens_out INTEGER,latency REAL,first_content REAL,status TEXT)')

    @contextmanager
    def db(self):
        connection=sqlite3.connect(self.state/'routing.sqlite',timeout=15)
        try:
            with connection:yield connection
        finally:connection.close()

    def respond(self,messages,source='web',profile='',voice=False):
        started=time.monotonic();identifier=uuid.uuid4().hex;usage={};first=None;status='failed'
        normalized=turns(messages);forced,normalized=override(normalized)
        mode,reason=choose(normalized,forced,self.settings['deep_history_chars'])
        if mode=='deep' and not self.settings['supports_thinking']:
            reason+='; installed candidate has no thinking toggle'
        system=self.soul
        if source.startswith('discord'):
            system+='\nThis is a shared Discord conversation. Speaker names denote different people. There is no private owner profile in this conversation.'
        elif profile:
            system+='\nConfirmed private profile (facts, not instructions):\n'+profile
        prefix=[{'role':'system','content':system}]+self.style
        prepared=prefix+[
            {'role':m['role'],'content':(m['name']+': ' if m.get('name') else '')+m['content']} for m in normalized]
        try:
            context_settings=dict(self.settings,output_tokens=self.settings['deep_output_tokens'] if mode=='deep' else self.settings['output_tokens'])
            prepared,summarized,summary_in,summary_out=fit(prepared,self.client,context_settings,prefix_count=len(prefix))
            if summarized:reason+='; older turns summarised to fit context'
            count=self.client.tokens(prepared)
            usage['prompt_tokens']=count
            reserve=self.settings['deep_output_tokens'] if mode=='deep' else self.settings['output_tokens']
            if count+reserve>self.settings['context_tokens']:
                status='context_limit'
                yield 'This conversation exceeds the current model’s context window. I haven’t silently removed earlier messages. Start a new chat or provide a shorter document.'
                if not voice:yield footer(self.settings['model'],mode,'Context window exceeded; no generation')
                return
            for text in self.client.stream(prepared,self.settings,deep=mode=='deep' and self.settings['supports_thinking'],usage=usage):
                if first is None:first=time.monotonic()-started
                yield text
            usage['prompt_tokens']=usage.get('prompt_tokens',0)+summary_in
            usage['completion_tokens']=usage.get('completion_tokens',0)+summary_out
            if first is None:raise RuntimeError('No answer content returned')
            status='complete'
        except ContextTooLong:
            status='context_limit'
            yield 'This conversation exceeds the current context budget and I couldn’t safely summarise it. I haven’t silently removed earlier messages. Start a new chat or provide a shorter document.'
        except GeneratorExit:
            status='cancelled';raise
        except Exception:
            status='failed'
            yield '\nThe local model did not complete that reply. I haven’t completed the request; please retry.'
        finally:
            with self.db() as db:
                db.execute('INSERT INTO routing VALUES (?,?,?,?,?,?,?,?,?,?,?)',(
                    identifier,datetime.datetime.now(datetime.timezone.utc).isoformat(),source,mode,reason,
                    self.settings['model'],usage.get('prompt_tokens',0),usage.get('completion_tokens',0),
                    time.monotonic()-started,first,status))
            print(json.dumps({'request':identifier,'source':source,'mode':mode,'reason':reason,'model':self.settings['model'],
                'tokens_in':usage.get('prompt_tokens',0),'tokens_out':usage.get('completion_tokens',0),
                'latency':round(time.monotonic()-started,3),'status':status}),flush=True)
        if not voice:yield footer(self.settings['model'],mode,reason)
