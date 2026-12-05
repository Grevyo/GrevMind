"""GrevMind on the Code side. Gemma (local, free) reads a request and picks who should do it,
with notes to help them, or decides it needs a proper plan. Plans are written by a strong cloud
model in read-only mode and the user approves them before anything runs."""
import json,os,pathlib,re,subprocess,urllib.request
import agents

CHAT_URL=os.environ.get('CHAT_URL','http://llama:8080')
ROSTER_FILE=pathlib.Path(__file__).with_name('roster.json')
# Optional edits that survive updates: same shape as roster.json.
ROSTER_EDITS=pathlib.Path(os.environ.get('WORK_DIR','/work'))/'.grevmind'/'roster.json'
PLANNERS=[('codex','gpt-6.1-sol','low'),('claude','opus','low')]
PLAN_SECONDS=900
# Cloud mode: only these do the work, and Sol 6.1 picks between them (Sonnet once Codex's allowance runs low),
# which keeps Claude's allowance for Opus.
CLOUD=('claude:opus','codex:gpt-6-astra','codex:gpt-6.1-sol')
PICKERS=[('codex','gpt-6.1-sol','low'),('claude','sonnet','low')]
RUNNING_LOW=80
ASTRA='codex:gpt-6-astra'
# "Astra: do this", "Opus 5.5 - do this" or "@sol do this" sends the job to that model.
MODEL_NAMES={'astra':ASTRA,'sol':'codex:gpt-6.1-sol','terra':'codex:gpt-6.1-terra','luna':'codex:gpt-6-luna',
             'opus':'claude:opus','sonnet':'claude:sonnet','haiku':'claude:haiku'}
_NAME='('+'|'.join(MODEL_NAMES)+')'
# Anywhere in the request, "Astra:" or "@astra" hands the part that follows to that model.
MENTION=re.compile(r'(?:^|(?<=[\s.,;!?(]))(?:@'+_NAME+r'\b|'+_NAME+r'(?:\s*\d+(?:\.\d+)?)?\s*:)',re.I)
ADDRESS=re.compile(r'\s*(?:@'+_NAME+r'\b[\s:,.-]*|'+_NAME+r'(?:\s*\d+(?:\.\d+)?)?\s*[:,\u2013\u2014-]\s*)',re.I)

TRIAGE='''You are GrevMind's dispatcher for coding work. Choose who does the user's request.
- Pick the cheapest worker that will do the job well, at the lowest effort that is enough.
- Small, clear, low-risk jobs (one file, a tweak, a rename, a quick script): a low-cost worker, lowest effort.
- Normal features and fixes: a medium-cost worker at low or medium effort.
- Only hard, risky or design-heavy work gets a high-cost worker or high effort.
- Avoid workers above 80% of an allowance unless nothing else fits. Prefer free workers when they are good enough and speed doesn't matter.
- decision is "plan" only when the request is big and has clearly separate parts that suit different workers (for example a design part plus lots of routine code). Otherwise "single".
- reason: one or two short sentences the user will read, saying why this worker and effort suit this request (what about the job made you choose it). Concerns about scope or the brief go in notes, not here.
- notes: only things the worker could not get from the request itself: a constraint or preference from the brief, a warning from the handoff (something half done, a failing test, a file to leave alone), or how to check the work. At most 3 short bullets.
- Never repeat or reword the request, and never just name the file the request already names. Most small jobs need no notes: leave notes empty then.'''

PLAN='''You are planning work for a team of coding agents on this project. Do not change any files. Look around the code as much as you need, then reply with only a JSON object, no prose and no code fences:
{{"summary": "one sentence", "steps": [{{"id": "s1", "title": "short title", "worker": "agent:model", "effort": "one of that worker's efforts", "files": ["paths this step may change"], "after": ["ids of steps that must finish first"], "task": "complete instructions for that worker"}}]}}
Rules:
- 2 to 6 steps. Hard or design-heavy parts go to strong workers; routine parts go to cheap or free ones.
- Each task must stand on its own: the worker sees the shared chat and handoff, but spell out what to build and how it fits with the other steps.
- Steps that change the same files must depend on each other through "after".

Workers (use these ids exactly):
{workers}

Project brief:
{brief}

Handoff from the last agent:
{handoff}

The user's request:
{request}'''

