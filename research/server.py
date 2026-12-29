"""Private authenticated SearXNG/page broker; no host files, shell or AI provider."""
import collections,datetime,hmac,json,os,threading,time,urllib.parse,urllib.request
from zoneinfo import ZoneInfo
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from .fetch import FetchError,find_news,read_page,read_picture,split_url,resolve_public
from .sources import REGISTRY,candidates,canonical,dates,geography,publisher
from .feeds import headlines

SEARCH_URL='http://search:8080'
NEWS_QUERY_SCOPE='(site:bbc.co.uk OR site:theguardian.com OR site:news.sky.com OR site:itv.com/news OR site:reuters.com OR site:apnews.com)'
UK_QUERY_SCOPE='(site:bbc.co.uk/news/articles OR site:theguardian.com/uk-news OR site:theguardian.com/politics OR site:news.sky.com/story OR site:itv.com/news OR site:reuters.com/world/uk)'
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
SEARCH_OPENER=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

def validate(name,arguments):
    key={'web_search':'query','find_news':'query','read_page':'url','read_picture':'url'}.get(name)
    allowed={'query','purpose','time_range','region','news_scope'} if name=='web_search' else {'query','safe'} if name=='find_news' else {'url','letters'} if name=='read_page' else {'url'}
    if not key or not isinstance(arguments,dict) or key not in arguments or set(arguments)-allowed:raise ValueError('Unsupported research request')
    value=arguments[key]
    if not isinstance(value,str) or not value.strip() or len(value)>(240 if key=='query' else 2048):raise ValueError('Research argument exceeds its limit')
    if key=='query' and any(ord(c)<32 for c in value):raise ValueError('Invalid search query')
    if key=='query':
        if arguments.get('purpose','general') not in ('general','news'):raise ValueError('Invalid search purpose')
        if arguments.get('time_range','any') not in ('any','day','month','year'):raise ValueError('Invalid search time range')
        if arguments.get('region','any') not in ('GB','any'):raise ValueError('Unsupported news region')
        if arguments.get('news_scope','topic') not in ('topic','headlines'):raise ValueError('Unsupported news scope')
        if any(token.startswith(('!',':')) for token in value.split()):raise ValueError('Search engine/category modifiers are not supported')
    if key=='url':
        split_url(value);letters=arguments.get('letters',2500)
        if type(letters) is not int or not 200<=letters<=8000:raise ValueError('Page length is out of range')
    return key,value

def search_json(query,category,window,timeout):
    params={'q':query,'format':'json','language':'en-GB','categories':category}
    if window!='any':params['time_range']=window
    # Fixed application endpoint; redirects and system proxies are disabled.
    endpoint=SEARCH_URL+'/search?'+urllib.parse.urlencode(params)
    request=urllib.request.Request(endpoint,headers={'Accept':'application/json'})
    with SEARCH_OPENER.open(request,timeout=timeout) as response:
        raw=response.read(500_001)
        if len(raw)>500_000:raise FetchError('Search response exceeds byte limit')
        data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get('results'),list):raise FetchError('Search response has no result list')
    return data

