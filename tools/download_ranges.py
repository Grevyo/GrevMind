"""Resumable bounded parallel HTTP ranges; caller verifies the final SHA256."""
import concurrent.futures,json,os,pathlib,threading,time,urllib.request

def download(url,path,size,workers=8,chunk=32*1024*1024):
    path=pathlib.Path(path);state=path.with_suffix('.ranges.json')
    identity={'url':url,'size':size,'chunk':chunk}
    completed=set();hashes={}
    if state.exists():
        saved=json.loads(state.read_text())
        if any(saved.get(k)!=v for k,v in identity.items()):raise RuntimeError('Resume identity mismatch')
        completed=set(saved['completed'])
        hashes=saved.get('hashes',{})
    elif path.exists():
        # A previous curl partial is a contiguous prefix. Incomplete tail is fetched again.
        completed=set(range(min(path.stat().st_size,size)//chunk))
    import hashlib
    lock=threading.Lock();fd=os.open(path,os.O_RDWR|os.O_CREAT,0o600);os.ftruncate(fd,size)
    # After a reboot, reject checkpointed ranges that contain unwritten holes or changed bytes.
    invalid=[]
    for index in sorted(completed):
        start=index*chunk;length=min(chunk,size-start)
        try:
            if os.lseek(fd,start,os.SEEK_HOLE)<start+length:invalid.append(index);continue
        except (OSError,AttributeError):pass
        block=os.pread(fd,length,start);digest=hashlib.sha256(block).hexdigest()
        if len(block)!=length or (str(index) in hashes and hashes[str(index)]!=digest):invalid.append(index)
        else:hashes[str(index)]=digest
    for index in invalid:completed.discard(index);hashes.pop(str(index),None)
    print('Resume check: '+str(len(completed))+' intact ranges; '+str(len(invalid))+' ranges need fetching',flush=True)
    count=(size+chunk-1)//chunk;last=[-1]
    def save():
        tmp=state.with_suffix('.tmp');tmp.write_text(json.dumps({**identity,'completed':sorted(completed),'hashes':hashes}));tmp.replace(state)
    with lock:save()
    def fetch(index):
        start=index*chunk;end=min(size-1,start+chunk-1)
        for attempt in range(4):
            try:
                request=urllib.request.Request(url,headers={'Range':'bytes='+str(start)+'-'+str(end)})
                with urllib.request.urlopen(request,timeout=90) as response:
                    expected='bytes '+str(start)+'-'+str(end)+'/'+str(size)
                    if response.status!=206 or response.headers.get('Content-Range')!=expected:raise RuntimeError('Server did not honour requested range')
                    data=response.read(end-start+2)
                if len(data)!=end-start+1:raise RuntimeError('Incomplete range')
                written=0
                while written<len(data):written+=os.pwrite(fd,data[written:],start+written)
                with lock:
                    os.fdatasync(fd)
                    hashes[str(index)]=hashlib.sha256(data).hexdigest()
                    completed.add(index);save();percent=len(completed)*100//count//10*10
                    if percent!=last[0]:print('Parallel model download '+str(percent)+'%',flush=True);last[0]=percent
                return
            except Exception:
                if attempt==3:raise
                time.sleep(attempt+1)
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for _ in pool.map(fetch,[i for i in range(count) if i not in completed]):pass
        os.fsync(fd)
    finally:os.close(fd)
