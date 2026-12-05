"""GrevMind workbench: coding projects that Codex, Claude and the local coder
share. Each project has one chat, one agent working at a time, a handoff note
every agent updates for the next, and a git checkpoint after every turn so any
turn can be undone. Only the dashboard talks to this, with a shared token."""
import hmac,json,mimetypes,os,pathlib,re,shutil,signal,subprocess,sys,tempfile,threading,time,types
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs,urlsplit
sys.path.insert(0,str(pathlib.Path(__file__).parent))
import agents,planner

WORK=pathlib.Path(os.environ.get('WORK_DIR','/work'))
STATE=WORK/'.grevmind'
TOKEN_FILE=pathlib.Path(os.environ.get('WORKBENCH_TOKEN_FILE','/run/workbench.token'))
RUN_SECONDS=int(os.environ.get('RUN_SECONDS',str(3*3600)))
MAX_RUNS=3
CONTEXT_CHARS=24000
SLUG=re.compile(r'^[a-z0-9][a-z0-9-]{0,47}$')
SHA=re.compile(r'^[0-9a-f]{7,40}$')
ARCHIVED=re.compile(r'^([a-z0-9][a-z0-9-]{0,47})-\d{8}-\d{6}$')
FOLDER=re.compile(r'^[0-9a-f]{12}$')
CHANGED=threading.Condition()
RUNS={}
BRIEF='''# {name}

What this project is, who it's for, and how you like things done.
Edit this from the Code page; every agent reads it before starting.
'''
HANDOFF='''# Handoff

Nothing done yet. The first agent to work here replaces this note with:
what was done, what's left, files changed, tests run and results, and the exact next step.
'''
# GrevMind itself, when it is the one holding a project: picking a worker, planning or running a plan.
GREVMIND=types.SimpleNamespace(id='grevmind',name='GrevMind',kind='router')

def git_env(name='GrevMind'):
    email=re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')+'@grevmind.local'
    return dict(os.environ,GIT_AUTHOR_NAME=name,GIT_AUTHOR_EMAIL=email,GIT_COMMITTER_NAME='GrevMind',
                GIT_COMMITTER_EMAIL='grevmind@grevmind.local',GIT_TERMINAL_PROMPT='0')

def git(cwd,*args,author='GrevMind',timeout=120,check=True):
    result=subprocess.run(['git',*args],cwd=cwd,capture_output=True,text=True,timeout=timeout,env=git_env(author))
    if check and result.returncode:raise RuntimeError((result.stderr or result.stdout).strip()[-400:] or 'git failed')
    return result.stdout.strip()

def ensure_repo(folder):
    if not (folder/'.git').exists():git(folder,'init','-q','-b','main')
    exclude=folder/'.git'/'info'/'exclude'
    exclude.parent.mkdir(parents=True,exist_ok=True)
    # Notes stay out of the project's own history, so pushes stay clean.
    if '.grevmind/' not in (exclude.read_text() if exclude.exists() else ''):
        with exclude.open('a') as handle:handle.write('\n.grevmind/\n')
    if git(folder,'rev-parse','--verify','-q','HEAD',check=False)=='':
        git(folder,'add','-A');git(folder,'commit','-q','--allow-empty','-m','GrevMind: start project')

def head(folder):return git(folder,'rev-parse','HEAD')

class Project:
    cache={}
    def __init__(self,slug):
        self.slug=slug;self.dir=WORK/slug;self.state=STATE/slug
        self.state.mkdir(parents=True,exist_ok=True)
        self.log=self.state/'chat.jsonl'
        self.events=[json.loads(line) for line in self.log.read_text().splitlines() if line.strip()] if self.log.exists() else []
    @classmethod
    def get(cls,slug):
        if not SLUG.match(slug or '') or not (WORK/slug).is_dir():raise KeyError(slug)
        with CHANGED:
            if slug not in cls.cache:cls.cache[slug]=cls(slug)
            return cls.cache[slug]
    def meta(self):
        try:return json.loads((self.state/'meta.json').read_text())
        except (OSError,ValueError):return {'name':self.slug}
    def save_meta(self,data):
        temporary=self.state/'meta.json.tmp';temporary.write_text(json.dumps(data));temporary.replace(self.state/'meta.json')
    def add(self,**event):
        with CHANGED:
            event['n']=len(self.events)+1;event['t']=round(time.time(),3)
            self.events.append(event)
            with self.log.open('a') as handle:handle.write(json.dumps(event)+'\n')
            CHANGED.notify_all()
        return event
    def queue(self):
        try:return json.loads((self.state/'queue.json').read_text())
        except (OSError,ValueError):return {'items':[],'paused':False}
    def save_queue(self,queue):
        temporary=self.state/'queue.json.tmp';temporary.write_text(json.dumps(queue));temporary.replace(self.state/'queue.json')
        with CHANGED:self.queue_rev=getattr(self,'queue_rev',0)+1;CHANGED.notify_all()
    def queue_view(self):
        queue=self.queue()
        return {'paused':queue['paused'],'items':[{'id':item['id'],'agent':item['data'].get('agent'),'model':item['data'].get('model',''),'text':agents.clip(item['data'].get('message',''),300),
                 'files':len(item['data'].get('files') or [])} for item in queue['items']]}
    def notes(self):
        folder=self.dir/'.grevmind';folder.mkdir(exist_ok=True)
        brief,handoff=folder/'brief.md',folder/'handoff.md'
        if not brief.exists():brief.write_text(BRIEF.format(name=self.meta().get('name',self.slug)))
        if not handoff.exists():handoff.write_text(HANDOFF)
        return brief,handoff
    def summary(self):
        meta=self.meta();last=self.events[-1] if self.events else {}
        return {'slug':self.slug,'name':meta.get('name',self.slug),'created':meta.get('created'),'updated':last.get('t',meta.get('created')),'plan':meta.get('plan'),
                'folder':meta.get('folder') if meta.get('folder') in folders() else None,'pinned':bool(meta.get('pinned')),
                'running':running(self.slug),'question':last.get('type')=='done' and bool(last.get('question')),'last_agent':last.get('agent'),
                'last_model':next((event.get('model','') for event in reversed(self.events) if event.get('type')=='user'),None)}

def running(slug):
    run=RUNS.get(slug)
    if not run:return None
    return {'agent':run.agent.id,'model':run.model,'activity':run.activity,'started':run.started,'grevmind':run.agent is GREVMIND or run.parent is not None}

