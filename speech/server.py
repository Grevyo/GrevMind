"""Memory-only audio processing for a measured, separately selected local speech profile."""
import hmac,io,json,os,pathlib,threading,time,urllib.request,urllib.parse
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

class Engine:
    def __init__(self,config,models):
        self.config=config;self.models=pathlib.Path(models);self.stt_lock=threading.Lock();self.tts_lock=threading.Lock()
        if config.get('selected') is not True:raise RuntimeError('Select a measured speech profile before starting speech')
        from faster_whisper import WhisperModel
        from faster_whisper.utils import download_model
        import onnxruntime as ort
        from kokoro_onnx import Kokoro
        model=download_model(config['stt_model'],cache_dir=str(self.models/'whisper'),local_files_only=True)
        self.whisper=WhisperModel(model,device=config['stt_device'],compute_type=config['stt_compute_type'],
          cpu_threads=config['stt_threads'],num_workers=1,local_files_only=True)
        options=ort.SessionOptions();options.intra_op_num_threads=config['tts_threads'];options.inter_op_num_threads=1
        session=ort.InferenceSession(str(self.models/'kokoro/kokoro-v1.0.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        self.kokoro=Kokoro.from_session(session,str(self.models/'kokoro/voices-v1.0.bin'))

    def transcribe(self,data):
        from faster_whisper.audio import decode_audio
        from faster_whisper.vad import get_speech_timestamps,VadOptions
        start=time.monotonic()
        with self.stt_lock:
            audio=decode_audio(io.BytesIO(data),sampling_rate=16000)
            if len(audio)>16000*30:raise ValueError('Utterance exceeds 30 seconds')
            spans=get_speech_timestamps(audio,VadOptions(min_silence_duration_ms=200))
            if not spans:return {'text':'','vad_end_seconds':None,'processing_seconds':time.monotonic()-start}
            segments,_=self.whisper.transcribe(audio,language='en',vad_filter=True,
              vad_parameters={'min_silence_duration_ms':200},beam_size=1,condition_on_previous_text=False)
            text=' '.join(segment.text.strip() for segment in segments)
            end=spans[-1]['end']/16000
            # No audio file, logging, transcription dataset or waveform cache is created.
            return {'text':text,'vad_end_seconds':end,'audio_seconds':len(audio)/16000,'processing_seconds':time.monotonic()-start}

    def pcm48(self,frames):
        import av
        resampler=av.AudioResampler(format='s16',layout='stereo',rate=48000)
        result=[]
        for frame in frames:
            for output in resampler.resample(frame):result.append(bytes(output.planes[0])[:output.samples*4])
        for output in resampler.resample(None):result.append(bytes(output.planes[0])[:output.samples*4])
        return b''.join(result)

    def synthesize(self,text):
        import av,numpy as np
        with self.tts_lock:
            try:
                audio,rate=self.kokoro.create(text,voice=self.config['tts_voice'],speed=1.0,lang='en-gb')
                frame=av.AudioFrame.from_ndarray(np.asarray(audio,dtype=np.float32).reshape(1,-1),format='flt',layout='mono')
                frame.sample_rate=rate
                return self.pcm48([frame]),'kokoro'
            except Exception:
                url=os.environ.get('PIPER_FALLBACK_URL','');key=os.environ.get('PIPER_API_KEY','')
                if not url or urllib.parse.urlparse(url).hostname not in ('grevmind-voice-api','127.0.0.1','localhost') or not key:raise
                payload={'model':'tts-1','input':text,'voice':'alloy','response_format':'mp3'}
                request=urllib.request.Request(url,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
                with urllib.request.urlopen(request,timeout=15) as response:data=response.read(8*1024*1024)
                with av.open(io.BytesIO(data)) as audio:return self.pcm48(audio.decode(audio=0)),'piper-fallback'

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def reply(self,status,data,kind='application/json',headers=None):
        raw=json.dumps(data).encode() if kind=='application/json' else data
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        for key,value in (headers or {}).items():self.send_header(key,str(value))
        self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/health':return self.reply(200,{'ready':True,'raw_audio_storage':False})
        return self.reply(404,{'error':'Not found'})
    def do_POST(self):
        self.connection.settimeout(30)
        key=os.environ.get('DISCORD_API_KEY','')
        if len(key)<32 or not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+key):return self.reply(401,{'error':'Unauthorized'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=8*1024*1024:raise ValueError('Request limit')
            body=self.rfile.read(length)
            if self.path=='/transcribe':return self.reply(200,self.server.engine.transcribe(body))
            if self.path=='/synthesize':
                payload=json.loads(body);text=payload.get('text')
                if not isinstance(text,str) or not 0<len(text)<=4096:raise ValueError('Invalid sentence')
                start=time.monotonic();pcm,engine=self.server.engine.synthesize(text)
                return self.reply(200,pcm,'audio/pcm;rate=48000;channels=2;encoding=s16le',
                  {'X-Speech-Engine':engine,'X-Generation-Seconds':round(time.monotonic()-start,4)})
            return self.reply(404,{'error':'Not found'})
        except (ValueError,KeyError,TypeError):return self.reply(400,{'error':'Invalid audio request'})
        except (BrokenPipeError,ConnectionResetError):self.close_connection=True
        except Exception:return self.reply(503,{'error':'Local speech processing failed'})

def main():
    os.umask(0o077)
    config=json.loads(pathlib.Path(os.environ.get('SPEECH_CONFIG','/app/config/speech.json')).read_text())
    server=ThreadingHTTPServer(('0.0.0.0',8001),Handler)
    server.engine=Engine(config,os.environ.get('SPEECH_MODELS','/models'))
    server.serve_forever()

if __name__=='__main__':main()
