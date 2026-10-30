import json,os,pathlib,sys,tempfile,textwrap,time,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'workbench'))
import agents,cloudchat,planner,server

# Lines captured from the real CLIs (Codex 0.162.1, Claude Code 2.1.296) on the Zima.
CODEX_LINES=[{'type':'thread.started','thread_id':'01a184a9'},{'type':'turn.started'},
    {'type':'error','message':'Reconnecting... 2/5 (unexpected status 401 Unauthorized)'},
    {'type':'item.started','item':{'type':'command_execution','command':'bash -lc ls'}},
    {'type':'item.completed','item':{'type':'command_execution','command':'bash -lc ls','aggregated_output':'a.py\n','exit_code':0}},
    {'type':'item.completed','item':{'type':'file_change','changes':[{'path':'/work/demo/a.py','kind':'update'}]}},
    {'type':'item.completed','item':{'type':'reasoning','text':'hidden'}},
    {'type':'item.completed','item':{'type':'agent_message','text':'Done.'}},
    {'type':'turn.completed','usage':{'input_tokens':10,'output_tokens':2}}]
CLAUDE_LINES=[{'type':'system','subtype':'init','session_id':'2851'},
    {'type':'assistant','message':{'content':[{'type':'text','text':'Looking.'},{'type':'tool_use','name':'Edit','input':{'file_path':'/work/demo/a.py'}}]}},
    {'type':'result','is_error':False,'subtype':'success','result':'Looking.','usage':{'output_tokens':5}}]
CLAUDE_SIGNED_OUT=[{'type':'assistant','message':{'content':[{'type':'text','text':'Not logged in · Please run /login'}]},'error':'authentication_failed','is_api_error_message':True},
    {'type':'result','is_error':True,'subtype':'success','result':'Not logged in · Please run /login'}]

def parsed(agent,lines):return [event for line in lines for event in agent.parse(line)]

class ClaudeUsageTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        self.agent=agents.Claude()
        for field,value in [('_usage',(0,None)),('_usage_until',0),('_usage_token',None)]:
            mock=patch.object(agents.Claude,field,value);mock.start();self.addCleanup(mock.stop)
        self.clock=patch.object(agents.time,'time',return_value=1000);self.now=self.clock.start();self.addCleanup(self.clock.stop)
        self.auth=patch.object(agents.Claude,'credentials',return_value={'accessToken':'fixture-token'});self.credentials=self.auth.start();self.addCleanup(self.auth.stop)
        mock=patch.object(agents,'get_json');self.fetch=mock.start();self.addCleanup(mock.stop)
    def error(self,code,headers=None):
        return agents.urllib.error.HTTPError('https://example.test',code,'private response must not be exposed',headers or {},None)
    def test_limited_without_reading_backs_off_and_explains(self):
        self.fetch.side_effect=self.error(429)
        first=self.agent.usage();self.assertEqual(first['windows'],[]);self.assertIn('limiting',first['reason'])
        self.now.return_value=1299;self.assertEqual(self.agent.usage(),first);self.assertEqual(self.fetch.call_count,1)
        self.now.return_value=1301;self.agent.usage();self.assertEqual(self.fetch.call_count,2)
        self.assertNotIn('private',str(first))
    def test_last_good_is_stale_until_success_and_keeps_timestamp(self):
        good={'five_hour':{'utilization':25,'resets_at':'2099-01-01T00:00:00Z'},'seven_day':{'utilization':80}}
        self.fetch.return_value=good;first=self.agent.usage()
        self.now.return_value=1061;self.fetch.side_effect=self.error(429,{'Retry-After':'600'})
        stale=self.agent.usage();self.assertTrue(stale['stale']);self.assertEqual(stale['checked'],1000);self.assertEqual(stale['windows'],first['windows'])
        self.now.return_value=1500;self.agent.usage();self.assertEqual(self.fetch.call_count,2)
        self.now.return_value=1662;self.fetch.side_effect=None
        fresh=self.agent.usage();self.assertNotIn('stale',fresh);self.assertNotIn('reason',fresh);self.assertEqual(fresh['checked'],1662)
    def test_http_date_retry_after_and_sign_in_errors(self):
        from email.utils import formatdate
        self.fetch.side_effect=self.error(429,{'Retry-After':formatdate(1600,usegmt=True)})
        self.agent.usage();self.assertEqual(agents.Claude._usage_until,1600)
        self.now.return_value=1601;self.fetch.side_effect=self.error(401)
        result=self.agent.usage();self.assertEqual(result['windows'],[]);self.assertIn('Sign in',result['reason'])
    def test_changed_sign_in_does_not_reuse_another_reading(self):
        self.fetch.return_value={'five_hour':{'utilization':20}};self.agent.usage()
        self.credentials.return_value={'accessToken':'different-fixture'};self.fetch.side_effect=TimeoutError()
        result=self.agent.usage();self.assertEqual(result['windows'],[]);self.assertNotIn('checked',result)
        self.credentials.return_value={};self.assertIn('Sign in',self.agent.usage()['reason']);self.assertEqual(self.fetch.call_count,2)
    def test_bad_or_partial_readings_never_invent_zero(self):
        self.fetch.return_value={'five_hour':{'utilization':'bad'},'seven_day':{'utilization':0}}
        result=self.agent.usage();self.assertEqual(result['windows'],[{'label':'week','used':0,'resets_at':None}])
        self.now.return_value=1061;self.fetch.return_value={'five_hour':{'utilization':float('nan')}}
        self.assertTrue(self.agent.usage()['stale'])
    def test_simultaneous_polls_share_one_request(self):
        from concurrent.futures import ThreadPoolExecutor
        def reply(*args,**kwargs):
            time.sleep(.03);return {'five_hour':{'utilization':25}}
        self.fetch.side_effect=reply
        with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(lambda _:self.agent.usage(),range(4)))
        self.assertEqual(self.fetch.call_count,1);self.assertTrue(all(r==results[0] for r in results))
    def test_stale_exhaustion_does_not_put_studio_workers_to_sleep(self):
        from unittest.mock import patch
        with patch.object(agents,'AGENTS',{'claude':self.agent}),patch.object(agents,'local_workers',return_value=[]),patch.object(server,'projects',return_value=[]),patch.object(self.agent,'usage',return_value={'stale':True,'windows':[{'used':100}]}):
            self.assertTrue(all(w['state']=='idle' for w in server.workers()))