def describe(event,agent_names):
    who=agent_names.get(event.get('agent'),'Agent')
    kind=event.get('type')
    if kind=='user' and event.get('by')=='grevmind':return 'GrevMind (passing it to '+who+'): '+agents.clip(event.get('text',''),1500)
    if kind=='user':return 'User (to '+who+'): '+event.get('text','')
    if kind=='plan':return '  [GrevMind planned: '+event.get('summary','')+' Steps: '+'; '.join(step['title']+' ('+step['name']+')' for step in event.get('steps',[]))+']'
    if kind=='plan_status':return '  [Plan '+event.get('status','')+': '+event.get('text','')+']'
    if kind=='text':return who+': '+agents.clip(event.get('text',''),3000)
    if kind=='tool':return '  ('+who+' '+event.get('label','')[:200]+')'
    if kind=='checkpoint':return '  [Checkpoint '+event.get('head','')[:8]+': '+', '.join(name for name,_,_ in event.get('files',[])[:12])+']'
    if kind=='undo':return '  [User undid checkpoint '+event.get('head','')[:8]+']'
    if kind=='error':return '  ['+who+' hit an error: '+event.get('text','')[:300]+']'
    if kind=='done' and event.get('stopped'):return '  [User stopped '+who+']'
    return ''

def prompt(project,agent,message,since,upto):
    names={key:value.name for key,value in agents.AGENTS.items()};names['grevmind']='GrevMind'
    lines=[line for line in (describe(event,names) for event in project.events if (since or 0)<event['n']<upto) if line]
    kept=[];size=0
    for line in reversed(lines):
        size+=len(line)+1
        if size>CONTEXT_CHARS:kept.append('(older chat left out; the handoff note covers it)');break
        kept.append(line)
    team=', '.join(value.name for value in agents.AGENTS.values())
    history='\n'.join(reversed(kept)) or '(nothing yet)'
    return f'''You are {agent.name}, working in the GrevMind workbench on the project "{project.meta().get('name',project.slug)}". A team of coding agents ({team}) shares this project and one chat. The user picks one agent at a time, so whoever went before you may have been someone else.

Read these first:
- .grevmind/brief.md: what the project is and how the user likes things done.
- .grevmind/handoff.md: where the work stands, written by whichever agent went last.

{'Shared chat since your last turn' if since else 'Recent shared chat'}:
{history}

The user's message to you:
{message}

Rules:
- Work inside this folder. Don't commit, push or rewrite git history: GrevMind saves a checkpoint of your changes when you finish.
- Before you finish, update .grevmind/handoff.md for the next agent: what you did, what's left, files changed, tests run and their results, and the exact next step. Keep it short and replace anything stale.
- Don't stop to ask about details you can sensibly choose yourself: pick, do the work, and say what you picked so the user can change it. Only finish with a question, one clear one, when you can't go on without the user's decision.
- When you do ask, end with 2 to 4 short choices the user can click, each on its own line as "Option: <choice>", your recommendation first.'''

OPTION=re.compile(r'^\s*(?:[-*]\s*)?\**option\**\s*:\s*(.+?)\s*$',re.I|re.M)
def options(said):
    """The choices a worker offered under its question ("Option: ..." lines), for the chat to show as buttons."""
    return [choice.strip('*_ ')[:120] for choice in OPTION.findall(said or '')][:4]

def reading(agent,since=0):
    try:return agent.usage(since)
    except Exception:return None

def allowance_change(before,after,started):
    """How far each allowance window moved during a turn. Only a reading taken after the turn began counts,
    and only against an earlier reading of the same window; anything else is unknown, never guessed."""
    if not after or after.get('stale') or (after.get('checked') or 0)<=started:return []
    old={w['label']:w for w in (before or {}).get('windows',[])}
    found=[]
    for window in after.get('windows',[]):
        was=old.get(window['label']);change=None
        if was and (before or {}).get('checked',0)<started and not (before or {}).get('stale'):
            a,b=agents.epoch(was.get('resets_at')),agents.epoch(window.get('resets_at'))
            if a and b and abs(a-b)<120 and window['used']>=was['used']:change=window['used']-was['used']
        found.append({'label':window['label'],'used':window['used'],'change':change})
    return found

