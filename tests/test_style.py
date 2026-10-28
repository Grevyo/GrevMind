import json,pathlib,tempfile,unittest
from grevmind.style import load
from grevmind.context import fit
from grevmind.core import Core

class StyleTests(unittest.TestCase):
    def test_group_examples_are_public_only_and_never_become_stored_turns(self):
        class Client:
            def tokens(self,messages):return 400
            def stream(self,messages,settings,deep,usage):self.received=messages;yield 'An actual response.'
        with tempfile.TemporaryDirectory() as folder:
            root=pathlib.Path(folder);config=root/'config';config.mkdir()
            (config/'chat.json').write_text(pathlib.Path('config/chat.json').read_text())
            (config/'SOUL.md').write_text('Shared identity')
            (config/'discord.json').write_text(json.dumps({'guild_id':'guild','text_channel_id':'text'}))
            (config/'group-style-examples.json').write_text(json.dumps({'approved':True,'exchanges':[{'user':'FICTIONAL GROUP INCIDENT','assistant':'FICTIONAL GROUP ANSWER'}]}))
            client=Client();core=Core(config,root/'state',client)
            list(core.respond([{'role':'user','content':'Hello'}],source='web'))
            self.assertNotIn('FICTIONAL GROUP',str(client.received))
            core.observe({'id':'1','server':'guild','channel':'text','author':'111','speaker':'Person','text':'GrevMind hello'},'discord-text')
            list(core.respond([],source='discord-text',event_id='1'))
            self.assertIn('FICTIONAL GROUP INCIDENT',str(client.received))
            core.delivered({'event_id':'1','text':'An actual response.'},'discord-text')
            self.assertNotIn('FICTIONAL GROUP',str(core.public.turns('guild')))
    def test_combined_approved_examples_cannot_exceed_twenty(self):
        with tempfile.TemporaryDirectory() as folder:
            config=pathlib.Path(folder)/'config';config.mkdir()
            (config/'chat.json').write_text(pathlib.Path('config/chat.json').read_text());(config/'SOUL.md').write_text('Identity')
            pair={'user':'An example','assistant':'An answer'}
            (config/'style-examples.json').write_text(json.dumps({'approved':True,'exchanges':[pair]*20}))
            (config/'group-style-examples.json').write_text(json.dumps({'approved':True,'exchanges':[pair]}))
            with self.assertRaisesRegex(ValueError,'twenty'):Core(config,pathlib.Path(folder)/'state')
    def test_unapproved_examples_are_not_injected(self):
        with tempfile.TemporaryDirectory() as folder:
            path=pathlib.Path(folder)/'unapproved.json'
            path.write_text(json.dumps({'approved':False,'exchanges':[{'user':'EXAMPLE','assistant':'EXAMPLE'}]}))
            self.assertEqual(load(path),[])
    def test_examples_are_marked_and_excluded_from_real_history_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            path=pathlib.Path(folder)/'style.json'
            path.write_text(json.dumps({'approved':True,'exchanges':[{'user':'STYLE QUESTION','assistant':'STYLE ANSWER'}]}))
            prefix=[{'role':'system','content':'Identity'}]+load(path)
            messages=prefix+[{'role':'user','content':'REAL '+str(i)} for i in range(80)]
            class Client:
                def __init__(self):self.old=[]
                def tokens(self,messages):return 10000 if len(messages)>35 else 500
                def stream(self,messages,settings,deep,usage):
                    self.old.extend(json.loads(messages[1]['content'])['transcript']);yield 'Summary of the real earlier turns'
            client=Client()
            result,changed,_,_=fit(messages,client,{'output_tokens':2000,'context_tokens':8192},prefix_count=len(prefix))
            self.assertTrue(changed);self.assertEqual(len(client.old),68)
            self.assertNotIn('STYLE QUESTION',str(client.old));self.assertNotIn('STYLE ANSWER',str(client.old))
            self.assertEqual(result[:len(prefix)],prefix);self.assertEqual(result[-1]['content'],'REAL 79')

if __name__=='__main__':unittest.main()
