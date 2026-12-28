import json,re,sys,time,wave,socket,base64,urllib.request,urllib.error
# score.py wy PORT           a Wyoming speech service
# score.py llama PORT [hints] Qwen3-ASR in llama-server, told to expect English
how,port=sys.argv[1],int(sys.argv[2]); hints=sys.argv[3] if len(sys.argv)>3 else ""
ONES="zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(); TENS="twenty thirty forty fifty".split()
num=lambda n:ONES[n] if n<20 else TENS[n//10-2]+(" "+ONES[n%10] if n%10 else "") if n<60 else str(n)
def words(s):
    s=s.lower().replace('’',"'").replace('good night','goodnight').replace('you tube','youtube').replace('%',' percent').replace('per cent','percent').replace('mister','mr').replace('mr.','mr').replace('grev home','grevhome')
    s=re.sub(r"\b0?3[:.]30\b(?: ?p\.?m\.?)?","half past three",s); s=re.sub(r"\b0?7[:.]00\b|\b7 ?(?:p\.?m\.?|o'clock)","seven o'clock",s); s=re.sub(r"\b\d{1,2}\b",lambda m:num(int(m[0])),s)
    return [{'whats':"what's",'ok':'okay','oclock':"o'clock"}.get(w,w) for w in re.findall(r"[a-z0-9']+",s)]
def dist(a,b):
    r=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        q,r[0]=r[0],i
        for j,y in enumerate(b,1): q,r[j]=r[j],min(r[j]+1,r[j-1]+1,q+(x!=y))
    return r[-1]
def wy(p):
    s=socket.create_connection(('127.0.0.1',port),60); f=s.makefile('rwb'); w=wave.open(p); a=w.readframes(w.getnframes())
    def ev(t,d=None,b=b''):
        j=json.dumps(d).encode() if d else b''; h={'type':t,'version':'1.5.0'}
        if j: h['data_length']=len(j)
        if b: h['payload_length']=len(b)
        f.write(json.dumps(h).encode()+b'\n'+j+b)
    F={'rate':16000,'width':2,'channels':1}; ev('transcribe',{'language':'en'}); ev('audio-start',F)
    for i in range(0,len(a),3200): ev('audio-chunk',F,a[i:i+3200])
    ev('audio-stop'); f.flush()
    while True:
        h=json.loads(f.readline()); d=dict(h.get('data') or {})
        if h.get('data_length'): d.update(json.loads(f.read(h['data_length'])))
        if h.get('payload_length'): f.read(h['payload_length'])
        if h['type']=='transcript': return d.get('text','')
def llama(p):
    m=[{"role":"system","content":hints}] if hints else []
    m.append({"role":"user","content":[{"type":"input_audio","input_audio":{"data":base64.b64encode(open(p,'rb').read()).decode(),"format":"wav"}}]})
    m.append({"role":"assistant","content":"language English<asr_text>"})
    b={"messages":m,"max_tokens":96,"temperature":0,"cache_prompt":False}
    try: r=json.load(urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{port}/v1/chat/completions',json.dumps(b).encode(),{'Content-Type':'application/json'}),timeout=60))
    except urllib.error.HTTPError as e: print(e.read()[:400]); sys.exit(1)
    t=r['choices'][0]['message']['content'] or ''; return re.sub(r'^language \w+\s*(<asr_text>)?','',t).strip()
go=wy if how=='wy' else llama
b=time.time(); go('/b/data/room00.wav'); print(f'first {time.time()-b:.1f}s'); print('quiet',[go(f'/b/data/q{i}.wav') for i in range(5)],flush=True)
res,bad,ts={},[],[]
for n,k,text in json.load(open('/b/data/man.json')):
    b=time.time(); o=go(f'/b/data/{n}.wav'); ts.append(time.time()-b); e=dist(words(text),words(o)); r=res.setdefault(k,[0,0,0,0]); r[0]+=e==0; r[1]+=1; r[2]+=e; r[3]+=len(words(text))
    if e: bad.append(f'{k}: {text!r} -> {o.strip()!r}')
ts.sort(); print('##',how,'hints' if hints else '',' '.join(f'{k}: {r[0]}/{r[1]} exact, {100*r[2]/r[3]:.1f}% words wrong;' for k,r in res.items()),f'median {ts[len(ts)//2]:.2f}s, 95% {ts[int(len(ts)*.95)]:.2f}s, worst {ts[-1]:.2f}s'); print('\n'.join(bad))
