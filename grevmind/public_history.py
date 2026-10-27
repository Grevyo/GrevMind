"""Public Discord text/voice transcript store; never opens the private web database."""
import json,pathlib,sqlite3
from contextlib import contextmanager
from .history import clean

class PublicHistory:
    def __init__(self,path):
        self.path=pathlib.Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY,event TEXT UNIQUE,server TEXT,role TEXT,speaker TEXT,content TEXT,medium TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS decisions (event TEXT PRIMARY KEY,mode TEXT)')
            columns={row[1] for row in db.execute('PRAGMA table_info(decisions)')}
            if 'author' not in columns:db.execute('ALTER TABLE decisions ADD COLUMN author TEXT')
            if 'identity' not in columns:db.execute('ALTER TABLE decisions ADD COLUMN identity TEXT')
    @contextmanager
    def db(self):
        connection=sqlite3.connect(self.path,timeout=15)
        try:
            with connection:yield connection
        finally:connection.close()
    def record(self,event,server,role,speaker,content,medium='text'):
        if role not in ('user','assistant'):raise ValueError('Public conversation roles only')
        with self.db() as db:
            result=db.execute('INSERT OR IGNORE INTO turns(event,server,role,speaker,content,medium) VALUES (?,?,?,?,?,?)',
              (str(event),str(server),role,str(speaker),clean(content) if role=='assistant' else content,medium))
            return result.rowcount==1
    def turns(self,server):
        return self.read_turns(str(server))
    def read_turns(self,server,through=None):
        sql="SELECT t.role,t.speaker,t.content,t.medium,d.author,d.identity,d.mode,t.event FROM turns t LEFT JOIN decisions d ON d.event=CASE WHEN t.role='assistant' AND substr(t.event,1,10)='assistant:' THEN substr(t.event,11) ELSE t.event END WHERE t.server=?"
        params=[server]
        if through is not None:sql+=' AND t.id<=?';params.append(through)
        with self.db() as db:rows=db.execute(sql+' ORDER BY t.id',params).fetchall()
        result=[]
        for role,name,content,medium,author,identity,mode,event in rows:
            turn={'role':role,'content':content}
            if role=='user':
                turn['name']=name
                if author:
                    metadata=json.loads(identity) if identity else {'user_id':author,'username':'','display_name':name,'mentions':[],'reply_to':{}}
                    metadata['medium']=medium;metadata['engagement']='optional' if mode=='consider' else 'direct' if mode=='direct' else 'observed'
                    turn['discord']=metadata
            elif author:
                turn['discord']={'speaker':'GrevMind','medium':medium,'reply_to':{'user_id':author,'message_id':event[10:]}}
            result.append(turn)
        return result
    def delivered(self,event,server,text,medium):
        inserted=self.record('assistant:'+event,server,'assistant','GrevMind',text,medium)
        if not inserted:
            with self.db() as db:
                db.execute("UPDATE turns SET content=? WHERE event=? AND server=? AND role='assistant'",(clean(text),'assistant:'+event,str(server)))
        return inserted
    def event(self,event):
        with self.db() as db:row=db.execute('SELECT id,server,role,speaker,content,medium FROM turns WHERE event=?',(str(event),)).fetchone()
        if not row or row[2]!='user':raise ValueError('Unknown public input event')
        return dict(zip(('id','server','role','speaker','content','medium'),row))
    def through(self,event):
        item=self.event(event)
        return self.read_turns(item['server'],item['id'])
    def is_latest_user(self,event):
        item=self.event(event)
        with self.db() as db:latest=db.execute("SELECT MAX(id) FROM turns WHERE server=? AND role='user'",(item['server'],)).fetchone()[0]
        return latest==item['id']
    def decision(self,event,mode=None,author=None,identity=None):
        with self.db() as db:
            if mode is not None:db.execute('INSERT OR REPLACE INTO decisions(event,mode,author,identity) VALUES (?,?,?,?)',(str(event),mode,author,json.dumps(identity) if identity else None))
            row=db.execute('SELECT mode FROM decisions WHERE event=?',(str(event),)).fetchone()
        return row[0] if row else None
    def author(self,event):
        with self.db() as db:row=db.execute('SELECT author FROM decisions WHERE event=?',(str(event),)).fetchone()
        return row[0] if row else None
