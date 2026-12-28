import wave,numpy as np,os
r=np.random.default_rng(1); t=np.arange(16000*5)/16000
def w(n,x):
    f=wave.open(f'/b/data/{n}.wav','wb'); f.setparams((1,2,16000,0,'NONE','')); f.writeframes((np.clip(x,-1,1)*32767).astype('<i2').tobytes()); f.close()
w('q0',np.zeros(len(t))); w('q1',r.standard_normal(len(t))*.01); w('q2',r.standard_normal(len(t))*.1)
c=sum(np.sin(2*np.pi*f*t)*(1+np.sin(2*np.pi*2*t)) for f in (220,277,330,440)); w('q3',c*.05); w('q4',sum(np.sin(2*np.pi*f*t)*np.exp(-(t%.5)*6) for f in (110,220,330))*.15)
