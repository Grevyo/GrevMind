"""Bounded public HTTP(S), with DNS resolved once and the connection pinned to it."""
import base64,concurrent.futures,html.parser,http.client,ipaddress,json,os,re,socket,ssl,subprocess,sys,threading,time,urllib.parse

MAX_BYTES=1_000_000
DNS=concurrent.futures.ThreadPoolExecutor(max_workers=4,thread_name_prefix='public-dns')
DNS_SLOTS=__import__('threading').BoundedSemaphore(4)
class FetchError(ValueError):pass

def split_url(url):
    if not isinstance(url,str) or not 1<=len(url)<=2048 or any(ord(c)<33 or ord(c)==127 for c in url):raise FetchError('Invalid public URL')
    try:
        parsed=urllib.parse.urlsplit(url)
        if parsed.scheme not in ('http','https') or parsed.username is not None or parsed.password is not None or not parsed.hostname:raise FetchError('Only public HTTP(S) URLs without credentials are allowed')
        host=parsed.hostname.encode('idna').decode('ascii').lower()
        if '%' in host or host.endswith('.') or host in ('localhost','localhost.localdomain') or host.endswith(('.localhost','.local','.internal')):raise FetchError('Local hostnames are blocked')
        port=parsed.port or (443 if parsed.scheme=='https' else 80)
        if port!=(443 if parsed.scheme=='https' else 80):raise FetchError('Only standard HTTP(S) ports are allowed')
    except (ValueError,UnicodeError) as error:raise FetchError('Invalid public URL') from error
    return parsed,host,port

def public_ip(value):
    address=ipaddress.ip_address(value)
    if isinstance(address,ipaddress.IPv6Address) and address.ipv4_mapped:address=address.ipv4_mapped
    return address.is_global and not(address.is_multicast or address.is_reserved or address.is_unspecified)

def resolve_public(host,port,timeout=2):
    if not DNS_SLOTS.acquire(blocking=False):raise FetchError('DNS resolver is busy')
    try:future=DNS.submit(socket.getaddrinfo,host,port,0,socket.SOCK_STREAM)
    except Exception:DNS_SLOTS.release();raise
    future.add_done_callback(lambda _:DNS_SLOTS.release())
    try:records=future.result(timeout=timeout)
    except (TimeoutError,OSError) as error:future.cancel();raise FetchError('Public DNS lookup failed or timed out') from error
    addresses=list(dict.fromkeys(row[4][0] for row in records))
    if not addresses or any(not public_ip(value) for value in addresses):raise FetchError('Non-public address blocked')
    return addresses

class PinnedHTTP(http.client.HTTPConnection):
    def __init__(self,host,port,address,timeout):super().__init__(host,port,timeout=timeout);self.address=address
    def connect(self):
        if time.monotonic()>=getattr(self,'deadline',float('inf')):raise FetchError('Page deadline exceeded')
        self.sock=socket.create_connection((self.address,self.port),self.timeout);self.transport=self.sock
        if time.monotonic()>=getattr(self,'deadline',float('inf')):self.abort();raise FetchError('Page deadline exceeded')
    def abort(self):
        transport=getattr(self,'transport',None)
        if transport:
            try:transport.shutdown(socket.SHUT_RDWR)
            except OSError:pass
        self.close()

class PinnedHTTPS(PinnedHTTP):
    def connect(self):
        super().connect()
        try:
            self.sock=ssl.create_default_context().wrap_socket(self.sock,server_hostname=self.host,do_handshake_on_connect=False);self.transport=self.sock
            self.sock.do_handshake()
        except Exception:self.sock.close();raise

def fetch(url,deadline=None,allowed_mimes=None):
    deadline=deadline or time.monotonic()+12
    for _ in range(4):
        remaining=deadline-time.monotonic()
        if remaining<=0:raise FetchError('Page deadline exceeded')
        parsed,host,port=split_url(url);addresses=resolve_public(host,port,min(2,remaining))
        connection=(PinnedHTTPS if parsed.scheme=='https' else PinnedHTTP)(host,port,addresses[0],min(4,max(.1,deadline-time.monotonic())))
        connection.deadline=deadline
        timer=threading.Timer(max(.01,deadline-time.monotonic()),getattr(connection,'abort',connection.close));timer.daemon=True;timer.start()
        try:
            target=urllib.parse.urlunsplit(('','',parsed.path or '/',parsed.query,''))
            connection.request('GET',target,headers={'Host':'['+host+']' if ':' in host else host,'User-Agent':'GrevMindResearch/1.0','Accept':','.join(allowed_mimes or ('text/html','text/plain')),'Accept-Encoding':'identity','Connection':'close'})
            response=connection.getresponse()
            if response.status in (301,302,303,307,308):
                location=response.getheader('Location')
                if not location:raise FetchError('Redirect has no destination')
                url=urllib.parse.urljoin(url,location);continue
            if response.status!=200:raise FetchError('Public page returned HTTP '+str(response.status))
            mime=response.getheader('Content-Type','').split(';',1)[0].strip().lower()
            if mime not in (allowed_mimes or ('text/html','text/plain','application/xhtml+xml')):raise FetchError('Response content type is not allowed')
            if response.getheader('Content-Encoding','identity').lower() not in ('','identity'):raise FetchError('Compressed page response rejected')
            length=response.getheader('Content-Length')
            if length and (not length.isdecimal() or int(length)>MAX_BYTES):raise FetchError('Page exceeds byte limit')
            content=bytearray()
            while True:
                remaining=deadline-time.monotonic()
                if remaining<=0:raise FetchError('Page deadline exceeded')
                connection.sock.settimeout(min(2,remaining)) if connection.sock else None
                block=response.read1(min(65536,MAX_BYTES+1-len(content)))
                if not block:break
                content.extend(block)
                if len(content)>MAX_BYTES:raise FetchError('Page exceeds byte limit')
            return url,bytes(content),mime
        except (OSError,http.client.HTTPException) as error:raise FetchError('Public page connection failed or timed out') from error
        finally:timer.cancel();connection.close()
    raise FetchError('Too many redirects')

