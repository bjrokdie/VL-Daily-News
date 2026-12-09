"""给讲好的故事 MP3 配上轻柔背景音乐和情节音效（全部用代码合成，无版权问题）。

用法: python kids-story/soundscape.py 朗读.mp3 cues.json 输出.mp3
cues.json 写每段音乐的情绪和每个音效出现的秒数，例：
  {"music": [[6.5, "warm"], [69.0, "storm"], [103.5, "playful"], [143.8, "morning"], [191, "warm"]],
   "sfx": [["rain", 69.4, 101], ["thunder", 74.2], ["knock", 78.6], ["bells", 183.8]]}
音效: think rain(起,止) thunder knock squelch tiptoe(起,止) pea poofs(起,止) climb crickets(起,止) birds(起,止) sparkle bells
"""
import json, subprocess, sys
import numpy as np
from scipy.signal import butter, sosfilt

SR = 44100
rng = np.random.default_rng(7)


def lp(x, fc, o=2): return sosfilt(butter(o, fc / (SR / 2), "low", output="sos"), x)
def hp(x, fc, o=2): return sosfilt(butter(o, fc / (SR / 2), "high", output="sos"), x)
def bp(x, lo, hi): return sosfilt(butter(2, [lo / (SR / 2), hi / (SR / 2)], "band", output="sos"), x)
def midi(n): return 440.0 * 2 ** ((n - 69) / 12)
def t_(n): return np.arange(n) / SR
def db(x): return 10 ** (x / 20)


def fade(x, a=0.01, r=0.05):
    n = len(x); e = np.ones(n)
    na, nr = min(n, int(a * SR)), min(n, int(r * SR))
    e[:na] = np.linspace(0, 1, na); e[n - nr:] *= np.linspace(1, 0, nr)
    return x * e


# ------------------------------------------------------------------ 音乐
def music_box_note(f, dur=2.5):
    t = t_(int(dur * SR))
    return (np.sin(2*np.pi*f*t) + .25*np.sin(2*np.pi*2*f*t)*np.exp(-t*4) + .08*np.sin(2*np.pi*3.98*f*t)*np.exp(-t*8)) * np.exp(-t*2.2)


def pad_chord(notes, dur):
    n = int(dur * SR); t = t_(n); x = np.zeros(n)
    for m in notes:
        f = midi(m)
        for det in (-0.003, 0.003):
            x += np.sin(2*np.pi*f*(1+det)*t) + 0.2*np.sin(2*np.pi*2*f*(1+det)*t)
    x = lp(x, 1800) / (len(notes) * 2)
    return fade(x, a=min(1.2, dur/3), r=min(1.2, dur/3))


MOODS = {  # (和弦根音进行, 每和弦秒数, 是否有八音盒琶音, 音区偏移)
    "warm":    ([(48, [60, 64, 67]), (41, [57, 60, 65]), (45, [57, 60, 64]), (43, [55, 59, 62])], 4.0, True, 12),
    "storm":   ([(45, [57, 60, 64]), (38, [57, 62, 65]), (40, [56, 59, 64]), (45, [57, 60, 64])], 4.0, False, 0),
    "playful": ([(48, [60, 64, 67]), (43, [55, 59, 62]), (45, [57, 60, 64]), (41, [57, 60, 65])], 3.0, True, 12),
    "morning": ([(43, [55, 59, 62]), (48, [60, 64, 67]), (41, [57, 60, 65]), (43, [55, 59, 62])], 4.0, True, 24),
    "night":   ([(41, [57, 60, 65]), (48, [55, 60, 64])], 5.0, True, 12),
}


def render_music(sections, total):
    out = np.zeros(int(total * SR))
    def add(sig, at):
        s = int(at * SR); e = min(len(out), s + len(sig))
        if 0 <= s < len(out): out[s:e] += sig[:e - s]
    for i, (start, mood) in enumerate(sections):
        end = sections[i + 1][0] if i + 1 < len(sections) else total
        if mood not in MOODS:  # "stop"：这一段不放音乐
            continue
        prog, cd, arp, up = MOODS[mood]
        t, k = start, 0
        while t < end - 0.5:
            root, ch = prog[k % len(prog)]
            d = min(cd, end - t) + 1.0  # 和弦之间稍微重叠，过渡更柔
            add(0.55 * pad_chord(ch + [root], d), t)
            if arp:
                pat = [ch[0], ch[1], ch[2], ch[1]] if mood != "playful" else [ch[0], ch[2], ch[1], ch[2], ch[0], ch[2]]
                step = cd / len(pat)
                for j, m in enumerate(pat):
                    if t + j * step < end - 0.3:
                        add(0.16 * music_box_note(midi(m + up)), t + j * step)
            if mood == "storm":  # 低沉的大提琴式长音
                n = int(d * SR); tt = t_(n)
                add(0.18 * fade(lp(np.sign(np.sin(2*np.pi*midi(root - 12)*tt)) * 0.5, 400), 1.0, 1.0), t)
            t += cd; k += 1
    return out