CLOUD_TRIAGE='''You pick which cloud model does the user's coding request, and tidy the request into a clear prompt for it. Do not change any files. Decide mostly from the text below; only look at a file or two if you need to name the right one, and keep it quick. Reply with only a JSON object, no prose and no code fences:
{{"decision": "single or plan", "worker": "one worker id from the list", "effort": "one of that worker's efforts", "reason": "why this model", "task": "the tidied prompt", "notes": ""}}
How the user likes it:
- Opus 5.5 (claude:opus) is the favourite: pick it for most work, small or large.
- Astra 6 (codex:gpt-6-astra) is mainly for graphics: visuals, UI and styling, art, images, animation, shaders, 3D.
- Sol 6.1 (codex:gpt-6.1-sol) when Opus is running low on allowance (above {low}% used), or for routine code where Opus isn't needed.
- decision is "plan" only when the request is big and has clearly separate parts that suit different models (for example a graphics part for Astra and a logic part for Opus). Otherwise "single".
- reason: one or two short sentences the user will read, saying why this model and effort suit this request (what about the job made you choose it, for example "Mostly animation and styling, which is Astra's strength"). Concerns about scope or the brief go in notes, not here.
- task: the user's request rewritten as the best prompt for the chosen model, written to it as "you". Fix spelling and grammar, and make vague wording specific using the brief and handoff (name the page, file or feature when it is clear which). Set out the goal, what to change, anything to leave alone, and how to check it is done. Keep every requirement the user gave and add nothing they didn't ask for. Where a detail is unclear, choose the sensible option and tell the model to go ahead with it and say what it chose; only tell it to ask first when a wrong guess would be costly or hard to undo. Keep small requests short.
- notes: only things the worker could not get from the request itself (a constraint from the brief, a warning from the handoff). Usually leave it empty.

Workers (use these ids exactly):
{workers}

Project brief:
{brief}

Handoff from the last agent:
{handoff}

The user's request:
{request}'''

def roster():
    data=json.loads(ROSTER_FILE.read_text())
    try:data.update(json.loads(ROSTER_EDITS.read_text()))
    except (OSError,ValueError):pass
    return data

def available():
    """Workers that can take a turn now, with what they're good at and how much allowance is left."""
    notes=roster();found=[]
    for agent in agents.AGENTS.values():
        if not agent.ready()[0]:continue
        try:usage=agent.usage()
        except Exception:usage=None
        windows=(usage or {}).get('windows',[])
        if any(window['used']>=100 for window in windows):continue
        for model in agent.models():
            key=agent.id+':'+model['id']
            found.append({'id':key,'agent':agent.id,'model':model['id'],'name':model.get('short') or model['name'],
                          'efforts':[effort['id'] for effort in model['efforts']],'cost':notes.get(key,{}).get('cost','medium'),
                          'good_for':notes.get(key,{}).get('good_for',''),'used':max((window['used'] for window in windows),default=0),
                          'allowance':', '.join(window['label']+' '+str(window['used'])+'% used' for window in windows) or ('unlimited' if agent.kind=='local' else 'not known yet')})
    return found

def listing(workers):
    return '\n'.join('- '+w['id']+' ('+w['name']+'): cost '+w['cost']+'; efforts '+('/'.join(w['efforts']) or 'none')+'; allowance '+w['allowance']+'. Good for: '+w['good_for'] for w in workers)

def gemma(messages,schema,timeout=240):
    """One structured answer from GrevMind's own model, through its idle server's lease."""
    def call(path,data,seconds=10,lease=None):
        headers={'Content-Type':'application/json'}
        if lease:headers['X-GrevMind-Lease']=lease
        request=urllib.request.Request(CHAT_URL+path,data=json.dumps(data).encode(),headers=headers)
        with urllib.request.urlopen(request,timeout=seconds) as response:return json.load(response)
    admission=call('/lifecycle/acquire',{'direct':True})
    lease=admission.get('lease')
    if admission.get('admitted') is not True or not lease:raise RuntimeError('GrevMind is busy')
    try:
        if admission.get('cold'):call('/lifecycle/wake',{'lease':lease},seconds=150)
        reply=call('/v1/chat/completions',{'model':'gemma4-26b','messages':messages,'stream':False,'temperature':0.2,'max_tokens':700,
                   'chat_template_kwargs':{'enable_thinking':False},'response_format':{'type':'json_schema','json_schema':{'schema':schema}}},seconds=timeout,lease=lease)
        return json.loads(reply['choices'][0]['message']['content'])
    finally:
        try:call('/lifecycle/release',{'lease':lease})
        except (OSError,ValueError):pass