def research(name,arguments):
    key,value=validate(name,arguments)
    if name=='read_page':return {'ok':True,'sources':[read_page(value,letters=arguments.get('letters',2500))]}
    if name=='find_news':return {'ok':True,'sources':find_news(value,arguments.get('safe') is True)}
    if name=='read_picture':return {'ok':True,'sources':[read_picture(value)]}
    purpose=arguments.get('purpose','general');window=arguments.get('time_range','day' if purpose=='news' else 'any');region=arguments.get('region','any')
    deadline=time.monotonic()+28;results=[];attempts=[];feed_pool=[];feed_excluded=0
    briefing=purpose=='news' and region=='GB' and arguments.get('news_scope')=='headlines'
    if briefing:
        feed_items,feed_attempts=headlines(min(deadline,time.monotonic()+7));attempts.extend(feed_attempts)
        feed_pool,feed_excluded=candidates(feed_items,purpose,window,region=region,trusted_feed=True)
    categories=() if len({source['publisher_id'] for source in feed_pool})>=2 else ('news','general') if purpose=='news' else ('general',)
    for category in categories:
        try:
            query=value
            if purpose=='news':
                if region=='GB':query+=' United Kingdom'
                if window=='day':
                    today=datetime.datetime.now(ZoneInfo('Europe/London')).date()
                    query+=' '+today.isoformat() # Retrieval hint only; page dates still enforce the rolling window.
                if category=='general':query+=' '+(UK_QUERY_SCOPE if region=='GB' else NEWS_QUERY_SCOPE)
            data=search_json(query,category,window,min(8,max(.1,deadline-time.monotonic())))
            results.extend(data['results'][:40]);attempts.append({'category':category,'query':query,'results':len(data['results']),'engine_errors':data.get('unresponsive_engines',[])})
        except (OSError,ValueError):
            attempts.append({'category':category,'results':0,'request_failed':True})
        pool,excluded=candidates(results,purpose,window,region=region)
        if purpose!='news' or len({source['publisher_id'] for source in pool})>=3 and (region!='GB' or sum(source['geographic_scope']=='GB' for source in pool)>=2):break
    pool,excluded=candidates(results,purpose,window,region=region);pool=feed_pool+pool;excluded+=feed_excluded
    # Take one from each available publisher first, then a second article when a
    # broad briefing has only two publishers. Duplicate publishers never inflate coverage.
    if briefing:
        first=[];rest=[];seen=set();urls=set()
        for source in pool:
            key=canonical(source['url'])
            if key in urls:continue
            urls.add(key)
            (rest if source['publisher_id'] in seen else first).append(source);seen.add(source['publisher_id'])
        pool=first+rest
    collected=[];read_count=0;page_attempts=0;seen_publishers=set();publisher_counts=collections.Counter();page_deadline=min(deadline,time.monotonic()+12)
    for source in pool:
        if time.monotonic()>=deadline or len(collected)>=6:break
        if purpose=='news' and publisher_counts[source['publisher_id']] >= (2 if briefing else 1):continue
        url=source['url']
        try:
            parsed,host,port=split_url(url);resolve_public(host,port,min(2,max(.1,deadline-time.monotonic())))
        except ValueError:continue
        if read_count<2 and page_attempts<4 and time.monotonic()<page_deadline:
            page_attempts+=1
            try:
                page=read_page(url,page_deadline)
                final_identity=publisher(page['url']) if purpose=='news' else {}
                if purpose=='news' and (final_identity is None or final_identity.get('source_class')!='newsroom_article'):raise FetchError('Redirect left the configured publisher article paths')
                if purpose=='news' and publisher_counts[final_identity['publisher_id']] >= (2 if briefing else 1):continue
                if len(page.get('text','').strip())<160:raise FetchError('Readable excerpt is too short; snippet only')
                source.update(page);source.update(final_identity);source['page_read']=True
            except (ValueError,OSError) as error:source['page_read_error']=str(error)[:180] if isinstance(error,FetchError) else 'Page unavailable; snippet only'
        source.update(dates(source,window))
        if purpose=='news':
            source['geographic_scope']=geography(source)
            if region=='GB' and source['geographic_scope']=='other':continue
        if purpose=='news' and source['freshness'] in ('out_of_window','future_date'):continue
        if source['page_read']:read_count+=1
        collected.append(source)
        if purpose=='news':seen_publishers.add(source['publisher_id']);publisher_counts[source['publisher_id']]+=1
        if purpose!='news' and len(collected)==3:break
    if purpose=='news':collected.sort(key=lambda source:(not source['page_read'],region=='GB' and source['geographic_scope']!='GB',source['freshness']!='within_requested_window',source['search_rank']))
    sources=collected[:3]
    coverage={'purpose':purpose,'time_range':window,'region_requested':region,'publisher_policy_version':REGISTRY['version'] if purpose=='news' else None,
              'publisher_count':len({source.get('publisher_id') for source in sources}) if purpose=='news' else None,
              'read_excerpt_count':sum(source['page_read'] for source in sources),'undated_count':sum(source['freshness']=='unknown' for source in sources),
              'geographic_scope_unconfirmed':sum(source.get('geographic_scope')=='unknown' for source in sources) if purpose=='news' and region=='GB' else None,
              'excluded_results':excluded,'fallback_used':any(item.get('category')=='general' for item in attempts) and purpose=='news','discovery':'publisher_feeds' if feed_pool else 'search','search_attempts':attempts}
    if not sources:return {'ok':False,'error':'No eligible news articles were retrieved' if purpose=='news' else 'Search returned no usable sources','sources':[],'coverage':coverage}
    return {'ok':True,'sources':sources,'coverage':coverage}

SLOTS=threading.BoundedSemaphore(2);RECENT=collections.deque();PICTURED=collections.deque();FOUND=collections.deque();RATE_LOCK=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def reply(self,status,data):
        raw=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
    def do_GET(self):
        if self.path=='/health':return self.reply(200,{'status':'ok','search_generation_checked':False,'publisher_policy_version':REGISTRY['version']})
        self.reply(404,{'error':'Not found'})
    def do_POST(self):
        self.connection.settimeout(5)
        if self.path!='/tool':return self.reply(404,{'error':'Not found'})
        if not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+os.environ['RESEARCH_API_KEY']).encode()):return self.reply(401,{'error':'Unauthorized'})
        if not SLOTS.acquire(blocking=False):return self.reply(429,{'error':'Research is busy'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=4096:raise ValueError('Research input size limit')
            data=json.loads(self.rfile.read(length))
            if not isinstance(data,dict) or set(data)!={'tool','arguments'}:raise ValueError('Invalid research request')
            # Finding news, and a story's picture, don't use up what the house's questions and the articles have.
            recent,most={'read_picture':(PICTURED,40),'find_news':(FOUND,90)}.get(data['tool'],(RECENT,20)) if isinstance(data.get('tool'),str) else (RECENT,20)
            with RATE_LOCK:
                now=time.monotonic()
                while recent and recent[0]<now-60:recent.popleft()
                if len(recent)>=most:return self.reply(429,{'error':'Research rate limit'})
                recent.append(now)
            result=research(data['tool'],data['arguments']);self.reply(200,result)
        except (ValueError,OSError,KeyError,TypeError) as error:
            self.reply(200,{'ok':False,'error':str(error)[:160] if isinstance(error,FetchError) else 'Research service failed or rejected the request','sources':[]})
        finally:SLOTS.release()

def main():
    if len(os.environ.get('RESEARCH_API_KEY',''))<32:raise SystemExit('Private research key required')
    ThreadingHTTPServer(('0.0.0.0',8003),Handler).serve_forever()
if __name__=='__main__':main()
