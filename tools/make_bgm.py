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
    # Saturday deep dive: warm, upbeat lo-fi/neo-soul groove (~112 bpm) with real song structure so it doesn't feel
    # like one loop: intro -> A (groove) -> B (new chords + melody) -> A' (melody + busier drums) -> breakdown -> B'.
    bpm=int(sys.argv[3]) if len(sys.argv)>3 else 112; b=60/bpm; BAR=4*b
    def keys(f,n):  # electric-piano-ish: FM bell with tremolo
        t=np.arange(n)/SR
        return (np.sin(2*np.pi*f*t+0.6*np.sin(2*np.pi*f*t)*np.exp(-t*2))*np.exp(-t*1.1))*(1+0.08*np.sin(2*np.pi*4.5*t))
    def pluck(f,n):  # soft guitar-like pluck for the melody
        t=np.arange(n)/SR
        return (np.sin(2*np.pi*f*t)+0.35*np.sin(2*np.pi*2*f*t)*np.exp(-t*4)+0.15*np.sin(2*np.pi*3*f*t)*np.exp(-t*7))*np.exp(-t*2.8)
    def brush():
        n=int(0.18*SR); t=np.arange(n)/SR; return 0.07*hp(rng.standard_normal(n),5000)*np.exp(-t*18)
    def snare():
        n=int(0.2*SR); t=np.arange(n)/SR
        return (0.16*hp(rng.standard_normal(n),1500)*np.exp(-t*22)+0.08*np.sin(2*np.pi*190*t)*np.exp(-t*30))
    def tom(f):
        n=int(0.3*SR); t=np.arange(n)/SR; return 0.3*np.sin(2*np.pi*np.cumsum(f*(1+0.5*np.exp(-t*20)))/SR)*np.exp(-t*9)
    A=[(50,[62,66,69,73]),(47,[62,66,69,71]),(52,[62,67,71,74]),(45,[61,64,67,69])]   # Dmaj7 Bm7 Em7 A7
    B=[(43,[62,66,67,71]),(45,[61,64,67,69]),(54,[61,64,66,69]),(47,[62,66,69,71])]   # Gmaj7 A7 F#m7 Bm7
    # melody motifs (beat offset, midi note, length in beats), one per chord
    MEL=[[(0,74,1),(1,76,0.5),(1.5,78,1.5),(3,76,1)],[(0,74,1.5),(1.5,73,0.5),(2,71,2)],
         [(0.5,71,0.5),(1,74,1),(2,76,1),(3,78,1)],[(0,76,2),(2.5,73,0.5),(3,69,1)]]
    form=[("intro",A,4),("A",A,8),("B",B,8),("A2",A,8),("break",B,4),("B2",B,8)]
    bars=sum(n for _,_,n in form); N=int(bars*BAR*SR)+SR
    bus={k:np.zeros(N) for k in('drums','bass','pad','lead','mel')}
    def add(k,sig,t):
        s=int(t*SR); e=min(N,s+len(sig))
        if s<N: bus[k][s:e]+=sig[:e-s]
    bar=0
    for sec,prog,nb in form:
        for i in range(nb):
            root,ch=prog[i%4]; t0=bar*BAR; last=(i==nb-1)
            drums=sec not in("intro","break"); busy=sec in("A2","B2")
            if drums:
                for k,g in((0,0.6),(1.5,0.4),(2,0.55),(3.5,0.35)) if not busy else ((0,0.6),(0.75,0.3),(1.5,0.45),(2,0.55),(2.75,0.3),(3.5,0.4)):
                    if not(last and k>=3): add('drums',kick(g),t0+k*b)
                add('drums',snare(),t0+b)
                if last:  # fill into the next section
                    for j,f in enumerate((220,180,150,120)): add('drums',tom(f),t0+3*b+j*b/4)
                else: add('drums',snare(),t0+3*b)
                for e in range(16 if busy else 8):
                    step=b/4 if busy else b/2
                    add('drums',brush()*(1.0 if e%2 else 0.55),t0+e*step+(0.02 if e%2 else 0))
            elif sec=="break":
                for e in range(8): add('drums',brush()*0.6,t0+e*b/2)
            # bass: simple in A, walking in B sections
            if sec!="intro":
                if sec.startswith("B"):
                    walk=[root,root+4,root+7,root+9] if i%2==0 else [root,root+7,root+5,root+2]
                    for j,nn in enumerate(walk):
                        n=int(0.45*SR); add('bass',0.42*(sine(midi(nn-12),n)+0.2*sine(midi(nn),n))*adsr(n,0.01,0.15,0.6,0.1),t0+j*b)
                else:
                    for e,l in((0,0.6),(1.5,0.4),(2,0.6),(3.5,0.4)):
                        n=int(l*SR); add('bass',0.45*(sine(midi(root-12),n)+0.2*sine(midi(root),n))*adsr(n,0.02,0.2,0.7,0.12),t0+e*b)
            # keys: long chords in intro/break, rhythmic stabs elsewhere
            if sec in("intro","break"):
                n=int(BAR*SR*1.1)
                for j,x in enumerate(ch): add('lead',0.22*keys(midi(x),n)*adsr(n,0.01,0.5,0.6,0.6),t0+j*0.03)
            else:
                pat=((0,0.9),(1.5,0.5),(2.5,0.9),(3.5,0.4)) if i%4!=3 else ((0,0.5),(0.75,0.4),(1.5,0.5),(2.5,1.2))
                for st,l in pat:
                    n=int(l*SR)
                    for j,x in enumerate(ch): add('lead',0.18*keys(midi(x),n)*adsr(n,0.01,0.3,0.6,0.15),t0+st*b+j*0.02)
            # melody in B, A2, B2 (varied: octave up on repeats, call-and-response in A2)
            if sec in("B","A2","B2") and not(sec=="A2" and i%2==1):
                shift=12 if sec=="B2" and i>=4 else 0
                for st,nn,l in MEL[i%4]:
                    nn2=nn+(-7 if sec=="A2" and prog is A and i%4==3 else 0)
                    n=int(l*b*SR)+int(0.3*SR); add('mel',0.16*pluck(midi(nn2+shift),n),t0+st*b)
            n=int(BAR*SR); pad=sum(lp(saw(midi(x),n,(-0.004,0.004)),900 if sec!="B2" else 1400) for x in ch[:3])/3
            add('pad',(0.16 if sec in("intro","break") else 0.1)*pad*adsr(n,0.6,0.4,0.8,0.6),t0)
            bar+=1
    m=0.75*bus['drums']+0.9*bus['bass']+0.8*bus['pad']+0.85*bus['lead']+0.9*bus['mel']
    m=lp(m,6000)
    wide=0.6*bus['pad']+0.4*bus['lead']+0.3*bus['mel']; d=int(0.015*SR)
    st=np.stack([m,m-wide+np.concatenate([np.zeros(d),wide[:-d]])],1)
    st=np.tanh(st/(np.max(np.abs(st))*0.8))*0.8
    st=st[:int(bars*BAR*SR)]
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
