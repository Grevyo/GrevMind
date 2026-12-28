import socket,json,random,wave,numpy as np
SAY="""Play Mr Brightside by The Killers on YouTube|Play Yellow by Coldplay|Play Ready or Not by The Breakers on YouTube Music|Close YouTube Music|Close YouTube|Close the app|Stop the music|YouTube Music is still open, close it|I want you to close YouTube Music|Close that down and stop the song|What's on the calendar tomorrow|Am I working on Friday night|Add a dentist appointment on Tuesday at half past three|Add milk, bread and eggs to the shopping list|We've run out of washing up liquid|Set a timer for twelve minutes for the pasta|What's the weather like on Saturday|What's for dinner tonight|Remind me to put the bins out at seven o'clock|How many tins of tomatoes have we got|Turn the volume down|Play some relaxing music|Play Peppa Pig on YouTube|Show me the calendar|Find a recipe for chicken curry|I've used two tins of beans|What time do I start work tomorrow|Tell everyone tea's ready|Good morning|Goodnight|Play Bohemian Rhapsody by Queen on YouTube Music|Play a video about fixing a bike puncture on YouTube|When is the next bank holiday|Take eggs off the shopping list|Put the football on|What can I make with mince and potatoes|Is there school on Monday|Play Fix You by Coldplay|Pause the video|Who's off work next week|Turn the living room lights off|Set a timer for fifteen minutes|Set a timer for fifty minutes|Set a timer for thirteen minutes|Set a timer for thirty minutes|Turn the bedroom lights down to thirty percent|Remind me to put the bins out tomorrow evening|What's the weather tomorrow|Play some music|What's on my calendar today""".split('|')
def tts(text,spk):
    s=socket.create_connection(('127.0.0.1',10299),30); f=s.makefile('rwb')
    d=json.dumps({'text':text,'voice':{'name':'en_GB-vctk-medium','speaker':spk}}).encode()
    f.write(json.dumps({'type':'synthesize','version':'1.5.0','data_length':len(d)}).encode()+b'\n'+d); f.flush()
    out=b''; rate=22050
    while True:
        h=json.loads(f.readline()); d=dict(h.get('data') or {})
        if h.get('data_length'): d.update(json.loads(f.read(h['data_length'])))
        p=f.read(h['payload_length']) if h.get('payload_length') else b''
        if h['type']=='audio-chunk': out+=p; rate=d['rate']
        if h['type']=='audio-stop': break
    x=np.frombuffer(out,'<i2').astype(float)/32768
    n=int(len(x)*16000/rate); return np.interp(np.arange(n)*rate/16000,np.arange(len(x)),x)
random.seed(3); rng=np.random.default_rng(3)
ids=json.load(open('/b/tts/en_GB-vctk-medium.onnx.json'))['speaker_id_map']; spks=random.sample(sorted(ids),50)
tv=np.concatenate([tts("Welcome back to the programme. Tonight we are in the kitchen, and the judges have a very difficult decision to make about the final two contestants.",s) for s in random.sample(sorted(ids),3)])
t=np.arange(int(.35*16000)); ir=rng.standard_normal(len(t))*np.exp(-t/(16000*.06))*.12; ir[0]=1   # a room, a few metres off
rms=lambda v:np.sqrt((v**2).mean())
man=[]
for i,(text,spk) in enumerate(zip(SAY,spks)):
    v=tts(text,spk); v=np.concatenate([np.zeros(3200),v,np.zeros(24000)]); v=np.convolve(v,ir)[:len(v)]; v/=rms(v)
    for kind,snr in (('room',18),('tv',6)):
        n=rng.standard_normal(len(v)); n=np.convolve(n,np.ones(8)/8)[:len(v)]
        if kind=='tv': o=rng.integers(0,len(tv)-1); n=np.convolve(np.resize(np.roll(tv,-o),len(v)),ir)[:len(v)]
        y=v+n/rms(n)*10**(-snr/20); y=y/np.abs(y).max()*.3
        w=wave.open(f'/b/data/{kind}{i:02}.wav','wb'); w.setparams((1,2,16000,0,'NONE','')); w.writeframes((y*32767).astype('<i2').tobytes()); w.close(); man.append([f'{kind}{i:02}',kind,text])
json.dump(man,open('/b/data/man.json','w')); print(len(man))
