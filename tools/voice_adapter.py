#!/usr/bin/env python3
"""Authenticated OpenAI-style TTS adapter; Piper is the replaceable speech backend."""
import hmac,io,json,os,socket,subprocess,threading,wave
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
KEY=os.environ["TTS_API_KEY"]
if len(KEY)<32:raise RuntimeError("A strong speech API key is required")
LIMIT=threading.BoundedSemaphore(1)
def synthesize(text):
    with socket.create_connection(("grevmind-piper",10200),timeout=10) as sock:
        sock.settimeout(60)
        sock.sendall(json.dumps({"type":"synthesize","data":{"text":text}}).encode()+b"\n")
        f=sock.makefile("rb"); audio=bytearray();fmt=None;finished=False
        def exact(n):
            out=bytearray()
            while len(out)<n:
                b=f.read(n-len(out))
                if not b:raise RuntimeError("Truncated speech response")
                out.extend(b)
            return bytes(out)
        for _ in range(10000):
            line=f.readline(65537)
            if not line or len(line)>65536:raise RuntimeError("Invalid speech response")
            h=json.loads(line);data=h.get("data",{})
            n=int(h.get("data_length",0));p=int(h.get("payload_length",0))
            if not 0<=n<=65536 or not 0<=p<=10_000_000:raise RuntimeError("Speech response exceeds limit")
            if n:data.update(json.loads(exact(n)))
            payload=exact(p) if p else b""
            if h["type"]=="audio-start":fmt=data
            elif h["type"]=="audio-chunk":
                audio.extend(payload)
                if len(audio)>32_000_000:raise RuntimeError("Speech exceeds size limit")
            elif h["type"]=="audio-stop":finished=True;break
            elif h["type"]=="error":raise RuntimeError("Speech engine error")
        if not finished or not fmt or not audio:raise RuntimeError("Incomplete speech")
        out=io.BytesIO()
        with wave.open(out,"wb") as wav:
            wav.setnchannels(fmt["channels"]);wav.setsampwidth(fmt["width"]);wav.setframerate(fmt["rate"]);wav.writeframes(audio)
        return out.getvalue()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass  # Never log text or authentication headers.
    def reply(self,status,data,kind="application/json"):
        if not isinstance(data,bytes):data=json.dumps(data).encode()
        self.send_response(status);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store");self.end_headers();self.wfile.write(data)
    def authorized(self):
        return hmac.compare_digest(self.headers.get("Authorization",""),"Bearer "+KEY)
    def do_GET(self):
        if self.path=="/health":return self.reply(200,{"status":"ok","engine":"piper"})
        if not self.authorized():return self.reply(401,{"error":"Unauthorized"})
        if self.path=="/v1/models":return self.reply(200,{"object":"list","data":[{"id":"piper","object":"model"}]})
        if self.path=="/v1/audio/voices":return self.reply(200,{"voices":[{"id":"alan","name":"Alan (British English)"}]})
        self.reply(404,{"error":"Not found"})
    def do_POST(self):
        self.connection.settimeout(15)
        if not self.authorized():return self.reply(401,{"error":"Unauthorized"})
        if self.path!="/v1/audio/speech":return self.reply(404,{"error":"Not found"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if not 0<n<=65536:raise ValueError()
            data=json.loads(self.rfile.read(n));text=data.get("input")
            if not isinstance(text,str) or not text.strip() or len(text)>4000:raise ValueError()
            fmt=data.get("response_format","mp3")
            if fmt not in ("mp3","wav"):raise ValueError()
            if data.get("model","piper") not in ("piper","tts-1"):raise ValueError()
            if data.get("voice","alan") not in ("alan","alloy","en_GB-alan-medium"):raise ValueError()
        except (ValueError,TypeError,AttributeError,socket.timeout):
            return self.reply(400,{"error":"Provide up to 4000 text characters, model piper, voice alan, and mp3 or wav format"})
        if not LIMIT.acquire(blocking=False):return self.reply(429,{"error":"Speech engine busy"})
        try:
            audio=synthesize(text)
            if fmt=="mp3":
                audio=subprocess.run(["ffmpeg","-nostdin","-v","error","-i","pipe:0","-f","mp3","pipe:1"],input=audio,capture_output=True,timeout=30,check=True).stdout
            self.reply(200,audio,"audio/wav" if fmt=="wav" else "audio/mpeg")
        except (OSError,RuntimeError,ValueError,KeyError,subprocess.SubprocessError):
            self.reply(502,{"error":"Speech generation failed"})
        finally:LIMIT.release()
if __name__=="__main__":
    ThreadingHTTPServer(("0.0.0.0",8000),Handler).serve_forever()
