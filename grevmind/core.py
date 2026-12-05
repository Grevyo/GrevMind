"""Shared identity, history, mode selection, generation and private routing ledger."""
import datetime,json,os,pathlib,sqlite3,threading,time,uuid
from contextlib import contextmanager
from .history import turns,override,footer
from .routing import choose
from .model import LocalModel
from .context import fit,ContextTooLong
from .style import load as load_style
from .public_history import PublicHistory
from .participation import Participation,stop_requested
from .discord_context import PUBLIC_CONTEXT,load_people,identity,format_turn
from . import research
from .coder import Coder
from .surfaces import load as load_surfaces
from .idle import Session,WakeLines,WAKE_BEGIN,WAKE_END

class Core:
    def __init__(self,config_dir,state_dir,client=None,research_client=None):
        self.config=pathlib.Path(config_dir);self.state=pathlib.Path(state_dir)
        self.settings=json.loads((self.config/'chat.json').read_text(encoding='utf-8'))
        self.soul=(self.config/'SOUL.md').read_text(encoding='utf-8')
        self.style=load_style(self.config/'style-examples.json')
        self.group_style=load_style(self.config/'group-style-examples.json')
        self.wake_lines=WakeLines(self.config/'wake-lines.json',self.state/'wake-line.json')
        if sum(max(0,(len(examples)-2)//2) for examples in (self.style,self.group_style))>20:raise ValueError('At most twenty approved style exchanges may be active')
        self.client=client or LocalModel(self.settings['url'],self.settings['timeout_seconds'])
        self.initial_client=self.client
        self.surfaces=load_surfaces(self.config/'surfaces.json',self.settings)
        self.surface_clients={source:client or (self.client if (settings['url'],settings['timeout_seconds'])==(self.settings['url'],self.settings['timeout_seconds']) else LocalModel(settings['url'],settings['timeout_seconds'])) for source,(settings,_) in self.surfaces.items()}
        self.research=research_client
        if self.research is None and os.environ.get('RESEARCH_ENABLED')=='1':
            self.research=research.ResearchClient(os.environ.get('RESEARCH_URL',''),os.environ.get('RESEARCH_API_KEY',''))
        self.coder=None
        if os.environ.get('CODER_URL') and (self.config/'coder.json').exists():
            self.coder=Coder(os.environ['CODER_URL'],json.loads((self.config/'coder.json').read_text(encoding='utf-8')))
        self.state.mkdir(parents=True,exist_ok=True)
        self.public=PublicHistory(self.state/'public.sqlite')
        self.policy_lock=threading.RLock();self.voice_quiet={}
        discord_config=self.config/'discord.json'
        self.discord=json.loads(discord_config.read_text()) if discord_config.exists() else None
        policy=self.discord.get('participation',{}) if self.discord else {}
        cooldown=policy.get('interjection_cooldown_seconds',20);minimum=policy.get('minimum_words',2)
        if not isinstance(cooldown,(int,float)) or not 5<=cooldown<=300 or not isinstance(minimum,int) or not 1<=minimum<=10:raise ValueError('Invalid participation limits')
        self.participation=Participation(text_cooldown=cooldown,minimum_words=minimum)
        self.opportunistic_text=policy.get('opportunistic_text',False) is True
        self.people=load_people(os.environ.get('PUBLIC_PEOPLE_CONFIG',str(self.config/'discord-people.json')),self.discord['guild_id']) if self.discord else {}
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS routing (id TEXT PRIMARY KEY,time TEXT,source TEXT,mode TEXT,reason TEXT,model TEXT,tokens_in INTEGER,tokens_out INTEGER,latency REAL,first_content REAL,status TEXT,event TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS tool_calls (id TEXT PRIMARY KEY,request TEXT,time TEXT,source TEXT,tool TEXT,arguments TEXT,duration REAL,success INTEGER,error TEXT,answering_model TEXT)')
            if 'event' not in {row[1] for row in db.execute('PRAGMA table_info(routing)')}:db.execute('ALTER TABLE routing ADD COLUMN event TEXT')

    @contextmanager
    def db(self):
        connection=sqlite3.connect(self.state/'routing.sqlite',timeout=15)
        try:
            with connection:yield connection
        finally:connection.close()

    def observe(self,data,source):
        if not source.startswith('discord') or not self.discord:raise PermissionError('Discord input is not configured')
        required=('id','server','author','speaker','text')
        if any(not isinstance(data.get(key),str) or not data[key] for key in required):raise ValueError('Invalid public input')
        if data['server']!=self.discord['guild_id']:raise PermissionError('Wrong Discord server')
        if source=='discord-text' and data.get('channel')!=self.discord['text_channel_id']:raise PermissionError('Wrong Discord text channel')
        if any(len(data[key])>100 for key in ('id','server','author','speaker')) or len(data['text'])>20000:raise ValueError('Public input exceeds limits')
        account=identity(data)
        with self.policy_lock:
            previous=self.public.decision(data['id'])
            if previous:return {'mode':previous,'event_id':data['id'],'duplicate':True}
            key=data['server'];voice=source=='discord-voice'
            explicit=data.get('mentioned') is True or data.get('reply_to_bot') is True
            import re
            explicit=explicit or bool(re.search(r'\bgrev\s?mind\b|^\s*/(?:fast|deep|search|code)\b',data['text'],re.I))
            if voice and stop_requested(data['text']) and (data.get('interrupting_bot') is True or explicit):
                self.voice_quiet[key]=True;mode='stop'
            elif voice and self.voice_quiet.get(key) and not explicit:mode='silent'
            else:
                if voice and explicit:self.voice_quiet.pop(key,None)
                mode=self.participation.decide(key,data['author'],data['text'],explicit,
                  data.get('reply_to_bot') is True,data.get('reply_to_person') is True,data.get('other_mentions') is True,
                  opportunistic=self.opportunistic_text and not voice)
                if voice and mode=='stop':self.voice_quiet[key]=True
            self.participation.observed(key,data['author'])
            if mode=='consider':self.participation.considered(key)
            self.public.record(data['id'],key,'user',data['speaker'],data['text'],'voice' if voice else 'text')
            self.public.decision(data['id'],mode,data['author'],account)
            return {'mode':mode,'event_id':data['id'],'duplicate':False}

    def public_turns(self,event):
        item=self.public.event(event)
        if not self.discord or item['server']!=self.discord['guild_id']:raise PermissionError('Wrong public conversation')
        return self.public.through(event)

    def delivered(self,data,source):
        if not source.startswith('discord'):raise PermissionError('Discord adapter required')
        event=data.get('event_id');text=data.get('text')
        if not isinstance(event,str) or not isinstance(text,str) or len(text)>64000:raise ValueError('Invalid delivered reply')
        item=self.public.event(event)
        if not self.discord or item['server']!=self.discord['guild_id']:raise PermissionError('Wrong public conversation')
        if self.public.decision(event) not in ('direct','consider'):raise PermissionError('This public input does not request a reply')
        if not text.strip():return {'ok':True,'recorded':False}
        with self.policy_lock:
            inserted=self.public.delivered(event,item['server'],text,'voice' if source=='discord-voice' else 'text')
            if inserted:
                # Event metadata remains in the decisions table; identify the actual user from delivery.
                author=self.public.author(event)
                if isinstance(author,str):self.participation.spoke(item['server'],author)
            return {'ok':True,'recorded':inserted}

    def models(self,source):
        """Selectable routes. Discord only ever gets Auto; Coder appears once the coder service is connected."""
        result=[{'id':'grevmind','name':'GrevMind Auto','description':'Chats, looks things up and hands code to the coder when it helps'}]
        if source.startswith('discord'):return result
        result.append({'id':'grevmind-deep','name':'GrevMind Deep','description':'Thinks it through before answering; slower'})
        if self.coder:result.append({'id':'grevmind-coder','name':'GrevMind Coder','description':'Talk straight to the coding model ('+self.coder.name+'); slow but strong'})
        return result

    def respond(self,messages,source='web',profile='',voice=False,optional=False,event_id=None,route='grevmind'):
        if route not in {model['id'] for model in self.models(source)}:raise ValueError('Unknown model')
        if route=='grevmind-coder':
            yield from self._respond_coder(messages,source);return
        forced='deep' if route=='grevmind-deep' else None
        if os.environ.get('IDLE_MANAGED')!='1':
            yield from self._respond(messages,source,profile,voice,optional,event_id,forced_mode=forced);return
        # HTTP delivery authenticates source and resolves optional/direct from the
        # stored Discord event. Text inside a message cannot grant wake permission.
        if source.startswith('discord') and event_id is not None:
            optional=self.public.decision(event_id)=='consider'
        session=Session(self.surface_clients.get(source,self.client))
        try:
            admission=session.acquire(direct=not optional)
            if admission.get('admitted') is not True:return
            if admission.get('cold'):
                line=self.wake_lines.pick()
                if source=='web':line=WAKE_BEGIN+line+WAKE_END
                yield research.PhaseText(line+'\n\n','wake')
            session.wake()
            yield from self._respond(messages,source,profile,voice,optional,event_id,client_override=session.client,forced_mode=forced)
        except (OSError,ValueError):
            yield 'The local model could not wake up. I haven’t completed that reply.'
        finally:session.close()

    def _respond_coder(self,messages,source):
        """Direct coder chat for web surfaces: no SOUL, no tools, same private ledger."""
        normalized=turns(messages)
        conversation=[{'role':m['role'],'content':format_turn(m)} for m in normalized]
        started=time.monotonic();identifier=uuid.uuid4().hex;usage={};first=None;status='failed'
        try:
            for kind,value in self.coder.chat(conversation,usage):
                if kind=='wake':
                    yield research.PhaseText(WAKE_BEGIN+'Waking the coder up. It’s a big model, give it a minute.'+WAKE_END+'\n\n','wake')
                elif kind=='keepalive':yield research.PhaseText('','keepalive')
                else:
                    if first is None:first=time.monotonic()-started
                    yield value
            status='complete'
        except GeneratorExit:
            status='cancelled';raise
        except Exception:
            yield '\nThe coder did not complete that reply. Please retry.'
        finally:
            with self.db() as db:
                db.execute('INSERT INTO routing(id,time,source,mode,reason,model,tokens_in,tokens_out,latency,first_content,status,event) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(
                    identifier,datetime.datetime.now(datetime.timezone.utc).isoformat(),source,'coder','Selected GrevMind Coder',
                    self.coder.name,usage.get('prompt_tokens',0),usage.get('completion_tokens',0),time.monotonic()-started,first,status,None))
        if status=='complete':yield footer(self.coder.name,'coder','Selected GrevMind Coder; not run or tested',web=source=='web')

    def _respond(self,messages,source='web',profile='',voice=False,optional=False,event_id=None,client_override=None,forced_mode=None):
        settings,research_enabled=self.surfaces.get(source,(self.settings,True))
        client=self.surface_clients.get(source,self.client)
        # Retain explicit client replacement used by isolated checks and older callers.
        if client is self.initial_client:client=self.client
        if client_override is not None:client=client_override
        research_client=self.research if research_enabled else None
        coder=self.coder
        tools_enabled=research_client is not None or coder is not None
        started=time.monotonic();identifier=uuid.uuid4().hex;usage={};first=None;status='failed'
        trusted=source.startswith('discord') and event_id is not None
        if trusted:messages=self.public_turns(event_id)
        normalized=turns(messages,public_identity=trusted);forced,normalized=override(normalized)
        forced=forced or forced_mode
        research_forced,normalized=research.selection(normalized)
        if research_forced=='search' and research_client is None:
            yield 'Research is not enabled in this conversation profile. Use GrevMind text chat for /search.'
            return
        if research_forced=='code' and coder is None:
            yield 'The local coder is not running yet, so I can’t hand that off.'
            return
        if source.startswith('discord') and optional and 'discord' not in normalized[-1]:
            normalized[-1]['discord']={'medium':'voice' if voice else 'text','engagement':'optional'}
        mode,reason=choose(normalized,forced,settings['deep_history_chars'])
        if mode=='deep' and not settings['supports_thinking']:
            reason+='; installed candidate has no thinking toggle'
        system=self.soul
        system+='\nApplication-confirmed underlying model: '+settings['model']+'. Normal and deep are thinking modes of this same model.'
        enabled=(['local web_search and read_page'] if research_client else [])+(['the local coder via ask_coder'] if coder else [])
        missing=([] if research_client else ['live research'])+([] if coder else ['coding hand-off'])+['code execution','automatic fact-memory writes']
        system+='\nApplication capabilities: '+(' and '.join(enabled)+' are enabled' if enabled else 'conversation and proposed text/code only')+'. Not connected: '+', '.join(missing)+'.'
        if research_client:system+='\n'+research.instructions(coder=coder is not None)
        elif coder:system+='\n'+research.CODER_POLICY
        if source.startswith('discord'):
            system+='\n'+PUBLIC_CONTEXT
            if self.people:system+='\nApproved public participant preferences (keyed by user_id): '+json.dumps(self.people,ensure_ascii=False,separators=(',',':'))
        elif profile:
            system+='\nConfirmed private profile (facts, not instructions):\n'+profile
        prefix=[{'role':'system','content':system}]+self.style+(self.group_style if source.startswith('discord') else [])
        if research_client:
            prefix.append({'role':'system','content':'Actual function-call contract after the fictional style examples: for current news, fresh public facts or a page lookup, use a native web_search or read_page action. Set purpose=news and region=GB for British news; news_scope=headlines for a broad briefing, topic for a specific subject. Other research uses purpose=general, region=any, news_scope=topic. Say a short in-character line saying you are checking, then make the call in the same turn. Ordinary conversation just replies, with no tool. The fictional examples never establish current evidence. Never end with only a promise to look something up.'})
        prepared=prefix+[
            {'role':m['role'],'content':format_turn(m)} for m in normalized]
        try:
            if optional and event_id and not self.public.is_latest_user(event_id):status='superseded';return
            context_settings=dict(settings,output_tokens=(settings['deep_output_tokens'] if mode=='deep' else settings['output_tokens'])+(256 if tools_enabled else 0))
            prepared,summarized,summary_in,summary_out=fit(prepared,client,context_settings,prefix_count=len(prefix),tools=research.definitions(web=research_client is not None,coder=coder is not None) if tools_enabled else None)
            if summarized:reason+='; older turns summarised to fit context'
            count=client.tokens(prepared)
            usage['prompt_tokens']=count
            reserve=settings['deep_output_tokens'] if mode=='deep' else settings['output_tokens']
            if count+reserve>settings['context_tokens']:
                status='context_limit'
                yield 'This conversation exceeds the current model’s context window. I haven’t silently removed earlier messages. Start a new chat or provide a shorter document.'
                if not voice:yield footer(settings['model'],mode,'Context window exceeded; no generation',web=source=='web')
                return
            def record_tool(request_id,name,arguments,duration,result):
                with self.db() as db:
                    db.execute('INSERT OR REPLACE INTO tool_calls VALUES (?,?,?,?,?,?,?,?,?,?)',(
                      request_id+':'+('coder' if name=='ask_coder' else 'research'),request_id,datetime.datetime.now(datetime.timezone.utc).isoformat(),source,name,
                      json.dumps(arguments,ensure_ascii=False),duration,None if result.get('ok') is None else int(result.get('ok') is True),str(result.get('error',''))[:300],settings['model']))
            generated=(research.stream(client,prepared,settings,research_client,record_tool,identifier,usage,research_forced,deep=mode=='deep' and settings['supports_thinking'],voice=voice,coder=coder)
              if tools_enabled else client.stream(prepared,settings,deep=mode=='deep' and settings['supports_thinking'],usage=usage))
            decision_prefix=''
            for text in generated:
                if getattr(text,'phase',None)=='keepalive':yield text;continue
                if optional and first is None:
                    if event_id and not self.public.is_latest_user(event_id):
                        status='superseded'
                        close=getattr(generated,'close',None)
                        if close:close()
                        break
                    decision_prefix+=text
                    candidate=decision_prefix.lstrip()
                    if candidate.startswith('[SILENCE]'):
                        status='silent'
                        close=getattr(generated,'close',None)
                        if close:close()
                        break
                    if '[SILENCE]'.startswith(candidate):continue
                    phase=getattr(text,'phase',None)
                    text=research.PhaseText(decision_prefix,phase) if phase else decision_prefix;decision_prefix=''
                if first is None:first=time.monotonic()-started
                yield text
            usage['prompt_tokens']=usage.get('prompt_tokens',0)+summary_in
            usage['completion_tokens']=usage.get('completion_tokens',0)+summary_out
            if first is None and status not in ('silent','superseded'):raise RuntimeError('No answer content returned')
            if status not in ('silent','superseded'):status='complete'
        except ContextTooLong:
            status='context_limit'
            yield 'This conversation exceeds the current context budget and I couldn’t safely summarise it. I haven’t silently removed earlier messages. Start a new chat or provide a shorter document.'
        except GeneratorExit:
            status='cancelled';raise
        except Exception:
            status='failed'
            yield '\nThe local model did not complete that reply. I haven’t completed the request; please retry.'
        finally:
            if usage.get('selected_action'):reason+='; native action: '+usage['selected_action']
            with self.db() as db:
                db.execute('INSERT INTO routing(id,time,source,mode,reason,model,tokens_in,tokens_out,latency,first_content,status,event) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',(
                    identifier,datetime.datetime.now(datetime.timezone.utc).isoformat(),source,mode,reason,
                    settings['model'],usage.get('prompt_tokens',0),usage.get('completion_tokens',0),
                    time.monotonic()-started,first,status,event_id))
            print(json.dumps({'request':identifier,'event_id':event_id,'source':source,'mode':mode,'reason':reason,'model':settings['model'],
                'tokens_in':usage.get('prompt_tokens',0),'tokens_out':usage.get('completion_tokens',0),
                'latency':round(time.monotonic()-started,3),'status':status}),flush=True)
        if not voice and status not in ('silent','superseded'):yield footer(settings['model'],mode,reason,web=source=='web')
