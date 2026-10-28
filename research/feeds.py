"""Fixed publisher UK feeds for broad headlines; never substitutes for a topic query."""
import concurrent.futures,time,urllib.parse,xml.parsers.expat
from .fetch import FetchError,fetch

FEEDS=('https://feeds.bbci.co.uk/news/uk/rss.xml','https://www.theguardian.com/uk-news/rss')
MIMES=('text/xml','application/xml','application/rss+xml')

def parse(raw,url):
    if url not in FEEDS or len(raw)>1_000_000:raise FetchError('Invalid publisher feed')
    parser=xml.parsers.expat.ParserCreate();items=[];stack=[];item=None;field=None
    def forbidden(*args):raise FetchError('Feed declarations and entities are not allowed')
    def start(name,attrs):
        nonlocal item,field
        name=name.split(':')[-1];stack.append(name)
        if len(stack)>24:raise FetchError('Feed nesting limit')
        if name=='item' and item is None:item={}
        if item is not None and name in ('title','link','description','pubDate'):field=name;item.setdefault(name,'')
    def data(value):
        if item is not None and field:item[field]=(item[field]+value)[:2000]
    def end(name):
        nonlocal item,field
        name=name.split(':')[-1]
        if name=='item' and item is not None:
            if len(items)<40:items.append({'url':item.get('link','').strip(),'title':item.get('title','').strip()[:160],
              'content':item.get('description','').strip()[:600],'feed_published_at':item.get('pubDate','').strip()[:100],'feed_url':url})
            item=None
        if name==field:field=None
        stack.pop()
    parser.StartDoctypeDeclHandler=forbidden;parser.EntityDeclHandler=forbidden;parser.ExternalEntityRefHandler=forbidden
    parser.StartElementHandler=start;parser.EndElementHandler=end;parser.CharacterDataHandler=data
    try:parser.Parse(raw,True)
    except xml.parsers.expat.ExpatError as error:raise FetchError('Malformed publisher feed') from error
    return items

def headlines(deadline):
    def read(url):
        try:
            final,raw,mime=fetch(url,min(deadline,time.monotonic()+6),allowed_mimes=MIMES)
            if urllib.parse.urlsplit(final).hostname!=urllib.parse.urlsplit(url).hostname:raise FetchError('Publisher feed redirected to another host')
            items=parse(raw,url)
            return items,{'source':'publisher_feed','url':url,'items':len(items),'ok':True}
        except (OSError,ValueError):return [],{'source':'publisher_feed','url':url,'items':0,'ok':False,'error':'Publisher feed unavailable or rejected'}
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(read,FEEDS))
    return [item for items,_ in results for item in items],[attempt for _,attempt in results]
