"""Private GrevMind chat for the dashboard: conversations in SQLite, replies streamed from the core's web endpoint."""
import json,os,pathlib,re,sqlite3,threading,time,urllib.error,urllib.request,uuid

DATA=pathlib.Path(os.environ.get('CHAT_DIR','/data'))
CORE=os.environ.get('CORE_URL','http://core:8000')
# GrevMind Cloud runs on the workbench, which holds the ChatGPT (Codex) and Claude sign-ins; the core and Discord never see it.
WORKBENCH=os.environ.get('WORKBENCH_URL','http://workbench:8095')
WORKBENCH_TOKEN=pathlib.Path(os.environ.get('WORKBENCH_TOKEN_FILE','/run/workbench.token'))
CLOUD='grevmind-cloud'
CLOUD_SEND=200000  # characters of recent chat sent to the workbench; it trims further for the prompt
LOCK=threading.Lock()

def config():
    """Web adapter key (and owner id, so the private profile applies) from a root-of-trust file, never the page."""
    path=pathlib.Path(os.environ.get('CHAT_CONFIG_FILE','/run/chat.json'))
    value=json.loads(path.read_text()) if path.exists() else {}
    if len(value.get('web_api_key',''))<32:raise RuntimeError('Chat is not configured')
    return value

def db():
    connection=sqlite3.connect(DATA/'chats.sqlite',timeout=10)
    connection.execute('CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY,title TEXT,created REAL,updated REAL)')
    connection.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT,chat TEXT,role TEXT,content TEXT,at REAL,complete INTEGER)')
    connection.execute('CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat,id)')
    for table in ('chats','messages'):
        if 'model' not in {row[1] for row in connection.execute('PRAGMA table_info('+table+')')}:connection.execute('ALTER TABLE '+table+' ADD COLUMN model TEXT')
    columns={row[1] for row in connection.execute('PRAGMA table_info(chats)')}
    for column,kind in (('folder','TEXT'),('archived','INTEGER DEFAULT 0'),('pinned','INTEGER DEFAULT 0')):
        if column not in columns:connection.execute('ALTER TABLE chats ADD COLUMN '+column+' '+kind)
    connection.execute('CREATE TABLE IF NOT EXISTS folders (id TEXT PRIMARY KEY,name TEXT,created REAL)')
    return connection

def headers():
    settings=config();result={'Content-Type':'application/json','Authorization':'Bearer '+settings['web_api_key']}
    if settings.get('owner_id'):result['X-OpenWebUI-User-Id']=settings['owner_id']
    return result

def models():
    """Whatever the core currently offers the web surface (Coder only appears once it is running)."""
    with urllib.request.urlopen(urllib.request.Request(CORE+'/v1/models',headers=headers()),timeout=5) as response:
        names={'grevmind':'GrevMind Auto','grevmind-deep':'GrevMind Deep','grevmind-coder':'GrevMind Coder'}
        found=[{'id':model['id'],'name':model.get('name') or names.get(model['id'],model['id']),'description':model.get('description','')} for model in json.load(response)['data']]
    return found+[{'id':CLOUD,'name':'GrevMind Cloud','description':'ChatGPT answers first; Claude checks it when you ask'}]

def valid(chat):return isinstance(chat,str) and len(chat)==32 and all(c in '0123456789abcdef' for c in chat)

def chats():
    with LOCK,db() as connection:
        return [{'id':i,'title':t,'updated':u,'model':m,'folder':f,'archived':bool(a),'pinned':bool(p)}
                for i,t,u,m,f,a,p in connection.execute('SELECT id,title,updated,model,folder,archived,pinned FROM chats ORDER BY updated DESC LIMIT 1000')]

def update(chat,data):
    """Rename, file in a folder, pin or archive a chat."""
    if not valid(chat) or not isinstance(data,dict):raise ValueError('Unknown chat')
    changes={}
    if 'title' in data:
        title=' '.join(str(data['title']).split())[:80]
        if not title:raise ValueError('Give it a name')
        changes['title']=title
    for flag in ('archived','pinned'):
        if flag in data:changes[flag]=int(bool(data[flag]))
    with LOCK,db() as connection:
        if 'folder' in data:
            folder=data['folder'] or None
            if folder and not connection.execute('SELECT 1 FROM folders WHERE id=?',(folder,)).fetchone():raise ValueError('No such folder')
            changes['folder']=folder
        if not changes:raise ValueError('Nothing to change')
        found=connection.execute('UPDATE chats SET '+','.join(key+'=?' for key in changes)+' WHERE id=?',(*changes.values(),chat)).rowcount
        if not found:raise ValueError('Unknown chat')

def folders():
    with LOCK,db() as connection:
        return [{'id':i,'name':n} for i,n in connection.execute('SELECT id,name FROM folders ORDER BY name COLLATE NOCASE')]

