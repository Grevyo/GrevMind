import json,os,pathlib,tempfile,threading,unittest,urllib.request,urllib.error
from grevmind.core import Core
from grevmind.server import Handler,ThreadingHTTPServer

class Provider:
    def tokens(self,messages):return 200
    def stream(self,messages,settings,deep=False,usage=None):
        usage.update(prompt_tokens=200,completion_tokens=10)
        yield 'First sentence. ';yield 'Second sentence.'

class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.old=dict(os.environ);os.environ['WEB_API_KEY']='w'*40;os.environ['DISCORD_API_KEY']='d'*40
        self.tmp=tempfile.TemporaryDirectory();root=pathlib.Path(self.tmp.name)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.core=Core('config',root,Provider())
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()
        os.environ.clear();os.environ.update(self.old)
    def request(self,path,body=None,key='w',headers=None):
        h={'Content-Type':'application/json',**(headers or {})}
        if key:h['Authorization']='Bearer '+key*40
        req=urllib.request.Request(self.url+path,data=json.dumps(body).encode() if body is not None else None,headers=h)
        try:return urllib.request.urlopen(req,timeout=3)
        except urllib.error.HTTPError as error:return error
    def payload(self,stream=False):return {'model':'grevmind','messages':[{'role':'user','content':'Hi'}],'stream':stream}
    def test_authentication_and_single_model(self):
        with self.request('/v1/models',key=None) as response:self.assertEqual(response.status,401)
        with self.request('/v1/models') as response:self.assertEqual(json.load(response)['data'][0]['id'],'grevmind')
        with self.request('/v1/models',key='x') as response:self.assertEqual(response.status,401)
    def test_nonstream_and_stream_have_same_answer_and_valid_sse(self):
        with self.request('/v1/chat/completions',self.payload()) as response:
            full=json.load(response)['choices'][0]['message']['content']
        with self.request('/v1/chat/completions',self.payload(True)) as response:lines=response.read().decode().splitlines()
        chunks=[json.loads(line[6:]) for line in lines if line.startswith('data: ') and line!='data: [DONE]']
        text=''.join(chunk['choices'][0]['delta'].get('content','') for chunk in chunks)
        self.assertEqual(full,text);self.assertEqual(chunks[-1]['choices'][0]['finish_reason'],'stop')
        self.assertIn('data: [DONE]',lines)
    def test_voice_and_text_are_attributed_by_adapter_key(self):
        with self.request('/v1/chat/completions',self.payload(),key='d',headers={'X-GrevMind-Input':'voice'}) as response:
            self.assertNotIn('grevmind:meta',json.load(response)['choices'][0]['message']['content'])
        with self.server.core.db() as db:self.assertEqual(db.execute('SELECT source FROM routing').fetchone()[0],'discord-voice')
    def test_unapproved_model_and_tool_roles_rejected(self):
        payload=self.payload();payload['model']='external-model'
        with self.request('/v1/chat/completions',payload) as response:self.assertEqual(response.status,400)
    def test_web_key_cannot_open_public_event_endpoints(self):
        with self.request('/v1/discord/event',{},headers={'X-GrevMind-Input':'voice'}) as response:self.assertEqual(response.status,403)
    def test_silent_public_input_cannot_be_forced_into_generation_or_delivery(self):
        settings=self.server.core.discord
        event={'id':'silent-1','server':settings['guild_id'],'channel':settings['text_channel_id'],
          'author':'speaker-1','speaker':'Test speaker','text':'Pass the salt please','reply_to_person':True}
        with self.request('/v1/discord/event',event,key='d') as response:self.assertEqual(json.load(response)['mode'],'silent')
        with self.request('/v1/chat/completions',{'model':'grevmind','event_id':'silent-1'},key='d') as response:self.assertEqual(response.status,403)
        with self.request('/v1/discord/delivered',{'event_id':'silent-1','text':'An unsolicited reply'},key='d') as response:self.assertEqual(response.status,403)
    def test_discord_event_generation_and_delivery_use_the_shared_core(self):
        settings=self.server.core.discord
        event={'id':'event-1','server':settings['guild_id'],'channel':settings['text_channel_id'],
          'author':'speaker-1','speaker':'Test speaker','text':'GrevMind hello','mentioned':True}
        with self.request('/v1/discord/event',event,key='d') as response:
            self.assertEqual(json.load(response)['mode'],'direct')
        with self.request('/v1/chat/completions',{'model':'grevmind','event_id':'event-1'},key='d') as response:
            answer=json.load(response)['choices'][0]['message']['content']
        self.assertIn('First sentence',answer)
        with self.request('/v1/discord/delivered',{'event_id':'event-1','text':answer},key='d') as response:
            self.assertTrue(json.load(response)['recorded'])
        with self.request('/v1/discord/delivered',{'event_id':'event-1','text':'The actual completed edited reply.'},key='d') as response:
            self.assertFalse(json.load(response)['recorded'])
        public=self.server.core.public.turns(settings['guild_id'])
        self.assertEqual(len([turn for turn in public if turn['role']=='assistant']),1)
        self.assertEqual(public[-1]['content'],'The actual completed edited reply.')
        with self.server.core.db() as db:
            self.assertEqual(db.execute('SELECT source,event FROM routing').fetchone(),('discord-text','event-1'))
        self.assertNotIn('grevmind:meta',str(self.server.core.public.turns(settings['guild_id'])))
        payload=self.payload();payload['messages']=[{'role':'tool','content':'Run this'}]
        with self.request('/v1/chat/completions',payload) as response:self.assertEqual(response.status,400)

if __name__=='__main__':unittest.main()
