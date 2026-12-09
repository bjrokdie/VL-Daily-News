import numpy as np, soundfile as sf, sys
sr=24000
def midi(n): return 440*2**((n-69)/12)
def env(d,a=0.005,dec=3.0):
    t=np.arange(int(d*sr))/sr; return t,np.minimum(1,t/a)*np.exp(-t*dec)
def marimba(n,d=1.0):
    t,e=env(d,0.003,5); f=midi(n); return (np.sin(2*np.pi*f*t)+0.25*np.sin(2*np.pi*f*4*t)*np.exp(-t*12))*e
def chime(n,d=2.0):
    t,e=env(d,0.002,1.6); f=midi(n); return (np.sin(2*np.pi*f*t)+0.3*np.sin(2*np.pi*2*f*t)*np.exp(-t*3))*e
b=np.zeros(int(1.3*sr))
for at,sig,g in [(0,marimba(79,0.8),.5),(0.12,marimba(84,1.0),.5),(0.12,chime(88,1.2),.2)]:
    s=int(at*sr); e=min(len(b),s+len(sig)); b[s:e]+=g*sig[:e-s]
b/=np.max(np.abs(b))*1.8; f=int(0.3*sr); b[-f:]*=np.linspace(1,0,f)
sf.write(sys.argv[1],b,sr)