# Attachments live in the project's .grevmind/uploads, which git ignores, so they never land in a checkpoint.
UPLOAD_BYTES=20<<20
MAX_FILES=8
IMAGES={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.gif':'image/gif','.webp':'image/webp'}

def upload(project,name,data):
    name=re.sub(r'[^A-Za-z0-9._-]+','-',pathlib.Path(str(name or '')).name).strip('.-')[:80] or 'file'
    if not data:raise ValueError('That file is empty')
    if len(data)>UPLOAD_BYTES:raise ValueError('Files can be up to 20 MB')
    folder=project.dir/'.grevmind'/'uploads';folder.mkdir(parents=True,exist_ok=True)
    path=folder/(time.strftime('%Y%m%d-%H%M%S')+'-'+os.urandom(3).hex()+'-'+name);path.write_bytes(data)
    return {'path':str(path.relative_to(project.dir)),'name':name,'image':path.suffix.lower() in IMAGES,'size':len(data)}

def attachments(project,files):
    """The uploaded files a message names, checked to be this project's own uploads."""
    if not isinstance(files,list) or len(files)>MAX_FILES:raise ValueError('Attach up to '+str(MAX_FILES)+' files')
    folder=(project.dir/'.grevmind'/'uploads').resolve();found=[]
    for name in files:
        path=(project.dir/str(name)).resolve()
        if path.parent!=folder or not path.is_file():raise ValueError('An attachment has gone; attach it again')
        found.append(str(path.relative_to(project.dir.resolve())))
    return found

def attached(files):
    if not files:return ''
    return '\n\nAttached files (in this project; look at them, images are screenshots or pictures from the user):\n'+'\n'.join('- '+name for name in files)

def agent_env():
    env={key:value for key,value in os.environ.items() if not key.startswith('WORKBENCH_')}
    env.update(NO_COLOR='1',TERM='dumb',DISABLE_AUTOUPDATER='1',CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',GIT_TERMINAL_PROMPT='0')
    return env

class Run(threading.Thread):
    def __init__(self,project,agent,model,effort,message,title=None,files=(),**about):
        super().__init__(daemon=True)
        self.project,self.agent,self.model,self.effort,self.message=project,agent,model,effort,message;self.files=list(files)
        if self.files:about['files']=self.files
        self.title=title or message;self.parent=None;self.result=None
        self.activity='Starting';self.started=time.time();self.proc=None;self.stopped=False;self.tokens={}
        # about: by='grevmind' plus why it was sent (reason) or which plan step it is (step).
        self.request=project.add(type='user',agent=agent.id,text=message,model=model,effort=effort,**about)['n']
    def note(self,text):
        with CHANGED:self.activity=text;CHANGED.notify_all()
    def run(self):
        try:self.work()
        except Exception as error:
            self.project.add(type='error',agent=self.agent.id,text='GrevMind could not finish this turn: '+str(error)[:300])
            self.result=self.project.add(type='done',agent=self.agent.id,ok=False,seconds=round(time.time()-self.started),stopped=self.stopped)
        finally:
            with CHANGED:
                # A worker GrevMind handed to gives the project back to GrevMind, not up for grabs.
                if self.parent:RUNS[self.project.slug]=self.parent
                else:RUNS.pop(self.project.slug,None)
                CHANGED.notify_all()
            if not self.parent:drain(self.project)
    def work(self):
        project,agent=self.project,self.agent
        ensure_repo(project.dir);project.notes()
        base=head(project.dir);before=reading(agent)
        meta=project.meta();sessions=meta.setdefault('sessions',{})
        mine=sessions.get(agent.id) or {}
        # Carry on the agent's own conversation when the model is unchanged; it then only needs the chat since its last turn.
        session=mine.get('id') if mine.get('model','')==self.model else None
        message=self.message+attached(self.files)
        ok,said,found,error=self.call(prompt(project,agent,message,mine.get('last') if session else None,self.request),session)
        if session and not ok and not said and not self.stopped:
            ok,said,found,error=self.call(prompt(project,agent,message,None,self.request),None)
        if error and not self.stopped:project.add(type='error',agent=agent.id,text=error)
        self.note('Saving a checkpoint')
        spend=allowance_change(before,reading(agent,self.started),self.started)
        saved=checkpoint(project,agent,base,self.title)
        if saved:project.add(type='checkpoint',agent=agent.id,**saved)
        done=self.result=project.add(type='done',agent=agent.id,ok=ok and not self.stopped,stopped=self.stopped,seconds=round(time.time()-self.started),
                         question=bool(ok and (said.rstrip().endswith('?') or options(said))),tokens=self.tokens,allowance=spend,**({'options':options(said)} if ok and options(said) else {}))
        meta=project.meta();meta.setdefault('sessions',{})
        if found:meta['sessions'][agent.id]={'id':found,'model':self.model,'last':done['n']}
        project.save_meta(meta)
    def call(self,text,session):
        args=self.agent.attach(self.agent.command(self.model,self.effort,session),self.files)
        if not self.agent.stdin:args=args+[text]
        self.proc=subprocess.Popen(args,cwd=self.project.dir,stdin=subprocess.PIPE if self.agent.stdin else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=agent_env(),start_new_session=True,text=True,encoding='utf-8',errors='replace',bufsize=1)
        stderr=[]
        def drain():
            for line in self.proc.stderr:stderr.append(line);del stderr[:-40]
        def feed():
            try:self.proc.stdin.write(text);self.proc.stdin.close()
            except OSError:pass
        threading.Thread(target=drain,daemon=True).start()
        if self.agent.stdin:threading.Thread(target=feed,daemon=True).start()
        timer=threading.Timer(RUN_SECONDS,self.stop);timer.daemon=True;timer.start()
        said='';found=None;errors=[]
        self.note('Thinking')
        for raw in self.proc.stdout:
            raw=raw.strip()
            if not raw.startswith('{'):continue
            try:line=json.loads(raw)
            except ValueError:continue
            for event in self.agent.parse(line):
                kind=event.pop('type')
                if kind=='session':found=event.get('id') or found
                elif kind=='activity':self.note(event['text'])
                elif kind=='tokens':self.tokens=event.get('usage') or {}
                elif kind=='error':errors.append(event['text'])
                elif kind=='text':said=event['text'];self.project.add(type='text',agent=self.agent.id,text=said);self.note('Thinking')
                elif kind=='tool':self.project.add(type='tool',agent=self.agent.id,**event);self.note(event['label'][:100])
        code=self.proc.wait();timer.cancel();self.proc.stdout.close();self.proc.stderr.close()
        if self.stopped:return False,said,found,None
        if errors or code:
            detail=errors[-1] if errors else 'It exited with code '+str(code)+'. '+''.join(stderr)[-600:].strip()
            return False,said,found,detail
        return True,said,found,None
    def stop(self):
        self.stopped=True
        if self.parent:self.parent.stopped=True
        if self.proc and self.proc.poll() is None:
            try:os.killpg(self.proc.pid,signal.SIGTERM)
            except ProcessLookupError:return
            def kill():
                if self.proc.poll() is None:
                    try:os.killpg(self.proc.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
            threading.Timer(5,kill).start()

def checkpoint(project,agent,base,message):
    folder=project.dir
    if git(folder,'status','--porcelain'):
        title=(message.strip().splitlines() or ['changes'])[0][:72]
        git(folder,'add','-A');git(folder,'commit','-q','-m',agent.name+': '+title,author=agent.name)
    now=head(folder)
    if now==base:return None
    files=[]
    for line in git(folder,'diff','--numstat',base,now).splitlines():
        added,removed,name=line.split('\t',2)
        files.append([name,int(added) if added.isdigit() else 0,int(removed) if removed.isdigit() else 0])
    return {'base':base,'head':now,'files':files}

def set_plan(project,status,text,**more):
    meta=project.meta();plan=meta.get('plan')
    if not plan:return
    plan.update(status=status,**more);project.save_meta(meta)
    project.add(type='plan_status',agent='grevmind',plan=plan['n'],status=status,text=text)

class Job(threading.Thread):
    """GrevMind holding a project: it keeps the project's slot while it works, and lends it to
    each worker it hands to, so nobody else can start in between."""
    agent=GREVMIND;model='';parent=None;files=()
    def __init__(self,project):
        super().__init__(daemon=True)
        self.project=project;self.activity='Starting';self.started=time.time();self.stopped=False;self.child=None;self.proc=None
    def note(self,text):
        with CHANGED:self.activity=text;CHANGED.notify_all()
    def hold(self,process):self.proc=process
    def run(self):
        try:self.work()
        except Exception as error:
            self.project.add(type='error',agent='grevmind',text='GrevMind could not finish: '+str(error)[:300])
            self.project.add(type='done',agent='grevmind',ok=False,seconds=round(time.time()-self.started),stopped=self.stopped)
        finally:
            with CHANGED:RUNS.pop(self.project.slug,None);CHANGED.notify_all()
            drain(self.project)
    def hand(self,worker,effort,message,title,**about):
        run=Run(self.project,agents.AGENTS[worker['agent']],worker['model'],effort,message,title=title,by='grevmind',files=self.files,**about)
        run.parent=self
        with CHANGED:RUNS[self.project.slug]=run;self.child=run;CHANGED.notify_all()
        run.run();self.child=None
        return run.result or {}
    def stop(self):
        self.stopped=True
        if self.child:self.child.stop()
        if self.proc and self.proc.poll() is None:
            try:os.killpg(self.proc.pid,signal.SIGTERM)
            except ProcessLookupError:pass

def asking(project,before):
    """The worker whose question this request answers: the turn just before it ended with one. Its user event has the model and effort."""
    earlier=[event for event in project.events if event.get('n',0)<before]
    done=next((event for event in reversed(earlier) if event.get('type')=='done'),None)
    if not done or not done.get('question') or done.get('agent')=='grevmind':return None
    asked=next((event for event in reversed(earlier) if event.get('type')=='user' and event.get('agent')==done['agent']),None)
    return asked and {'agent':done['agent'],'model':asked.get('model',''),'effort':asked.get('effort','')}

class Route(Job):
    """A request to GrevMind: Gemma picks one worker and adds notes, or a cloud planner splits it
    into steps that wait for the user's approval."""
    def __init__(self,project,message,cloud=None,files=()):
        # cloud: {'effort','astra'} for Cloud mode, where only Opus, Astra and Sol work and a cloud model picks.
        super().__init__(project);self.message=message;self.cloud=cloud;self.routing=not cloud;self.cleaned='';self.named=[];self.picker={};self.files=list(files)
        self.request=project.add(type='user',agent='grevmind',text=message,**({'cloud':True} if cloud else {}),**({'files':self.files} if self.files else {}))['n']
    def work(self):
        project=self.project;ensure_repo(project.dir)
        brief,handoff=(path.read_text() for path in project.notes())
        meta=project.meta()
        if (meta.get('plan') or {}).get('status')=='waiting':set_plan(project,'cancelled','Replaced by your newer request.')
        everyone=planner.available()
        workers=planner.cloud(everyone) if self.cloud else everyone
        if not workers:raise RuntimeError('None of Opus, Astra or Sol is free: sign in, or wait for an allowance to reset' if self.cloud else 'No worker is free: sign one in, or wait for an allowance to reset')
        asked,word=planner.addressed(self.message)
        wanted=next((w for w in everyone if w['id']==asked),None)
        # An answer to a worker's question goes straight back to that worker, in its own words and its own session.
        waiting=None if asked or planner.mentions(self.message) else asking(project,self.request)
        back=waiting and next((w for w in everyone if w['agent']==waiting['agent'] and w['model']==waiting['model']),None)
        if back:
            self.routing=False;effort=waiting.get('effort','')
            return self.hand(back,effort if effort in back['efforts'] else '',self.message,self.message,reason='Answering '+back['name']+"'s question, so it goes straight back to "+back['name']+'.')
        # Parts handed to models by name (or more than one name): it becomes a plan with those steps given to them.
        mentioned=planner.mentions(self.message)
        named=[w for key,_ in mentioned for w in everyone if w['id']==key] if mentioned and (len(mentioned)>1 or mentioned[0][0]!=asked) else []
        if named:wanted=None;workers=workers+[w for w in named if w not in workers]
        if self.cloud:
            judge=planner.picker(everyone);choice={}
            if judge:
                self.note(judge[0]['name']+(' is tidying the prompt for '+wanted['name'] if wanted else ' is picking the right model'))
                # Picking spends the picker's allowance too, so its tokens are shown with the turn.
                spent=lambda usage:self.picker.update(name=judge[0]['name'],tokens=usage)
                try:choice=self.readonly(lambda:planner.cloud_triage(project.dir,agent_env(),self.message+attached(self.files),brief,handoff,workers,*judge,note=self.note,hold=self.hold,asked=wanted,named=named,settings=self.cloud,spent=spent))
                except Exception:choice={}
                if isinstance(choice,dict):self.cleaned=str(choice.get('task') or '').strip()[:20000]
            picked=planner.check(choice,workers)
            if not picked:
                picked=planner.cloud_fallback(self.message,workers)
                choice={'decision':'single','notes':'','reason':'The picker '+('could not answer' if judge else 'was not free')+', so it went with '+picked[0]['name']+'.'}
            else:choice['reason']=str(choice.get('reason') or '').strip()+' (picked by '+judge[0]['name']+')'
        else:
            self.note('Picking the right worker')
            try:choice=planner.triage(self.message+attached(self.files),brief,handoff,workers);by='gemma'
            except Exception as error:choice={};by='was busy' if 'busy' in str(error) else 'could not be reached'
            picked=planner.check(choice,workers)
            if not picked:
                picked=planner.fallback(self.message,workers)
                choice={'decision':'single','notes':'','reason':'GrevMind\'s own model '+by+', so it went by simple rules.' if by!='gemma' else 'GrevMind\'s pick was not available, so it went by simple rules.'}
        # Named in the request: that model does it, whatever the picker thought.
        if wanted:
            effort=picked[1] if picked[0]['id']==wanted['id'] else ''
            picked=wanted,(effort if effort in wanted['efforts'] else '');choice['decision']='single'
            choice['reason']='You asked for '+wanted['name']+'.'+(' '+judge[0]['name']+' tidied the prompt.' if self.cloud and judge and self.cleaned else '')
        elif asked and not named:choice['reason']=word+' isn\'t free right now (signed out or out of allowance), so: '+str(choice.get('reason') or '')
        if named:choice['decision']='plan';self.named=named
        self.routing=False
        if self.stopped:return project.add(type='done',agent='grevmind',ok=False,stopped=True,seconds=round(time.time()-self.started))
        if choice.get('decision')=='plan' and self.plan(workers,brief,handoff):return
        if self.stopped:return project.add(type='done',agent='grevmind',ok=False,stopped=True,seconds=round(time.time()-self.started))
        worker,effort=picked
        if self.cloud:effort=planner.cloud_effort(worker,effort,self.cloud)
        notes=planner.useful(choice.get('notes'),self.message)
        message=(self.cleaned or self.message)+('\n\nNotes from GrevMind, the team\'s dispatcher:\n'+notes if notes else '')+self.original()
        self.hand(worker,effort,message,self.message,reason=str(choice.get('reason') or '')[:300],**({'cleaned':self.cleaned,'original':self.message} if self.cleaned else {}),**({'picker':self.picker} if self.picker else {}))
    def original(self):
        """The user's own words under a tidied prompt, so nothing they said is lost."""
        return '\n\nThe user\'s own words (the prompt above was tidied from these; if they disagree, the user\'s words win):\n'+self.message if self.cleaned else ''
    def plan(self,workers,brief,handoff):
        picked=planner.planner(workers)
        if not picked:return False
        worker,effort=picked;folder=self.project.dir
        self.note(worker['name']+' is writing a plan')
        request=(self.cleaned or self.message)+self.original()+(planner.assignment(self.named) if self.named else '')+attached(self.files)
        spent={}
        try:plan=planner.tidy(self.readonly(lambda:planner.write_plan(folder,agent_env(),request,brief,handoff,workers,worker,effort,note=self.note,hold=self.hold,spent=spent.update)),workers)
        except Exception as error:
            if not self.stopped:self.project.add(type='error',agent='grevmind',text='The plan could not be written ('+str(error)[:200]+'), so GrevMind picked one worker instead.')
            return False
        if self.stopped:return False
        if self.cloud:
            for step in plan['steps']:
                doer=next(w for w in workers if w['id']==step['worker']);step['effort']=planner.cloud_effort(doer,step['effort'],self.cloud)
        extra={'cloud':self.cloud} if self.cloud else {}
        if self.named:extra['named']=[w['id'] for w in self.named]
        if spent:extra['tokens']=spent
        if self.files:extra['files']=self.files
        if self.picker:extra['picker']=self.picker
        event=self.project.add(type='plan',agent='grevmind',planner=worker['name'],request=self.message,status='waiting',**extra,**plan)
        meta=self.project.meta();meta['plan']={'n':event['n'],'status':'waiting','done':[]};self.project.save_meta(meta)
        self.project.add(type='done',agent='grevmind',ok=True,plan=True,seconds=round(time.time()-self.started))
        return True
    def readonly(self,work):
        """Picking and planning only read the project; anything they change anyway is thrown away."""
        folder=self.project.dir
        if git(folder,'status','--porcelain'):git(folder,'add','-A');git(folder,'commit','-q','-m','GrevMind: save edits before planning')
        try:return work()
        finally:
            self.proc=None
            if git(folder,'status','--porcelain'):git(folder,'reset','-q','--hard');git(folder,'clean','-fdq')

STEP='''You are doing step {index} of {total} in a plan GrevMind made for the user's request. Other workers do the other steps.

The user's request:
{request}

The plan: {summary}
{steps}

Your step: {title}
{task}
{files}
Only do your step; later steps belong to other workers. Say in the handoff what the next step needs to know.'''

class PlanRun(Job):
    """Runs an approved plan's steps in order. Any step that fails, is stopped or asks a question
    pauses the plan; the user sorts it out in the chat and resumes."""
    def __init__(self,project,number):
        super().__init__(project);self.number=number
    def work(self):
        project=self.project
        plan=next(event for event in project.events if event['n']==self.number and event['type']=='plan')
        self.files=[name for name in plan.get('files',[]) if (project.dir/name).is_file()]
        done=set(project.meta()['plan'].get('done',[]));steps=plan['steps']
        set_plan(project,'running','Started.' if not done else 'Resumed.')
        for index,step in enumerate(steps,1):
            if step['id'] in done:continue
            workers=planner.available()
            if plan.get('cloud'):workers=[w for w in workers if w['id'] in planner.CLOUD or w['id'] in plan.get('named',[])]
            picked=planner.check(step,workers);reason=''
            if not picked:
                picked=planner.fallback(step['task'],workers)
                if not picked:return set_plan(project,'paused','No worker is free for step '+str(index)+'. Resume when one is.')
                reason=step['name']+' was not free, so '+picked[0]['name']+' took this step.'
                if plan.get('cloud'):picked=picked[0],planner.cloud_effort(picked[0],picked[1],plan['cloud'])
            worker,effort=picked
            lines='\n'.join(str(number)+'. '+other['title']+' ('+other['name']+(', done' if other['id'] in done else '')+')' for number,other in enumerate(steps,1))
            message=STEP.format(index=index,total=len(steps),request=plan.get('request',''),summary=plan.get('summary',''),steps=lines,title=step['title'],task=step['task'],
                                files=('Files this step is expected to change: '+', '.join(step['files'])+'\n') if step['files'] else '')
            result=self.hand(worker,effort,message,step['title'],reason=reason,step={'plan':self.number,'id':step['id'],'title':step['title'],'index':index,'total':len(steps)})
            if self.stopped:return set_plan(project,'paused','You stopped it at step '+str(index)+'. Resume to try that step again.')
            if not result.get('ok'):return set_plan(project,'paused','Step '+str(index)+' did not finish. Sort it out in the chat, then resume to try it again.')
            done.add(step['id']);meta=project.meta();meta['plan']['done']=sorted(done);project.save_meta(meta)
            if result.get('question') and index<len(steps):return set_plan(project,'paused',worker['name']+' asked you something at step '+str(index)+'. Answer in the chat, then resume.')
        set_plan(project,'finished','All '+str(len(steps))+' steps are done.')

def create(data):
    name=str(data.get('name','')).strip()[:60]
    if not name:raise ValueError('Give the project a name')
    slug=re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')[:40] or 'project'
    base,number=slug,2
    while (WORK/slug).exists() or (STATE/slug).exists():slug=base+'-'+str(number);number+=1
    url=str(data.get('git_url') or '').strip()
    if url:
        if not re.match(r'^https://[\w.-]+/[\w./~-]+$',url):raise ValueError('Use an https git address')
        result=subprocess.run(['git','clone','-q',url,str(WORK/slug)],capture_output=True,text=True,timeout=600,env=git_env())
        if result.returncode:shutil.rmtree(WORK/slug,ignore_errors=True);raise ValueError('Could not clone: '+result.stderr.strip()[-300:])
    else:(WORK/slug).mkdir(parents=True)
    project=Project.get(slug)
    project.save_meta({'name':name,'created':time.time(),'sessions':{}})
    ensure_repo(project.dir)
    brief,_=project.notes()
    if str(data.get('brief','')).strip():brief.write_text('# '+name+'\n\n'+str(data['brief']).strip()[:20000]+'\n')
    project.add(type='created',text=('Cloned '+url) if url else 'New project')
    return slug

def folders():
    try:return json.loads((STATE/'folders.json').read_text())
    except (OSError,ValueError):return {}

def save_folders(data):
    temporary=STATE/'folders.json.tmp';temporary.write_text(json.dumps(data));temporary.replace(STATE/'folders.json')

def folder_action(pieces,data):
    """POST /folders makes one; POST /folders/<id> renames it, or with delete removes it (its projects stay, unfiled)."""
    with CHANGED:
        found=folders()
        if len(pieces)==1:
            key=os.urandom(6).hex();found[key]=folder_name(data);save_folders(found);return {'id':key}
        key=pieces[1]
        if not FOLDER.match(key) or key not in found:raise ValueError('No such folder')
        if data.get('delete'):found.pop(key)
        else:found[key]=folder_name(data)
        save_folders(found);return {'ok':True}

def folder_name(data):
    name=' '.join(str(data.get('name','')).split())[:60]
    if not name:raise ValueError('Give the folder a name')
    return name

def update(project,data):
    """Rename a project, file it in a folder or pin it."""
    meta=project.meta()
    if 'name' in data:
        name=' '.join(str(data['name']).split())[:60]
        if not name:raise ValueError('Give the project a name')
        meta['name']=name
    if 'folder' in data:
        if data['folder'] and data['folder'] not in folders():raise ValueError('No such folder')
        meta['folder']=data['folder'] or None
    if 'pinned' in data:meta['pinned']=bool(data['pinned'])
    project.save_meta(meta)
    with CHANGED:CHANGED.notify_all()

def archived():
    """Projects put away from the Code page, newest first; restore brings one back."""
    found=[];box=WORK/'.archive'
    for folder in box.iterdir() if box.exists() else []:
        if not folder.is_dir() or not ARCHIVED.match(folder.name):continue
        try:meta=json.loads((box/(folder.name+'.chat')/'meta.json').read_text())
        except (OSError,ValueError):meta={}
        found.append({'id':folder.name,'name':meta.get('name',ARCHIVED.match(folder.name).group(1)),'archived':folder.stat().st_mtime})
    return sorted(found,key=lambda item:item['archived'],reverse=True)

def restore(name):
    match=ARCHIVED.match(name or '');box=WORK/'.archive'
    if not match or not (box/name).is_dir():raise KeyError(name)
    slug=base=match.group(1);number=2
    with CHANGED:
        while (WORK/slug).exists() or (STATE/slug).exists():slug=base+'-'+str(number);number+=1
        shutil.move(str(box/name),str(WORK/slug))
        if (box/(name+'.chat')).is_dir():shutil.move(str(box/(name+'.chat')),str(STATE/slug))
        Project.cache.pop(slug,None)
    project=Project.get(slug);project.add(type='created',text='Restored from the archive')
    return slug

def projects():
    found=[]
    for folder in sorted(WORK.iterdir()) if WORK.exists() else []:
        if folder.is_dir() and not folder.name.startswith('.') and SLUG.match(folder.name):found.append(Project.get(folder.name).summary())
    return sorted(found,key=lambda project:project.get('updated') or 0,reverse=True)

def agent_list():
    others=[agent.ready()[0] for agent in agents.AGENTS.values()]
    found=[{'id':'grevmind','name':'GrevMind','kind':'router','ready':any(others),'status':'Picks the right worker, or plans a big job across several' if any(others) else 'Sign a worker in first',
            'models':[],'usage':None,'working':next((slug for slug,run in RUNS.items() if run.agent is GREVMIND or run.parent),None)}]
    # Cloud mode: the effort picked here goes to whichever model gets the job; "model" says what Astra does.
    levels=[];cloud_ready=False
    for agent in agents.AGENTS.values():
        if agent.kind!='cloud' or not agent.ready()[0]:continue
        for model in agent.models():
            if agent.id+':'+model['id'] in planner.CLOUD:cloud_ready=True;levels+=[effort for effort in model['efforts'] if effort not in levels]
    found.append({'id':'grevmind-cloud','name':'Cloud','kind':'router','ready':cloud_ready,
                  'status':'Opus, Astra and Sol only; Sol 6.1 picks who' if cloud_ready else 'Sign Codex or Claude in first','models':[
                      {'id':'light','name':'Astra on Light','efforts':levels,'default_effort':''},
                      {'id':'same','name':'Astra uses this effort','efforts':levels,'default_effort':''}],'usage':None,'working':found[0]['working']})
    for agent in agents.AGENTS.values():
        ready,status=agent.ready()
        try:usage=agent.usage() if ready else None
        except Exception:usage=None
        found.append({'id':agent.id,'name':agent.name,'kind':agent.kind,'ready':ready,'status':status,'models':agent.models(),'usage':usage,
                      'working':next((slug for slug,run in RUNS.items() if run.agent.id==agent.id),None)})
    return found

def workers():
    """One office worker per model: working, a question waiting, asleep (signed out, out of allowance
    or not running) or free. Cloud workers are keyed agent:model so the page can tell them apart."""
    listing=projects();found=[]
    def task(agent,model):
        for project in listing:
            run=project['running']
            if run and run['agent']==agent and run['model']==model:return 'working',project
        for project in listing:
            if project['question'] and project['last_agent']==agent and project['last_model']==model:return 'question',project
        return None,None
    for agent in agents.AGENTS.values():
        if agent.kind!='cloud':continue
        ready,status=agent.ready()
        try:usage=agent.usage() if ready else None
        except Exception:usage=None
        spent=bool(usage and not usage.get('stale') and any(window['used']>=100 for window in usage['windows']))
        for model in agent.models():
            state,project=task(agent.id,model['id'])
            if not state:state='sleep' if spent or not ready else 'idle'
            note=('Working on ' if state=='working' else 'Has a question in ')+project['name'] if project else ('Out of allowance' if spent else status if not ready else 'Free')
            found.append({'id':agent.id+':'+(model['id'] or 'default'),'name':model.get('short') or model['name'],'family':agent.id,
                          'state':state,'note':note,'project':project['slug'] if project else None})
    routing=next((project for project in listing if any(isinstance(run,Route) and run.routing and slug==project['slug'] for slug,run in list(RUNS.items()))),None)
    for worker in agents.local_workers():
        state,note,project='idle' if worker['state']=='idle' else 'sleep',worker['note'],None
        if worker['id']=='gemma' and routing:state,note,project='working','Picking a worker for '+routing['name'],routing
        if worker['coder']:
            busy,project=task('local','grevmind/coder')
            if busy:state,note=busy,('Working on ' if busy=='working' else 'Has a question in ')+project['name']
        found.append({'id':'local:'+worker['id'],'name':worker['name'],'family':'local','role':worker['role'],'state':state,'note':note,
                      'project':project['slug'] if project else None})
    return found

def begin(project,make):
    with CHANGED:
        if project.slug in RUNS:raise ValueError(RUNS[project.slug].agent.name+' is already working on this project')
        if len(RUNS)>=MAX_RUNS:raise ValueError('Three projects are already busy; wait for one to finish')
        RUNS[project.slug]=job=make()
    job.start()

def job(project,data):
    """Check a request and return what will run it. A queued request is checked when it is added and again when its turn comes."""
    message=str(data.get('message','')).strip()
    if not message:raise ValueError('Say what you want done')
    files=attachments(project,data.get('files') or [])
    if data.get('agent')=='grevmind':
        if not any(agent.ready()[0] for agent in agents.AGENTS.values()):raise ValueError('Sign a worker in first')
        return lambda:Route(project,message[:60000],files=files)
    if data.get('agent')=='grevmind-cloud':
        if not planner.cloud(planner.available()):raise ValueError('None of Opus, Astra or Sol is free right now')
        settings={'effort':str(data.get('effort') or '')[:20],'astra':'same' if data.get('model')=='same' else 'light'}
        return lambda:Route(project,message[:60000],cloud=settings,files=files)
    agent=agents.AGENTS.get(data.get('agent'))
    if not agent:raise ValueError('Pick an agent')
    ready,status=agent.ready()
    if not ready:raise ValueError(agent.name+': '+status)
    models={model['id']:model for model in agent.models()}
    model=str(data.get('model') or '');effort=str(data.get('effort') or '')
    if model not in models:raise ValueError('Unknown model for '+agent.name)
    if effort and effort not in [level['id'] for level in models[model]['efforts']]:raise ValueError('That effort level is not available for this model')
    return lambda:Run(project,agent,model,effort,message[:60000],files=files)

QUEUE_LOCK=threading.Lock()
MAX_QUEUE=10

def settled(project):
    """Whether the turn that just ended leaves things fit for the next queued message: not stopped, not failed, no plan waiting for approval."""
    done=next((event for event in reversed(project.events) if event.get('type')=='done'),{})
    return bool(done.get('ok')) and not done.get('stopped') and (project.meta().get('plan') or {}).get('status') not in ('waiting','paused')

def drain(ended=None):
    """Start the next queued message in each free project. Called whenever a turn ends, so messages sent while a worker was busy follow on."""
    with QUEUE_LOCK:
        if ended:
            queue=ended.queue()
            # Stopping, a failure or a plan to approve means Grev should look before anything else goes.
            if queue['items'] and not queue['paused'] and not settled(ended):queue['paused']=True;ended.save_queue(queue)
        for project in list(Project.cache.values()):
            queue=project.queue()
            if not queue['items'] or queue['paused'] or project.slug in RUNS:continue
            item=queue['items'].pop(0)
            try:make=job(project,item['data'])
            except (ValueError,RuntimeError) as error:
                queue['paused']=True;queue['items'].insert(0,item);project.save_queue(queue)
                project.add(type='error',agent='grevmind',text='Your queued message could not start: '+str(error)[:200]);continue
            project.save_queue(queue)
            try:begin(project,make)
            except ValueError:queue['items'].insert(0,item);project.save_queue(queue)  # three projects busy: it goes when one finishes

def queue_action(project,data):
    action=data.get('action')
    with QUEUE_LOCK:
        queue=project.queue()
        if action=='add':
            if len(queue['items'])>=MAX_QUEUE:raise ValueError('Up to '+str(MAX_QUEUE)+' messages can wait')
            job(project,data)
            queue['items'].append({'id':os.urandom(6).hex(),'t':round(time.time(),3),'data':{key:data.get(key) for key in ('agent','model','effort','message','files')}})
        elif action=='remove':queue['items']=[item for item in queue['items'] if item['id']!=data.get('id')]
        elif action=='clear':queue['items']=[]
        elif action=='resume':queue['paused']=False
        else:raise ValueError('Unknown queue action')
        if not queue['items']:queue['paused']=False
        project.save_queue(queue)
    drain()  # nothing running (it ended between polls, or Grev resumed): go now
    return project.queue_view()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,code,data,kind='application/json'):
        body=data if isinstance(data,bytes) else json.dumps(data).encode()
        self.send_response(code);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def allowed(self):
        supplied=self.headers.get('X-Workbench-Token','')
        return bool(TOKEN) and hmac.compare_digest(supplied.encode(),TOKEN.encode())
    def body(self):
        length=int(self.headers.get('Content-Length','0'))
        if not 0<=length<=262144:raise ValueError('Too big')
        data=json.loads(self.rfile.read(length) or b'{}')
        if not isinstance(data,dict):raise ValueError('Bad request')
        return data
    def route(self):
        parts=urlsplit(self.path);query=parse_qs(parts.query)
        pieces=[piece for piece in parts.path.split('/') if piece]
        return pieces,{key:values[0] for key,values in query.items()}
    def do_GET(self):
        if self.path=='/health':return self.send(200,{'status':'ok','version':VERSION})
        if not self.allowed():return self.send(401,{'error':'Not allowed'})
        pieces,query=self.route()
        try:
            if pieces==['agents']:return self.send(200,agent_list())
            if pieces==['workers']:return self.send(200,workers())
            if pieces==['projects']:return self.send(200,projects())
            if pieces==['folders']:return self.send(200,[{'id':key,'name':name} for key,name in sorted(folders().items(),key=lambda item:item[1].lower())])
            if pieces==['archive']:return self.send(200,archived())
            if len(pieces)>=2 and pieces[0]=='projects':
                project=Project.get(pieces[1])
                if len(pieces)==2:
                    brief,handoff=project.notes()
                    return self.send(200,dict(project.summary(),brief=brief.read_text(),handoff=handoff.read_text(),events=project.events[-500:],queue=project.queue_view()))
                if pieces[2:]==['ship']:return self.send(200,ship_info(project,query.get('since','')))
                if pieces[2:]==['upload']:
                    # Only pictures are sent back, for thumbnails; anything else could run as a page on the dashboard.
                    name=attachments(project,[query.get('path','')])[0];kind=IMAGES.get(pathlib.Path(name).suffix.lower())
                    if not kind:raise ValueError('Only pictures can be shown')
                    return self.send(200,(project.dir/name).read_bytes(),kind)
                if pieces[2:]==['events']:return self.send(200,self.wait(project,int(query.get('after',0)),min(int(query.get('wait',0)),25),query.get('busy')))
                if pieces[2:]==['diff']:
                    base,now=query.get('base',''),query.get('head','')
                    if not (SHA.match(base) and SHA.match(now)):raise ValueError('Bad checkpoint')
                    return self.send(200,git(project.dir,'diff','--no-color','--stat','--patch',base,now)[:400000].encode(),'text/plain; charset=utf-8')
        except KeyError:return self.send(404,{'error':'No such project'})
        except (ValueError,RuntimeError) as error:return self.send(400,{'error':str(error)})
        self.send(404,{'error':'Not found'})
    def wait(self,project,after,seconds,busy=None):
        deadline=time.time()+seconds
        with CHANGED:
            # The page says whether it thinks someone is working, so a turn that ended between polls shows at once.
            before=running(project.slug) if busy is None or (busy=='1')==bool(RUNS.get(project.slug)) else 'changed';queued=getattr(project,'queue_rev',0)
            while time.time()<deadline and project.events[-1:] and project.events[-1]['n']<=after and running(project.slug)==before and getattr(project,'queue_rev',0)==queued:
                CHANGED.wait(max(0.1,deadline-time.time()))
            # Re-read the brief and handoff each time: agents rewrite them mid-turn.
            return {'events':[event for event in project.events if event['n']>after],'running':running(project.slug),'queue':project.queue_view(),
                    'handoff':(project.dir/'.grevmind'/'handoff.md').read_text() if (project.dir/'.grevmind'/'handoff.md').exists() else ''}
    def do_POST(self):
        if not self.allowed():return self.send(401,{'error':'Not allowed'})
        pieces,query=self.route()
        try:
            if len(pieces)==3 and pieces[0]=='projects' and pieces[2]=='upload':
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<=UPLOAD_BYTES:raise ValueError('Files can be up to 20 MB')
                return self.send(200,upload(Project.get(pieces[1]),query.get('name'),self.rfile.read(length)))
            data=self.body()
            if pieces==['projects']:return self.send(200,{'slug':create(data)})
            if pieces and pieces[0]=='folders' and len(pieces)<=2:return self.send(200,folder_action(pieces,data))
            if len(pieces)==3 and pieces[0]=='archive' and pieces[2]=='restore':return self.send(200,{'slug':restore(pieces[1])})
            if len(pieces)==3 and pieces[0]=='projects':
                project=Project.get(pieces[1]);action=pieces[2]
                if action=='run':return self.start(project,data)
                if action=='queue':return self.send(200,queue_action(project,data))
                if action=='plan':return self.plan(project,data)
                if action=='update':update(project,data);return self.send(200,{'ok':True})
                if action=='stop':
                    run=RUNS.get(project.slug)
                    if run:run.stop()
                    return self.send(200,{'ok':True})
                if action=='brief':
                    brief,_=project.notes();brief.write_text(str(data.get('text',''))[:20000]);return self.send(200,{'ok':True})
                if action=='undo':return self.undo(project,data)
                if action=='check':return self.send(200,ship_check(project,data.get('commit')))
                if action=='archive':
                    if project.slug in RUNS:raise ValueError('Stop the agent first')
                    stamp=time.strftime('%Y%m%d-%H%M%S');archive=WORK/'.archive';archive.mkdir(exist_ok=True)
                    shutil.move(str(project.dir),str(archive/(project.slug+'-'+stamp)));shutil.move(str(project.state),str(archive/(project.slug+'-'+stamp+'.chat')))
                    with CHANGED:Project.cache.pop(project.slug,None)
                    return self.send(200,{'ok':True})
        except KeyError:return self.send(404,{'error':'No such project'})
        except (ValueError,RuntimeError,subprocess.TimeoutExpired) as error:return self.send(400,{'error':str(error)})
        self.send(404,{'error':'Not found'})
    def claim(self,project,make):
        begin(project,make)
        return self.send(200,{'ok':True})
    def plan(self,project,data):
        current=project.meta().get('plan') or {}
        if not current or current.get('n')!=data.get('plan'):raise ValueError('That plan is no longer the current one')
        action=data.get('action')
        if action=='cancel':
            if project.slug in RUNS:raise ValueError('Stop the plan first')
            if current['status'] not in ('waiting','paused'):raise ValueError('That plan is already '+current['status'])
            set_plan(project,'cancelled','You cancelled it.');return self.send(200,{'ok':True})
        if action not in ('approve','resume'):raise ValueError('Unknown plan action')
        if current['status']!=('waiting' if action=='approve' else 'paused'):raise ValueError('That plan is '+current['status'])
        return self.claim(project,lambda:PlanRun(project,current['n']))
    def start(self,project,data):return self.claim(project,job(project,data))
    def undo(self,project,data):
        base,now=str(data.get('base','')),str(data.get('head',''))
        if not (SHA.match(base) and SHA.match(now)):raise ValueError('Bad checkpoint')
        if project.slug in RUNS:raise ValueError('Wait for the agent to finish first')
        folder=project.dir
        if git(folder,'status','--porcelain'):git(folder,'add','-A');git(folder,'commit','-q','-m','GrevMind: save edits before undo')
        result=subprocess.run(['git','revert','--no-commit',base+'..'+now],cwd=folder,capture_output=True,text=True,timeout=120,env=git_env())
        if result.returncode:
            git(folder,'revert','--abort',check=False)
            raise ValueError('Later changes touch the same lines, so this checkpoint cannot be undone on its own')
        git(folder,'commit','-q','--allow-empty','-m','Undo checkpoint '+now[:8])
        project.add(type='undo',base=base,head=now,commit=head(folder))
        return self.send(200,{'ok':True})

# Ship it (the dashboard asks; tools/shipper.py copies the code live).
HERE=pathlib.Path(__file__).parent
VERSION=(HERE/'.shipped').read_text().strip() if (HERE/'.shipped').exists() else ''
COMMIT=re.compile(r'^[0-9a-f]{40}$')
def ship_info(project,since):
    """What would go live: the project's checkpoints since the live version."""
    folder=project.dir
    known=bool(COMMIT.match(since or '')) and bool(git(folder,'rev-parse','--verify','-q',since+'^{commit}',check=False))
    lines=git(folder,'log','--format=%H%x09%s','-n','30',since+'..HEAD' if known else 'HEAD')
    return {'head':head(folder),'commits':[dict(zip(('commit','subject'),line.split('	',1))) for line in lines.splitlines() if '	' in line],
            'busy':running(project.slug),'dirty':bool(git(folder,'status','--porcelain'))}
def ship_check(project,commit):
    """Run the tests on exactly that commit, in a throwaway copy here in the sandbox."""
    if not COMMIT.match(str(commit)) or not git(project.dir,'rev-parse','--verify','-q',commit+'^{commit}',check=False):raise ValueError('Unknown checkpoint')
    if project.slug in RUNS:raise ValueError('Wait for '+RUNS[project.slug].agent.name+' to finish first')
    folder=pathlib.Path(tempfile.mkdtemp(prefix='ship-check-'))
    git(project.dir,'worktree','add','-q','--detach',str(folder),commit)
    try:
        env={key:value for key,value in agent_env().items() if key!='CODER_URL'}
        result=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests'],cwd=folder,capture_output=True,text=True,timeout=900,env=env)
        output=(result.stdout+result.stderr).strip()
    except subprocess.TimeoutExpired:result=None;output='The tests took longer than 15 minutes'
    finally:
        git(project.dir,'worktree','remove','--force',str(folder),check=False);shutil.rmtree(folder,ignore_errors=True)
    ok=bool(result) and result.returncode==0
    summary=' · '.join(line for line in output.splitlines() if line.startswith(('Ran ','OK','FAILED')))[-200:] or (output.splitlines() or ['no output'])[-1][-200:]
    project.add(type='ship',agent='grevmind',ok=ok,commit=commit,text=('Tests passed on '+commit[:7]+', shipping it: '+summary) if ok else 'Not shipped: the tests failed on '+commit[:7]+' ('+summary+')')
    return {'ok':ok,'summary':summary,**({} if ok else {'output':output[-3000:]})}
def reload_when_shipped(wait=1200):
    """The shipper writes .shipped last; then this server exits once no agent is working (or after 20 minutes) and Docker restarts it."""
    def watch():
        while True:
            time.sleep(2)
            try:now=(HERE/'.shipped').read_text().strip()
            except OSError:continue
            if now and now!=VERSION:
                deadline=time.time()+wait
                while RUNS and time.time()<deadline:time.sleep(2)
                os._exit(0)
    threading.Thread(target=watch,daemon=True).start()

TOKEN=''
def main():
    global TOKEN
    TOKEN=TOKEN_FILE.read_text().strip()
    if len(TOKEN)<32:raise SystemExit('Workbench token missing or too short')
    STATE.mkdir(parents=True,exist_ok=True)
    agents.opencode_config()
    reload_when_shipped()
    # Messages queued before a restart carry on once it is back.
    for folder in STATE.iterdir() if STATE.exists() else []:
        if (folder/'queue.json').exists():
            try:Project.get(folder.name)
            except KeyError:pass
    drain()
    ThreadingHTTPServer(('0.0.0.0',8095),Handler).serve_forever()

if __name__=='__main__':main()