class ParserTests(unittest.TestCase):
    def test_codex_events_become_chat_tools_and_session(self):
        events=parsed(agents.Codex(),CODEX_LINES)
        self.assertEqual(events[0],{'type':'session','id':'01a184a9'})
        self.assertEqual(events[1]['type'],'activity')  # reconnects are not errors
        self.assertEqual([event['type'] for event in events[2:]],['activity','tool','tool','text','tokens'])
        self.assertEqual(events[4]['label'],'Edited a.py')
        self.assertEqual(events[3]['label'],'Ran ls')
        self.assertEqual(agents.shell("/bin/bash -lc 'python -B -m unittest -v test_hello.py'"),'python -B -m unittest -v test_hello.py')
    def test_claude_events_and_signed_out_error(self):
        events=parsed(agents.Claude(),CLAUDE_LINES)
        self.assertEqual([event['type'] for event in events],['session','text','tool','tokens'])
        self.assertEqual(events[2]['label'],'Edited a.py')
        errors=[event for event in parsed(agents.Claude(),CLAUDE_SIGNED_OUT) if event['type']=='error']
        self.assertTrue(errors and 'Not logged in' in errors[0]['text'])
    def test_opencode_events(self):
        events=parsed(agents.Local(),[{'type':'tool_use','sessionID':'ses1','part':{'tool':'bash','state':{'input':{'command':'pytest'},'status':'completed','output':'ok'}}},
                                      {'type':'text','sessionID':'ses1','part':{'text':'All green.'}}])
        self.assertEqual([event['type'] for event in events],['session','tool','session','text'])
        self.assertEqual(events[1]['label'],'Ran pytest')
    def test_codex_usage_from_session_log(self):
        with tempfile.TemporaryDirectory() as home:
            folder=pathlib.Path(home)/'.codex'/'sessions'/'2026'/'10'/'28';folder.mkdir(parents=True)
            (folder/'rollout.jsonl').write_text(json.dumps({'type':'event_msg','payload':{'type':'token_count','rate_limits':{
                'primary':{'used_percent':23.0,'window_minutes':300,'resets_at':1700000000},'secondary':{'used_percent':61.5,'window_minutes':10080,'resets_at':1700500000}}}})+'\n')
            old=agents.HOME;agents.HOME=pathlib.Path(home)
            try:usage=agents.Codex().usage()
            finally:agents.HOME=old
        self.assertEqual([(window['label'],window['used']) for window in usage['windows']],[('5h',23),('week',62)])
    def test_codex_models_are_gpt6_and_up_only(self):
        with tempfile.TemporaryDirectory() as home:
            (pathlib.Path(home)/'.codex').mkdir()
            (pathlib.Path(home)/'.codex'/'models_cache.json').write_text(json.dumps({'models':[
                {'slug':'gpt-6.1-sol','display_name':'GPT-6.1-Sol','supported_reasoning_levels':[{'effort':'low'},{'effort':'ultra'}],'visibility':'list'},
                {'slug':'gpt-6-astra','display_name':'GPT-6-Astra','supported_reasoning_levels':[],'visibility':'list'},
                {'slug':'gpt-6-sol','display_name':'GPT-6-Sol','visibility':'list'},
                {'slug':'gpt-5.6-sol','display_name':'GPT-5.6-Sol','visibility':'list'},
                {'slug':'codex-mini','display_name':'Codex mini','visibility':'list'}]}))
            old=agents.HOME;agents.HOME=pathlib.Path(home)
            try:models=agents.Codex().models()
            finally:agents.HOME=old
        self.assertEqual([model['id'] for model in models],['gpt-6.1-sol','gpt-6-astra'])
        self.assertEqual([effort['name'] for effort in models[0]['efforts']],['Light','Ultra'])
        self.assertEqual([model['short'] for model in models],['Sol 6.1','Astra 6'])
    def test_codex_models_fall_back_without_cache(self):
        old=agents.HOME;agents.HOME=pathlib.Path(tempfile.gettempdir())/'no-such-home'
        try:self.assertEqual(agents.Codex().models()[0]['id'],'')
        finally:agents.HOME=old

