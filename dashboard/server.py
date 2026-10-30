"""GrevMind dashboard: private chat, the Code workbench, plus read-only model state, GPUs, services, requests and Discord activity."""
import chat,hashlib,hmac,json,os,pathlib,re,secrets,sqlite3,subprocess,threading,time,urllib.error,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

KEY=os.environ.get('DASHBOARD_KEY','')
if not KEY and os.environ.get('DASHBOARD_KEY_FILE'):KEY=pathlib.Path(os.environ['DASHBOARD_KEY_FILE']).read_text().strip()
STATE=pathlib.Path(os.environ.get('STATE_DIR','/state'))
HERE=pathlib.Path(__file__).parent
# One header for every page, so the tabs always match.
HEADER=b'''<header class="gm-head"><button id="menu" type="button" aria-label="Menu">&#9776;</button>
<a class="gm-brand" href="/chat"><img src="/logo.png" alt=""><span>GrevMind</span></a>
<div class="gm-state" id="gmState"><i></i><span>Gemma</span></div>
<nav class="gm-nav"><a href="/chat">Chat</a><a href="/code">Code</a><a href="/">Status</a><a href="/rate">Blind test</a></nav>
<button id="gmSound" type="button" title="Sounds on">&#9834;</button>
<a class="gm-out" href="/logout">Sign out</a></header>'''
def page(name):return (HERE/name).read_bytes().replace(b'<!--GM-HEADER-->',HEADER)
PAGE=page('index.html');RATE_PAGE=page('rate.html');CHAT_PAGE=page('chat.html');CODE_PAGE=page('code.html')
SHARED={'/ui.css':((HERE/'ui.css').read_bytes(),'text/css; charset=utf-8'),'/ui.js':((HERE/'ui.js').read_bytes(),'text/javascript; charset=utf-8')}
WORKBENCH=os.environ.get('WORKBENCH_URL','http://workbench:8095')
WORKBENCH_TOKEN=pathlib.Path(os.environ.get('WORKBENCH_TOKEN_FILE','/run/workbench.token'))
BLIND=pathlib.Path(os.environ.get('BLIND_DIR','/blind'))
ICON=b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#171a21"/><circle cx="32" cy="30" r="15" fill="none" stroke="#6b8cff" stroke-width="5"/><circle cx="26" cy="28" r="3" fill="#3fbf7f"/><circle cx="38" cy="28" r="3" fill="#3fbf7f"/><path d="M24 50h16" stroke="#6b8cff" stroke-width="5" stroke-linecap="round"/></svg>'''
SERVICES={'Chat model (Gemma)':'http://llama:8080/health','Core':'http://core:8000/health',
  'Research broker':'http://research:8003/health','Search (SearXNG)':'http://search:8080/healthz','Speech':'http://speech:8001/health',
  'Code workbench':WORKBENCH+'/health','Local coder':'http://coder:8080/health'}
OPTIONAL={'Local coder'}  # shown as "not set up" rather than down until it is deployed
MAIN_GPU=os.environ.get('MAIN_GPU_UUID','');CODER_GPU=os.environ.get('CODER_GPU_UUID','')
BENCHMARKS=pathlib.Path(os.environ.get('BENCHMARK_DIR','/benchmarks'))
SESSIONS={};LOCK=threading.Lock();FAILED=[]
# Ship it: you approve a checkpoint of the GrevMind project here, its tests run in the workbench sandbox,
# then tools/shipper.py (its own container) copies it live. Agents can't write to /ship, so only you can ship.
SHIP=pathlib.Path(os.environ.get('SHIP_DIR','/ship'));SHIP_PROJECT=os.environ.get('SHIP_PROJECT','grevmind')
COMMIT=re.compile(r'^[0-9a-f]{40}$')
VERSION=(HERE/'.shipped').read_text().strip() if (HERE/'.shipped').exists() else ''
def reload_when_shipped(idle,wait=300):
    """The shipper writes .shipped last; then this server exits (once no chat reply is running) and Docker starts it on the new code."""
    def watch():
        while True:
            time.sleep(2)
            try:now=(HERE/'.shipped').read_text().strip()
            except OSError:continue
            if now and now!=VERSION:
                deadline=time.time()+wait
                while not idle() and time.time()<deadline:time.sleep(2)
                os._exit(0)
    threading.Thread(target=watch,daemon=True).start()
