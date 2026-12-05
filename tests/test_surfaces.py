import json,pathlib,tempfile,unittest
from grevmind.core import Core
from grevmind.context import fit,ContextTooLong
from grevmind.surfaces import load
from tools.update_core_profiles import switch

class SummaryTests(unittest.TestCase):
    def test_summary_is_a_new_request_not_continuation_of_an_assistant_or_silence(self):
        transcript=[{'role':'user' if i%2==0 else 'assistant','content':('account 222 renamed to New Handle; [SILENCE]' if i==19 else 'turn '+str(i))} for i in range(32)]
        class Client:
            def tokens(self,messages,tools=None):return 10000 if len(messages)>20 else 100
            def stream(self,messages,settings,deep,usage):
                self.request=messages
                yield 'Account 222 changed its handle.'
        client=Client();prepared=[{'role':'system','content':'identity'}]+transcript
        result,changed,_,_=fit(prepared,client,{'context_tokens':8192,'output_tokens':1024})
        self.assertTrue(changed)
        self.assertEqual([m['role'] for m in client.request],['system','user'])
        self.assertEqual(json.loads(client.request[-1]['content'])['transcript'],transcript[:-12])
        self.assertEqual(result[-12:],transcript[-12:])
        self.assertIn('Account 222',result[1]['content'])
    def test_tool_schema_is_counted_before_deciding_history_fits(self):
        class Client:
            def tokens(self,messages,tools=None):
                basic=300 if any(m['content'].startswith('Summary of earlier') for m in messages) else 700
                return basic+(500 if tools else 0)
            def stream(self,messages,settings,deep,usage):yield 'Earlier facts.'
        _,changed,_,_=fit([{'role':'system','content':'identity'}]+[{'role':'user','content':'turn'}]*18,Client(),{'context_tokens':1024,'output_tokens':200},tools=[{'schema':'fixture'}])
        self.assertTrue(changed)
    def test_empty_summary_preserves_failure_instead_of_dropping_history(self):
        class Client:
            def tokens(self,messages):return 10000 if len(messages)>20 else 100
            def stream(self,*args,**kwargs):yield ''
        with self.assertRaises(ContextTooLong):fit([{'role':'user','content':'turn'}]*30,Client(),{'context_tokens':8192,'output_tokens':1024})

class SurfaceTests(unittest.TestCase):
    def test_deployment_changes_only_core_and_restores_it_if_health_fails(self):
        commands=[];checks=[]
        def health():
            checks.append(True)
            if len(checks)==1:raise RuntimeError('candidate unhealthy')
        with self.assertRaises(RuntimeError):switch(lambda *a:commands.append(a),['compose'],'old-image','new-image',health)
        self.assertEqual(commands,[('docker','image','tag','new-image','grevmind-core:rework'),('compose','up','-d','--no-deps','--pull','never','core'),('docker','image','tag','old-image','grevmind-core:rework'),('compose','up','-d','--no-deps','--pull','never','core')])
    def test_models_and_capabilities_are_selected_by_surface_without_cross_request_mutation(self):
        class Client:
            def __init__(self):self.requests=[]
            def tokens(self,*args,**kwargs):return 100
            def stream(self,messages,settings,deep,usage):
                self.requests.append((settings['model'],settings['output_tokens'],messages));yield 'Local reply.'
            def native(self,messages,settings,tools,choice,usage):
                if choice=='required':yield {'kind':'call','call':{'id':'choice','type':'function','function':{'name':'answer_directly','arguments':'{}'}}}
                else:
                    self.requests.append((settings['model'],settings['output_tokens'],messages));yield {'kind':'content','text':'Local reply.'}
        class Broker:
            def execute(self,*args):raise AssertionError('Ordinary chat must not perform research')
        with tempfile.TemporaryDirectory() as folder:
            root=pathlib.Path(folder);config=root/'config';config.mkdir()
            (config/'SOUL.md').write_text('One shared identity')
            (config/'chat.json').write_text(pathlib.Path('config/chat.json').read_text())
            (config/'surfaces.json').write_text(json.dumps({'version':1,'profiles':{
                'web':{'model_settings':{'model':'web-fixture','output_tokens':2048},'research_enabled':True},
                'discord-text':{'model_settings':{'model':'discord-fixture','output_tokens':1024},'research_enabled':False},
                'discord-voice':{'model_settings':{'model':'voice-fixture','output_tokens':512},'research_enabled':False}}}))
            client=Client();core=Core(config,root/'state',client, research_client=Broker())
            for source in ('web','discord-text','discord-voice','web'):
                list(core.respond([{'role':'user','content':'Hello'}],source=source,voice=source=='discord-voice',profile='PRIVATE OWNER FACT'))
            self.assertEqual([(m,n) for m,n,_ in client.requests],[('web-fixture',2048),('discord-fixture',1024),('voice-fixture',512),('web-fixture',2048)])
            for model,_,messages in client.requests:
                self.assertTrue(messages[0]['content'].startswith('One shared identity'))
                self.assertEqual('PRIVATE OWNER FACT' in messages[0]['content'],model=='web-fixture')
                self.assertEqual('local web_search and read_page are enabled' in messages[0]['content'],model=='web-fixture')
            self.assertIn('not enabled',''.join(core.respond([{'role':'user','content':'/search headlines'}],source='discord-voice',voice=True)))
    def test_unrecognised_capabilities_and_cloud_model_urls_are_rejected(self):
        base=json.loads(pathlib.Path('config/chat.json').read_text())
        with tempfile.TemporaryDirectory() as folder:
            path=pathlib.Path(folder)/'surfaces.json'
            for entry in ({'shell':True},{'model_settings':{'url':'https://api.example.com'}},{'model_settings':{'context_tokens':True}}):
                path.write_text(json.dumps({'version':1,'profiles':{'web':entry}}))
                with self.assertRaises(ValueError):load(path,base)