FAKE=textwrap.dedent('''
    import json,pathlib,sys
    prompt=sys.stdin.read()
    pathlib.Path('prompt.txt').write_text(prompt)
    print(json.dumps({'type':'thread.started','thread_id':'thread-1'}),flush=True)
    pathlib.Path('app.py').write_text('print("hi")\\n')
    pathlib.Path('.grevmind/handoff.md').write_text('# Handoff\\nWrote app.py. Next: tests.\\n')
    print(json.dumps({'type':'item.completed','item':{'type':'file_change','changes':[{'path':'app.py','kind':'add'}]}}),flush=True)
    print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Wrote app.py. Want tests next?'}}),flush=True)
''')

class FakeAgent(agents.Codex):
    id,name='fake','Fake'
    def ready(self):return True,'Ready'
    def models(self):return [{'id':'','name':'Default','efforts':[],'default_effort':''}]
    def command(self,model,effort,session):
        self.calls.append(session)
        return [sys.executable,str(self.script)]

class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=pathlib.Path(self.temp.name)
        self.old=(server.WORK,server.STATE,dict(agents.AGENTS))
        server.WORK=root/'work';server.STATE=server.WORK/'.grevmind';server.STATE.mkdir(parents=True)
        server.Project.cache.clear()
        self.agent=FakeAgent();self.agent.calls=[];self.agent.script=root/'fake.py';self.agent.script.write_text(FAKE)
        agents.AGENTS['fake']=self.agent
    def tearDown(self):
        server.WORK,server.STATE,saved=self.old;agents.AGENTS.clear();agents.AGENTS.update(saved)
        server.Project.cache.clear();self.temp.cleanup()
    def turn(self,project,message):
        run=server.Run(project,self.agent,'','',message);server.RUNS[project.slug]=run;run.start();run.join(30)
        self.assertFalse(run.is_alive())
    def test_ship_lists_new_checkpoints_and_tests_the_exact_commit(self):
        project=server.Project.get(server.create({'name':'Shippy'}));folder=project.dir
        (folder/'tests').mkdir();(folder/'tests'/'test_ok.py').write_text('import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):pass\n')
        server.git(folder,'add','-A');server.git(folder,'commit','-q','-m','Add a passing test');live=server.head(folder)
        (folder/'tests'/'test_ok.py').write_text('import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):self.fail("broken")\n')
        server.git(folder,'commit','-qam','Break it');broken=server.head(folder)
        info=server.ship_info(project,live)
        self.assertEqual((info['head'],[c['subject'] for c in info['commits']]),(broken,['Break it']))
        self.assertEqual(len(server.ship_info(project,'0'*40)['commits']),3)  # unknown live version: show recent ones
        result=server.ship_check(project,broken)
        self.assertFalse(result['ok']);self.assertIn('broken',result['output'])
        self.assertTrue(server.ship_check(project,live)['ok'])  # the passing commit, even though the folder has the broken one
        self.assertEqual([e['ok'] for e in project.events if e['type']=='ship'],[False,True])
        self.assertFalse([p for p in pathlib.Path(server.tempfile.gettempdir()).glob('ship-check-*') if live[:7] in str(p)])
        for bad in ('HEAD',live[:7],'f'*40):
            with self.assertRaises(ValueError):server.ship_check(project,bad)
    def test_turn_records_chat_checkpoint_handoff_and_resumes(self):
        slug=server.create({'name':'Demo Game','brief':'A small football game.'})
        project=server.Project.get(slug)
        self.assertEqual(slug,'demo-game')
        self.turn(project,'Make app.py')
        kinds=[event['type'] for event in project.events]
        self.assertEqual(kinds,['created','user','tool','text','checkpoint','done'])
        done=project.events[-1];self.assertTrue(done['ok']);self.assertTrue(done['question'])
        checkpoint=project.events[-2]
        self.assertIn(['app.py',1,0],checkpoint['files'])
        self.assertNotIn('.grevmind/handoff.md',[name for name,_,_ in checkpoint['files']])  # notes stay out of git
        prompt=(project.dir/'prompt.txt').read_text()
        self.assertIn('.grevmind/handoff.md',prompt);self.assertIn('Make app.py',prompt)
        self.assertIn('football',(project.dir/'.grevmind'/'brief.md').read_text())
        self.assertEqual(project.meta()['sessions']['fake']['id'],'thread-1')
        self.turn(project,'Now add tests')
        self.assertEqual(self.agent.calls,[None,'thread-1'])
        second=(project.dir/'prompt.txt').read_text()
        self.assertNotIn('Make app.py',second)  # resumed: only the chat since its last turn
    def test_undo_reverts_a_checkpoint(self):
        project=server.Project.get(server.create({'name':'Undo me'}))
        self.turn(project,'Make app.py')
        checkpoint=[event for event in project.events if event['type']=='checkpoint'][0]
        class Reply:
            def send(self,code,data):self.code=code
        handler=server.Handler.__new__(server.Handler);handler.send=Reply().send
        server.Handler.undo(handler,project,{'base':checkpoint['base'],'head':checkpoint['head']})
        self.assertFalse((project.dir/'app.py').exists())
        self.assertEqual(project.events[-1]['type'],'undo')
    def test_workers_one_per_model_with_live_state(self):
        old=agents.HOME,agents.LOCAL_WORKERS
        agents.HOME=pathlib.Path(self.temp.name)  # no sign-ins here: Codex and Claude are signed out
        agents.LOCAL_WORKERS=[{'id':'gemma','name':'Gemma 4','role':'GrevMind chat','url':None}]
        try:
            project=server.Project.get(server.create({'name':'Office'}))
            self.turn(project,'Make app.py')
            found={worker['id']:worker for worker in server.workers()}
        finally:agents.HOME,agents.LOCAL_WORKERS=old
        self.assertEqual(found['fake:default']['state'],'question')
        self.assertEqual(found['fake:default']['project'],'office')
        self.assertEqual(found['claude:opus']['state'],'sleep')
        self.assertEqual(found['local:gemma']['state'],'sleep')
        self.assertIn('claude:sonnet',found)
    def test_another_agent_sees_the_shared_chat(self):
        project=server.Project.get(server.create({'name':'Shared'}))
        project.add(type='user',agent='codex',text='Build the login page')
        project.add(type='text',agent='codex',text='Login page done.')
        text=server.prompt(project,agents.AGENTS['claude'],'Review it',None,99)
        self.assertIn('User (to Codex): Build the login page',text)
        self.assertIn('Codex: Login page done.',text)
        self.assertIn('You are Claude',text)

