"""Public Discord text/voice transcript store; never opens the private web database."""
import pathlib,sqlite3
from contextlib import contextmanager
from .history import clean

class PublicHistory:
    def __init__(self,path):
        self.path=pathlib.Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY,event TEXT UNIQUE,server TEXT,role TEXT,speaker TEXT,content TEXT,medium TEXT)')
    @contextmanager
    def db(self):
        connection=sqlite3.connect(self.path,timeout=15)
        try:
            with connection:yield connection
        finally:connection.close()
    def record(self,event,server,role,speaker,content,medium='text'):
        if role not in ('user','assistant'):raise ValueError('Public conversation roles only')
        with self.db() as db:db.execute('INSERT OR IGNORE INTO turns(event,server,role,speaker,content,medium) VALUES (?,?,?,?,?,?)',
            (str(event),str(server),role,str(speaker),clean(content) if role=='assistant' else content,medium))
    def turns(self,server):
        with self.db() as db:rows=db.execute('SELECT role,speaker,content FROM turns WHERE server=? ORDER BY id',(str(server),)).fetchall()
        return [dict(role=role,content=content,**({'name':name} if role=='user' else {})) for role,name,content in rows]
