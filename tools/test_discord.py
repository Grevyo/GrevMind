"""Offline checks for channel isolation, context limits and Discord message sizing."""
import ast,asyncio,json,os,pathlib,re,sqlite3,tempfile,time,types
from contextlib import contextmanager
from discord_chat_policy import available_routes,conversation_payload,checked_route
from discord_participation import participation_mode,stop_requested
assert participation_mode('I am getting some food')=='silent'
assert participation_mode('GrevMind, you there?')=='direct'
assert participation_mode('what?',reply_to_bot=True)=='direct'
assert participation_mode('what?',recent_followup=True)=='direct'
assert participation_mode('anyone know the answer?',reply_to_person=True)=='silent'
assert participation_mode('anyone know the answer?',other_mentions=True)=='silent'
assert participation_mode('anyone know how RAM works?')=='consider'
assert stop_requested('GrevMind, stop replying')
assert not stop_requested('GrevMind, shut George down')
for request in ('yo Grevmind give @Dont Of The Know some shit','just give him some shit, swear at him or something and at @Dont Of The Know in your reply as well, this is george','hello','you are chatting shit'):
    assert available_routes(request)==['fast']
    assert checked_route(request,'coding')=='fast'
    assert 'format' not in conversation_payload([],request,'Brev')
assert 'coding' in available_routes('Write a Python function that adds two numbers.')
for request in ('I was learning Python today','What is Python?','compare tea and coffee','that research sounds boring','George is terrible at coding'):
    assert available_routes(request)==['fast'],request
for request,route in [('Debug this Python function','coding'),('Create a PowerShell calculator GUI','coding'),('Do a thorough analysis of this migration plan','reasoning'),('Research the latest GPU prices','reasoning')]:
    assert route in available_routes(request),(request,route)
payload=conversation_payload([('Brev','hello'),('GrevMind','Alright, Brev.')],'how are you?','Brev')
assert payload['messages'][-2]=={'role':'assistant','content':'Alright, Brev.'}
assert payload['messages'][-1]['content']=='Brev: how are you?'
print('PASS: ordinary banter cannot select a coding specialist; real conversation roles preserved.')
source=ast.parse(pathlib.Path(__file__).with_name('discord_bot.py').read_text())
functions=ast.Module(body=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in {'permitted','chunks','database','record','history'}],type_ignores=[])
with tempfile.TemporaryDirectory() as folder:
    env={'CONFIG':{'guild_id':'1','channel_id':'2'},'STATE':pathlib.Path(folder),'sqlite3':sqlite3,'contextmanager':contextmanager}
    exec(compile(functions,'discord-policy-fixture','exec'),env)
    def message(guild=1,channel=2,bot=False,webhook=None):
        return types.SimpleNamespace(guild=types.SimpleNamespace(id=guild) if guild else None,channel=types.SimpleNamespace(id=channel),author=types.SimpleNamespace(bot=bot),webhook_id=webhook)
    assert env['permitted'](message())
    for rejected in [message(guild=3),message(channel=4),message(guild=None),message(bot=True),message(webhook=5)]:assert not env['permitted'](rejected)
    assert ''.join(env['chunks']('x'*6001))=='x'*6001
    assert max(map(len,env['chunks']('x'*6001)))<=1900
    for i in range(205):env['record']('user '+str(i),'shared '+str(i))
    with env['database']() as c:assert c.execute('select count(*) from context').fetchone()[0]==200
    h=env['history']();assert 'shared 204' in h and 'shared 100' not in h
print('PASS: server/channel isolation; bot/webhook/DM rejection; bounded public context; message sizing. No Discord messages sent.')

# A busy specialist must not hold the conversational-model lock.
async def concurrency_check():
    definition=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='GrevMind')
    env={'discord':types.SimpleNamespace(Client=object),'asyncio':asyncio,'MODELS':{'fast':'main','coding':'coder'},'record':lambda *args:None}
    exec(compile(ast.Module(body=[definition],type_ignores=[]),'discord-class-fixture','exec'),env)
    client=env['GrevMind']();client.main_lock=asyncio.Lock();client.specialist_lock=asyncio.Lock();client.slots=asyncio.Semaphore(8);client.last_error=None
    client.queue=asyncio.Queue();await client.queue.put('code');await client.queue.put('hello')
    calls=[]
    async def first(message):calls.append(message.content);return ('coding' if message.content=='code' else 'fast','fixture')
    async def send(*args):pass
    client.first_reply=first;client.send_reply=send
    await client.specialist_lock.acquire()
    coding=asyncio.create_task(client.process_message(types.SimpleNamespace(content='code')))
    await asyncio.sleep(0)
    hello=asyncio.create_task(client.process_message(types.SimpleNamespace(content='hello')))
    await asyncio.wait_for(hello,1)
    assert calls==['code','hello'] and not coding.done()
    coding.cancel();await asyncio.gather(coding,return_exceptions=True)
    assert client.queue._unfinished_tasks==0