if __name__=='__main__':unittest.main()

class ModelRouteTests(unittest.TestCase):
    def make(self,folder,coder=None):
        class Client:
            def __init__(self):self.deep=[]
            def tokens(self,*args,**kwargs):return 100
            def stream(self,messages,settings,deep,usage):self.deep.append(deep);yield 'Local reply.'
        root=pathlib.Path(folder);config=root/'config';config.mkdir()
        (config/'SOUL.md').write_text('One shared identity')
        (config/'chat.json').write_text(pathlib.Path('config/chat.json').read_text())
        client=Client();core=Core(config,root/'state',client);core.coder=coder
        return core,client
    def test_discord_only_gets_auto_and_coder_appears_only_when_connected(self):
        with tempfile.TemporaryDirectory() as folder:
            core,_=self.make(folder)
            self.assertEqual([m['id'] for m in core.models('discord-text')],['grevmind'])
            self.assertEqual([m['id'] for m in core.models('web')],['grevmind','grevmind-deep'])
            with self.assertRaises(ValueError):list(core.respond([{'role':'user','content':'hi'}],source='discord-text',route='grevmind-deep'))
            with self.assertRaises(ValueError):list(core.respond([{'role':'user','content':'hi'}],source='web',route='grevmind-coder'))
    def test_deep_route_forces_thinking(self):
        with tempfile.TemporaryDirectory() as folder:
            core,client=self.make(folder);core.settings['supports_thinking']=True
            for source,(settings,enabled) in core.surfaces.items():settings['supports_thinking']=True
            text=''.join(core.respond([{'role':'user','content':'hi'}],source='web',route='grevmind-deep'))
            self.assertEqual(client.deep,[True]);self.assertIn('deep',text)
    def test_coder_route_talks_to_the_coder_directly_and_is_logged(self):
        class FakeCoder:
            name='Test Coder'
            def __init__(self):self.seen=None
            def chat(self,messages,usage):
                self.seen=messages;yield 'wake',None;yield 'keepalive',None;yield 'text','def f(): pass'
        with tempfile.TemporaryDirectory() as folder:
            coder=FakeCoder();core,client=self.make(folder,coder)
            self.assertIn('grevmind-coder',[m['id'] for m in core.models('web')])
            parts=list(core.respond([{'role':'user','content':'write f'}],source='web',route='grevmind-coder'))
            self.assertEqual(coder.seen,[{'role':'user','content':'write f'}]);self.assertEqual(client.deep,[])
            self.assertEqual([getattr(p,'phase',None) for p in parts[:2]],['wake','keepalive'])
            self.assertIn('def f(): pass',''.join(parts));self.assertIn('Test Coder',''.join(parts))
            import sqlite3
            connection=sqlite3.connect(pathlib.Path(folder)/'state'/'routing.sqlite')
            try:row=connection.execute('SELECT mode,model,status FROM routing').fetchone()
            finally:connection.close()
            self.assertEqual(row,('coder','Test Coder','complete'))