def folder_name(data):
    name=' '.join(str((data or {}).get('name','')).split())[:60] if isinstance(data,dict) else ''
    if not name:raise ValueError('Give the folder a name')
    return name

def save_folder(folder,data):
    """Create a folder (folder None) or rename one."""
    name=folder_name(data)
    with LOCK,db() as connection:
        if folder is None:
            folder=uuid.uuid4().hex;connection.execute('INSERT INTO folders(id,name,created) VALUES (?,?,?)',(folder,name,time.time()))
        elif not valid(folder) or not connection.execute('UPDATE folders SET name=? WHERE id=?',(name,folder)).rowcount:raise ValueError('No such folder')
    return folder

def delete_folder(folder):
    """The folder goes; its chats stay, unfiled."""
    if not valid(folder):raise ValueError('No such folder')
    with LOCK,db() as connection:
        connection.execute('UPDATE chats SET folder=NULL WHERE folder=?',(folder,));connection.execute('DELETE FROM folders WHERE id=?',(folder,))

def messages(chat):
    if not valid(chat):raise ValueError('Unknown chat')
    with LOCK,db() as connection:
        if not connection.execute('SELECT 1 FROM chats WHERE id=?',(chat,)).fetchone():raise ValueError('Unknown chat')
        return [{'role':r,'content':c,'complete':bool(k),'model':m} for r,c,k,m in connection.execute('SELECT role,content,complete,model FROM messages WHERE chat=? ORDER BY id',(chat,))]

def create():
    chat=uuid.uuid4().hex;now=time.time()
    with LOCK,db() as connection:connection.execute('INSERT INTO chats(id,title,created,updated) VALUES (?,?,?,?)',(chat,'New chat',now,now))
    return chat

def delete(chat):
    if not valid(chat):raise ValueError('Unknown chat')
    with LOCK,db() as connection:
        connection.execute('DELETE FROM messages WHERE chat=?',(chat,));connection.execute('DELETE FROM chats WHERE id=?',(chat,))

def add(chat,role,content,complete=True,model=None):
    now=time.time()
    with LOCK,db() as connection:
        connection.execute('INSERT INTO messages(chat,role,content,at,complete,model) VALUES (?,?,?,?,?,?)',(chat,role,content,now,int(complete),model))
        # The chat remembers the mode it was sent in, not which cloud model answered.
        if model and role=='user':connection.execute('UPDATE chats SET model=? WHERE id=?',(model,chat))
        if role=='user' and connection.execute("SELECT title FROM chats WHERE id=?",(chat,)).fetchone()[0]=='New chat':
            connection.execute('UPDATE chats SET title=? WHERE id=?',(' '.join(content.split())[:60] or 'New chat',chat))
        connection.execute('UPDATE chats SET updated=? WHERE id=?',(now,chat))

LIVE={}  # chat id -> Reply, while GrevMind is still answering in it
LIVE_LOCK=threading.Lock()

class Reply:
    """A reply being written. It runs on its own thread, so closing or backgrounding the page doesn't stop it;
    any page that opens the chat follows along from the start."""
    def __init__(self):self.events=[];self.done=False;self.stopped=False;self.cond=threading.Condition()
    def push(self,event):
        with self.cond:self.events.append(event);self.cond.notify_all()
    def finish(self):
        with self.cond:self.done=True;self.cond.notify_all()
    def follow(self,write,idle=lambda:None):
        """write(event) for everything so far and everything to come; idle() every 15s of quiet."""
        seen=0
        while True:
            with self.cond:
                if seen==len(self.events) and not self.done:self.cond.wait(15)
                new=self.events[seen:];seen+=len(new);over=self.done and seen==len(self.events)
            for event in new:write(event)
            if over:return
            if not new:idle()

def live(chat):
    with LIVE_LOCK:return LIVE.get(chat)

def stop(chat):
    reply=live(chat)
    if reply:reply.stopped=True
    return bool(reply)

def start(chat,content,model='grevmind'):
    """Store the user turn and start the reply in the background. Returns the Reply to follow."""
    if not isinstance(content,str) or not content.strip() or len(content)>32000:raise ValueError('Write a message')
    if not isinstance(model,str) or not model.startswith('grevmind'):raise ValueError('Pick a model')
    history=messages(chat)
    with LIVE_LOCK:
        if chat in LIVE:raise ValueError('GrevMind is still answering this chat')
        reply=LIVE[chat]=Reply()
    try:
        if history and history[-1]['role']=='user':history.pop()  # an unanswered turn is replaced, not doubled
        add(chat,'user',content,model=model)
    except Exception:
        with LIVE_LOCK:LIVE.pop(chat,None)
        raise
    if model==CLOUD:
        threading.Thread(target=cloud,args=(chat,cloud_turns(history)+[{'role':'user','content':content}],'codex',reply),daemon=True).start()
        return reply
    turns=[{'role':m['role'],'content':m['content']} for m in history if m['content']]+[{'role':'user','content':content}]
    threading.Thread(target=answer,args=(chat,turns,model,reply),daemon=True).start()
    return reply

