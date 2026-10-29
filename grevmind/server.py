"""OpenAI-compatible delivery layer; web and Discord use this exact core."""
import hmac,json,os,pathlib,time,uuid
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .core import Core

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*args):pass
    def write_json(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status)
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(raw)
    def source(self):
        auth=self.headers.get('Authorization','')
        for key,source in (('WEB_API_KEY','web'),('DISCORD_API_KEY','discord-text')):
            value=os.environ.get(key,'')
            if len(value)>=32 and hmac.compare_digest(auth,'Bearer '+value):
                return 'discord-voice' if source=='discord-text' and self.headers.get('X-GrevMind-Input')=='voice' else source
        return None
    def do_GET(self):
        if self.path=='/health':return self.write_json(200,{'status':'ok','generation_checked':False})
        if not self.source():return self.write_json(401,{'error':'Unauthorized'})
        if self.path=='/v1/models':return self.write_json(200,{'object':'list','data':[dict(model,object='model',owned_by='GrevMind') for model in self.server.core.models(self.source())]})
        return self.write_json(404,{'error':'Not found'})
    def do_POST(self):
        self.connection.settimeout(30)
        source=self.source()
        if not source:return self.write_json(401,{'error':'Unauthorized'})
        if self.path not in ('/v1/chat/completions','/v1/discord/event','/v1/discord/delivered'):return self.write_json(404,{'error':'Not found'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=2_000_000:raise ValueError('Request size limit')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict):raise ValueError('Expected request object')
            if self.path.startswith('/v1/discord/'):
                if not source.startswith('discord'):return self.write_json(403,{'error':'Discord adapter required'})
                operation=self.server.core.observe if self.path.endswith('/event') else self.server.core.delivered
                return self.write_json(200,operation(data,source))
            if source.startswith('discord') and isinstance(data.get('event_id'),str):
                data['messages']=self.server.core.public_turns(data['event_id'])
                decision=self.server.core.public.decision(data['event_id'])
                if decision not in ('direct','consider'):return self.write_json(403,{'error':'This public input does not request a reply'})
                data['optional_interjection']=decision=='consider'
            if data.get('model') not in {model['id'] for model in self.server.core.models(source)}:raise ValueError('Select a GrevMind model')
            # Validate before SSE headers; ignore caller tool declarations entirely.
            from .history import turns,override
            from .research import selection
            selection(override(turns(data.get('messages')))[1])
        except PermissionError:return self.write_json(403,{'error':'Conversation scope denied'})
        except (ValueError,KeyError,TypeError):return self.write_json(400,{'error':'Invalid text conversation'})
        profile='';owner=os.environ.get('PRIMARY_USER_ID','')
        if source=='web' and owner and self.headers.get('X-OpenWebUI-User-Id')==owner:
            path=pathlib.Path(os.environ.get('PRIVATE_PROFILE','/private/web-profile.md'))
            if path.exists():profile=path.read_text(encoding='utf-8')
        stream=bool(data.get('stream'));identifier='chatcmpl-'+uuid.uuid4().hex;created=int(time.time())
        def event(content=None,finish=None):
            return {'id':identifier,'object':'chat.completion.chunk','created':created,'model':'grevmind',
              'choices':[{'index':0,'delta':dict({'content':content},**({'grevmind_phase':content.phase} if getattr(content,'phase',None) else {})) if content is not None else {},'finish_reason':finish}]}
        try:
            if stream:
                self.send_response(200);self.send_header('Content-Type','text/event-stream')
                self.send_header('Cache-Control','no-cache');self.send_header('Connection','close')
                self.send_header('X-Accel-Buffering','no');self.end_headers()
            answer=[]
            for text in self.server.core.respond(data['messages'],source,profile,voice=source=='discord-voice',optional=source.startswith('discord') and data.get('optional_interjection') is True,event_id=data.get('event_id') if source.startswith('discord') else None,route=data['model']):
                if getattr(text,'phase',None)=='keepalive':
                    if stream:self.wfile.write(b': keepalive\n\n');self.wfile.flush()
                    continue
                if stream:
                    self.wfile.write(('data: '+json.dumps(event(text))+'\n\n').encode());self.wfile.flush()
                else:answer.append(text)
            if stream:
                self.wfile.write(('data: '+json.dumps(event(finish='stop'))+'\n\ndata: [DONE]\n\n').encode())
                self.wfile.flush();self.close_connection=True
            else:self.write_json(200,{'id':identifier,'object':'chat.completion','created':created,'model':'grevmind',
              'choices':[{'index':0,'message':{'role':'assistant','content':''.join(answer)},'finish_reason':'stop'}]})
        except (BrokenPipeError,ConnectionResetError):self.close_connection=True

def main():
    os.umask(0o077)
    if any(len(os.environ.get(key,''))<32 for key in ('WEB_API_KEY','DISCORD_API_KEY')):
        raise SystemExit('Two separate strong adapter keys are required')
    server=ThreadingHTTPServer(('0.0.0.0',8000),Handler)
    server.core=Core(os.environ.get('CONFIG_DIR','/app/config'),os.environ.get('STATE_DIR','/state'))
    server.serve_forever()

if __name__=='__main__':main()
