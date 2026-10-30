"""The coding agents the workbench can drive: how to start each one headless,
how to read its JSON events, which models and effort levels it offers, and how
much of its subscription allowance is left. Logins belong to the user; this
module only reads what the CLIs saved after the user signed in."""
import datetime,hashlib,json,math,os,pathlib,re,shlex,threading,time,urllib.error,urllib.request
from email.utils import parsedate_to_datetime

HOME=pathlib.Path(os.environ.get('HOME','/home/agent'))
BIN=pathlib.Path(os.environ.get('AGENT_BIN','/opt/tools/bin'))
CODER_URL=os.environ.get('CODER_URL','')
MIN_CODEX_VERSION=6
EFFORT_NAMES={'minimal':'Minimal','low':'Light','medium':'Medium','high':'High','xhigh':'Extra high','max':'Max','ultra':'Ultra'}

def clip(text,limit=4000):
    text=str(text or '')
    return text if len(text)<=limit else text[:limit//2]+'\n…\n'+text[-limit//2:]

def shell(command):
    """Codex wraps every command in `/bin/bash -lc '...'`; show just the command."""
    command=str(command or '')
    wrapped=re.match(r'^(?:\S*/)?(?:ba|z)?sh\s+-lc\s+(.*)$',command,re.S)
    if not wrapped:return command
    try:parts=shlex.split(wrapped.group(1))
    except ValueError:return wrapped.group(1)
    return parts[0] if len(parts)==1 else wrapped.group(1)

def epoch(value):
    """A reset time as seconds: Codex gives numbers, Claude ISO strings."""
    if isinstance(value,(int,float)) and math.isfinite(value):return float(value)
    try:return datetime.datetime.fromisoformat(str(value).replace('Z','+00:00')).timestamp()
    except ValueError:return None

def efforts(values):return [{'id':value,'name':EFFORT_NAMES.get(value,value.title())} for value in values]

def get_json(url,headers=None,timeout=3):
    request=urllib.request.Request(url,headers=headers or {})
    with urllib.request.urlopen(request,timeout=timeout) as response:return json.load(response)

class Agent:
    id=name=kind=''
    stdin=True  # False: the prompt goes last on the command line instead
    def ready(self):return True,'Ready'
    def models(self):return []
    def usage(self,since=0):return None
    def attach(self,args,files):return args  # Claude opens attached files itself; the prompt names them
    def command(self,model,effort,session):raise NotImplementedError
    def parse(self,line):return []

class Codex(Agent):
    """OpenAI Codex, signed in with ChatGPT Plus."""
    id,name,kind='codex','Codex','cloud'
    def ready(self):
        return ((HOME/'.codex'/'auth.json').exists(),'Signed in with ChatGPT' if (HOME/'.codex'/'auth.json').exists() else 'Sign-in needed')
    def models(self):
        # Codex caches the models your plan can use; read that rather than guess names.
        default=[{'id':'','name':'Default','efforts':efforts(['low','medium','high','xhigh']),'default_effort':''}]
        try:data=json.loads((HOME/'.codex'/'models_cache.json').read_text())
        except (OSError,ValueError):return default
        found=[]
        for model in data.get('models',[]) if isinstance(data,dict) else []:
            if not isinstance(model,dict) or model.get('visibility') in ('hide','hidden'):continue
            slug=model.get('slug') or model.get('id') or model.get('model')
            # GPT-6 and up only. Older or unversioned models are never offered or sent.
            version=re.match(r'^gpt-(\d+(?:\.\d+)?)-?(.*)$',str(slug or ''))
            if not version or float(version.group(1))<MIN_CODEX_VERSION:continue
            levels=[level.get('effort') if isinstance(level,dict) else level for level in model.get('supported_reasoning_levels') or []]
            line=version.group(2)
            found.append({'id':slug,'name':model.get('display_name') or slug,'efforts':efforts([level for level in levels if level]),
                          'default_effort':model.get('default_reasoning_level') or '','line':line,'version':float(version.group(1)),
                          'short':(line.replace('-',' ').title()+' '+version.group(1)).strip()})
        # Only the newest of each line (Sol 6.1 replaces Sol 6), and no "Default": it could quietly pick an older model.
        newest={}
        for model in found:newest[model['line']]=max(newest.get(model['line'],0),model['version'])
        found=[{key:value for key,value in model.items() if key not in ('line','version')} for model in found if model['version']==newest[model['line']]]
        return found or default
    def command(self,model,effort,session):
        args=[str(BIN/'codex'),'exec','--json','--skip-git-repo-check','--color','never',
              # The workbench container is the sandbox: agents may only reach /work and their own home.
              '--dangerously-bypass-approvals-and-sandbox','-c','check_for_update_on_startup=false']
        if model:args+=['-m',model]
        if effort:args+=['-c','model_reasoning_effort="'+effort+'"']
        return args+(['resume',session,'-'] if session else ['-'])
    def attach(self,args,files):
        # Codex can't see pixels through its shell, so pictures go with the prompt (before the final "-").
        images=['--image='+name for name in files if pathlib.Path(name).suffix.lower() in ('.png','.jpg','.jpeg','.gif','.webp')]
        return args[:-1]+images+args[-1:]
    def parse(self,line):
        kind=line.get('type')
        if kind=='thread.started':return [{'type':'session','id':line.get('thread_id')}]
        if kind=='error':
            message=str(line.get('message',''))
            return [{'type':'activity','text':message[:120]}] if message.startswith('Reconnecting') else [{'type':'error','text':message}]
        if kind=='turn.failed':return [{'type':'error','text':(line.get('error') or {}).get('message','Codex stopped')}]
        if kind=='turn.completed':return [{'type':'tokens','usage':line.get('usage') or {}}]
        item=line.get('item') or {}
        if kind=='item.started' and item.get('type')=='command_execution':return [{'type':'activity','text':'Running '+shell(item.get('command'))[:100]}]
        if kind!='item.completed':return []
        what=item.get('type')
        if what=='agent_message':return [{'type':'text','text':item.get('text','')}]
        if what=='command_execution':
            return [{'type':'tool','label':'Ran '+shell(item.get('command')),'detail':clip(item.get('aggregated_output')),'failed':item.get('exit_code') not in (0,None)}]
        if what=='file_change':
            changes=item.get('changes') or []
            return [{'type':'tool','label':'Edited '+', '.join(str(change.get('path','')).rsplit('/',1)[-1] for change in changes[:6]),
                     'detail':'\n'.join(str(change.get('kind',''))+' '+str(change.get('path','')) for change in changes)}]
        if what=='mcp_tool_call':return [{'type':'tool','label':'Used '+str(item.get('server',''))+'.'+str(item.get('tool','')),'detail':''}]
        if what=='web_search':return [{'type':'tool','label':'Searched the web: '+str(item.get('query','')),'detail':''}]
        if what=='todo_list':return [{'type':'tool','label':'Updated its plan','detail':'\n'.join(('[x] ' if task.get('completed') else '[ ] ')+str(task.get('text','')) for task in item.get('items') or [])}]
        if what=='error':return [{'type':'error','text':item.get('message','')}]
        return []
    def usage(self,since=0):
        # Codex writes your plan's rate limits into its session logs after each turn.
        files=sorted((HOME/'.codex'/'sessions').rglob('*.jsonl'),key=lambda path:path.stat().st_mtime,reverse=True)[:5] if (HOME/'.codex'/'sessions').exists() else []
        for path in files:
            try:lines=path.read_text(errors='replace').splitlines()
            except OSError:continue
            for raw in reversed(lines):
                if '"rate_limits"' not in raw:continue
                try:entry=json.loads(raw)
                except ValueError:continue
                limits=(entry.get('payload') or entry).get('rate_limits') or {}
                when=path.stat().st_mtime
                windows=[]
                for key in ('primary','secondary'):
                    window=limits.get(key)
                    if not isinstance(window,dict) or window.get('used_percent') is None:continue
                    resets=window.get('resets_at') or (when+window['resets_in_seconds'] if window.get('resets_in_seconds') is not None else None)
                    minutes=window.get('window_minutes') or 0
                    windows.append({'label':'5h' if minutes and minutes<=300 else 'week' if minutes>=10000 else (str(minutes//60)+'h' if minutes else key),
                                    'used':round(float(window['used_percent'])),'resets_at':resets})
                if not windows:continue
                # Codex only reports after a turn, so a window that has reset since would otherwise show its old figure for hours.
                now=time.time();gone=[w for w in windows if (epoch(w['resets_at']) or now+1)<=now]
                result={'windows':[w for w in windows if w not in gone],'checked':when}
                if gone:result['reason']="Codex's "+' and '.join({'5h':'5-hour','week':'weekly'}.get(w['label'],w['label']) for w in gone)+' limit has reset since its last reading. Codex reports usage again after its next turn.'
                return result
        return None

class Claude(Agent):
    """Claude Code, signed in with Claude Pro."""
    id,name,kind='claude','Claude','cloud'
    LEVELS=['low','medium','high','xhigh','max']
    _usage=(0,None)
    _usage_until=0
    _usage_token=None
    _usage_ok=False
    _usage_lock=threading.Lock()
    def credentials(self):
        try:return json.loads((HOME/'.claude'/'.credentials.json').read_text()).get('claudeAiOauth') or {}
        except (OSError,ValueError):return {}
    def ready(self):
        signed=bool(self.credentials())
        return signed,'Signed in with Claude' if signed else 'Sign-in needed'
    def models(self):
        # Aliases always mean the newest of each; the names say which that is today.
        return [{'id':'opus','name':'Opus 5.5','short':'Opus 5.5','efforts':efforts(self.LEVELS),'default_effort':''},
                {'id':'sonnet','name':'Sonnet 5.5','short':'Sonnet 5.5','efforts':efforts(self.LEVELS),'default_effort':''},
                {'id':'haiku','name':'Haiku 5.5','short':'Haiku 5.5','efforts':[],'default_effort':''}]
    def command(self,model,effort,session):
        args=[str(BIN/'claude'),'-p','--output-format','stream-json','--verbose','--permission-mode','bypassPermissions']
        if model:args+=['--model',model]
        if effort:args+=['--effort',effort]
        return args+(['--resume',session] if session else [])
    def parse(self,line):
        kind=line.get('type')
        if kind=='system' and line.get('subtype')=='init':return [{'type':'session','id':line.get('session_id')}]
        if kind=='result':
            found=[{'type':'tokens','usage':line.get('usage') or {}}]
            if line.get('is_error'):found.append({'type':'error','text':line.get('result') or 'Claude stopped'})
            return found
        if kind!='assistant':return []
        message=line.get('message') or {}
        if line.get('error') or line.get('is_api_error_message'):
            return [{'type':'error','text':' '.join(block.get('text','') for block in message.get('content') or [] if block.get('type')=='text') or 'Claude could not answer'}]
        found=[]
        for block in message.get('content') or []:
            if block.get('type')=='text' and block.get('text','').strip():found.append({'type':'text','text':block['text']})
            elif block.get('type')=='tool_use':found.append(self.tool(block.get('name',''),block.get('input') or {}))
        return found
    @staticmethod
    def tool(name,data):
        path=str(data.get('file_path') or data.get('path') or '')
        if name=='Bash':return {'type':'tool','label':'Ran '+str(data.get('command','')),'detail':''}
        if name in ('Edit','Write','MultiEdit','NotebookEdit'):
            # Show what changed, as Codex's file list and the desktop apps do, not just the file name.
            edits=data.get('edits') or [data]
            change='\n'.join(('\n'.join('- '+line for line in str(e.get('old_string','')).splitlines())+'\n' if e.get('old_string') else '')
                              +'\n'.join('+ '+line for line in str(e.get('new_string',e.get('content',e.get('new_source',''))) or '').splitlines()) for e in edits if isinstance(e,dict))
            return {'type':'tool','label':'Edited '+path.rsplit('/',1)[-1],'detail':clip(path+('\n'+change if change.strip() else ''))}
        if name=='Read':return {'type':'tool','label':'Read '+path.rsplit('/',1)[-1],'detail':path}
        if name in ('Grep','Glob'):return {'type':'tool','label':'Searched for '+str(data.get('pattern','')),'detail':''}
        if name in ('WebSearch','WebFetch'):return {'type':'tool','label':'Looked online: '+str(data.get('query') or data.get('url') or ''),'detail':''}
        if name in ('TodoWrite','TaskCreate','TaskUpdate'):return {'type':'tool','label':'Updated its plan','detail':''}
        return {'type':'tool','label':'Used '+name,'detail':''}
    def usage(self,since=0):
        with Claude._usage_lock:return self._read_usage(since)
    def _read_usage(self,since=0):
        # A failed refresh must not silently erase the last real reading or hammer a limited endpoint.
        token=self.credentials().get('accessToken')
        identity=hashlib.sha256(token.encode()).digest() if token else None
        if identity!=Claude._usage_token:
            Claude._usage=(0,None);Claude._usage_until=0;Claude._usage_token=identity;Claude._usage_ok=False
        now=time.time();checked,cached=Claude._usage
        # since: a turn that just finished wants a reading taken after it began, unless Claude is pushing back.
        if now<Claude._usage_until and not (Claude._usage_ok and checked<since):return cached
        delay=60;windows=[];reason='Claude has not reported usage limits.'
        if not token:reason='Sign in to Claude to read usage.'
        else:
            try:
                data=get_json('https://api.anthropic.com/api/oauth/usage',{'Authorization':'Bearer '+token,'anthropic-beta':'oauth-2025-04-20','User-Agent':'grevmind-workbench'},timeout=5)
                for key,label in (('five_hour','5h'),('seven_day','week')):
                    window=data.get(key) if isinstance(data,dict) else None
                    if not isinstance(window,dict) or window.get('utilization') is None:continue
                    try:used=float(window['utilization'])
                    except (TypeError,ValueError):continue
                    if not math.isfinite(used) or not 0<=used<=100:continue
                    windows.append({'label':label,'used':round(used),'resets_at':window.get('resets_at')})
            except urllib.error.HTTPError as error:
                if error.code==429:
                    reason='Claude is limiting usage checks. Retrying automatically.';delay=300
                    retry=(error.headers or {}).get('Retry-After')
                    if retry:
                        try:delay=float(retry)
                        except (TypeError,ValueError):
                            try:delay=parsedate_to_datetime(retry).timestamp()-now
                            except (TypeError,ValueError,OverflowError):delay=300
                        delay=max(60,delay) if math.isfinite(delay) else 300
                elif error.code in (401,403):reason='Claude rejected the usage sign-in. Sign in to Claude again.'
                else:reason='Claude usage is temporarily unavailable. Retrying automatically.'
            except Exception:reason='Could not reach Claude usage. Retrying automatically.'
        if windows:result={'windows':windows,'checked':now}
        elif cached and cached.get('windows'):
            result={**cached,'stale':True,'reason':reason}
        else:result={'windows':[],'reason':reason}
        Claude._usage=(now,result);Claude._usage_until=now+delay;Claude._usage_ok=bool(windows)
        return result

class Local(Agent):
    """GrevMind's own coder on the K2200, through OpenCode. Free and never runs out."""
    id,kind='local','local'
    stdin=False
    def __init__(self):
        try:self.name=json.loads(pathlib.Path(os.environ.get('CODER_CONFIG','/run/coder.json')).read_text()).get('name') or 'Local coder'
        except (OSError,ValueError):self.name='Local coder'
    def ready(self):
        if not CODER_URL:return False,'Not set up yet'
        try:state=get_json(CODER_URL+'/health',timeout=2).get('model_state','')
        except Exception:return False,'Not reachable'
        return True,'Asleep, wakes in about a minute' if state in ('asleep','sleeping','stopped') else 'Ready'
    def models(self):return [{'id':'grevmind/coder','name':self.name,'efforts':[],'default_effort':''}]
    def attach(self,args,files):return args+['--file='+name for name in files]
    def command(self,model,effort,session):
        args=[str(BIN/'opencode'),'run','--format','json','--auto','-m',model or 'grevmind/coder']
        return args+(['--session',session] if session else [])
    def parse(self,line):
        kind=line.get('type');part=line.get('part') or {}
        found=[{'type':'session','id':line['sessionID']}] if line.get('sessionID') else []
        if kind=='text' and part.get('text','').strip():found.append({'type':'text','text':part['text']})
        elif kind=='tool_use':
            state=part.get('state') or {};data=state.get('input') or {}
            tool=str(part.get('tool',''))
            label='Ran '+str(data.get('command','')) if tool=='bash' else ('Edited ' if tool in ('edit','write','patch') else 'Used '+tool+' ')+str(data.get('filePath') or data.get('path') or '').rsplit('/',1)[-1]
            found.append({'type':'tool','label':label.strip(),'detail':clip(state.get('output')),'failed':state.get('status')=='error'})
        elif kind=='error':
            error=line.get('error') or {}
            found.append({'type':'error','text':(error.get('data') or {}).get('message') or error.get('message') or error.get('name') or 'The local coder stopped'})
        return found

AGENTS={agent.id:agent for agent in (Codex(),Claude(),Local())}

# Every local model GrevMind has, so the office shows them all. `url` is where its idle
# server answers /health; the rest are on disk but not running anywhere yet.
LOCAL_WORKERS=[{'id':'gemma','name':'Gemma 4','role':'GrevMind chat','url':os.environ.get('CHAT_URL','http://llama:8080')},
               {'id':'qwen-coder','name':'Qwen3 Coder','role':'Coder candidate','url':None},
               {'id':'gpt-oss','name':'gpt-oss 120B','role':'Coder candidate','url':None},
               {'id':'qwen36','name':'Qwen 3.6','role':'Chat candidate','url':None}]

def local_workers():
    """The local models with how each is doing; the deployed coder is the Local coder agent's worker."""
    try:coder=json.loads(pathlib.Path(os.environ.get('CODER_CONFIG','/run/coder.json')).read_text()).get('worker')
    except (OSError,ValueError):coder=None
    found=[]
    for worker in LOCAL_WORKERS:
        worker=dict(worker,coder=worker['id']==coder)
        url=CODER_URL if worker['coder'] else worker['url']
        if not url:state,note='sleep','Not running anywhere yet'
        else:
            try:model=get_json(url+'/health',timeout=1).get('model_state','')
            except Exception:model='offline'
            state,note={'asleep':('sleep','Asleep, wakes when needed'),'offline':('sleep','Not running')}.get(model,('idle','Awake'))
        found.append(dict(worker,state=state,note=note))
    return found

def opencode_config():
    """Point OpenCode at the local coder only, with sharing and updates off."""
    if not CODER_URL:return
    path=HOME/'.config'/'opencode'/'opencode.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'$schema':'https://opencode.ai/config.json','autoupdate':False,'share':'disabled',
        'provider':{'grevmind':{'npm':'@ai-sdk/openai-compatible','name':'GrevMind','options':{'baseURL':CODER_URL+'/v1','timeout':900000},
                                'models':{'coder':{'name':AGENTS['local'].name,'limit':{'context':32768,'output':12000}}}}}},indent=1))
