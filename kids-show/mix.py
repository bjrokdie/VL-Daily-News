"""Voice MP3 -> finished episode: soft music plus optional real sound effects, each in its own gap (never over speech).
python3 mix.py script.txt voice.mp3 cues.json out.mp3
cues.json: {"music": [["text in a paragraph", "warm|playful|morning|night|storm"], ...], "sfx": [["text in the paragraph it comes BEFORE", "cow|pig|splash|applause"], ...]}
Music "warm" always starts at the top. Prints each paragraph's time, the sfx times and the overlap (must be 0.0)."""
import sys,re,json,os,subprocess,wave,numpy as np
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.join(H,"..","kids-story")); sys.dont_write_bytecode=True
import soundscape as S
SR=S.SR; script,V,cue,out=sys.argv[1:5]; cues=json.load(open(cue,encoding="utf-8"))
raw=subprocess.run(["ffmpeg","-loglevel","error","-i",V,"-f","f32le","-ac","1","-ar",str(SR),"-"],capture_output=True,check=True).stdout
voice=np.frombuffer(raw,dtype=np.float32).astype(float); L=len(voice)/SR
o=subprocess.run(["ffmpeg","-hide_banner","-i",V,"-af","silencedetect=noise=-35dB:d=0.35","-f","null","-"],capture_output=True,text=True).stderr
sil=[(float(a),float(b),float(d)) for a,b,d in re.findall(r"silence_start: ([\d.]+).*?silence_end: ([\d.]+) \| silence_duration: ([\d.]+)",o,re.S)]
P=[p.strip() for p in open(script,encoding="utf-8").read().split("\n\n") if p.strip()]
zh=lambda p:len(re.findall(r"[\u4e00-\u9fff]",p)); pun=lambda p:len(re.findall(r"[，。！？：……—]",p))
intro=P[0]; P=P[1:]; words=len(re.findall(r"[A-Za-z]+",intro)); W=[zh(p)+1.2*pun(p) for p in P]
if not sil or sil[-1][1]<L-.6: sil.append((L-.1,L,.1))
def align(i0):
    c=sil[i0:]; n=len(c)
    if n<=len(P): return None
    k=(c[-1][0]-c[0][1]-1.15*(len(P)-1))/sum(W)
    if k<=0: return None
    D={(0,0):(0,None)}
    for p in range(1,len(P)+1):
        ex=k*W[p-1]
        for j in range(p,n):
            b=None
            for i in range(max(p-1,j-14),j):
                if (p-1,i) in D:
                    d=c[j][0]-c[i][1]; v=D[(p-1,i)][0]+((d-ex)/(.5+.25*ex))**2+(0 if c[j][2]>.9 else 1.5)
                    if b is None or v<b[0]: b=(v,i)
            if b: D[(p,j)]=b
    if (len(P),n-1) not in D: return None
    j=n-1;T=[]
    for p in range(len(P),0,-1): i=D[(p,j)][1]; T.append((c[i][1],c[j][0])); j=i
    return D[(len(P),n-1)][0],T[::-1]
cand=[(r[0]+(0 if sil[i][2]>.8 else 4)+((sil[i][1]-words*.6)/8)**2,r[1]) for i in range(len(sil)) if words*.35<sil[i][1]<words*1.1 for r in [align(i)] if r]
if not cand: sys.exit("could not align the script with the audio")
cost,T=min(cand,key=lambda r:r[0]); print(f"alignment cost {cost:.1f} (over ~60 means check it)")
for (a,b),p in zip(T,P): print(f"{a:6.1f}-{b:6.1f} {p[:22]}")
def at(s):
    for i,p in enumerate(P):
        if s in p: return i
    sys.exit(f"cue text not found in the script: {s}")
LV={"cow":-23,"pig":-23,"splash":-22,"applause":-27}
def clip(n):
    w=wave.open(os.path.join(H,"sfx",n+".wav")); x=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2")/32768
    x=S.lp(S.hp(x,90),10000); h=int(.05*SR); r=np.sqrt(np.mean(x[:len(x)//h*h].reshape(-1,h)**2,1)); x=x/np.sqrt(np.mean(r[r>r.max()*.2]**2))*S.db(LV[n])
    if np.abs(x).max()>.6: x=np.tanh(x/.7)*.7
    return S.fade(x,.15 if n=="applause" else .03,1.2 if n=="applause" else .3)
parts=[];pos=0;shift=[];fxat=[]
for i,x in sorted(((at(s),clip(n)) for s,n in cues.get("sfx",[])),key=lambda z:z[0]):
    if i==0: sys.exit("no sfx before the first Chinese paragraph")
    a,b=T[i-1][1],T[i][0]; cut=int((a+b)/2*SR); ad=int(max(0,len(x)/SR+.7-(b-a))*SR)
    fxat.append((a+.35+sum(s for _,s in shift),x)); parts+=[voice[pos:cut],np.zeros(ad)]; shift.append((b-.01,ad/SR)); pos=cut
vo=np.concatenate(parts+[voice[pos:]]); sh=lambda t:t+sum(s for a,s in shift if t>=a)
fx=np.zeros(len(vo)); busy=np.zeros(len(vo))
for t,x in fxat: s=int(t*SR); fx[s:s+len(x)]+=x; busy[s:s+len(x)]=1; print(f"sfx {t:.1f}-{t+len(x)/SR:.1f}")
mus=[[.3,"warm"]]+sorted([sh(T[at(s)][0]),m] for s,m in cues.get("music",[]))
for _,m in mus:
    if m not in S.MOODS: sys.exit(f"unknown music mood {m}")
env=S.lp(np.abs(vo),4); env/=env.max(); duck=S.db(-7)+(1-S.db(-7))*(1-S.lp(np.clip(np.maximum(env/.08,busy),0,1),1.5))
mu=S.render_music(mus,len(vo)/SR)[:len(vo)]; mu=np.pad(mu,(0,len(vo)-len(mu))); mu=mu/np.abs(mu).max()*S.db(-21)
mix=vo+mu*duck+fx; mix=mix/np.abs(mix).max()*.95
print("overlap",float(np.sum((np.abs(fx)>.005)&(np.abs(vo)>.02))/SR))
subprocess.run(["ffmpeg","-y","-loglevel","error","-f","f64le","-ar",str(SR),"-ac","1","-i","-","-af","loudnorm=I=-16:TP=-1.5","-ar","44100","-b:a","160k",out],input=mix.tobytes(),check=True)
print(f"done {out} {len(vo)/SR:.0f}s")
