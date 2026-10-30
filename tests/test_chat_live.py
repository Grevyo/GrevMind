import json,os,pathlib,sys,tempfile,threading,time,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'dashboard'))
import chat

class Core(BaseHTTPRequestHandler):
    """A slow fake core: three words, a little apart."""
    def log_message(self,*args):pass
    def do_POST(self):
        self.rfile.read(int(self.headers['Content-Length']))
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
        try:self.words()
        except OSError:pass  # the stop test hangs up early
    def words(self):
        for word in ('Hello ','there ','Grev'):
            self.wfile.write(b'data: '+json.dumps({'choices':[{'delta':{'content':word}}]}).encode()+b'\n\n');self.wfile.flush();time.sleep(0.15)
        self.wfile.write(b'data: [DONE]\n\n')

class LiveReplyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);root=pathlib.Path(self.temp.name)
        (root/'chat.json').write_text(json.dumps({'web_api_key':'x'*40}))
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Core);threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.old=chat.DATA,chat.CORE,os.environ.get('CHAT_CONFIG_FILE')
        chat.DATA=root;chat.CORE='http://127.0.0.1:%d'%self.server.server_port;os.environ['CHAT_CONFIG_FILE']=str(root/'chat.json')
    def tearDown(self):
        self.server.shutdown();self.server.server_close()
        chat.DATA,chat.CORE,config=self.old
        if config is None:os.environ.pop('CHAT_CONFIG_FILE',None)
        else:os.environ['CHAT_CONFIG_FILE']=config
        self.temp.cleanup()
    def wait(self,identifier):
        for _ in range(100):
            if not chat.live(identifier):return
            time.sleep(0.05)
        self.fail('reply never finished')
    def test_reply_carries_on_after_the_page_goes(self):
        identifier=chat.create();reply=chat.start(identifier,'hi')
        def gone(event):raise BrokenPipeError  # the phone closed the page after the first word
        with self.assertRaises(BrokenPipeError):reply.follow(gone)
        with self.assertRaises(ValueError):chat.start(identifier,'again')  # one reply at a time
        # Another page joins part way and still gets the whole reply.
        seen=[];chat.live(identifier).follow(seen.append)
        self.assertEqual(''.join(event.get('text','') for event in seen),'Hello there Grev')
        self.wait(identifier)
        saved=chat.messages(identifier)
        self.assertEqual([(m['role'],m['content'],m['complete']) for m in saved],[('user','hi',True),('assistant','Hello there Grev',True)])
    def test_stop(self):
        identifier=chat.create();reply=chat.start(identifier,'hi')
        time.sleep(0.05);self.assertTrue(chat.stop(identifier))
        events=[];reply.follow(events.append);self.wait(identifier)
        self.assertIn({'stopped':True},events)
        self.assertFalse(chat.messages(identifier)[-1].get('complete',True) and chat.messages(identifier)[-1]['role']=='assistant')
        self.assertFalse(chat.stop(identifier))

class Workbench(BaseHTTPRequestHandler):
    """A fake workbench for GrevMind Cloud: records what it was sent and answers as whichever model was asked."""
    def log_message(self,*args):pass
    def do_POST(self):
        data=json.loads(self.rfile.read(int(self.headers['Content-Length'])));self.server.sent.append((self.headers.get('X-Workbench-Token'),data))
        if self.server.refuse:
            body=json.dumps({'error':self.server.refuse}).encode()
            self.send_response(400);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        self.send_response(200);self.end_headers()
        name={'codex':'ChatGPT · Sol 6.1','claude':'Claude · Opus 5.5'}[data['agent']]
        lines=[{'model':name}]+[{'text':word} for word in ({'codex':['Pineapple ','is ','elite.'],'claude':['Actually, ','margherita.']}[data['agent']])]
        try:
            for line in lines+[{}]*self.server.idle:self.wfile.write((json.dumps(line)+'\n').encode());self.wfile.flush();time.sleep(0.05)
        except OSError:self.server.hung_up=True

class CloudReplyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);root=pathlib.Path(self.temp.name)
        (root/'token').write_text('t'*40+'\n')
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Workbench);self.server.sent=[];self.server.refuse=None;self.server.idle=0;self.server.hung_up=False
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        self.old=chat.DATA,chat.CORE,chat.WORKBENCH,chat.WORKBENCH_TOKEN
        chat.DATA=root;chat.CORE='http://127.0.0.1:9';chat.WORKBENCH='http://127.0.0.1:%d'%self.server.server_port;chat.WORKBENCH_TOKEN=root/'token'
    def tearDown(self):
        self.server.shutdown();self.server.server_close()
        chat.DATA,chat.CORE,chat.WORKBENCH,chat.WORKBENCH_TOKEN=self.old;self.temp.cleanup()
    def finish(self,reply):events=[];reply.follow(events.append);return events
    def test_chatgpt_answers_first_and_claude_only_when_asked(self):
        identifier=chat.create()
        events=self.finish(chat.start(identifier,'Best pizza?','grevmind-cloud'))
        self.assertEqual(''.join(e.get('text','') for e in events),'Pineapple is elite.\n\n---\n*Model: ChatGPT · Sol 6.1 · GrevMind Cloud*')
        token,sent=self.server.sent[-1]
        self.assertEqual((token,sent),('t'*40,{'agent':'codex','turns':[{'role':'user','content':'Best pizza?'}]}))
        saved=chat.messages(identifier)
        self.assertEqual([(m['role'],m['model']) for m in saved],[('user','grevmind-cloud'),('assistant','grevmind-cloud:codex')])
        self.assertEqual(len(self.server.sent),1)  # Claude never runs by itself
        self.assertEqual(next(c['model'] for c in chat.chats() if c['id']==identifier),'grevmind-cloud')
        self.finish(chat.check(identifier))
        _,sent=self.server.sent[-1]
        # Claude sees ChatGPT's answer, labelled, without the page footer.
        self.assertEqual(sent,{'agent':'claude','turns':[{'role':'user','content':'Best pizza?'},{'role':'assistant','content':'Pineapple is elite.','by':'codex'}]})
        saved=chat.messages(identifier)
        self.assertEqual(saved[-1]['model'],'grevmind-cloud:claude');self.assertTrue(saved[-1]['content'].startswith('Actually, margherita.'))
        with self.assertRaisesRegex(ValueError,'no ChatGPT answer'):chat.check(identifier)  # already checked
        self.finish(chat.start(identifier,'And chips?','grevmind-cloud'))
        _,sent=self.server.sent[-1]
        self.assertEqual([t.get('by') for t in sent['turns']],[None,'codex','claude',None])
    def test_check_needs_a_chatgpt_answer(self):
        identifier=chat.create()
        with self.assertRaises(ValueError):chat.check(identifier)
        chat.add(identifier,'user','hi',model='grevmind');chat.add(identifier,'assistant','Local hello',model='grevmind')
        with self.assertRaises(ValueError):chat.check(identifier)  # a local GrevMind answer is not ChatGPT's
        with self.assertRaises(ValueError):chat.check('nope')
    def test_workbench_refusal_is_shown_and_nothing_saved(self):
        self.server.refuse='ChatGPT is not available right now: sign it in on the Code page, or wait for its allowance to reset'
        identifier=chat.create();events=self.finish(chat.start(identifier,'hi','grevmind-cloud'))
        self.assertIn({'error':self.server.refuse},events)
        self.assertEqual([m['role'] for m in chat.messages(identifier)],['user'])
        chat.WORKBENCH='http://127.0.0.1:9';events=self.finish(chat.start(identifier,'hi again','grevmind-cloud'))
        self.assertIn({'error':'The workbench is not running'},events)
    def test_stop_hangs_up_on_the_workbench(self):
        self.server.idle=200  # keepalives while the model thinks
        identifier=chat.create();reply=chat.start(identifier,'hi','grevmind-cloud')
        time.sleep(0.3);self.assertTrue(chat.stop(identifier))
        events=self.finish(reply)
        self.assertIn({'stopped':True},events);self.assertIsNone(chat.live(identifier))
        last=chat.messages(identifier)[-1]
        self.assertEqual((last['role'],last['complete'],last['content']),('assistant',False,'Pineapple is elite.'))  # kept, marked cut short, no footer
        for _ in range(40):
            if self.server.hung_up:break
            time.sleep(0.05)
        self.assertTrue(self.server.hung_up)
    def test_cloud_is_offered_alongside_the_cores_models(self):
        class Models(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                body=json.dumps({'data':[{'id':'grevmind'}]}).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        core=ThreadingHTTPServer(('127.0.0.1',0),Models);threading.Thread(target=core.serve_forever,daemon=True).start()
        config=pathlib.Path(self.temp.name)/'chat.json';config.write_text(json.dumps({'web_api_key':'x'*40}))
        old=os.environ.get('CHAT_CONFIG_FILE');os.environ['CHAT_CONFIG_FILE']=str(config);chat.CORE='http://127.0.0.1:%d'%core.server_port
        try:self.assertEqual([m['id'] for m in chat.models()],['grevmind','grevmind-cloud'])
        finally:
            core.shutdown();core.server_close()
            if old is None:os.environ.pop('CHAT_CONFIG_FILE',None)
            else:os.environ['CHAT_CONFIG_FILE']=old

if __name__=='__main__':unittest.main()