def triage(request,brief,handoff,workers):
    efforts=sorted({effort for worker in workers for effort in worker['efforts']}|{''})
    schema={'type':'object','properties':{'decision':{'type':'string','enum':['single','plan']},'worker':{'type':'string','enum':[w['id'] for w in workers]},
            'effort':{'type':'string','enum':efforts},'reason':{'type':'string'},'notes':{'type':'string'}},'required':['decision','worker','effort','reason','notes']}
    question='Workers you can pick:\n'+listing(workers)+'\n\nProject brief:\n'+agents.clip(brief,2500)+'\n\nHandoff from the last agent:\n'+agents.clip(handoff,2500)+'\n\nThe user\'s request:\n'+agents.clip(request,6000)
    return gemma([{'role':'system','content':TRIAGE},{'role':'user','content':question}],schema)

def useful(notes,request):
    """Gemma's notes without the lines that only echo the request back."""
    asked=set(re.findall(r'[a-z0-9_.]+',request.lower()))
    kept=[]
    for line in str(notes or '').splitlines():
        words=[word for word in re.findall(r'[a-z0-9_.]+',line.lower()) if word not in ('file','files','task','the','a','to','in','of')]
        if words and sum(word in asked for word in words)/len(words)<0.75:kept.append(line.rstrip())
    return '\n'.join(kept[:3]).strip()

def check(choice,workers):
    """A worker, model and effort that exist right now, or None."""
    worker=next((w for w in workers if w['id']==choice.get('worker')),None)
    if not worker:return None
    effort=choice.get('effort') or ''
    if effort not in worker['efforts']:effort=''
    return worker,effort

def fallback(request,workers):
    """When Gemma can't answer: everyday work to a mid-cost worker, short asks to a cheap one."""
    want='low' if len(request)<240 else 'medium'
    for cost in (want,'medium','low','high','free'):
        worker=next((w for w in workers if w['cost']==cost),None)
        if worker:return worker,('low' if 'low' in worker['efforts'] else '')
    return None

def cloud(workers):return [worker for worker in workers if worker['id'] in CLOUD]

def picker(workers):
    """Who picks in cloud mode: Sol 6.1, unless Codex is running low, then Sonnet."""
    for agent,model,effort in PICKERS:
        worker=next((w for w in workers if w['agent']==agent and w['model']==model),None)
        if worker and worker.get('used',0)<RUNNING_LOW:return worker,(effort if effort in worker['efforts'] else '')
    return None

def addressed(request):
    """The worker id the user asked for by name at the start of the request, and the name as they wrote it."""
    match=ADDRESS.match(request or '')
    if not match:return None,''
    word=match.group(1) or match.group(2)
    return MODEL_NAMES[word.lower()],word

def mentions(request):
    """Every model the user handed part of the request to, in order: [(worker id, name as written)]."""
    found=[]
    for match in MENTION.finditer(request or ''):
        word=match.group(1) or match.group(2);key=MODEL_NAMES[word.lower()]
        if key not in [k for k,_ in found]:found.append((key,word))
    return found

def assignment(named):
    """What the picker and planner are told when the user gave parts of the job to models by name."""
    return ('\n\nThe user gave parts of this to models by name: '+'; '.join(w['name']+' ('+w['id']+')' for w in named)+
            '. The part after each name (for example "Astra: ...") is that model\'s step and must go to it; plan the rest as usual.')

def cloud_triage(folder,env,request,brief,handoff,workers,worker,effort,note=lambda text:None,hold=lambda process:None,asked=None,named=(),settings=None,spent=lambda usage:None):
    text=CLOUD_TRIAGE.format(low=RUNNING_LOW,workers=listing(workers),brief=agents.clip(brief,2500),handoff=agents.clip(handoff,2500),request=agents.clip(request,8000))
    if named:text+=assignment(named)+' Keep each "Name:" part and its name in the tidied prompt, and set decision to "plan".'
    elif asked:text+='\n\nThe user addressed this to '+asked['name']+' ('+asked['id']+') by name, so that model will do it: write the tidied prompt for it, leave the name off the front, and set worker to that id.'
    fixed=efforts_note(settings or {})
    if fixed:text+='\n\n'+fixed
    return ask(folder,env,worker,effort,text,note,hold,seconds=240,spent=spent)

def efforts_note(settings):
    """What the picker is told about efforts the user has already set, so its reason doesn't promise a different one."""
    rules=[]
    if settings.get('astra')!='same':rules.append('Astra 6 always runs on Light')
    if settings.get('effort'):rules.append(('the other models' if rules else 'every model')+' run at '+settings['effort']+' effort')
    if not rules:return ''
    return 'The user has set the effort: '+' and '.join(rules)+'. Your effort pick is ignored there, so don\'t mention effort in the reason.'