FOOTER=re.compile(r'\n*---\n\*Model: [^\n]*\*\s*$')
def footer(name):return '\n\n---\n*Model: '+re.sub(r'[\r\n*<>]',' ',name)[:120]+' · GrevMind Cloud*'

def speaker(message):
    model=message.get('model') or ''
    return model.split(':',1)[1] if model.startswith(CLOUD+':') else 'grevmind'

def cloud_turns(history):
    turns=[{'role':m['role'],'content':FOOTER.sub('',m['content']) if m['role']=='assistant' else m['content'],**({'by':speaker(m)} if m['role']=='assistant' else {})} for m in history if m['content']]
    kept=[];size=0
    for turn in reversed(turns):
        size+=len(turn['content'])
        if size>CLOUD_SEND and kept:break
        kept.append(turn)
    return kept[::-1]

def check(chat):
    """Have Claude check ChatGPT's latest answer. Only ever started by Grev pressing the button."""
    history=messages(chat)
    if not history or history[-1]['role']!='assistant' or speaker(history[-1])!='codex':raise ValueError('There is no ChatGPT answer to check')
    with LIVE_LOCK:
        if chat in LIVE:raise ValueError('GrevMind is still answering this chat')
        reply=LIVE[chat]=Reply()
    threading.Thread(target=cloud,args=(chat,cloud_turns(history),'claude',reply),daemon=True).start()
    return reply

def cloud(chat,turns,agent,reply):
    """Stream ChatGPT's answer or Claude's check from the workbench into the Reply, then store whatever arrived."""
    parts=[];complete=False;name=None
    try:
        try:token=WORKBENCH_TOKEN.read_text().strip()
        except OSError:raise RuntimeError('The workbench is not set up yet') from None
        request=urllib.request.Request(WORKBENCH+'/chat',json.dumps({'agent':agent,'turns':turns}).encode(),{'X-Workbench-Token':token,'Content-Type':'application/json'})
        try:response=urllib.request.urlopen(request,timeout=660)
        except urllib.error.HTTPError as error:raise RuntimeError(json.loads(error.read() or b'{}').get('error') or 'The workbench said no') from None
        except urllib.error.URLError:raise RuntimeError('The workbench is not running') from None
        with response:
            complete=True
            for line in response:
                if reply.stopped:complete=False;break
                if not line.strip():continue
                event=json.loads(line)
                name=event.get('model') or name
                if event.get('text'):parts.append(event['text']);reply.push({'text':event['text']})
                if event.get('error'):complete=False;reply.push({'error':event['error']})
        if complete and not parts:complete=False;reply.push({'error':'GrevMind Cloud did not answer'})
        # The same footer as the core's web replies, so the page shows which model answered.
        if complete and name:parts.append(footer(name));reply.push({'text':parts[-1]})
    except RuntimeError as error:reply.push({'error':str(error)[:300]})
    except Exception as error:complete=False;reply.push({'error':'GrevMind Cloud did not answer: '+type(error).__name__})
    finally:
        try:
            if parts:add(chat,'assistant',''.join(parts),complete,CLOUD+':'+agent)
        finally:
            if reply.stopped:reply.push({'stopped':True})
            with LIVE_LOCK:LIVE.pop(chat,None)
            reply.finish()

def answer(chat,turns,model,reply):
    """Stream the core's reply into the Reply, then store whatever arrived."""
    parts=[];complete=False
    try:
        request=urllib.request.Request(CORE+'/v1/chat/completions',json.dumps({'model':model,'stream':True,'messages':turns}).encode(),headers())
        with urllib.request.urlopen(request,timeout=330) as response:
            for line in response:
                if reply.stopped:break
                if not line.startswith(b'data:'):continue
                raw=line[5:].strip()
                if raw==b'[DONE]':complete=True;break
                for choice in json.loads(raw).get('choices',[]):
                    delta=choice.get('delta',{})
                    if delta.get('content'):parts.append(delta['content']);reply.push({'text':delta['content'],'phase':delta.get('grevmind_phase')})
    except Exception as error:reply.push({'error':'GrevMind did not answer: '+type(error).__name__})
    finally:
        try:
            if parts:add(chat,'assistant',''.join(parts),complete,model)
        finally:
            if reply.stopped:reply.push({'stopped':True})
            with LIVE_LOCK:LIVE.pop(chat,None)
            reply.finish()
