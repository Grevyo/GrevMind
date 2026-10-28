import json,pathlib,sqlite3,tempfile,unittest
from grevmind.core import Core
from grevmind.history import clean,footer,turns,override
from grevmind.participation import Participation
from grevmind.public_history import PublicHistory

class FakeModel:
    def __init__(self):self.received=[];self.mode=None;self.fail=False;self.count=500
    def tokens(self,messages):return self.count
    def stream(self,messages,settings,deep=False,usage=None):
        self.received=messages;self.mode=deep
        if self.fail:raise OSError('fixture model unavailable')
        usage.update(prompt_tokens=500,completion_tokens=8)
        yield 'A proper answer. ';yield 'Another sentence.'

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        config=self.root/'config';config.mkdir()
        settings=json.loads(pathlib.Path('config/chat.json').read_text());settings['model']='fixture-30b';settings['supports_thinking']=True
        (config/'chat.json').write_text(json.dumps(settings));(config/'SOUL.md').write_text('Shared identity')
        self.model=FakeModel();self.core=Core(config,self.root/'state',self.model)
    def tearDown(self):self.tmp.cleanup()
    def test_all_history_and_clean_delivery_metadata(self):
        messages=[{'role':'user','content':'Earlier fact '+str(i)} for i in range(100)]
        messages.insert(1,{'role':'assistant','content':'Earlier answer'+footer('old','fast','fixture')})
        result=list(self.core.respond(messages));content=''.join(result)
        self.assertEqual(len(self.model.received),102)
        self.assertIn('Earlier fact 0',str(self.model.received))
        self.assertNotIn('grevmind:meta',str(self.model.received))
        self.assertEqual(clean(content),'A proper answer. Another sentence.')
        self.assertIn('fixture-30b',content)
    def test_discord_has_shared_personality_but_no_web_profile(self):
        list(self.core.respond([{'role':'user','content':'Hi','name':'George'}],source='discord-text',profile='PRIVATE FACT'))
        self.assertTrue(self.model.received[0]['content'].startswith('Shared identity'))
        self.assertNotIn('PRIVATE FACT',str(self.model.received))
        self.assertEqual(self.model.received[1]['content'],'George: Hi')
    def test_override_works_with_speaker_names(self):
        content=''.join(self.core.respond([{'role':'user','name':'George','content':'/deep think this through'}],source='discord-text'))
        self.assertTrue(self.model.mode);self.assertNotIn('/deep',str(self.model.received))
        self.assertIn('deep',content)
        list(self.core.respond([{'role':'user','content':'/fast explain this in depth'}]));self.assertFalse(self.model.mode)
    def test_backend_failure_is_clear_and_recorded(self):
        self.model.fail=True
        self.assertIn('did not complete',''.join(self.core.respond([{'role':'user','content':'Hello'}])))
        with self.core.db() as db:self.assertEqual(db.execute('SELECT status FROM routing').fetchone()[0],'failed')
    def test_context_overflow_does_not_silently_discard_history(self):
        self.model.count=10000
        self.assertIn('haven’t silently removed',''.join(self.core.respond([{'role':'user','content':'Long document'}])))
        self.assertEqual(self.model.received,[])
    def test_voice_omits_footer(self):
        content=''.join(self.core.respond([{'role':'user','content':'Hi'}],source='discord-voice',voice=True))
        self.assertNotIn('grevmind:meta',content)
        self.assertIn('transcribed speech from a joined Discord voice call',self.model.received[0]['content'])
        self.assertIn('fixture-30b',self.model.received[0]['content'])
    def test_web_footer_renders_without_internal_markers_and_cleans_on_followup(self):
        answer=''.join(self.core.respond([{'role':'user','content':'Hello'}]))
        self.assertIn('\n---\n*Model: fixture-30b · fast',answer)
        self.assertNotIn('<!--',answer)
        list(self.core.respond([{'role':'user','content':'Hello'},{'role':'assistant','content':answer},{'role':'user','content':'Continue'}]))
        self.assertEqual(self.model.received[-2]['content'],'A proper answer. Another sentence.')
    def test_optional_reply_streams_before_provider_finishes(self):
        class Streaming(FakeModel):
            completed=False
            def stream(self,*args,**kwargs):
                yield 'Useful first sentence. '
                self.completed=True
                yield 'Then another.'
        model=Streaming();self.core.client=model
        output=self.core.respond([{'role':'user','content':'Anyone know how this works?'}],source='discord-voice',voice=True,optional=True)
        self.assertEqual(next(output),'Useful first sentence. ')
        self.assertFalse(model.completed)
        self.assertEqual(''.join(output),'Then another.')
    def test_optional_split_silence_never_reaches_the_listener(self):
        class Silent(FakeModel):
            def stream(self,*args,**kwargs):
                yield '  [SI';yield 'LENCE]';yield ' '
        self.core.client=Silent()
        self.assertEqual(''.join(self.core.respond([{'role':'user','content':'A question between friends?'}],source='discord-voice',voice=True,optional=True)),'')
        with self.core.db() as db:self.assertEqual(db.execute('SELECT status FROM routing').fetchone()[0],'silent')
    def test_old_turns_are_summarized_only_after_context_limit(self):
        class LongConversation(FakeModel):
            def __init__(self):super().__init__();self.summary_inputs=[]
            def tokens(self,messages):
                if messages[0]['content'].startswith('Summarise'):
                    return 500*len(json.loads(messages[1]['content'])['transcript'])
                return 10000 if len(messages)>30 else 500
            def stream(self,messages,settings,deep=False,usage=None):
                if messages[0]['content'].startswith('Summarise'):
                    self.assert_summary_prompt=messages
                    self.summary_inputs.extend(json.loads(messages[1]['content'])['transcript']);usage.update(prompt_tokens=500,completion_tokens=12)
                    yield 'Earlier confirmed callback facts, including the repaired kitchen tap.'
                else:yield from super().stream(messages,settings,deep,usage)
        model=LongConversation();self.core.client=model
        messages=[{'role':'user','content':'Message '+str(i)} for i in range(80)]
        answer=''.join(self.core.respond(messages))
        self.assertEqual(len(model.summary_inputs),68)
        self.assertEqual(model.assert_summary_prompt[-1]['role'],'user')
        self.assertEqual(model.received[-1]['content'],'Message 79')
        self.assertIn('repaired kitchen tap',model.received[1]['content'])
        self.assertIn('older turns summarised',answer)
    def test_public_store_separates_servers_and_is_idempotent(self):
        store=PublicHistory(self.root/'public.sqlite')
        store.record('1','server-a','user','George','Hi')
        store.record('1','server-a','user','George','Hi')
        store.record('2','server-b','user','Brev','Private to other server')
        store.record('3','server-a','assistant','GrevMind','Hello'+footer('m','fast','r'),'voice')
        self.assertEqual(len(store.turns('server-a')),2)
        self.assertNotIn('server-b',str(store.turns('server-a')))
        self.assertEqual(store.turns('server-a')[-1]['content'],'Hello')
    def test_participation_stops_and_handles_peer_conversation(self):
        clock=[1000];p=Participation(clock=lambda:clock[0])
        self.assertEqual(p.decide('s','a','GrevMind, hello'),'direct');p.spoke('s','a')
        self.assertEqual(p.decide('s','a','What do you mean?'),'direct')
        self.assertEqual(p.decide('s','b','How is your dinner?',reply_to_person=True),'silent')
        p.observed('s','b');self.assertEqual(p.decide('s','a','What now?'),'consider')
        p.considered('s');self.assertEqual(p.decide('s','a','What now?'),'silent')
        self.assertEqual(p.decide('s','a','GrevMind shut up'),'stop')
        self.assertEqual(p.decide('s','a','What?'),'silent')
        self.assertEqual(p.decide('s','a','GrevMind, come back'),'direct')
    def test_optional_interjection_can_be_silent_without_posting_metadata(self):
        class Silent(FakeModel):
            def stream(self,*args,usage=None,**kwargs):
                usage.update(prompt_tokens=100,completion_tokens=3);yield '[SILENCE]'
        self.core.client=Silent()
        result=''.join(self.core.respond([{'role':'user','content':'Anyone know the latest score?'}],source='discord-text',optional=True))
        self.assertEqual(result,'')
        with self.core.db() as db:self.assertEqual(db.execute('SELECT status FROM routing').fetchone()[0],'silent')

if __name__=='__main__':unittest.main()