FAKE_WORKER={'id':'fake:','agent':'fake','model':'','name':'Fake','efforts':[],'cost':'low','good_for':'tests','allowance':'unlimited'}

class Reply:
    def send(self,code,data):self.code,self.data=code,data

class GrevMindTests(WorkbenchTests):
    def setUp(self):
        super().setUp()
        self.saved=planner.available,planner.triage,planner.write_plan,planner.PLANNERS
        planner.available=lambda:[dict(FAKE_WORKER)]
        planner.PLANNERS=[('fake','','')]
        self.handler=server.Handler.__new__(server.Handler);self.reply=Reply();self.handler.send=self.reply.send
    def tearDown(self):
        planner.available,planner.triage,planner.write_plan,planner.PLANNERS=self.saved
        super().tearDown()
    def ask(self,project,method,**data):
        getattr(self.handler,method)(project,data)
        job=server.RUNS.get(project.slug)
        if job:job.join(60);self.assertFalse(job.is_alive())
        self.assertNotIn(project.slug,server.RUNS)
    def test_gemma_picks_a_worker_and_its_notes_reach_them(self):
        planner.triage=lambda *args:{'decision':'single','worker':'fake:','effort':'','reason':'Small job.','notes':'- Only touch app.py'}
        project=server.Project.get(server.create({'name':'Routed'}))
        self.ask(project,'start',agent='grevmind',message='Make app.py')
        users=[event for event in project.events if event['type']=='user']
        self.assertEqual([user['agent'] for user in users],['grevmind','fake'])
        self.assertEqual(users[1]['by'],'grevmind');self.assertEqual(users[1]['reason'],'Small job.')
        self.assertIn('Only touch app.py',(project.dir/'prompt.txt').read_text())
        self.assertEqual(project.events[-1]['type'],'done')
        self.assertIn('Fake: Make app.py',server.git(project.dir,'log','-1','--format=%s'))
    def test_notes_that_only_echo_the_request_are_dropped(self):
        request='Add a one-line docstring to the main function in hello.py'
        self.assertEqual(planner.useful('- File: `hello.py`\n- Task: Add a one-line docstring to the main function.',request),'')
        self.assertEqual(planner.useful('- File: hello.py\n- The brief says keep Python 3.9 compatible\n- test_hello.py must still pass',request),
                         '- The brief says keep Python 3.9 compatible\n- test_hello.py must still pass')
        planner.triage=lambda *args:{'decision':'single','worker':'fake:','effort':'','reason':'Tiny.','notes':'- File: app.py\n- Task: Make app.py'}
        project=server.Project.get(server.create({'name':'Echo'}))
        self.ask(project,'start',agent='grevmind',message='Make app.py')
        self.assertNotIn('Notes from GrevMind',(project.dir/'prompt.txt').read_text())
    def test_rules_take_over_when_gemma_cannot_answer(self):
        def down(*args):raise OSError('connection refused')
        planner.triage=down
        project=server.Project.get(server.create({'name':'Fallback'}))
        self.ask(project,'start',agent='grevmind',message='Make app.py')
        forwarded=[event for event in project.events if event.get('by')=='grevmind'][0]
        self.assertIn('simple rules',forwarded['reason'])
        self.assertTrue((project.dir/'app.py').exists())
    def test_plan_waits_for_approval_pauses_on_a_question_and_resumes(self):
        planner.triage=lambda *args:{'decision':'plan','worker':'fake:','effort':'','reason':'Big.','notes':''}
        def write(folder,*args,**kwargs):
            (pathlib.Path(folder)/'stray.txt').write_text('planners should not edit')
            return {'summary':'Two parts.','steps':[{'id':'a','title':'Make the app','worker':'fake:','task':'Write app.py'},
                                                    {'id':'b','title':'Polish','worker':'nobody:here','after':['a','zz'],'task':'Tidy app.py'}]}
        planner.write_plan=write
        project=server.Project.get(server.create({'name':'Planned'}))
        self.ask(project,'start',agent='grevmind',message='Build the whole thing')
        self.assertFalse((project.dir/'stray.txt').exists())
        plan=[event for event in project.events if event['type']=='plan'][0]
        self.assertEqual(project.meta()['plan']['status'],'waiting')
        self.assertEqual(plan['steps'][1]['worker'],'fake:')  # unknown worker swapped for one that exists
        self.assertEqual(plan['steps'][1]['after'],['a'])
        self.assertFalse((project.dir/'app.py').exists())  # nothing runs before approval
        self.ask(project,'plan',plan=plan['n'],action='approve')
        self.assertEqual(project.meta()['plan']['status'],'paused')  # the fake worker always ends on a question
        self.assertEqual(project.meta()['plan']['done'],['a'])
        self.assertIn('step 1 of 2',(project.dir/'prompt.txt').read_text())
        with self.assertRaises(ValueError):self.handler.plan(project,{'plan':plan['n'],'action':'approve'})
        self.ask(project,'plan',plan=plan['n'],action='resume')
        self.assertEqual(project.meta()['plan']['status'],'finished')
        steps=[event['step']['index'] for event in project.events if event.get('step')]
        self.assertEqual(steps,[1,2])
        self.assertIn('Fake: Polish',server.git(project.dir,'log','-1','--format=%s'))
    def test_new_request_replaces_a_waiting_plan(self):
        project=server.Project.get(server.create({'name':'Replaced'}))
        event=project.add(type='plan',agent='grevmind',steps=[],summary='')
        meta=project.meta();meta['plan']={'n':event['n'],'status':'waiting','done':[]};project.save_meta(meta)
        planner.triage=lambda *args:{'decision':'single','worker':'fake:','effort':'','reason':'','notes':''}
        self.ask(project,'start',agent='grevmind',message='Something else')
        self.assertEqual(project.meta()['plan']['status'],'cancelled')

