"""Bounded public HTTP(S), with DNS resolved once and the connection pinned to it."""
import concurrent.futures,http.client,ipaddress,json,os,socket,ssl,subprocess,sys,threading,time,urllib.parse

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
            connection.request('GET',target,headers={'Host':'['+host+']' if ':' in host else host,'User-Agent':'GrevMindResearch/1.0','Accept':'text/html,text/plain','Accept-Encoding':'identity','Connection':'close'})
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

def read_page(url,deadline=None,extractor=None,letters=2500):
    deadline=deadline or time.monotonic()+12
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
    return {'url':final,'text':text[:letters],'truncated':len(text)>letters,'untrusted':True,**metadata}