def cloud_fallback(request,workers):
    """When the picker can't answer: Opus unless it is running low, then Sol, then Astra."""
    for key in ('claude:opus','codex:gpt-6.1-sol',ASTRA):
        worker=next((w for w in workers if w['id']==key and (w.get('used',0)<RUNNING_LOW or key==ASTRA)),None)
        if worker:return worker,''
    return (workers[0],'') if workers else None

def cloud_effort(worker,picked,settings):
    """The effort chosen in the GrevMind window, for whichever model got the job; Astra stays on Light unless overridden."""
    want='low' if worker['id']==ASTRA and settings.get('astra')!='same' else settings.get('effort') or picked
    return want if want in worker['efforts'] else (picked if picked in worker['efforts'] else '')

def planner(workers):
    for agent,model,effort in PLANNERS:
        worker=next((w for w in workers if w['agent']==agent and w['model']==model),None)
        if worker:return worker,(effort if effort in worker['efforts'] else '')
    return None

def plan_command(worker,effort):
    """Planning runs. Codex's own sandbox can't run inside the container, so it is told not to edit
    and the workbench throws away anything it changes; Claude has its editing tools switched off."""
    agent=agents.AGENTS[worker['agent']]
    if agent.id=='codex':
        args=[str(agents.BIN/'codex'),'exec','--json','--skip-git-repo-check','--color','never','--dangerously-bypass-approvals-and-sandbox',
              '-c','check_for_update_on_startup=false','-m',worker['model']]
        return args+(['-c','model_reasoning_effort="'+effort+'"'] if effort else [])+['-']
    args=[str(agents.BIN/'claude'),'-p','--output-format','stream-json','--verbose','--model',worker['model'],
          '--disallowedTools','Edit','Write','MultiEdit','NotebookEdit','Bash']
    return args+(['--effort',effort] if effort else [])

def ask(folder,env,worker,effort,text,note=lambda text:None,hold=lambda process:None,seconds=PLAN_SECONDS,spent=lambda usage:None):
    """Run a cloud worker read-only on text and return the JSON object it answers with."""
    agent=agents.AGENTS[worker['agent']]
    process=subprocess.Popen(plan_command(worker,effort),cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                             env=env,start_new_session=True,text=True,encoding='utf-8',errors='replace')
    hold(process)
    process.stdin.write(text);process.stdin.close()
    said=''
    try:
        for raw in process.stdout:
            raw=raw.strip()
            if not raw.startswith('{'):continue
            try:line=json.loads(raw)
            except ValueError:continue
            for event in agent.parse(line):
                if event['type']=='text':said=event['text']
                elif event['type']=='tool':note(worker['name']+' is reading: '+event['label'][:80])
                elif event['type']=='tokens':spent(event['usage'])
        process.wait(timeout=seconds)
    finally:
        if process.poll() is None:process.kill()
        process.stdout.close()
    start,end=said.find('{'),said.rfind('}')
    if start<0 or end<start:raise ValueError(worker['name']+' did not answer with JSON')
    return json.loads(said[start:end+1])

def write_plan(folder,env,request,brief,handoff,workers,worker,effort,note=lambda text:None,hold=lambda process:None,spent=lambda usage:None):
    text=PLAN.format(workers=listing(workers),brief=agents.clip(brief,4000),handoff=agents.clip(handoff,4000),request=agents.clip(request,12000))
    return ask(folder,env,worker,effort,text,note,hold,spent=spent)

def tidy(plan,workers):
    """Keep a plan to workers, efforts and step order that are actually possible."""
    steps=plan.get('steps') if isinstance(plan,dict) else None
    if not isinstance(steps,list) or not 1<=len(steps)<=8:raise ValueError('The plan had no usable steps')
    seen=[];clean=[]
    for number,step in enumerate(steps,1):
        if not isinstance(step,dict) or not str(step.get('task','')).strip():raise ValueError('A plan step had no task')
        sid=str(step.get('id') or 's'+str(number))[:20]
        if sid in seen:sid='s'+str(number)
        picked=check(step,workers) or fallback(str(step.get('task')),workers)
        if not picked:raise ValueError('No worker is available for this plan')
        worker,effort=picked
        clean.append({'id':sid,'title':str(step.get('title') or 'Step '+str(number))[:120],'worker':worker['id'],'agent':worker['agent'],
                      'model':worker['model'],'name':worker['name'],'effort':effort,
                      'files':[str(path)[:200] for path in step.get('files') or [] if isinstance(path,str)][:30],
                      'after':[str(other) for other in step.get('after') or [] if str(other) in seen],'task':str(step['task'])[:20000]})
        seen.append(sid)
    return {'summary':str(plan.get('summary') or '')[:400],'steps':clean}
