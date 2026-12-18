import numpy as np, soundfile as sf, sys
from scipy.signal import butter, sosfilt
SR=24000; rng=np.random.default_rng(5)
def midi(n): return 440.0*2**((n-69)/12)
def lp(x,fc): return sosfilt(butter(2,min(fc,SR/2-100)/(SR/2),'low',output='sos'),x)
def hp(x,fc): return sosfilt(butter(2,fc/(SR/2),'high',output='sos'),x)
def adsr(n,a,d,s,r):
    t=np.arange(n)/SR; L=n/SR
    e=np.where(t<a,t/max(a,1e-4),np.where(t<a+d,1-(1-s)*(t-a)/max(d,1e-4),s))
    return e*np.clip((L-t)/max(r,1e-4),0,1)
def saw(f,n,det):
    t=np.arange(n)/SR; return sum(2*(((f*(1+d))*t+rng.random())%1.0)-1 for d in det)/len(det)
def sine(f,n): return np.sin(2*np.pi*f*np.arange(n)/SR)
def kick(p):
    n=int(0.35*SR); t=np.arange(n)/SR; f=45+110*np.exp(-t*35)
    return p*np.sin(2*np.pi*np.cumsum(f)/SR)*np.exp(-t*9)
def clap():
    n=int(0.25*SR); t=np.arange(n)/SR; x=hp(rng.standard_normal(n),900)
    env=sum(np.exp(-np.clip(t-k*0.012,0,None)*40)*(t>=k*0.012) for k in range(3))
    return 0.35*x*env/3
def ohat():
    n=int(0.25*SR); t=np.arange(n)/SR; return 0.18*hp(rng.standard_normal(n),7000)*np.exp(-t*12)
def piano(f,n):
    t=np.arange(n)/SR
    return (np.sin(2*np.pi*f*t)+0.5*np.sin(2*np.pi*2*f*t)*np.exp(-t*3)+0.25*np.sin(2*np.pi*3*f*t)*np.exp(-t*5))*np.exp(-t*3.5)
if len(sys.argv)>2 and sys.argv[2]=="weekend":
    # Saturday deep dive: relaxed, warm lo-fi bed (~96 bpm), soft kick, brushed hats, jazzy 7th chords on a mellow keys sound
    bpm=int(sys.argv[3]) if len(sys.argv)>3 else 96; b=60/bpm; BAR=4*b; bars=16; N=int(bars*BAR*SR)
    bus={k:np.zeros(N) for k in('drums','bass','pad','lead')}
    def add(k,sig,t):
        s=int(t*SR); e=min(N,s+len(sig))
        if s<N: bus[k][s:e]+=sig[:e-s]
    def keys(f,n):
        t=np.arange(n)/SR
        return (np.sin(2*np.pi*f*t+0.6*np.sin(2*np.pi*f*t)*np.exp(-t*2))*np.exp(-t*1.1))*(1+0.08*np.sin(2*np.pi*4.5*t))
    def brush():
        n=int(0.18*SR); t=np.arange(n)/SR; return 0.07*hp(rng.standard_normal(n),5000)*np.exp(-t*18)
    def rim():
        n=int(0.12*SR); t=np.arange(n)/SR; return 0.12*hp(rng.standard_normal(n),1800)*np.exp(-t*45)
    prog=[(50,[62,66,69,73]),(47,[62,66,69,71]),(52,[62,67,71,74]),(45,[61,64,67,69])]  # Dmaj7 Bm7 Em7 A7
    for bar in range(bars):
        root,ch=prog[bar%4]; t0=bar*BAR
        add('drums',kick(0.5),t0); add('drums',kick(0.35),t0+2.5*b)
        add('drums',rim(),t0+b); add('drums',rim(),t0+3*b)
        for e in range(8): add('drums',brush()*(1.0 if e%2 else 0.6),t0+e*b/2+(0.04 if e%2 else 0))
        for e,l in((0,1.4),(2.5,1.2)):
            n=int(l*SR); add('bass',0.45*(sine(midi(root-12),n)+0.2*sine(midi(root),n))*adsr(n,0.02,0.2,0.7,0.3),t0+e*b)
        n=int(BAR*SR*1.1)
        for j,x in enumerate(ch): add('lead',0.22*keys(midi(x),n)*adsr(n,0.01,0.5,0.6,0.6),t0+j*0.03)
        if bar%2: n=int(1.2*SR); add('lead',0.12*keys(midi(ch[-1]+12),n),t0+2.5*b)
        n=int(BAR*SR); pad=sum(lp(saw(midi(x),n,(-0.004,0.004)),900) for x in ch[:3])/3
        add('pad',0.12*pad*adsr(n,0.8,0.4,0.8,0.8),t0)
    m=0.7*bus['drums']+0.9*bus['bass']+0.8*bus['pad']+0.9*bus['lead']
    m=lp(m,5000)  # soft, slightly dusty top end
    wide=0.6*bus['pad']+0.4*bus['lead']; d=int(0.015*SR)
    st=np.stack([m,m-wide+np.concatenate([np.zeros(d),wide[:-d]])],1)
    st=np.tanh(st/(np.max(np.abs(st))*0.8))*0.8
    f=int(0.05*SR); st[:f]*=np.linspace(0,1,f)[:,None]; st[-f:]*=np.linspace(1,0,f)[:,None]
    sf.write(sys.argv[1],st,SR); sys.exit()
bpm=124; b=60/bpm; BAR=4*b; bars=32; N=int(bars*BAR*SR)
bus={k:np.zeros(N) for k in('drums','bass','pad','lead')}
def add(k,sig,t):
    s=int(t*SR); e=min(N,s+len(sig))
    if s<N: bus[k][s:e]+=sig[:e-s]
prog=[(48,[60,64,67,72]),(45,[60,64,69,72]),(41,[60,65,69,72]),(43,[62,67,71,74])]
for bar in range(bars):
    root,ch=prog[bar%4]; t0=bar*BAR
    for q in range(4):
        add('drums',kick(0.85),t0+q*b); add('drums',ohat(),t0+q*b+b/2)
        if q in(1,3): add('drums',clap(),t0+q*b)
    for e in(0,0.75,1.5,2,2.75,3.5):
        n=int(0.3*SR); add('bass',0.5*(sine(midi(root-12),n)+0.3*sine(midi(root),n))*adsr(n,0.005,0.05,0.6,0.08),t0+e*b)
    if bar>=4:
        for st in(0,1.5,2.5,3.5):
            n=int(0.7*SR); add('lead',0.3*sum(piano(midi(x),n) for x in ch)/4,t0+st*b)
    n=int(BAR*SR); pad=sum(lp(saw(midi(x+12),n,(-0.005,0.005)),1500) for x in ch[:3])/3
    add('pad',0.15*pad*adsr(n,0.4,0.3,0.8,0.4),t0)
m=0.8*bus['drums']+0.9*bus['bass']+0.8*bus['pad']+0.9*bus['lead']
wide=0.6*bus['pad']+0.3*bus['lead']; d=int(0.012*SR)
st=np.stack([m,m-wide+np.concatenate([np.zeros(d),wide[:-d]])],1)
st=np.tanh(st/(np.max(np.abs(st))*0.7))*0.8
f=int(0.05*SR); st[:f]*=np.linspace(0,1,f)[:,None]; st[-f:]*=np.linspace(1,0,f)[:,None]
sf.write(sys.argv[1],st,SR)
