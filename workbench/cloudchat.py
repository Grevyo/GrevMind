"""GrevMind Cloud in Chat: ChatGPT (through Codex) answers as GrevMind, and Claude checks that answer
only when Grev asks. Both run read-only in an empty folder: no project, no private profile, no Discord."""
import json,os,pathlib,queue,re,signal,subprocess,tempfile,threading
import agents,planner

SOUL=pathlib.Path(os.environ.get('SOUL_FILE',str(pathlib.Path(os.environ.get('WORK_DIR','/work'))/'grevmind'/'config'/'SOUL.md')))
# Sol keeps chat cheap on Codex's allowance; Claude only runs on request, so it gets Opus.
MODELS={'codex':('gpt-6.1-sol','low'),'claude':('opus','')}
NAMES={'codex':'ChatGPT','claude':'Claude'}
SPEAKERS={'user':'Grev','codex':'ChatGPT (as GrevMind)','claude':'Claude (checking ChatGPT)','grevmind':'GrevMind (local model)'}
CONTEXT_CHARS=24000
SECONDS=600
KEEPALIVE=5  # a blank event this often lets the dashboard notice Stop while the model is still thinking

ANSWER='''{soul}

You are GrevMind in GrevMind Cloud, answering through ChatGPT. Grev can then ask Claude to check your answer.
This is a conversation, not a coding job: don't run commands or read or change files, just reply in Markdown.
Nothing you write is run for Grev, so never claim code was run or tested.

The conversation so far:
{history}

Reply to Grev's last message.'''

CHECK='''{soul}

You are Claude, checking the answer ChatGPT just gave as GrevMind in GrevMind Cloud. Grev pressed "Have Claude check this".
This is a conversation, not a coding job: don't run commands or read or change files, just reply in Markdown.
Nothing either of you writes is run for Grev, so never claim code was run or tested.

The conversation so far (ChatGPT's answer is last):
{history}

Go over ChatGPT's last answer. Fix anything wrong, correct mistakes, change recommendations you would make differently,
and offer better alternatives where they exist. Say briefly what you agree with rather than repeating it.
If it is all sound, say so in a line or two. Keep GrevMind's voice.'''

def soul():
    try:return SOUL.read_text(encoding='utf-8').strip()
    except OSError:return "You are GrevMind, Grev's private AI: plain, friendly UK English."

def transcript(turns):
    lines=[SPEAKERS.get(turn.get('by') if turn.get('role')=='assistant' else 'user','GrevMind')+': '+str(turn.get('content','')).strip()
           for turn in turns if isinstance(turn,dict) and str(turn.get('content','')).strip()]
    kept=[];size=0
    for line in reversed(lines):
        size+=len(line)+2
        if size>CONTEXT_CHARS and kept:kept.append('(older messages left out)');break
        kept.append(agents.clip(line,CONTEXT_CHARS))
    return '\n\n'.join(reversed(kept))

def prompt(agent,turns):
    if not isinstance(turns,list) or not turns:raise ValueError('Nothing to answer')
    last=turns[-1] if isinstance(turns[-1],dict) else {}
    if agent=='codex' and last.get('role')!='user':raise ValueError('Nothing to answer')
    if agent=='claude' and (last.get('role')!='assistant' or last.get('by')!='codex'):raise ValueError('There is no ChatGPT answer to check')
    return (ANSWER if agent=='codex' else CHECK).format(soul=soul(),history=transcript(turns))

def worker(agent):
    """The model this agent uses for chat, if it is signed in and has allowance left."""
    found=[w for w in planner.available() if w['agent']==agent]
    model,effort=MODELS[agent]
    chosen=next((w for w in found if w['model']==model),found[0] if found else None)
    if not chosen:raise RuntimeError(NAMES[agent]+' is not available right now: sign it in on the Code page, or wait for its allowance to reset')
    return chosen,effort if effort in chosen['efforts'] else ''

def failure(agent,said,errors):
    last=errors[-1] if errors else ''
    # Codex's own limit message pushes upgrades; say plainly whose limit it is and when it lifts.
    if agent=='codex' and 'usage limit' in last.lower():
        when=re.search(r'try again at (.+?)\.?\s*$',last)
        return ("ChatGPT's allowance is used up. GrevMind can only reach ChatGPT through your Codex sign-in, so chat shares Codex's limit. "
                +('It lifts at '+when.group(1)+'.' if when else 'Try again when it resets.'))
    return NAMES[agent]+' did not '+('finish its' if said else 'give an')+' answer'+(': '+last[:300] if last else '.')

def reply(agent,turns,env):
    """Yield {'model'}, then {'text'} pieces as the model writes, or an {'error'}. Closing the generator stops the model."""
    if agent not in MODELS:raise ValueError('Pick ChatGPT or Claude')
    text=prompt(agent,turns);chosen,effort=worker(agent)
    yield {'model':NAMES[agent]+' · '+chosen['name']}
    with tempfile.TemporaryDirectory(prefix='cloudchat-') as folder:
        process=subprocess.Popen(planner.plan_command(chosen,effort),cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                                 env=env,start_new_session=True,text=True,encoding='utf-8',errors='replace')
        def kill():
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass
        timer=threading.Timer(SECONDS,kill);timer.daemon=True;timer.start()
        said=False;errors=[];lines=queue.Queue()
        def read():
            for raw in process.stdout:lines.put(raw)
            lines.put(None)
        reader=threading.Thread(target=read,daemon=True);reader.start()
        try:
            try:process.stdin.write(text);process.stdin.close()
            except OSError:pass  # it exited early; that is reported below
            while True:
                try:raw=lines.get(timeout=KEEPALIVE)
                except queue.Empty:yield {};continue
                if raw is None:break
                raw=raw.strip()
                if not raw.startswith('{'):continue
                try:line=json.loads(raw)
                except ValueError:continue
                for event in agents.AGENTS[agent].parse(line):
                    if event['type']=='text' and event['text'].strip():
                        yield {'text':('\n\n' if said else '')+event['text'].strip()};said=True
                    elif event['type']=='error':errors.append(event['text'])
            code=process.wait()
            if not said or code:yield {'error':failure(agent,said,errors)}
        finally:
            timer.cancel()
            if process.poll() is None:kill();process.wait()
            reader.join(5)
            if not reader.is_alive():process.stdout.close()
