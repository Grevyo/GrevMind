"""Own one fixed llama-server child; idle unload without Docker socket access."""
import contextlib,hashlib,http.client,json,os,pathlib,secrets,subprocess,sys,threading,time,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

def log(event,**fields):print(json.dumps({'event':event,**fields}),flush=True)

class Controller:
    def __init__(self,backend,ttl=900,clock=time.monotonic):
        if not 1<=ttl<=86400:raise ValueError('Invalid idle timeout')
        self.backend=backend;self.ttl=ttl;self.clock=clock
        self.lock=threading.RLock();self.io=threading.Lock();self.state='asleep';self.leases={};self.last_used=clock();self.last_error=None
    def expire(self):
        now=self.clock()
        for key in list(self.leases):
            if self.leases[key]<now:self.leases.pop(key)
    def acquire(self,direct):
        with self.lock:
            self.expire()
            if self.state=='awake' and not self.backend.running():self.state='asleep'
            if not direct and self.state!='awake':return {'admitted':False,'state':self.state}
            key=secrets.token_hex(24);self.leases[key]=self.clock()+1800
            return {'admitted':True,'lease':key,'cold':self.state!='awake','state':self.state}
    def valid(self,key):
        with self.lock:
            self.expire()
            return isinstance(key,str) and key in self.leases
    def wake(self,key):
        if not self.valid(key):raise PermissionError('No active lease')
        with self.io:
            with self.lock:
                if not self.valid(key):raise PermissionError('Lease expired')
                if self.state=='awake' and self.backend.running():return
                self.state='waking'
            try:self.backend.start()
            except BaseException:
                with self.lock:self.state='asleep';self.last_error='load_failed'
                self.backend.stop();raise
            with self.lock:self.state='awake';self.last_error=None
            log('model_awake')
    def release(self,key):
        with self.lock:
            if self.leases.pop(key,None) is not None:self.last_used=self.clock()
    def tick(self):
        with self.io:
            with self.lock:
                self.expire()
                if self.state!='awake' or self.leases or self.clock()-self.last_used<self.ttl:return False
                self.state='saving'
            try:self.backend.save()
            except Exception:
                with self.lock:self.last_error='cache_save_failed'
                log('slot_save_failed',fallback='cold_prefill_on_next_wake')
            with self.lock:
                # A request can be admitted while save is in progress. It gets its
                # filler immediately, and the impending unload is then cancelled.
                if self.leases:self.state='awake';return False
                self.state='stopping'
            try:self.backend.stop()
            except Exception:
                with self.lock:self.state='awake';self.last_error='stop_failed'
                raise
            with self.lock:self.state='asleep'
            log('model_asleep');return True
    def status(self):
        with self.lock:
            self.expire()
            return {'state':self.state,'active_requests':len(self.leases),'idle_seconds':max(0,self.clock()-self.last_used),'ttl_seconds':self.ttl,'last_error':self.last_error}