def ship_state():
    try:state=json.loads((SHIP/'status.json').read_text())
    except (OSError,ValueError):state={}
    live=str(state.get('live') or VERSION)
    code,body,_=workbench('GET','/projects/'+SHIP_PROJECT+'/ship'+('?since='+live if COMMIT.match(live) else ''))
    try:info=json.loads(body)
    except ValueError:info={}
    if code!=200:info={'error':info.get('error') or 'The workbench did not answer'}
    return dict(info,project=SHIP_PROJECT,live=live,status=state,ready=SHIP.is_dir(),pending=(SHIP/'request.json').exists())
SHIP_LOCK=threading.Lock()
def ship_status(**fields):
    path=SHIP/'status.json'
    try:state=json.loads(path.read_text())
    except (OSError,ValueError):state={}
    state.update(fields,at=time.time())
    temp=SHIP/'status.dashboard.tmp';temp.write_text(json.dumps(state));temp.replace(path)
    return state

def ship(commit):
    if not SHIP.is_dir():raise ValueError('Shipping is not set up on the Zima yet')
    if not COMMIT.match(str(commit)):raise ValueError('Pick a checkpoint to ship')
    if not SHIP_LOCK.acquire(blocking=False):raise ValueError('A ship is already under way')
    try:
        try:state=json.loads((SHIP/'status.json').read_text())
        except (OSError,ValueError):state={}
        if (SHIP/'request.json').exists() or state.get('state') in ('queued','shipping','rolling back') or (state.get('state')=='testing' and time.time()-state.get('at',0)<1200):raise ValueError('A ship is already under way')
        ship_status(state='testing',stage='tests',commit=commit,completed=[],note='Running checkpoint tests')
        try:
            code,body,_=workbench('POST','/projects/'+SHIP_PROJECT+'/check',json.dumps({'commit':commit}).encode())
            result=json.loads(body or b'{}')
            if code!=200:raise ValueError(result.get('error') or 'The tests could not run')
            if not result.get('ok'):
                ship_status(state='failed',stage='tests',note='Checkpoint tests failed. Nothing was shipped. '+str(result.get('summary','')))
                return result
            ship_status(state='queued',stage=None,completed=['tests'],note='Tests passed. Waiting for the shipper.')
            temp=SHIP/'request.tmp';temp.write_text(json.dumps({'commit':commit,'at':time.time()}));temp.replace(SHIP/'request.json')
            return result
        except Exception:
            ship_status(state='failed',stage='tests',note='The shipping request could not finish. Nothing was queued.')
            raise
    finally:SHIP_LOCK.release()
ASSETS={name:(pathlib.Path(__file__).parent/'assets'/name).read_bytes() for name in ('logo.png','icon.png','favicon.png')}
SESSION_DAYS=90
SESSION_FILE=chat.DATA/'sessions.json'

def token_hash(token):return hashlib.sha256(token.encode()).hexdigest()

def load_sessions():
    # Only hashes are stored: a copied file cannot be replayed as a cookie.
    try:SESSIONS.update({k:v for k,v in json.loads(SESSION_FILE.read_text()).items() if v>time.time()})
    except (OSError,ValueError):pass

def save_sessions():
    now=time.time();live={k:v for k,v in SESSIONS.items() if v>now}
    try:
        temporary=SESSION_FILE.with_suffix('.tmp');temporary.write_text(json.dumps(live));temporary.chmod(0o600);temporary.replace(SESSION_FILE)
    except OSError:pass

load_sessions()

def workbench(method,path,body=None):
    # Signed-in requests pass through to the workbench, which only trusts this token.
    try:token=WORKBENCH_TOKEN.read_text().strip()
    except OSError:return 503,b'{"error":"The workbench is not set up yet"}','application/json'
    timeout=660 if method=='POST' and (path=='/projects' or path.endswith('/check')) else 60
    request=urllib.request.Request(WORKBENCH+path,data=body,method=method,headers={'X-Workbench-Token':token,'Content-Type':'application/json'})
    try:
        with urllib.request.urlopen(request,timeout=timeout) as response:return response.status,response.read(),response.headers.get('Content-Type','application/json')
    except urllib.error.HTTPError as error:return error.code,error.read(),'application/json'
    except Exception:return 502,b'{"error":"The workbench is not running"}','application/json'