asyncio.run(concurrency_check())
print('PASS: main replies can complete while a specialist is occupied.')

async def participation_check():
    definition=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='GrevMind')
    records=[];sent=[];requests=[]
    env={'discord':types.SimpleNamespace(Client=object),'asyncio':asyncio,'json':json,'re':re,'time':time,'os':os,
        'MODELS':{'fast':'test-main','coding':'test-coder'},'MAIN':'test-provider','participation_mode':participation_mode,'stop_requested':stop_requested,
        'permitted':lambda m:True,'record':lambda who,text:records.append((who,text)),'turns':lambda:list(records),
        'conversation_payload':conversation_payload,'checked_route':checked_route}
    exec(compile(ast.Module(body=[definition],type_ignores=[]),'discord-participation-fixture','exec'),env)
    client=env['GrevMind']();client.user=types.SimpleNamespace(id=999);client.contexts={};client.last_reply={};client.human_sequence=0;client.last_interjection=0;client.muted_until={};client.queue=asyncio.Queue(maxsize=8)
    client.main_lock=asyncio.Lock();client.slots=asyncio.Semaphore(8)
    class Typing:
        async def __aenter__(self):return self
        async def __aexit__(self,*args):pass
    def message(mid,text,author=10,reference=None,mentions=None):
        return types.SimpleNamespace(id=mid,content=text,clean_content=text,author=types.SimpleNamespace(id=author,display_name='Tester'),mentions=mentions or [],reference=reference,guild=types.SimpleNamespace(name='Test server'),channel=types.SimpleNamespace(name='test-channel',typing=Typing))
    async def model(endpoint,payload):requests.append(payload);return 'Alright.'
    async def send(message,text):sent.append(text)
    client.model=model;client.send_reply=send
    await client.on_message(message(1,'I am getting food.'))
    assert client.queue.empty() and len(records)==1 and not requests and not sent
    await client.on_message(message(2,'Anyone know this?',reference=types.SimpleNamespace(resolved=types.SimpleNamespace(author=types.SimpleNamespace(id=20)),message_id=50)))
    assert client.queue.empty() and len(records)==2
    direct=message(3,'GrevMind, are you there?')
    await client.on_message(direct);assert client.queue.qsize()==1
    queued=client.queue.get_nowait();await client.process_message(queued)
    assert sum(text==direct.clean_content for who,text in records)==1,records
    assert len(sent)==1 and len(requests)==1
    client.last_reply={'author':10,'message_id':100,'sequence':client.human_sequence,'at':time.monotonic()}
    await client.on_message(message(4,'what?'));assert client.queue.qsize()==1
    queued=client.queue.get_nowait();client.queue.task_done();client.contexts.pop(queued.id)
    await client.on_message(message(5,'I am back.',author=20))
    await client.on_message(message(6,'what?'));assert client.queue.empty()
    await client.on_message(message(7,'GrevMind, stop replying'));assert client.queue.empty() and client.muted_until
    await client.on_message(message(8,'anyone know how RAM works?'));assert client.queue.empty()
    await client.on_message(message(9,'GrevMind, answer this'));assert client.queue.qsize()==1 and not client.muted_until
    queued=client.queue.get_nowait();client.queue.task_done();client.contexts.pop(queued.id)
    await client.on_message(message(10,'anyone know how RAM works?'));assert client.queue.qsize()==1
    async def decline(*args):return False
    assert await client.worth_saying(message(11,'anyone know this?'),[]) is False
    async def decision(endpoint,payload):return '{"should_reply":true}'
    client.model=decision
    assert await client.worth_saying(message(11,'anyone know how RAM works?'),[]) is True
    client.worth_saying=decline
    before=len(sent);queued=client.queue.get_nowait();await client.process_message(queued)
    assert len(sent)==before and client.queue._unfinished_tasks==0
asyncio.run(participation_check())
print('PASS: unaddressed chat is retained silently; direct mentions, replies and follow-ups work; peer replies stay quiet; declined interjections send nothing; messages are not duplicated.')