class Backend:
    def __init__(self,args,folder,restore=True,binary='/opt/llama/llama-server',port=8081,spawn=subprocess.Popen):
        self.process=None;self.args=list(args);self.restore=restore;self.binary=binary;self.port=port;self.spawn=spawn
        self.folder=pathlib.Path(folder);self.folder.mkdir(mode=0o700,parents=True,exist_ok=True);self.folder.chmod(0o700)
        def value(flag):return self.args[self.args.index(flag)+1]
        model=pathlib.Path(value('--model'));info=model.stat()
        identity={'binary':hashlib.sha256(pathlib.Path(binary).read_bytes()).hexdigest(),'args':self.args,'model_size':info.st_size,'model_mtime_ns':info.st_mtime_ns,'deployment':os.environ.get('CACHE_ID','')}
        self.name=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()+'.bin'
        for flag in ('--host','--port','--slot-save-path','--sleep-idle-seconds'):
            while flag in self.args:
                index=self.args.index(flag);del self.args[index:index+2]
        self.args+=['--host','127.0.0.1','--port',str(port),'--slot-save-path',str(self.folder),'--sleep-idle-seconds','-1']
    def call(self,path,data=None,timeout=10):
        request=urllib.request.Request('http://127.0.0.1:'+str(self.port)+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
        with urllib.request.urlopen(request,timeout=timeout) as response:return json.load(response)
    def running(self):return self.process is not None and self.process.poll() is None
    def start(self):
        if self.running():return
        self.process=self.spawn([self.binary]+self.args)
        for _ in range(2*int(os.environ.get('LOAD_SECONDS','120'))):
            if not self.running():raise RuntimeError('Model child exited during load')
            try:
                if self.call('/health',timeout=1).get('status')=='ok':break
            except (OSError,ValueError):pass
            time.sleep(0.5)
        else:raise RuntimeError('Model load deadline exceeded')
        cache=self.folder/self.name
        if self.restore and cache.is_file():
            try:
                value=self.call('/slots/0?action=restore',{'filename':self.name},timeout=30)
                log('slot_restored',tokens=value.get('n_restored'),bytes=value.get('n_read'),milliseconds=value.get('timings',{}).get('restore_ms'))
            except (OSError,ValueError):log('slot_restore_failed',fallback='cold_prefill')
    def save(self):
        if not self.running():return
        partial=self.name+'.partial';value=self.call('/slots/0?action=save',{'filename':partial},timeout=45)
        if value.get('n_saved',0)>0:
            path=self.folder/partial;path.chmod(0o600);os.replace(path,self.folder/self.name)
        log('slot_saved',tokens=value.get('n_saved'),bytes=value.get('n_written'),milliseconds=value.get('timings',{}).get('save_ms'))
    def stop(self):
        if self.running():
            self.process.terminate()
            try:self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait(timeout=10)
        self.process=None

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def answer(self,status,value):
        raw=json.dumps(value).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/health':return self.answer(200,{'status':'ok','model_state':self.server.manager.status()['state'],'generation_checked':False})
        if self.path=='/lifecycle/status':return self.answer(200,self.server.manager.status())
        return self.answer(404,{'error':'Not found'})
    def do_POST(self):
        manager=self.server.manager
        try:
            self.connection.settimeout(180);length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=2_000_000:raise ValueError('Request size')
            raw=self.rfile.read(length);data=json.loads(raw)
            if not isinstance(data,dict):raise ValueError('Object required')
            if self.path=='/lifecycle/acquire':
                if not isinstance(data.get('direct'),bool):raise ValueError('Explicit admission required')
                return self.answer(200,manager.acquire(data['direct']))
            if self.path in ('/lifecycle/wake','/lifecycle/release'):
                key=data.get('lease')
                if not manager.valid(key):raise PermissionError('No active lease')
                if self.path.endswith('/wake'):manager.wake(key)
                else:manager.release(key)
                return self.answer(200,{'ok':True})
            if self.path not in ('/apply-template','/tokenize','/v1/chat/completions','/completion'):return self.answer(404,{'error':'Not found'})
            if not manager.valid(self.headers.get('X-GrevMind-Lease')):raise PermissionError('Active request admission required')
            if manager.status()['state']!='awake':return self.answer(503,{'error':'Model is not ready'})
        except PermissionError:return self.answer(403,{'error':'Request admission denied'})
        except (ValueError,TypeError):return self.answer(400,{'error':'Invalid request'})
        except Exception:return self.answer(503,{'error':'Local model could not wake'})
        upstream=http.client.HTTPConnection('127.0.0.1',self.server.backend_port,timeout=180)
        try:
            upstream.request('POST',self.path,body=raw,headers={'Content-Type':'application/json'})
            response=upstream.getresponse();self.send_response(response.status)
            for name in ('Content-Type','Content-Length','Cache-Control'):
                if response.getheader(name) is not None:self.send_header(name,response.getheader(name))
            self.send_header('Connection','close');self.end_headers();self.close_connection=True
            while block:=response.read1(8192):self.wfile.write(block);self.wfile.flush()
        except (OSError,TimeoutError):self.close_connection=True
        finally:upstream.close()

def main():
    os.umask(0o077)
    backend=Backend(sys.argv[1:],'/slots',restore=os.environ.get('RESTORE_SLOTS','1')=='1')
    manager=Controller(backend,int(os.environ.get('IDLE_SECONDS','900')))
    server=ThreadingHTTPServer(('0.0.0.0',8080),Handler);server.manager=manager;server.backend_port=8081
    def watch():
        while True:
            time.sleep(1)
            try:manager.tick()
            except Exception:log('idle_watch_error')
    threading.Thread(target=watch,daemon=True).start()
    try:server.serve_forever()
    finally:backend.stop()

if __name__=='__main__':main()