class CloudModeTests(GrevMindTests):
    def setUp(self):
        super().setUp()
        self.cloud_saved=planner.CLOUD,planner.PICKERS,planner.cloud_triage
        planner.CLOUD=('fake:',);planner.PICKERS=[('fake','','')]
    def tearDown(self):
        planner.CLOUD,planner.PICKERS,planner.cloud_triage=self.cloud_saved
        super().tearDown()
    def test_cloud_picker_routes_without_gemma(self):
        asked=[]
        def gemma(*args):raise AssertionError('Gemma must not be asked in cloud mode')
        planner.triage=gemma
        def pick(folder,env,request,brief,handoff,workers,worker,effort,**kwargs):
            asked.append((worker['id'],[w['id'] for w in workers]))
            return {'decision':'single','worker':'fake:','effort':'','reason':'Opus is the favourite.','notes':'','task':'Create app.py with a main() that prints hello.'}
        planner.cloud_triage=pick
        project=server.Project.get(server.create({'name':'Cloudy'}))
        self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='mak app.py')
        self.assertEqual(asked,[('fake:',['fake:'])])
        users=[event for event in project.events if event['type']=='user']
        self.assertTrue(users[0]['cloud']);self.assertEqual(users[1]['reason'],'Opus is the favourite. (picked by Fake)')
        self.assertEqual((users[1]['cleaned'],users[1]['original']),('Create app.py with a main() that prints hello.','mak app.py'))
        sent=(project.dir/'prompt.txt').read_text()
        self.assertLess(sent.index('Create app.py with a main()'),sent.index("The user's own words"));self.assertIn("The user's own words",sent);self.assertIn('mak app.py',sent)
        self.assertEqual(project.events[-1]['type'],'done')
    def test_cloud_falls_back_when_the_picker_fails(self):
        def broken(*args,**kwargs):raise ValueError('no JSON')
        planner.cloud_triage=broken
        project=server.Project.get(server.create({'name':'Fallback'}))
        self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='Make app.py')
        users=[event for event in project.events if event['type']=='user']
        self.assertIn('could not answer',users[1]['reason'])
    def test_a_question_s_choices_become_options(self):
        said='Which pages?\nOption: Code only\n- **Option:** All pages\nOption: Chat and Code\nOption: d\nOption: e'
        self.assertEqual(server.options(said),['Code only','All pages','Chat and Code','d'])
        self.assertEqual(server.options('Done. Option is fine: no list here?'),[])
    def test_an_answer_goes_straight_back_to_the_worker_that_asked(self):
        picks=[]
        planner.cloud_triage=lambda *args,**kwargs:picks.append(1) or {'decision':'single','worker':'fake:','effort':'','reason':'Why.','notes':'','task':'Make app.py.'}
        project=server.Project.get(server.create({'name':'Asked'}))
        self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='Make app.py')
        self.assertTrue(project.events[-1]['question'])  # the fake worker always ends on a question
        self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='Docked, the whole page')
        users=[event for event in project.events if event['type']=='user']
        self.assertEqual(len(picks),1)
        self.assertEqual((users[-1]['agent'],users[-1]['text']),('fake','Docked, the whole page'))
        self.assertEqual(users[-1]['reason'],"Answering Fake's question, so it goes straight back to Fake.")
    def test_a_model_named_in_the_request_gets_the_job(self):
        self.assertEqual(planner.addressed('Astra: make the menu prettier'),('codex:gpt-6-astra','Astra'))
        self.assertEqual(planner.addressed('@sol add tests')[0],'codex:gpt-6.1-sol')
        self.assertEqual(planner.addressed('Opus 5.5 - fix this')[0],'claude:opus')
        for text in ('Opus is great, use it','Solve this bug','Astrology page please'):self.assertEqual(planner.addressed(text),(None,''))
        told=[]
        def pick(*args,asked=None,**kwargs):
            told.append(asked and asked['id'])
            return {'decision':'plan','worker':'nobody:','effort':'','reason':'','notes':'','task':'Make app.py.'}
        planner.cloud_triage=pick;saved=planner.addressed
        try:
            planner.addressed=lambda text:('fake:','Fake')
            project=server.Project.get(server.create({'name':'Named'}))
            self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='Fake: make app.py')
            users=[event for event in project.events if event['type']=='user']
            self.assertEqual(told,['fake:']);self.assertEqual(users[1]['agent'],'fake')
            self.assertEqual(users[1]['reason'],'You asked for Fake. Fake tidied the prompt.')
            self.assertFalse([event for event in project.events if event['type']=='plan'])  # naming a model means no plan
            planner.addressed=lambda text:('claude:opus','Opus')  # not signed in here
            self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='Opus: make app.py')
            self.assertTrue([event for event in project.events if event['type']=='user'][-1]['reason'].startswith("Opus isn't free right now"))
        finally:planner.addressed=saved
    def test_a_model_named_part_way_through_gets_its_own_plan_step(self):
        self.assertEqual(planner.mentions('I want this and that, but Astra: do the graphics'),[('codex:gpt-6-astra','Astra')])
        self.assertEqual([k for k,_ in planner.mentions('Opus: build the API. @astra style it')],['claude:opus','codex:gpt-6-astra'])
        for text in ('the ratio is 3:2','Use the Opus model to look'):self.assertEqual(planner.mentions(text),[])
        told=[];asked=[]
        planner.cloud_triage=lambda *args,named=(),**kwargs:told.append([w['id'] for w in named]) or {'decision':'single','worker':'fake:','effort':'','reason':'','notes':'','task':''}
        def write(folder,env,request,*args,**kwargs):
            asked.append(request)
            return {'summary':'Two parts.','steps':[{'id':'a','title':'Logic','worker':'fake:','task':'Write app.py'},{'id':'b','title':'Graphics','worker':'fake:','after':['a'],'task':'Draw'}]}
        planner.write_plan=write;saved=planner.mentions
        try:
            planner.mentions=lambda text:[('fake:','Fake')]
            project=server.Project.get(server.create({'name':'Split'}))
            self.ask(project,'start',agent='grevmind-cloud',model='light',effort='',message='Make the app, but Fake: draw the graphics')
        finally:planner.mentions=saved
        self.assertEqual(told,[['fake:']])
        self.assertIn('gave parts of this to models by name: Fake (fake:)',asked[0])
        plan=[event for event in project.events if event['type']=='plan'][0]
        self.assertEqual(plan['named'],['fake:']);self.assertEqual(project.meta()['plan']['status'],'waiting')
    def test_cloud_efforts_pickers_and_fallback(self):
        def worker(key,used=0,efforts=('low','medium','high','xhigh')):
            agent,model=key.split(':');return {'id':key,'agent':agent,'model':model,'name':key,'efforts':list(efforts),'used':used}
        astra,opus,sol=worker('codex:gpt-6-astra'),worker('claude:opus'),worker('codex:gpt-6.1-sol',efforts=('low','medium','high'))
        # Your effort goes to whoever gets the job; Astra stays on Light unless overridden.
        self.assertEqual(planner.cloud_effort(opus,'medium',{'effort':'xhigh','astra':'light'}),'xhigh')
        self.assertEqual(planner.cloud_effort(astra,'high',{'effort':'xhigh','astra':'light'}),'low')
        self.assertEqual(planner.cloud_effort(astra,'high',{'effort':'xhigh','astra':'same'}),'xhigh')
        self.assertEqual(planner.cloud_effort(opus,'medium',{'effort':'','astra':'light'}),'medium')
        self.assertEqual(planner.cloud_effort(sol,'medium',{'effort':'xhigh','astra':'light'}),'medium')  # Sol has no extra high
        planner.PICKERS=self.cloud_saved[1]
        sonnet,sol_picker=worker('claude:sonnet'),worker('codex:gpt-6.1-sol')
        self.assertEqual(planner.picker([sonnet,sol_picker])[0]['id'],'codex:gpt-6.1-sol')
        sol_picker['used']=85
        self.assertEqual(planner.picker([sonnet,sol_picker])[0]['id'],'claude:sonnet')  # Codex running low
        self.assertEqual(planner.cloud_fallback('x',[astra,opus,sol])[0]['id'],'claude:opus')
        opus['used']=90
        self.assertEqual(planner.cloud_fallback('x',[astra,opus,sol])[0]['id'],'codex:gpt-6.1-sol')
        planner.CLOUD=self.cloud_saved[0]
        self.assertEqual([w['id'] for w in planner.cloud([astra,opus,sol,sonnet])],['codex:gpt-6-astra','claude:opus','codex:gpt-6.1-sol'])

