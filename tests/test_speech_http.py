"""HTTP compatibility/auth checks with fixture audio, not a speech-quality test."""
import json,os,threading,unittest,urllib.error,urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from speech.server import Handler

class SpeechHTTPTests(unittest.TestCase):
    def setUp(self):
        self.keys=patch.dict(os.environ,{'TTS_API_KEY':'t'*40,'DISCORD_API_KEY':'d'*40});self.keys.start()
        class Engine:
            config={'tts_voice':'bm_lewis'}
            def transcribe(self,data):return {'text':'Fixture transcription'}
            def synthesize(self,text):return b'\0'*16,'fixture'
            def encode(self,pcm,format):return b'fixture '+format.encode(),'audio/mpeg'
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.server.engine=Engine()
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.keys.stop()
    def call(self,path,key=None,data=None):
        headers={'Authorization':'Bearer '+key} if key else {}
        body=json.dumps(data).encode() if isinstance(data,dict) else data
        return urllib.request.urlopen(urllib.request.Request(self.url+path,data=body,headers=headers),timeout=3)
    def test_voice_and_model_discovery_require_existing_tts_key(self):
        for path in ('/v1/models','/v1/audio/voices'):
            for key in (None,'d'*40):
                with self.assertRaises(urllib.error.HTTPError) as error:self.call(path,key)
                self.assertEqual(error.exception.code,401)
        with self.call('/v1/models','t'*40) as response:self.assertEqual(json.load(response)['data'][0]['id'],'kokoro')
        with self.call('/v1/audio/voices','t'*40) as response:self.assertEqual(json.load(response)['voices'][0]['id'],'bm_lewis')
    def test_webui_mp3_endpoint_uses_tts_key(self):
        with self.call('/v1/audio/speech','t'*40,{'input':'Hello','response_format':'mp3'}) as response:
            self.assertEqual(response.read(),b'fixture mp3');self.assertEqual(response.headers['Content-Type'],'audio/mpeg')
        with self.assertRaises(urllib.error.HTTPError) as error:self.call('/v1/audio/speech','d'*40,{'input':'Hello'})
        self.assertEqual(error.exception.code,401)
    def test_transcription_keeps_discord_key_separate(self):
        with self.call('/transcribe','d'*40,b'fixture audio') as response:self.assertEqual(json.load(response)['text'],'Fixture transcription')
        with self.assertRaises(urllib.error.HTTPError) as error:self.call('/transcribe','t'*40,b'fixture audio')
        self.assertEqual(error.exception.code,401)