# ------------------------------------------------------------------ 音效
def sfx_rain(dur):
    n = int(dur * SR)
    bed = lp(hp(rng.standard_normal(n), 400), 6000) * 0.12
    drops = np.zeros(n)
    for p in rng.integers(0, n - 2000, int(dur * 60)):
        L = int(rng.uniform(0.004, 0.012) * SR)
        drops[p:p + L] += rng.uniform(.05, .25) * np.exp(-t_(L) * 400) * rng.standard_normal(L)
    x = bed + hp(drops, 1500)
    swell = 0.8 + 0.2 * np.sin(2*np.pi*t_(n)/7.0)
    return fade(x * swell, 2.5, 3.0)


def sfx_thunder():
    n = int(4.5 * SR); t = t_(n)
    crack = hp(rng.standard_normal(n), 800) * np.exp(-t * 25) * 0.5
    rumble = lp(np.cumsum(rng.standard_normal(n)) / 300, 140, 4)
    rumble *= (1 - np.exp(-t * 8)) * np.exp(-t * 0.9) * (1 + 0.5 * np.sin(2*np.pi*1.3*t))
    x = crack + rumble / (np.max(np.abs(rumble)) + 1e-9) * 0.9
    return fade(x, 0.005, 1.0)


def knock_one():
    n = int(0.25 * SR); t = t_(n)
    body = np.sin(2*np.pi*95*t) * np.exp(-t * 28) + 0.6 * np.sin(2*np.pi*190*t) * np.exp(-t * 40)
    tap = lp(rng.standard_normal(n), 1500) * np.exp(-t * 90) * 0.6
    return body + tap


def sfx_knock():
    x = np.zeros(int(1.6 * SR))
    for k, at in enumerate((0, 0.38, 0.76)):
        s = int(at * SR); kn = knock_one() * (1 - 0.1 * k); x[s:s + len(kn)] += kn
    return x * 0.8


def sfx_squelch():
    x = np.zeros(int(1.4 * SR))
    for at in (0.0, 0.6):
        n = int(0.28 * SR); t = t_(n)
        f = 700 - 400 * t / t[-1]
        tone = np.sin(2*np.pi*np.cumsum(f)/SR) * np.exp(-t * 10)
        wet = bp(rng.standard_normal(n), 300, 2500) * np.exp(-t * 14)
        s = int(at * SR); x[s:s + n] += 0.35 * tone + 0.5 * wet
    return x * 0.6


def pluck(f, dur=0.6, bright=0.5):
    n = int(dur * SR); N = max(2, int(SR / f)); buf = rng.uniform(-1, 1, N) * bright
    y = np.zeros(n)
    for i in range(n):
        y[i] = buf[i % N]; buf[i % N] = 0.5 * (buf[i % N] + buf[(i + 1) % N]) * 0.996
    return y


def sfx_tiptoe(dur):
    x = np.zeros(int(dur * SR)); notes = [72, 76, 74, 77, 76, 79, 77, 81]
    for i, at in enumerate(np.arange(0, dur - 0.4, 0.45)):
        p = pluck(midi(notes[i % len(notes)]), 0.4) * 0.35
        s = int(at * SR); x[s:s + len(p)] += p[:len(x) - s]
    return x


def sfx_pea():
    n = int(1.2 * SR); t = t_(n)
    return 0.3 * (np.sin(2*np.pi*1568*t) + 0.4*np.sin(2*np.pi*2349*t)) * np.exp(-t * 5)


def sfx_poofs(dur):
    x = np.zeros(int(dur * SR)); k = 0
    for at in np.arange(0, dur - 0.6, 0.55):
        n = int(0.45 * SR); t = t_(n)
        env = np.sin(np.pi * t / t[-1]) ** 2
        p = lp(rng.standard_normal(n), 500 + 60 * k) * env * 0.35
        s = int(at * SR); x[s:s + n] += p; k += 1
    return x


def sfx_climb():
    x = np.zeros(int(2.0 * SR))
    for i, m in enumerate([67, 69, 71, 72, 74, 76, 77, 79]):
        p = pluck(midi(m), 0.6, 0.4) * 0.3; s = int(i * 0.16 * SR); x[s:s + len(p)] += p[:len(x) - s]
    return x


