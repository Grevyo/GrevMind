"""Private authenticated SearXNG/page broker; no host files, shell or AI provider."""
import collections,hmac,json,os,threading,time,urllib.parse,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .fetch import FetchError,read_page,split_url,resolve_public

def validate(name,arguments):
    key={'web_search':'query','read_page':'url'}.get(name)
    if not key or not isinstance(arguments,dict) or set(arguments)!={key}:raise ValueError('Unsupported research request')
    value=arguments[key]
    if not isinstance(value,str) or not value.strip() or len(value)>(240 if key=='query' else 2048):raise ValueError('Research argument exceeds its limit')
    if key=='query' and any(ord(c)<32 for c in value):raise ValueError('Invalid search query')
    if key=='url':split_url(value)
    return key,value

def research(name,arguments):
    key,value=validate(name,arguments)
    if name=='read_page':return {'ok':True,'sources':[read_page(value)]}
    # This endpoint is fixed application configuration, never a model-supplied URL.
    endpoint='http://search:8080/search?'+urllib.parse.urlencode({'q':value,'format':'json','language':'en-GB'})
    request=urllib.request.Request(endpoint,headers={'Accept':'application/json'})
    with urllib.request.urlopen(request,timeout=10) as response:
        raw=response.read(500_001)
        if len(raw)>500_000:raise FetchError('Search response exceeds byte limit')
        data=json.loads(raw)
    sources=[];deadline=time.monotonic()+12
    for result in data.get('results',[])[:8]:
        if time.monotonic()>=deadline:break
        url=result.get('url','')
        try:
            parsed,host,port=split_url(url);resolve_public(host,port,min(2,max(.1,deadline-time.monotonic())))
        except ValueError:continue
        source={'url':url,'title':str(result.get('title',''))[:160],'snippet':str(result.get('content',''))[:600],'untrusted':True,'page_read':False}
        if len(sources)<2:
            try:source.update(read_page(url,deadline));source['page_read']=True
            except (ValueError,OSError):source['page_read_error']='Page unavailable or blocked; snippet only'
        sources.append(source)
        if len(sources)==3:break
    if not sources:raise FetchError('Search returned no usable sources')
    return {'ok':True,'sources':sources,'unresponsive_engine_count':len(data.get('unresponsive_engines',[]))}

SLOTS=threading.BoundedSemaphore(2);RECENT=collections.deque();RATE_LOCK=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/health':return self.reply(200,{'status':'ok','search_generation_checked':False})
        self.reply(404,{'error':'Not found'})
    def do_POST(self):
        self.connection.settimeout(5)
        if self.path!='/tool':return self.reply(404,{'error':'Not found'})
        if not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+os.environ['RESEARCH_API_KEY']).encode()):return self.reply(401,{'error':'Unauthorized'})
        with RATE_LOCK:
            now=time.monotonic()
            while RECENT and RECENT[0]<now-60:RECENT.popleft()
            if len(RECENT)>=20:return self.reply(429,{'error':'Research rate limit'})
            RECENT.append(now)
        if not SLOTS.acquire(blocking=False):return self.reply(429,{'error':'Research is busy'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=4096:raise ValueError('Research input size limit')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict) or set(data)!={'tool','arguments'}:raise ValueError('Invalid research request')
            result=research(data['tool'],data['arguments']);self.reply(200,result)
        except (ValueError,OSError,KeyError,TypeError) as error:
            self.reply(200,{'ok':False,'error':str(error)[:160] if isinstance(error,FetchError) else 'Research service failed or rejected the request','sources':[]})
        finally:SLOTS.release()

def main():
    if len(os.environ.get('RESEARCH_API_KEY',''))<32:raise SystemExit('Private research key required')
    ThreadingHTTPServer(('0.0.0.0',8003),Handler).serve_forever()
if __name__=='__main__':main()
