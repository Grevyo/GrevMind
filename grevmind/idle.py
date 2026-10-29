"""Admission before wake: optional Discord turns cannot load a sleeping model."""
import copy,json,os,secrets,threading,urllib.request

class WakeLines:
    def __init__(self,path,state_path=None):
        data=json.loads(path.read_text()) if path.exists() else {}
        self.lines=data.get('lines',[]) if data.get('approved') is True else []
        if self.lines and (not 30<=len(self.lines)<=100 or any(not isinstance(line,str) or not line or len(line)>200 or any(ord(c)<32 for c in line) for line in self.lines) or len(set(self.lines))!=len(self.lines)):raise ValueError('Invalid approved wake lines')
        self.last=None;self.lock=threading.Lock();self.state_path=state_path
        if state_path is not None and state_path.exists() and state_path.stat().st_size<=1000:
            try:self.last=json.loads(state_path.read_text()).get('last')
            except (OSError,ValueError):pass
    def pick(self):
        if not self.lines:raise ValueError('Wake lines require approval before enabling idle mode')
        with self.lock:
            line=secrets.choice([line for line in self.lines if line!=self.last]);self.last=line
            if self.state_path is not None:
                temporary=self.state_path.with_suffix('.tmp');temporary.write_text(json.dumps({'last':line})+'\n');temporary.chmod(0o600);os.replace(temporary,self.state_path)
            return line

class Session:
    def __init__(self,client):self.original=client;self.client=None;self.key=None
    def call(self,path,data,timeout=10):
        request=urllib.request.Request(self.original.url+'/lifecycle/'+path,data=json.dumps(data).encode(),headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=timeout) as response:return json.load(response)
    def acquire(self,direct):
        value=self.call('acquire',{'direct':direct})
        if value.get('admitted') is not True:return value
        key=value.get('lease')
        if not isinstance(key,str) or len(key)!=48:raise ValueError('Invalid model admission')
        self.key=key;self.client=copy.copy(self.original);self.client.lease=key
        return value
    def wake(self,timeout=150):self.call('wake',{'lease':self.key},timeout=timeout)
    def close(self):
        if self.key:
            try:self.call('release',{'lease':self.key})
            except (OSError,ValueError):pass

WAKE_BEGIN='<!-- grevmind:wake -->'
WAKE_END='<!-- /grevmind:wake -->'