def sfx_crickets(dur):
    n = int(dur * SR); t = t_(n)
    gate = (np.sin(2*np.pi*14*t) > 0.6) * (np.sin(2*np.pi*0.7*t) > 0)
    x = np.sin(2*np.pi*4400*t) * lp(gate.astype(float), 200) * 0.05
    return fade(x, 1.0, 1.5)


def sfx_birds(dur):
    x = np.zeros(int(dur * SR))
    for at in np.arange(0.3, dur - 0.6, 0.9):
        at += rng.uniform(-0.2, 0.2)
        for c in range(rng.integers(2, 4)):
            n = int(0.09 * SR); t = t_(n)
            f0 = rng.uniform(2600, 3600); f = f0 + 1400 * np.sin(np.pi * t / t[-1])
            ch = np.sin(2*np.pi*np.cumsum(f)/SR) * np.sin(np.pi * t / t[-1]) ** 2 * 0.09
            s = int((at + c * 0.13) * SR)
            if s + n < len(x): x[s:s + n] += ch
    return fade(x, 0.5, 1.0)


def sfx_sparkle():
    x = np.zeros(int(2.2 * SR))
    for i, m in enumerate([84, 88, 91, 96]):
        p = music_box_note(midi(m), 1.6) * 0.12; s = int(i * 0.09 * SR); x[s:s + len(p)] += p
    return x


def sfx_bells():
    x = np.zeros(int(5.0 * SR))
    for i, m in enumerate([76, 72, 74, 67, 67, 74, 76, 72]):
        n = int(2.5 * SR); t = t_(n); f = midi(m)
        b = sum(a * np.sin(2*np.pi*f*r*t) * np.exp(-t * dcy) for r, a, dcy in
                ((1, 1, 1.6), (2.0, .5, 2.5), (2.76, .3, 3.5), (5.4, .15, 6)))
        s = int(i * 0.42 * SR); x[s:s + n] += 0.13 * b[:len(x) - s]
    return fade(x, 0.001, 1.0)


def sfx_think():  # 留给孩子回答的停顿：三声轻轻的“叮、叮、叮”
    x = np.zeros(int(3.2 * SR))
    for i, m in enumerate([79, 83, 86]):
        p = music_box_note(midi(m), 1.5) * 0.2; s = int(i * 0.8 * SR); x[s:s + len(p)] += p
    return x


SFX = {"think": sfx_think, "rain": sfx_rain, "thunder": sfx_thunder, "knock": sfx_knock, "squelch": sfx_squelch,
       "tiptoe": sfx_tiptoe, "pea": sfx_pea, "poofs": sfx_poofs, "climb": sfx_climb,
       "crickets": sfx_crickets, "birds": sfx_birds, "sparkle": sfx_sparkle, "bells": sfx_bells}
SFX_GAIN = {"think": -15, "rain": -14, "thunder": -9, "knock": -8, "squelch": -12, "tiptoe": -10, "pea": -12,
            "poofs": -12, "climb": -11, "crickets": -16, "birds": -13, "sparkle": -12, "bells": -12}


def main():
    voice_mp3, cues_path, out_mp3 = sys.argv[1:4]
    cues = json.load(open(cues_path, encoding="utf-8"))
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", voice_mp3, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    voice = np.frombuffer(raw, dtype=np.float32).astype(np.float64)
    total = len(voice) / SR

    # 人声包络 → 说话时把背景压低（ducking）
    env = lp(np.abs(voice), 4)
    env = env / (np.max(env) + 1e-9)
    speaking = np.clip(env / 0.08, 0, 1)
    duck = db(-7) + (1 - db(-7)) * (1 - lp(speaking, 1.5))

    music = render_music(cues["music"], total)
    music = music / (np.max(np.abs(music)) + 1e-9) * db(-21)  # 背景音乐很轻

    fx = np.zeros(len(voice))
    for item in cues["sfx"]:
        name, at = item[0], item[1]
        sig = SFX[name](item[2] - at) if len(item) > 2 else SFX[name]()
        sig = sig / (np.max(np.abs(sig)) + 1e-9) * db(SFX_GAIN[name])
        s = int(at * SR); e = min(len(fx), s + len(sig)); fx[s:e] += sig[:e - s]

    mix = voice + music * duck + fx * (0.55 + 0.45 * duck)
    mix = mix / (np.max(np.abs(mix)) + 1e-9) * 0.95
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "f64le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-b:a", "160k", out_mp3],
                   input=mix.tobytes(), check=True)
    print(f"完成: {out_mp3} ({total:.0f} 秒)")


if __name__ == "__main__":
    main()
