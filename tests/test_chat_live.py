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

if __name__=='__main__':unittest.main()
