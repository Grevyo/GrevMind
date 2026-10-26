import json,pathlib,tempfile,unittest
from grevmind.style import load
from grevmind.context import fit

class StyleTests(unittest.TestCase):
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
                    self.old.extend(messages[1:]);yield 'Summary of the real earlier turns'
            client=Client()
            result,changed,_,_=fit(messages,client,{'output_tokens':2000,'context_tokens':8192},prefix_count=len(prefix))
            self.assertTrue(changed);self.assertEqual(len(client.old),68)
            self.assertNotIn('STYLE QUESTION',str(client.old));self.assertNotIn('STYLE ANSWER',str(client.old))
            self.assertEqual(result[:len(prefix)],prefix);self.assertEqual(result[-1]['content'],'REAL 79')

if __name__=='__main__':unittest.main()
