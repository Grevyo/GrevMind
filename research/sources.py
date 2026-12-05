"""Source policy is selected by a structured tool argument, never question keywords."""
import datetime,email.utils,json,pathlib,urllib.parse

REGISTRY=json.loads(pathlib.Path(__file__).with_name('publishers.json').read_text())
UTC=datetime.timezone.utc
def hosted(host,domain):return host==domain or host.endswith('.'+domain)

def dated_path(parts):
    return any(len(part)==4 and part.isdecimal() and len(parts)>index+3 and parts[index+2].isdecimal()
               for index,part in enumerate(parts))

def publisher(url):
    try:
        parsed=urllib.parse.urlsplit(url);host=(parsed.hostname or '').lower();path=parsed.path;parts=[part for part in path.split('/') if part]
        if parsed.scheme not in ('http','https') or parsed.username is not None or parsed.password is not None or parsed.port not in (None,443 if parsed.scheme=='https' else 80):return None
    except ValueError:return None
    for item in REGISTRY['publishers']:
        if not any(hosted(host,domain) for domain in item['domains']):continue
        profile=item['profile']
        article=((path.startswith(('/news/articles/','/news/live/')) and len(parts)>=3 or path.startswith('/sport/') and ('/articles/' in path or '/live/' in path)) if profile=='bbc' else
                 path.startswith('/article/') and len(parts)>=2 if profile=='ap' else
                 path.startswith('/story/') and len(parts)>=2 if profile=='sky' else
                 path.startswith('/content/') and len(parts)>=2 if profile=='ft' else
                 path.startswith('/news/') and path.endswith('.html') if profile=='independent' else
                 len(parts)>=3 and parts[0]=='news' and len(parts[1])==10 if profile=='itv' else
                 len(parts)>=3 and parts[0] in ('world','business','technology','legal','sports','markets','sustainability') if profile=='reuters' else
                 dated_path(parts) if profile=='dated' else False)
        if article:return {'publisher_id':item['id'],'publisher':item['name'],'source_class':'newsroom_article','live_updates':'/live/' in path}
        return None
    for domain in ('gov.uk','police.uk','nhs.uk'):
        if hosted(host,domain) and '/news/' in path:return {'publisher_id':'official:'+domain,'publisher':host,'source_class':'official_statement','live_updates':False}
    return None

def timestamp(value):
    if not isinstance(value,str) or len(value)>100:return None
    try:result=datetime.datetime.fromisoformat(value.strip().replace('Z','+00:00'))
    except ValueError:
        try:result=email.utils.parsedate_to_datetime(value)
        except (ValueError,TypeError,IndexError):return None
    try:return result.replace(tzinfo=UTC) if result.tzinfo is None else result.astimezone(UTC)
    except (ValueError,OverflowError):return None

def dates(source,window,now=None):
    now=now or datetime.datetime.now(UTC)
    published=timestamp(source.get('page_published_at')) or timestamp(source.get('feed_published_at')) or timestamp(source.get('search_published_at'))
    updated=timestamp(source.get('page_updated_at'))
    effective=max(item for item in (published,updated) if item is not None) if published or updated else None
    basis='page_metadata' if timestamp(source.get('page_published_at')) or updated else 'publisher_feed' if timestamp(source.get('feed_published_at')) else 'search_metadata' if published else 'unknown'
    freshness='unknown'
    if effective:
        days={'day':1,'month':31,'year':366}.get(window)
        freshness='future_date' if effective>now+datetime.timedelta(hours=6) else 'out_of_window' if days and effective<now-datetime.timedelta(days=days) else 'within_requested_window'
    return {'published_at':published.isoformat() if published else None,'updated_at':updated.isoformat() if updated else None,'date_basis':basis,'freshness':freshness}

def canonical(url):
    value=urllib.parse.urlsplit(url)
    query=urllib.parse.urlencode([(key,text) for key,text in urllib.parse.parse_qsl(value.query) if not key.lower().startswith('utm_') and key.lower() not in ('gclid','fbclid','at_medium','at_campaign')])
    return urllib.parse.urlunsplit((value.scheme,(value.netloc or '').lower(),value.path.rstrip('/'),query,''))

def geography(source):
    """Only explicit publisher sections establish scope; a .co.uk host does not."""
    path=urllib.parse.urlsplit(source['url']).path;identity=source.get('publisher_id')
    if identity=='guardian':
        if path.startswith(('/uk-news/','/politics/')):return 'GB'
        if path.startswith(('/australia-news/','/us-news/')):return 'other'
    if identity=='reuters':
        if path.startswith('/world/uk/'):return 'GB'
        if path.startswith(('/world/us/','/world/china/','/world/india/','/world/asia-pacific/')):return 'other'
    section=str(source.get('reported_section','')).strip().lower()
    if section in ('uk','uk news','united kingdom','england','scotland','wales','northern ireland','uk politics'):return 'GB'
    if section in ('australia','australia news','us news','united states','china','india'):return 'other'
    if source.get('feed_url') in ('https://feeds.bbci.co.uk/news/uk/rss.xml','https://www.theguardian.com/uk-news/rss'):return 'GB'
    return 'unknown'

def candidates(results,purpose,window,now=None,region='any',trusted_feed=False):
    accepted=[];seen=set();excluded=0
    for rank,result in enumerate(results[:80]):
        if not isinstance(result,dict):excluded+=1;continue
        url=result.get('url')
        if not isinstance(url,str):excluded+=1;continue
        try:key=canonical(url)
        except ValueError:excluded+=1;continue
        if key in seen:excluded+=1;continue
        identity=publisher(url) if purpose=='news' else {}
        if purpose=='news' and (identity is None or identity.get('source_class')!='newsroom_article'):excluded+=1;continue
        source={'url':url,'title':str(result.get('title',''))[:160],'snippet':str(result.get('content',''))[:600],
                'search_published_at':result.get('publishedDate'),'untrusted':True,'page_read':False,'search_rank':rank,**identity}
        if trusted_feed:
            source.update(feed_url=result.get('feed_url'),feed_published_at=result.get('feed_published_at'),discovery='publisher_feed')
        source['geographic_scope']=geography(source) if purpose=='news' else 'unknown'
        if purpose=='news' and region=='GB' and source['geographic_scope']=='other':excluded+=1;continue
        source.update(dates(source,window,now))
        if purpose=='news' and (source['freshness']=='future_date' or source['freshness']=='out_of_window' and not source.get('live_updates')):excluded+=1;continue
        seen.add(key);accepted.append(source)
    if purpose=='news':accepted.sort(key=lambda item:(region=='GB' and item['geographic_scope']!='GB',item['freshness']!='within_requested_window',item['search_rank']))
    return accepted,excluded