CLOUD_FAKE=textwrap.dedent('''
    import json,os,sys
    prompt=sys.stdin.read()
    if 'LIMIT' in prompt:print(json.dumps({'type':'turn.failed','error':{'message':'You\u2019ve hit your usage limit. Upgrade to Pro (https://chatgpt.com/explore/pro), visit https://chatgpt.com/settings/usage to purchase more credits or try again at 1:03 AM.'}}),flush=True);sys.exit(1)
    if 'FAIL' in prompt:print(json.dumps({'type':'turn.failed','error':{'message':'boom'}}),flush=True);sys.exit(1)
    said={'folder':os.getcwd(),'files':os.listdir('.'),'prompt':prompt,'args':sys.argv[1:]}
    print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':json.dumps(said)}}),flush=True)
''')

class CloudChatTests(unittest.TestCase):
    """GrevMind Cloud in Chat: ChatGPT answers, Claude checks only when asked, both in a throwaway empty folder."""
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=pathlib.Path(self.temp.name)
        script=root/'cloud.py';script.write_text(CLOUD_FAKE);(root/'SOUL.md').write_text('You are GrevMind, cheeky and kind.')
        self.saved=planner.available,planner.plan_command,cloudchat.SOUL
        cloudchat.SOUL=root/'SOUL.md'
        self.workers=[{'id':'codex:gpt-6.1-sol','agent':'codex','model':'gpt-6.1-sol','name':'Sol 6.1','efforts':['low','high']},
                      {'id':'claude:opus','agent':'claude','model':'opus','name':'Opus 5.5','efforts':['low']}]
        planner.available=lambda:list(self.workers)
        # Both answer in Codex's JSON so one fake serves both; Claude's parser is covered by ParserTests.
        planner.plan_command=lambda worker,effort:[sys.executable,str(script),worker['model'],effort]
        self.claude=agents.AGENTS['claude'];agents.AGENTS['claude']=agents.AGENTS['codex']
    def tearDown(self):
        planner.available,planner.plan_command,cloudchat.SOUL=self.saved;agents.AGENTS['claude']=self.claude;self.temp.cleanup()
    def run_chat(self,agent,turns):
        events=list(cloudchat.reply(agent,turns,dict(os.environ)))
        said=json.loads(''.join(event.get('text','') for event in events) or 'null')
        return events,said
    def test_chatgpt_answers_as_grevmind_in_an_empty_folder(self):
        events,said=self.run_chat('codex',[{'role':'user','content':'Best pizza?'}])
        self.assertEqual(events[0],{'model':'ChatGPT · Sol 6.1'});self.assertNotIn('error',events[-1])
        self.assertEqual(said['files'],[]);self.assertFalse(pathlib.Path(said['folder']).exists())  # nothing to read, and gone afterwards
        self.assertEqual(said['args'],['gpt-6.1-sol','low'])
        self.assertIn('cheeky and kind',said['prompt']);self.assertIn('Grev: Best pizza?',said['prompt']);self.assertIn('answering through ChatGPT',said['prompt'])
    def test_claude_checks_only_chatgpts_latest_answer(self):
        turns=[{'role':'user','content':'Best pizza?'},{'role':'assistant','by':'codex','content':'Pineapple, obviously.'}]
        events,said=self.run_chat('claude',turns)
        self.assertEqual(events[0],{'model':'Claude · Opus 5.5'});self.assertEqual(said['args'],['opus',''])
        self.assertIn('ChatGPT (as GrevMind): Pineapple, obviously.',said['prompt']);self.assertIn('Have Claude check this',said['prompt'])
        for bad in ([{'role':'user','content':'hi'}],turns+[{'role':'assistant','by':'claude','content':'Checked.'}],[]):
            with self.assertRaises(ValueError):list(cloudchat.reply('claude',bad,{}))
        with self.assertRaises(ValueError):list(cloudchat.reply('codex',turns,{}))  # ChatGPT only answers Grev
        with self.assertRaises(ValueError):list(cloudchat.reply('local',turns,{}))
    def test_unavailable_or_failed_models_say_so(self):
        self.workers=[w for w in self.workers if w['agent']!='codex']
        with self.assertRaisesRegex(RuntimeError,'ChatGPT is not available'):list(cloudchat.reply('codex',[{'role':'user','content':'hi'}],{}))
        self.workers=[{'id':'codex:gpt-6-astra','agent':'codex','model':'gpt-6-astra','name':'Astra 6','efforts':[]}]
        events=list(cloudchat.reply('codex',[{'role':'user','content':'FAIL'}],dict(os.environ)))
        self.assertEqual(events[0],{'model':'ChatGPT · Astra 6'})  # Sol missing: the next Codex model, without an effort it lacks
        self.assertEqual(events[-1],{'error':'ChatGPT did not give an answer: boom'})
        # Grev's first real Cloud message: Codex's limit, which ChatGPT chat shares. Said plainly, with no upgrade pitch.
        events=list(cloudchat.reply('codex',[{'role':'user','content':'LIMIT'}],dict(os.environ)))
        self.assertEqual(events[-1],{'error':"ChatGPT's allowance is used up. GrevMind can only reach ChatGPT through your Codex sign-in, so chat shares Codex's limit. It lifts at 1:03 AM."})
    def test_long_chats_keep_the_latest_turns(self):
        turns=[{'role':'user','content':'old '*9000},{'role':'assistant','by':'codex','content':'reply'},{'role':'user','content':'newest'}]
        text=cloudchat.prompt('codex',turns)
        self.assertIn('(older messages left out)',text);self.assertIn('Grev: newest',text);self.assertNotIn('old old',text)
    def test_hanging_up_stops_the_model(self):
        import socket,threading,http.server
        pid=pathlib.Path(self.temp.name)/'pid'
        slow=pathlib.Path(self.temp.name)/'slow.py';slow.write_text('import os,sys,time\nsys.stdin.read()\nopen(sys.argv[1],"w").write(str(os.getpid()))\ntime.sleep(60)\n')
        planner.plan_command=lambda worker,effort:[sys.executable,str(slow),str(pid)]
        old=server.TOKEN,cloudchat.KEEPALIVE;server.TOKEN='k'*40;cloudchat.KEEPALIVE=0.1
        httpd=http.server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);threading.Thread(target=httpd.serve_forever,daemon=True).start()
        try:
            body=json.dumps({'agent':'codex','turns':[{'role':'user','content':'hi'}]}).encode()
            with socket.create_connection(('127.0.0.1',httpd.server_port)) as sock:
                sock.sendall(b'POST /chat HTTP/1.1\r\nHost: x\r\nX-Workbench-Token: '+b'k'*40+b'\r\nContent-Length: '+str(len(body)).encode()+b'\r\n\r\n'+body)
                got=b'';sock.settimeout(5)
                while b'Sol 6.1' not in got and (chunk:=sock.recv(4096)):got+=chunk  # headers and the first line may arrive apart
                self.assertIn(b'ChatGPT \\u00b7 Sol 6.1',got)
                for _ in range(100):
                    if pid.exists() and pid.read_text():break
                    time.sleep(0.05)
            for _ in range(100):  # Stop in the dashboard closes this connection; the model goes soon after
                try:os.kill(int(pid.read_text()),0)
                except ProcessLookupError:break
                time.sleep(0.05)
            else:self.fail('the model kept running after the dashboard hung up')
            bad=urllib_post(httpd.server_port,{'agent':'claude','turns':[{'role':'user','content':'hi'}]})
            self.assertEqual(bad[0],400);self.assertIn('no ChatGPT answer',bad[1]['error'])
        finally:httpd.shutdown();httpd.server_close();server.TOKEN,cloudchat.KEEPALIVE=old

def urllib_post(port,data):
    import urllib.error,urllib.request
    request=urllib.request.Request('http://127.0.0.1:%d/chat'%port,json.dumps(data).encode(),{'X-Workbench-Token':'k'*40})
    try:
        with urllib.request.urlopen(request,timeout=10) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as error:return error.code,json.load(error)

if __name__=='__main__':unittest.main()