class Words(html.parser.HTMLParser):
    """The words in a piece of HTML, a paragraph to a line."""
    def __init__(self):super().__init__();self.out=[];self.off=0
    def handle_starttag(self,tag,_):
        if tag in ('script','style'):self.off+=1
        elif tag in ('p','br','li','h2','h3','div'):self.out.append('\n')
    def handle_endtag(self,tag):
        if tag in ('script','style') and self.off:self.off-=1
    def handle_data(self,value):
        if not self.off:self.out.append(value)

MSN=re.compile(r'https://www\.msn\.com/([a-z]{2}-[a-z]{2})/(?:[^?#]*/)?(?:ar|vi)-(AA[A-Za-z0-9]{4,12}|BB[A-Za-z0-9]{4,12})(?:[?#].*)?')
def read_msn(url,locale,item,deadline,letters):
    """MSN's pages are empty until their scripts run. This is the public data those scripts load, which also says where it came from."""
    _,raw,_=fetch(f'https://assets.msn.com/content/view/v2/Detail/{locale}/{item}',deadline,('application/json',))
    try:
        data=json.loads(raw);words=Words();words.feed(str(data.get('body') or ''));words.close()
        pictures=[data.get('thumbnail') or {},*(data.get('imageResources') or [])]
        picture=next((u for u in (str((p.get('image') or p).get('url') or '') for p in pictures if isinstance(p,dict)) if u.startswith('https://')),'')
        origin=str(data.get('sourceHref') or '')
        found={'page_published_at':str(data.get('publishedDateTime') or '')[:100],'page_title':str(data.get('title') or '')[:200],'page_image':picture[:1500],
            'page_origin':origin if origin.startswith('https://') and len(origin)<=1500 else '','page_from':str((data.get('provider') or {}).get('name') or '')[:60]}
    except (ValueError,AttributeError,TypeError,RecursionError) as error:raise FetchError('Page extraction failed') from error
    text='\n'.join(' '.join(line.split()) for line in ''.join(words.out).split('\n') if line.strip())
    return {'url':url,'text':text[:letters],'truncated':len(text)>letters,'untrusted':True,**{k:v for k,v in found.items() if v}}

PICTURES={'image/jpeg':lambda b:b[:3]==b'\xff\xd8\xff','image/png':lambda b:b[:8]==b'\x89PNG\r\n\x1a\n','image/webp':lambda b:b[:4]==b'RIFF' and b[8:12]==b'WEBP'}
def read_picture(url,deadline=None):
    """A page's own picture, as it is. Only the kinds that can't hold a script, by what's really in it."""
    final,raw,_=fetch(url,deadline or time.monotonic()+8,tuple(PICTURES))
    kind=next((mime for mime,is_ in PICTURES.items() if is_(raw)),None)
    if not kind:raise FetchError('That is not a picture')
    return {'url':final,'mime':kind,'data':base64.b64encode(raw).decode()}

def read_page(url,deadline=None,extractor=None,letters=2500):
    deadline=deadline or time.monotonic()+12
    if found:=MSN.fullmatch(url):return read_msn(url,found[1],found[2],deadline,letters)
    final,raw,mime=fetch(url,deadline)
    metadata={}
    if mime=='text/plain':text=raw.decode('utf8',errors='replace')
    else:
        if extractor is None:
            try:
                result=subprocess.run([sys.executable,'-B','-m','research.extract',final],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                  timeout=max(.1,min(5,deadline-time.monotonic())),check=True,env={'PATH':os.environ.get('PATH',''),'LANG':'C.UTF-8','HOME':'/tmp'})
                parsed=json.loads(result.stdout);text=parsed.pop('text');metadata=parsed
                if metadata.get('access_restricted'):raise FetchError('Page metadata declares restricted access; article body was not used')
            except FetchError:raise
            except (subprocess.SubprocessError,ValueError,KeyError):raise FetchError('Page extraction failed or exceeded its time/memory limit')
        else:text=extractor(raw,url=final,include_comments=False,include_tables=False,fast=True) or ''
    if not text.strip():raise FetchError('No readable page text was extracted')
    return {'url':final,'text':text[:letters],'truncated':len(text)>letters,'untrusted':True,**metadata,**({'page_image':urllib.parse.urljoin(final,metadata['page_image'])} if metadata.get('page_image') else {})}
