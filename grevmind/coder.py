"""Local coder: an idle-managed llama.cpp server on the spare GPU. Never calls an external AI."""
import concurrent.futures,json,time
from .model import LocalModel
from .idle import Session

SYSTEM='''You are the coding specialist behind GrevMind. Another assistant hands you a self-contained task.
Write correct, complete, idiomatic code. Prefer the standard library. Handle edge cases and invalid input explicitly.
Reply with the code in fenced blocks, followed by at most five short bullet points on assumptions or how to use it.
Nothing has been executed: never claim code was run or tested.'''
CHAT_SYSTEM='''You are GrevMind's coding model, talking directly with Grev. Be direct and practical.
Write correct, complete code in fenced blocks; explain briefly when it helps. Nothing you write is executed: never claim code was run or tested.'''

def definition():
    return {'type':'function','function':{'name':'ask_coder','description':'Hand a programming job (write, fix, review or explain code) to the local coding model. It is slower but much stronger at code than you.',
      'parameters':{'type':'object','properties':{
        'task':{'type':'string','description':'A complete, self-contained description of the coding job: language, inputs/outputs, constraints, and any code the user supplied, copied exactly.'},
        'acknowledgement':{'type':'string','description':'Optional: one short natural line to say first, only if you did not already say one.'}},
        'required':['task'],'additionalProperties':False}}}

class Coder:
    def __init__(self,url,settings,timeout=900):
        if url.rstrip('/')!='http://coder:8080':raise ValueError('Use the configured local coder service')
        self.model=LocalModel(url,timeout);self.settings=settings
        self.name=settings.get('name','Coder')

    def chat(self,messages,usage,system=CHAT_SYSTEM,keepalive=15):
        """Yields ('wake'|'keepalive'|'text', value). Keepalives cover loading and hidden reasoning."""
        session=Session(self.model)
        try:
            admission=session.acquire(direct=True)
            if admission.get('admitted') is not True:raise RuntimeError('Coder admission denied')
            if admission.get('cold'):yield 'wake',None
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                job=pool.submit(session.wake,self.settings.get('wake_seconds',600))
                while True:
                    try:job.result(timeout=keepalive);break
                    except concurrent.futures.TimeoutError:yield 'keepalive',None
            payload={'model':self.settings['model'],'messages':[{'role':'system','content':system}]+messages,
              'stream':True,'stream_options':{'include_usage':True},'max_tokens':self.settings['output_tokens'],**self.settings.get('sampling',{})}
            session.client.timeout=self.model.timeout;finished=None;last=time.monotonic();produced=False
            with session.client.post('/v1/chat/completions',payload) as response:
                for line in response:
                    if time.monotonic()-last>keepalive:last=time.monotonic();yield 'keepalive',None
                    if not line.startswith(b'data:'):continue
                    raw=line[5:].strip()
                    if raw==b'[DONE]':break
                    event=json.loads(raw)
                    if event.get('error'):raise RuntimeError('Coder model error')
                    if event.get('usage'):usage.update(event['usage'])
                    for choice in event.get('choices',[]):
                        finished=choice.get('finish_reason') or finished
                        # Coder reasoning stays internal; only the final answer is shown.
                        text=choice.get('delta',{}).get('content')
                        if text:produced=True;last=time.monotonic();yield 'text',text
            if finished!='stop' or not produced:raise RuntimeError('Coder did not finish its answer')
        finally:session.close()

    def solve(self,task,usage):
        if not isinstance(task,str) or not 10<=len(task)<=24000:raise ValueError('Invalid coder task')
        started=time.monotonic()
        answer=''.join(value for kind,value in self.chat([{'role':'user','content':task}],usage,system=SYSTEM) if kind=='text').strip()
        return {'ok':True,'answer':answer,'seconds':round(time.monotonic()-started,1)}
