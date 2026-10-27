"""Public Discord text/voice transcript store; never opens the private web database."""
import pathlib,sqlite3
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
        with self.db() as db:rows=db.execute('SELECT role,speaker,content FROM turns WHERE server=? ORDER BY id',(str(server),)).fetchall()
        return [dict(role=role,content=content,**({'name':name} if role=='user' else {})) for role,name,content in rows]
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
        with self.db() as db:rows=db.execute('SELECT role,speaker,content FROM turns WHERE server=? AND id<=? ORDER BY id',(item['server'],item['id'])).fetchall()
        return [dict(role=role,content=content,**({'name':name} if role=='user' else {})) for role,name,content in rows]
    def decision(self,event,mode=None,author=None):
        with self.db() as db:
            if mode is not None:db.execute('INSERT OR REPLACE INTO decisions(event,mode,author) VALUES (?,?,?)',(str(event),mode,author))
            row=db.execute('SELECT mode FROM decisions WHERE event=?',(str(event),)).fetchone()
        return row[0] if row else None
    def author(self,event):
        with self.db() as db:row=db.execute('SELECT author FROM decisions WHERE event=?',(str(event),)).fetchone()
        return row[0] if row else None