def fetch(url,timeout=2):
    try:
        with urllib.request.urlopen(url,timeout=timeout) as response:
            raw=response.read(4096)
            try:return response.status,json.loads(raw)
            except ValueError:return response.status,None
    except Exception:return None,None

def gpus():
    try:out=subprocess.run(['nvidia-smi','--query-gpu=index,name,memory.used,memory.total,utilization.gpu,power.draw,temperature.gpu,uuid',
      '--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5).stdout
    except (OSError,subprocess.TimeoutExpired):return []
    rows=[]
    for line in out.strip().splitlines():
        index,name,used,total,util,power,temp,uuid=[part.strip() for part in line.split(',')]
        def number(value):
            try:return float(value)
            except ValueError:return None
        rows.append({'index':int(index),'name':name,'memory_used':number(used),'memory_total':number(total),
          'utilization':number(util),'power':number(power),'temperature':number(temp),'uuid':uuid})
    return rows

_cpu=[None]
def host():
    info={}
    for line in pathlib.Path('/proc/meminfo').read_text().splitlines():
        key,value=line.split(':',1);info[key]=int(value.split()[0])*1024
    fields=[int(x) for x in pathlib.Path('/proc/stat').read_text().splitlines()[0].split()[1:]]
    idle,total=fields[3]+fields[4],sum(fields);cpu=None
    if _cpu[0]:
        previous_idle,previous_total=_cpu[0]
        if total>previous_total:cpu=round(100*(1-(idle-previous_idle)/(total-previous_total)),1)
    _cpu[0]=(idle,total)
    disks=[]
    for label,path in (('Model SSD',STATE),('System disk',pathlib.Path(__file__).parent)):
        try:stats=os.statvfs(path);disks.append({'name':label,'total':stats.f_blocks*stats.f_frsize,'free':stats.f_bavail*stats.f_frsize})
        except OSError:pass
    return {'disks':disks,'memory_total':info['MemTotal'],'memory_available':info['MemAvailable'],'cpu_percent':cpu,
      'load':[float(x) for x in pathlib.Path('/proc/loadavg').read_text().split()[:3]],'cores':os.cpu_count()}

def benchmarks():
    """Benchmarks running on the server itself: their logs, named model@gpu, are still being written."""
    found=[];now=time.time()
    for path in BENCHMARKS.glob('*/*@*'):
        try:fresh=now-path.stat().st_mtime<90
        except OSError:continue
        if not fresh or not path.name.endswith('.log'):continue
        model,_,gpu=path.name.partition('@')
        item={'suite':path.parent.name,'model':model,'gpu':gpu.split('.')[0]}
        if item not in found:found.append(item)
    return found

def hardware(lifecycle,graphics,coder,running,bench,machine):
    """What each piece of hardware is doing right now, in words."""
    lifecycle=lifecycle or {}
    def on(card,tag):return tag and tag.lower() in card['name'].lower().replace(' ','')
    devices=[]
    for card in graphics:
        jobs=[];role='Not assigned'
        if card['uuid']==MAIN_GPU:
            role='Chat model'
            state=lifecycle.get('state')
            if state=='awake':jobs.append(['ok','Gemma 4 loaded · '+('answering' if lifecycle.get('active_requests') else 'idle, sleeps after '+str(round(lifecycle.get('ttl_seconds',900)/60))+' min quiet')])
            elif state in ('waking','saving','stopping'):jobs.append(['warn','Gemma 4 '+('waking up' if state=='waking' else 'going to sleep')])
            elif state=='asleep':jobs.append(['sleep','Gemma 4 asleep · memory handed back'])
            if lifecycle.get('last_error')=='load_failed':jobs.append(['bad','Gemma 4 could not load last time: the card was full'])
        if card['uuid']==CODER_GPU:
            role='Local coder'
            if coder:jobs.append(['ok' if coder.get('model_state')=='awake' else 'sleep','Local coder '+str(coder.get('model_state') or 'running')])
        for item in bench:
            if on(card,item['gpu']):jobs.append(['warn','Benchmark: '+item['model']+' ('+item['suite']+')'])
        if not jobs:jobs.append(['dim','Nothing running'] if (card['memory_used'] or 0)<300 else ['warn','Memory held by something outside GrevMind'])
        devices.append({'kind':'gpu','index':card['index'],'name':card['name'],'role':role,'jobs':jobs})
    jobs=[]
    if lifecycle.get('state')=='awake':jobs.append(['ok','Gemma 4 expert layers (they run on the CPU, in RAM)'])
    for item in bench:jobs.append(['warn','Benchmark: '+item['model']+' (its CPU and RAM side)'])
    for turn in running:jobs.append(['ok',turn])
    jobs.append(['dim','Core, Discord, speech and search, waiting for work'])
    devices.append({'kind':'cpu','name':'CPU and RAM','role':str((machine or {}).get('cores') or '?')+' cores','jobs':jobs})
    return devices

def code_side():
    """The Code workbench's team, allowances and who is working where."""
    code,body,_=workbench('GET','/agents')
    if code!=200:return None,[]
    team=json.loads(body);turns=[]
    code,body,_=workbench('GET','/projects')
    for project in json.loads(body) if code==200 else []:
        run=project.get('running')
        if not run:continue
        who=next((agent['name'] for agent in team if agent['id']==run['agent']),run['agent'])
        cloud=run['agent'] in ('codex','claude')
        turns.append(who+(' · '+run['model'] if run.get('model') else '')+' working on '+project['name']+(' (model in the cloud, its tools run here)' if cloud else ''))
    return [{key:agent.get(key) for key in ('id','name','kind','ready','status','usage','working')} for agent in team],turns

def query(name,sql,args=()):
    path=STATE/(name+'.sqlite')
    if not path.exists():return []
    connection=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=3)
    connection.row_factory=sqlite3.Row
    try:return [dict(row) for row in connection.execute(sql,args)]
    except sqlite3.Error:return []
    finally:connection.close()

def blind_seed():
    path=BLIND/'seed'
    if not path.exists():path.write_text(secrets.token_hex(16));path.chmod(0o600)
    return path.read_text().strip().encode()

def blind_id(seed,scenario,model):return hmac.new(seed,(scenario+'\0'+model).encode(),'sha256').hexdigest()[:12]

def blind():
    """Replies shuffled per scenario under opaque ids; model names never leave the server."""
    path=BLIND/'replies.json'
    if not path.exists():return {'scenarios':[],'rated':{}}
    seed=blind_seed();ratings=load_ratings();scenarios=[]
    for name,entry in json.loads(path.read_text()).get('scenarios',{}).items():
        if len(entry['replies'])<2:continue
        replies=sorted(({'id':blind_id(seed,name,model),'text':reply['text']} for model,reply in entry['replies'].items()),key=lambda item:item['id'])
        scenarios.append({'id':name,'source':entry['source'],'messages':[{'role':m['role'],'name':m.get('name',''),'content':m['content']} for m in entry['messages']],'replies':replies})
    return {'scenarios':scenarios,'rated':{key:value for key,value in ratings.items()}}

def load_ratings():
    path=BLIND/'ratings.json'
    return json.loads(path.read_text()) if path.exists() else {}

def save_rating(data):
    scenario=data.get('scenario');scores=data.get('scores');best=data.get('best');note=data.get('note','')
    known={item['id']:item for item in blind()['scenarios']}
    if scenario not in known:raise ValueError('Unknown scenario')
    ids={reply['id'] for reply in known[scenario]['replies']}
    if not isinstance(scores,dict) or set(scores)!=ids or any(not isinstance(v,int) or isinstance(v,bool) or not 1<=v<=5 for v in scores.values()):raise ValueError('Score every reply 1-5')
    if best not in ids or not isinstance(note,str) or len(note)>1000:raise ValueError('Pick the best reply')
    with LOCK:
        ratings=load_ratings();ratings[scenario]={'scores':scores,'best':best,'note':note,'at':time.time()}
        temporary=BLIND/'ratings.tmp';temporary.write_text(json.dumps(ratings,indent=1));temporary.replace(BLIND/'ratings.json')

def status():
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:
        checks={name:pool.submit(fetch,url) for name,url in SERVICES.items()}
        cycle=pool.submit(fetch,'http://llama:8080/lifecycle/status');cards=pool.submit(gpus);team=pool.submit(code_side)
        services=[{'name':name,'ok':job.result()[0]==200,'optional':name in OPTIONAL,'detail':job.result()[1]} for name,job in checks.items()]
        lifecycle=cycle.result()[1];graphics=cards.result();agents,turns=team.result()
        coder=checks['Local coder'].result()[1] if checks['Local coder'].result()[0]==200 else None
    requests=query('routing','SELECT time,source,mode,reason,tokens_in,tokens_out,latency,first_content,status FROM routing ORDER BY time DESC LIMIT 40')
    tools=query('routing','SELECT time,source,tool,arguments,duration,success,error FROM tool_calls ORDER BY time DESC LIMIT 15')
    day=query('routing',"SELECT source,status,COUNT(*) AS n,AVG(first_content) AS first,AVG(latency) AS total FROM routing WHERE time>=strftime('%Y-%m-%dT%H:%M:%S','now','-1 day') GROUP BY source,status")
    discord=query('public','SELECT t.role,t.speaker,substr(t.content,1,400) AS content,t.medium,d.mode FROM turns t LEFT JOIN decisions d ON d.event=t.event ORDER BY t.id DESC LIMIT 25')
    try:machine=host()
    except (OSError,ValueError,KeyError):machine=None
    return {'at':time.time(),'lifecycle':lifecycle,'services':services,'gpus':graphics,'host':machine,'code':agents,
      'hardware':hardware(lifecycle,graphics,coder,turns,benchmarks(),machine),
      'requests':requests,'tools':tools,'last_day':day,'discord':discord}

LOGIN=b'''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>GrevMind</title><link rel=icon href=/favicon.png>
<style>body{font-family:system-ui,-apple-system,Segoe UI,sans-serif;background:radial-gradient(900px 600px at 50% -10%,#1b2a6b55,transparent),radial-gradient(700px 500px at 100% 100%,#6a1b9a33,transparent),#090b12;color:#e8eaf2;display:grid;place-items:center;min-height:100vh;margin:0}
form{background:#121624cc;border:1px solid #ffffff14;backdrop-filter:blur(12px);padding:32px 28px;border-radius:0;display:grid;gap:14px;width:min(340px,90vw);text-align:center;box-shadow:0 30px 80px #0008}
img{width:96px;height:96px;margin:0 auto;filter:drop-shadow(0 8px 30px #2f7bff66)}h1{margin:0;font-size:22px;font-weight:650;letter-spacing:.2px}p{margin:-6px 0 6px;color:#8d93a8;font-size:14px}
input,button{padding:12px 14px;border-radius:0;border:1px solid #ffffff1a;background:#0b0e18;color:inherit;font:inherit}input:focus{outline:none;border-color:#4f7cff}
button{background:linear-gradient(135deg,#2f7bff,#8a3cff);border:0;color:#fff;cursor:pointer;font-weight:600}</style>
<form method=post action=/login><img src=/logo.png alt=""><h1>GrevMind</h1><p>Sign in once on this device</p><input type=password name=key placeholder="Dashboard key" autocomplete=current-password autofocus><button>Sign in</button></form>'''

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,code,body,kind='application/json',headers=()):
        self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'")
        for key,value in headers:self.send_header(key,value)
        if getattr(self,'renew',None) and not any(key=='Set-Cookie' for key,_ in headers):self.send_header('Set-Cookie',self.session_cookie(self.renew))
        self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def cookie(self):
        for part in self.headers.get('Cookie','').split(';'):
            name,_,value=part.strip().partition('=')
            if name=='gm' and value:return value
        return None
    def session(self):
        token=self.cookie()
        if not token:return False
        key=token_hash(token);now=time.time()
        with LOCK:
            expires=SESSIONS.get(key)
            if not expires or expires<=now:return False
            # Sliding expiry: using the dashboard keeps you signed in.
            if expires-now<(SESSION_DAYS-1)*86400:
                SESSIONS[key]=now+SESSION_DAYS*86400;save_sessions();self.renew=token
        return True
    def session_cookie(self,token):return 'gm='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age='+str(SESSION_DAYS*86400)
    def do_GET(self):
        if self.path=='/health':return self.send(200,json.dumps({'status':'ok','version':VERSION}).encode())
        if self.path=='/icon.svg':return self.send(200,ICON,'image/svg+xml')
        if self.path in SHARED:return self.send(200,*SHARED[self.path])
        if self.path.lstrip('/') in ASSETS:return self.send(200,ASSETS[self.path.lstrip('/')],'image/png',headers=[('Cache-Control','public, max-age=86400')])
        if not self.session():return self.send(200,LOGIN,'text/html; charset=utf-8')
        if self.path=='/':return self.send(200,PAGE,'text/html; charset=utf-8')
        if self.path=='/rate':return self.send(200,RATE_PAGE,'text/html; charset=utf-8')
        if self.path=='/chat':return self.send(200,CHAT_PAGE,'text/html; charset=utf-8')
        if self.path=='/code':return self.send(200,CODE_PAGE,'text/html; charset=utf-8')
        if self.path.startswith('/api/code/'):return self.send(*workbench('GET',self.path[9:]))
        if self.path=='/api/chats':return self.send(200,json.dumps(chat.chats()).encode())
        if self.path=='/api/folders':return self.send(200,json.dumps(chat.folders()).encode())
        if self.path=='/api/state':return self.send(200,json.dumps(fetch('http://llama:8080/lifecycle/status')[1]).encode())
        if self.path=='/api/models':
            try:return self.send(200,json.dumps(chat.models()).encode())
            except Exception:return self.send(200,json.dumps([{'id':'grevmind','name':'GrevMind Auto','description':'Core unreachable right now'}]).encode())
        if self.path.startswith('/api/chats/') and self.path.endswith('/live'):return self.stream_reply(self.path[11:-5])
        if self.path.startswith('/api/chats/'):
            try:return self.send(200,json.dumps(chat.messages(self.path[11:])).encode())
            except ValueError:return self.send(404,b'{"error":"Unknown chat"}')
        if self.path=='/api/blind':return self.send(200,json.dumps(blind()).encode())
        if self.path=='/api/status':return self.send(200,json.dumps(status()).encode())
        if self.path=='/api/ship':return self.send(200,json.dumps(ship_state()).encode())
        if self.path=='/logout':
            with LOCK:SESSIONS.pop(token_hash(self.cookie() or ''),None);save_sessions()
            return self.send(302,b'',headers=[('Location','/'),('Set-Cookie','gm=; Max-Age=0; Path=/')])
        self.send(404,b'{"error":"Not found"}')
    def body(self,limit):
        if self.headers.get('Content-Type')!='application/json':raise ValueError('JSON required')
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=limit:raise ValueError('Bad request')
        return json.loads(self.rfile.read(length))
    def do_DELETE(self):
        if not self.session():return self.send(401,b'{"error":"Sign in"}')
        try:
            if self.path.startswith('/api/chats/'):chat.delete(self.path[11:])
            elif self.path.startswith('/api/folders/'):chat.delete_folder(self.path[13:])
            else:return self.send(404,b'{"error":"Not found"}')
        except ValueError as error:return self.send(404,json.dumps({'error':str(error)}).encode())
        self.send(200,b'{"ok":true}')
    def stream_reply(self,identifier,data=None,check=False):
        """New-line JSON events of a reply. data starts one, check starts Claude's check; otherwise follow the one already running (204 if none)."""
        try:
            if check:reply=chat.check(identifier)
            elif data is None:
                reply=chat.live(identifier)
                if not reply:return self.send(204,b'')
            else:reply=chat.start(identifier,data.get('content') if isinstance(data,dict) else None,data.get('model','grevmind') if isinstance(data,dict) else None)
        except ValueError as error:return self.send(409 if 'still answering' in str(error) else 400,json.dumps({'error':str(error)}).encode())
        except Exception as error:return self.send(502,json.dumps({'error':'GrevMind did not answer: '+type(error).__name__}).encode())
        self.send_response(200);self.send_header('Content-Type','application/x-ndjson');self.send_header('Cache-Control','no-store')
        self.send_header('X-Accel-Buffering','no');self.send_header('Connection','close');self.end_headers();self.close_connection=True
        def write(event):self.wfile.write((json.dumps(event)+'\n').encode());self.wfile.flush()
        def idle():self.wfile.write(b'\n');self.wfile.flush()
        # Leaving the page only ends this stream; the reply carries on and is saved.
        try:reply.follow(write,idle);self.wfile.write(b'{"done":true}\n')
        except OSError:pass
    def do_POST(self):
        if self.path in ('/api/chats','/api/rate','/api/folders','/api/ship') or self.path.startswith(('/api/chats/','/api/code/','/api/folders/')):
            if not self.session():return self.send(401,b'{"error":"Sign in"}')
        if self.path.startswith('/api/code/'):
            length=int(self.headers.get('Content-Length','0'))
            if not 0<=length<=262144:return self.send(400,b'{"error":"Too big"}')
            return self.send(*workbench('POST',self.path[9:],self.rfile.read(length)))
        if self.path=='/api/ship':
            try:return self.send(200,json.dumps(ship(self.body(4096).get('commit'))).encode())
            except (ValueError,TypeError,AttributeError) as error:return self.send(400,json.dumps({'error':str(error)}).encode())
        if self.path=='/api/chats':return self.send(200,json.dumps({'id':chat.create()}).encode())
        if self.path.startswith('/api/chats/') and self.path.endswith('/send'):
            try:data=self.body(65536)
            except (ValueError,TypeError) as error:return self.send(400,json.dumps({'error':str(error)}).encode())
            return self.stream_reply(self.path[11:-5],data)
        if self.path.startswith('/api/chats/') and self.path.endswith('/check'):return self.stream_reply(self.path[11:-6],check=True)
        if self.path.startswith('/api/chats/') and self.path.endswith('/stop'):return self.send(200,json.dumps({'stopped':chat.stop(self.path[11:-5])}).encode())
        if self.path=='/api/folders' or self.path.startswith('/api/folders/') or (self.path.startswith('/api/chats/') and self.path.endswith('/update')):
            try:
                data=self.body(4096)
                if self.path=='/api/folders':return self.send(200,json.dumps({'id':chat.save_folder(None,data)}).encode())
                if self.path.startswith('/api/folders/'):chat.save_folder(self.path[13:],data)
                else:chat.update(self.path[11:-7],data)
                return self.send(200,b'{"ok":true}')
            except (ValueError,TypeError) as error:return self.send(400,json.dumps({'error':str(error)}).encode())
        if self.path=='/api/rate':
            try:save_rating(self.body(16384))
            except (ValueError,TypeError,AttributeError) as error:return self.send(400,json.dumps({'error':str(error)}).encode())
            return self.send(200,b'{"ok":true}')
        if self.path!='/login':return self.send(404,b'{"error":"Not found"}')
        now=time.time()
        with LOCK:
            FAILED[:]=[t for t in FAILED if t>now-300]
            if len(FAILED)>=10:return self.send(429,b'Too many attempts; wait five minutes.','text/plain')
        length=int(self.headers.get('Content-Length','0'))
        if not 0<length<=4096:return self.send(400,b'Bad request','text/plain')
        from urllib.parse import parse_qs
        supplied=parse_qs(self.rfile.read(length).decode()).get('key',[''])[0]
        if not hmac.compare_digest(supplied.encode(),KEY.encode()):
            with LOCK:FAILED.append(now)
            return self.send(302,b'',headers=[('Location','/')])
        token=secrets.token_urlsafe(32)
        with LOCK:SESSIONS[token_hash(token)]=now+SESSION_DAYS*86400;save_sessions()
        self.send(302,b'',headers=[('Location','/chat'),('Set-Cookie',self.session_cookie(token))])

def main():
    if len(KEY)<16:raise SystemExit('Set DASHBOARD_KEY or DASHBOARD_KEY_FILE (at least 16 characters)')
    reload_when_shipped(lambda:not chat.LIVE)
    ThreadingHTTPServer(('0.0.0.0',8090),Handler).serve_forever()

if __name__=='__main__':main()
