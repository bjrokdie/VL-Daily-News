"""Build one Mile High News Daily episode from a two-host dialogue script.

Usage: python tools/build_episode.py scripts/YYYY-MM-DD.txt
   or: python tools/build_episode.py scripts/test-NAME.txt   (test: output goes to tests/, feed untouched)

Script format: blocks separated by a line containing only ===.
Each line inside a block is "SPEAKER: text" (daily show: MAYA and LEO). Inline cues such as <laugh>
or <short pause> are allowed. A companion scripts/YYYY-MM-DD.json holds {"desc": "..."}.

Saturday deep dive: the companion JSON adds
  {"kind": "weekend", "title": "Topic headline", "host": "MAYA",
   "speakers": {"MAYA": {"name": "Maya", "voice": "Sulafat", "kokoro": "af_heart"},
                "NORA": {"name": "Nora", "voice": "Gacrux", "kokoro": "bf_emma"}}}
Exactly two speakers per episode (Gemini multi-speaker limit): one host plus one guest.

Voices: Gemini TTS (two speakers per request, free tier) with automatic fallback
to the offline Kokoro engine if Gemini is unavailable.
"""
import base64, datetime as dt, email.utils, io, json, os, re, subprocess, sys, time, urllib.request, urllib.error
import numpy as np, soundfile as sf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SR = 24000
BASE = "https://bjrokdie.github.io/VL-Daily-News"
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
SPEAKERS = {"MAYA": ("Maya", "Sulafat"), "LEO": ("Leo", "Achird")}  # Sulafat = warm, Achird = friendly
KOKORO = {"MAYA": [("af_heart", 0.8), ("af_nicole", 0.2)], "LEO": [("am_michael", 0.7), ("am_puck", 0.3)]}
DIRECTION = ("Read this as a lively, upbeat morning show between two friends, Maya and Leo. "
             "Warm, energetic and fun, with real chemistry and genuine reactions; natural and spontaneous, "
             "like they're actually talking, not reading a script.")
STYLE = "lively, warm and upbeat morning-show energy; natural and spontaneous, not scripted"
WEEKEND = False

def configure(side):
    """Apply per-episode settings from the companion JSON (Saturday deep dive: host + guest voices)."""
    global SPEAKERS, KOKORO, DIRECTION, STYLE, WEEKEND
    if side.get("kind") != "weekend": return
    WEEKEND = True
    sp = side.get("speakers") or {}
    if len(sp) != 2: raise SystemExit("weekend episode needs exactly two speakers in the JSON")
    SPEAKERS = {k.upper(): (v["name"], v["voice"]) for k, v in sp.items()}
    KOKORO = {k.upper(): [(v.get("kokoro", "af_heart"), 1.0)] for k, v in sp.items()}
    names = " and ".join(v[0] for v in SPEAKERS.values())
    # Same lively, friends-chatting energy as the weekday show; only the format differs (one topic, in depth).
    DIRECTION = (f"Read this as a lively, upbeat conversation between two friends, {names}, digging into one big topic. "
                 "Warm, energetic and fun, with real chemistry and genuine reactions, quick back-and-forth, interruptions "
                 "and laughter; natural and spontaneous, like they're actually talking, not reading a script.")
    STYLE = "lively, warm and upbeat; two friends really talking, quick reactions and real laughter, not scripted"
LOG = []

def log(*a):
    line = " ".join(str(x) for x in a); print(line, flush=True); LOG.append(line)

# ---------------------------------------------------------------- script
def parse(path):
    blocks = []
    for raw in open(path, encoding="utf-8").read().split("\n===\n"):
        turns = []
        for line in raw.strip().splitlines():
            m = re.match(r"\s*([A-Za-z]+)\s*:\s*(.+)", line)
            if m and m.group(1).upper() in SPEAKERS: turns.append((m.group(1).upper(), m.group(2).strip()))
            elif line.strip() and turns:  # continuation line
                turns[-1] = (turns[-1][0], turns[-1][1] + " " + line.strip())
        if turns: blocks.append(turns)
    return blocks

def undot(t):  # U.S. -> US (dotted acronyms read badly in every engine)
    return re.sub(r"\b((?:[A-Za-z]\.){2,})(?=\s|$|[,;:!?])", lambda m: m.group(1).replace(".", "").upper(), t)

# ---------------------------------------------------------------- Gemini
def http(url, body, timeout=300):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "x-goog-api-key": KEY})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def find_audio(obj):
    """Return the longest base64 'data' string found anywhere in the response."""
    best = ""
    def walk(o):
        nonlocal best
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "data" and isinstance(v, str) and len(v) > len(best): best = v
                else: walk(v)
        elif isinstance(o, list):
            for v in o: walk(v)
    walk(obj)
    return best

def pcm_from_b64(b64):
    raw = base64.b64decode(b64)
    if raw[:4] == b"RIFF":
        data, _ = sf.read(io.BytesIO(raw), dtype="float32"); return data if data.ndim == 1 else data.mean(1)
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0

def transcript(turns):
    return "\n".join(f"{SPEAKERS[s][0]}: {undot(t)}" for s, t in turns)

def req_generate_content(model, turns):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": DIRECTION + "\n\n" + transcript(turns)}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"multiSpeakerVoiceConfig": {
                "speakerVoiceConfigs": [{"speaker": n, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}
                                        for n, v in SPEAKERS.values()]}}}}
    return http(url, body)

def req_interactions(model, turns):
    url = "https://generativelanguage.googleapis.com/v1beta/interactions"
    items = [{"type": "text", "text": undot(t),
              "annotations": [{"type": "speech_metadata", "speaker": SPEAKERS[s][0], "style": STYLE}]} for s, t in turns]
    body = {"model": model, "input": items, "response_format": {"type": "audio"},
            "generation_config": {"speech_config": {"speakers": [{"speaker": n, "voice": v} for n, v in SPEAKERS.values()]}}}
    return http(url, body)

# The first entry is the show's normal voice. generateContent/gemini-3.8-flash-tts was removed: it always
# answers HTTP 400 (it wants per-part speaker metadata), so it only burned a request before the fallback.
METHODS = [("interactions", "gemini-3.8-flash-tts", req_interactions),
           ("generateContent", "gemini-3.1-flash-tts-preview", req_generate_content),
           ("generateContent", "gemini-2.5-flash-preview-tts", req_generate_content)]
_working = None
_dead = False
VOICE_CHANGED = []  # blocks read by anything other than the show's normal voice model (older model or Kokoro)
PROBLEMS = []       # every TTS error, even ones a retry recovered from
_last_call = 0.0

def gemini_block(turns):
    """Synthesize one block with Gemini. Returns mono float32 at 24 kHz or None."""
    global _working, _last_call, _dead
    if not KEY: log("no GEMINI_API_KEY"); return None
    if _dead: return None
    order = ([_working] if _working else []) + [m for m in METHODS if m is not _working]
    for meth in order:
        name, model, fn = meth
        primary = meth is METHODS[0]
        # The normal voice gets real patience on "high demand" (5xx) errors, ~12 minutes, before we
        # settle for an older model that sounds different. 5xx failures don't count against the quota.
        tries = 7 if primary else 3
        for attempt in range(tries):
            wait = 21 - (time.time() - _last_call)  # free tier: ~3 requests/minute
            if wait > 0: time.sleep(wait)
            _last_call = time.time()
            try:
                resp = fn(model, turns)
                b64 = find_audio(resp)
                if len(b64) < 1000: raise ValueError(f"no audio in response: {json.dumps(resp)[:300]}")
                audio = pcm_from_b64(b64)
                log(f"gemini ok via {name}/{model}: {len(audio)/SR:.1f}s")
                _working = meth
                if meth is not METHODS[0] and f"{name}/{model}" not in VOICE_CHANGED: VOICE_CHANGED.append(f"{name}/{model}")
                return audio
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace")[:400]
                log(f"gemini {name}/{model} HTTP {e.code}: {msg}"); PROBLEMS.append(f"{name}/{model} HTTP {e.code}")
                if e.code == 429 and attempt < 2: time.sleep(45); continue
                if e.code == 429: _dead = True; log("gemini quota exhausted; using Kokoro for the rest"); return None
                if e.code in (401, 403): _dead = True; log("gemini key rejected"); return None
                if e.code >= 500 and attempt < tries - 1:
                    time.sleep(min(180, 30 * (attempt + 1)) if primary else 10); continue
                if primary: log(f"WARNING: normal voice model unavailable; falling back to an older model (voices will sound different)")
                break  # 400/404: this method/model is not available, try the next one
            except Exception as e:
                log(f"gemini {name}/{model} error: {e}"); PROBLEMS.append(f"{name}/{model} error: {str(e)[:80]}")
                if attempt < 1: continue
                break
    return None

# ---------------------------------------------------------------- Kokoro fallback
_k = None
def kokoro():
    global _k
    if _k: return _k
    from kokoro_onnx import Kokoro
    d = "/tmp/kokoro"; os.makedirs(d, exist_ok=True)
    rel = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
    for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
        if not os.path.exists(f"{d}/{f}"): urllib.request.urlretrieve(rel + f, f"{d}/{f}")
    k = Kokoro(f"{d}/kokoro-v1.0.onnx", f"{d}/voices-v1.0.bin"); g = k.get_voice_style
    voices = {s: sum(w * g(v) for v, w in mix).astype(np.float32) for s, mix in KOKORO.items()}
    _k = (k, voices); return _k

ACR = re.compile(r"\b([A-Z]{2,5})(s|'s)?\b")
def phon(tk, text):
    def smooth(a):
        ph = tk.phonemize(a, "en-us").strip(); marks = [i for i, c in enumerate(ph) if c in "ˈˌ"]
        if len(marks) < 2: return None
        return "".join(c for i, c in enumerate(ph) if not (c in "ˈˌ" and i != marks[-1])).replace(" ", "")
    text = re.sub(r"<[^>]+>", "", undot(text)); out = []; pos = 0
    for m in ACR.finditer(text):
        sm = smooth(m.group(1))
        if sm is None: continue
        seg = text[pos:m.start()]
        if seg.strip(): out.append(tk.phonemize(seg, "en-us").strip())
        out.append(sm + ("z" if m.group(2) else "")); pos = m.end()
    if text[pos:].strip(): out.append(tk.phonemize(text[pos:], "en-us").strip())
    return " ".join(out).replace("ˈɛnvˈɪdiə", "ɛnvˈɪdiə")

def kokoro_block(turns):
    k, voices = kokoro(); parts = []
    for s, t in turns:
        if not re.sub(r"<[^>]+>", "", t).strip(): continue
        a, _ = k.create(phon(k.tokenizer, t), voice=voices[s], speed=1.06, is_phonemes=True)
        parts += [a.astype(np.float32), np.zeros(int(0.25 * SR), np.float32)]
    return np.concatenate(parts)

# ---------------------------------------------------------------- chunking
MAX_WORDS = 750  # ~4-5 minutes per Gemini request (free tier: 10 requests/day)
SMALL = 250       # opening/closing blocks shorter than this ride along with their neighbour

def words(turns): return sum(len(re.sub(r"<[^>]+>", "", t).split()) for _, t in turns)

def split_turns(turns, limit):
    chunks, cur = [], []
    for t in turns:
        if cur and words(cur + [t]) > limit: chunks.append(cur); cur = []
        cur.append(t)
    if cur: chunks.append(cur)
    return chunks

def synth(turns, depth=0):
    """Gemini with a truncation check: if the audio is far shorter than the text needs, split and redo."""
    a = gemini_block(turns)
    if a is None: return None
    need = words(turns) / 3.2  # seconds at a brisk 190 wpm
    if len(a) / SR < 0.6 * need and len(turns) > 1 and depth < 2:
        log(f"audio looks truncated ({len(a)/SR:.0f}s for {words(turns)} words); splitting")
        half = len(turns) // 2
        parts = [synth(turns[:half], depth + 1), synth(turns[half:], depth + 1)]
        if any(p is None for p in parts): return None
        return np.concatenate([parts[0], np.zeros(int(0.25 * SR), np.float32), parts[1]])
    return a

# ---------------------------------------------------------------- assemble
VOICE_RMS_DB = -20.0  # every chunk is brought to the same speech loudness, so no block comes out quiet

def level(a):
    """Even out loudness between chunks: scale by the RMS of the speech (not by the single loudest peak,
    which left quieter chunks buried under the music), then softly limit any peaks above 0.9."""
    n = len(a) // 480 * 480
    if n == 0: return a
    fr = np.sqrt((a[:n].reshape(-1, 480) ** 2).mean(1) + 1e-12)
    act = fr[fr > fr.max() * 0.03]  # frames with speech (ignore the pauses)
    rms = float(np.sqrt((act ** 2).mean())) if len(act) else float(fr.mean())
    a = a * (10 ** (VOICE_RMS_DB / 20) / max(rms, 1e-6))
    over = np.abs(a) > 0.9
    a[over] = np.sign(a[over]) * (0.9 + 0.09 * np.tanh((np.abs(a[over]) - 0.9) / 0.09))
    return a.astype(np.float32)

def sh(cmd): subprocess.run(cmd, shell=True, check=True)

def factcheck_summary(script, test):
    """Log the result of the independent fact check (scripts/NAME.factcheck.json, written by the
    daily task before it pushes the script). The build never blocks on it; the log line is the audit trail."""
    p = os.path.splitext(script)[0] + ".factcheck.json"
    if not os.path.exists(p):
        if not test: log("fact-check: MISSING (no scripts/*.factcheck.json was pushed with this script)")
        return
    try:
        fc = json.load(open(p))
        log(f"fact-check: {fc.get('checked', '?')} claims checked by {fc.get('checker', '?')}; "
            f"{fc.get('supported', '?')} supported, {len(fc.get('corrected', []))} corrected, "
            f"{len(fc.get('removed', []))} removed, {fc.get('rewritten_copied', 0)} copied lines rewritten")
    except Exception as e:
        log(f"fact-check: file unreadable ({e})")

def main(script):
    name = os.path.splitext(os.path.basename(script))[0]
    test = name.startswith("test-")
    side_p = os.path.splitext(script)[0] + ".json"
    side = json.load(open(side_p)) if os.path.exists(side_p) else {}
    configure(side)
    factcheck_summary(script, test)
    blocks = parse(script)
    log(f"{name}: {len(blocks)} blocks, {sum(len(b) for b in blocks)} turns")
    tmp = "/tmp/ep"; os.makedirs(tmp, exist_ok=True)
    sh(f"python {ROOT}/tools/make_chime.py {tmp}/chime.wav && python {ROOT}/tools/make_bgm.py {tmp}/bgm.wav{' weekend' if WEEKEND else ''}")
    chime, _ = sf.read(f"{tmp}/chime.wav", dtype="float32")
    # merge a short opening into the next block and a short closing into the previous one (saves requests)
    if len(blocks) > 2 and words(blocks[0]) < SMALL: blocks = [blocks[0] + blocks[1]] + blocks[2:]
    if len(blocks) > 2 and words(blocks[-1]) < SMALL: blocks = blocks[:-2] + [blocks[-2] + blocks[-1]]
    n_req = sum(len(split_turns(b, MAX_WORDS)) for b in blocks)
    log(f"planned Gemini requests: {n_req}")
    engine_used = set(); voice = []
    remix = os.environ.get("REMIX_VOICE", "").strip()
    if remix:  # re-mix a saved voice track: no TTS requests at all
        v, vsr = sf.read(remix, dtype="float32")
        if v.ndim > 1: v = v.mean(1)
        if vsr != SR: raise SystemExit(f"saved voice track is {vsr} Hz, expected {SR}")
        log(f"remix: reusing saved voice track {remix} ({len(v)/SR/60:.1f} min), no TTS requests"); voice = [v]
        engine_used.add("saved voice"); blocks = []
    for i, turns in enumerate(blocks):
        pieces = []
        for chunk in split_turns(turns, MAX_WORDS):
            a = synth(chunk)
            if a is None:
                log(f"block {i}: falling back to Kokoro"); a = kokoro_block(chunk); engine_used.add("kokoro")
                if "kokoro (offline)" not in VOICE_CHANGED: VOICE_CHANGED.append("kokoro (offline)")
            else: engine_used.add("gemini")
            pieces += [level(a), np.zeros(int(0.25 * SR), np.float32)]
        a = np.concatenate(pieces[:-1])
        if i: voice += [np.zeros(int(0.4 * SR), np.float32), chime * 0.8, np.zeros(int(0.3 * SR), np.float32)]
        voice.append(a)
    sf.write(f"{tmp}/voice.wav", np.concatenate(voice), SR)
    # keep the voice track (uploaded as a workflow artifact) so the mix can be redone without new TTS requests
    sf.write(os.path.join(tmp, f"{name}-voice.flac"), np.concatenate(voice), SR)
    # Voices that sound different are something listeners notice, so such an episode is HELD: built into held/,
    # kept out of the feed, and the owner is alerted. Publish it with the "Release held episode" workflow.
    hold = bool(VOICE_CHANGED) and not test and os.environ.get("PUBLISH_ANYWAY", "") != "1"
    outdir = os.path.join(ROOT, "tests" if test else ("held" if hold else "episodes")); os.makedirs(outdir, exist_ok=True)
    mp3 = os.path.join(outdir, f"{name}.mp3")
    if not test and not hold:  # a remake of an existing day gets a new file name, so podcast apps treat it as a new episode
        old = sorted(f for f in os.listdir(outdir) if f.startswith(name) and f.endswith(".mp3"))
        if old:
            mp3 = os.path.join(outdir, f"{name}-v{len(old) + 1}.mp3")
            for f in old: os.remove(os.path.join(outdir, f)); log("replaced", f)
    # Saturday's groove has drums and a melody, which fight with speech far more than the weekday bed,
    # so it sits lower and ducks harder under the voices.
    mixenv = "MUSIC_VOL=0.10 DUCK_THRESH=0.02 DUCK_RATIO=6 " if WEEKEND else ""
    sh(f"{mixenv}bash {ROOT}/tools/mix.sh {tmp}/voice.wav {tmp}/bgm.wav {mp3}")
    dur = float(subprocess.check_output(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {mp3}", shell=True))
    log(f"wrote {mp3}: {dur/60:.1f} min, engines: {sorted(engine_used)}")
    if not test:
        entry = {"desc": side.get("desc", ""), "engine": sorted(engine_used)}
        if WEEKEND:
            entry.update(kind="weekend", title=side.get("title", ""), host=side.get("host", ""),
                         guest=[v[0] for k, v in SPEAKERS.items() if k not in ("MAYA", "LEO")])
        if hold:
            json.dump(entry, open(os.path.join(outdir, f"{name}.json"), "w"), indent=1)
            log(f"HELD: voices came from {', '.join(VOICE_CHANGED)} instead of the normal voice; not published")
        else:
            publish(name, mp3, entry)
    write_alert(name, test, hold)
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    open(os.path.join(ROOT, "logs", f"{name}.log"), "w").write("\n".join(LOG) + "\n")

def publish(name, mp3, entry):
    meta_p = os.path.join(ROOT, "episodes", "meta.json")
    meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
    for f in [f for f in meta if f.startswith(name)]: meta.pop(f)
    meta[os.path.basename(mp3)] = entry
    prune(meta); json.dump(meta, open(meta_p, "w"), indent=1)
    build_feed(meta)

def write_alert(name, test, hold=False):
    """Voices that sound different are something listeners notice, so when any part of the episode was read by
    something other than the normal voice model, write /tmp/ep/alert.md; the workflow turns it into a GitHub
    issue, which GitHub emails to the repo owner. (Errors that a retry recovered from don't alert.)"""
    if not VOICE_CHANGED: return
    from collections import Counter
    lines = [f"Episode **{name}**" + (" (test)" if test else "") + (" was **held, not published**: its voices changed."
             if hold else " was published with **different voices**."), "",
             f"- The normal voice model failed, so it used: {', '.join(VOICE_CHANGED)}.",
             "- Errors before the fallback: " + ("; ".join(f"{k} ×{n}" for k, n in Counter(PROBLEMS).items()) or "none logged"),
             "- To redo it with the normal voices, rebuild it once the daily voice limit resets."]
    if hold:
        lines += [f"- To publish it as it is, run the **Release held episode** workflow (Actions tab) with `{name}`. "
                  f"You can listen first: held/{name}.mp3 in the repo."]
    os.makedirs("/tmp/ep", exist_ok=True)
    open("/tmp/ep/alert-title.txt", "w").write(f"Held: {name} — voices changed" if hold else f"{name}: voices changed")
    open("/tmp/ep/alert.md", "w").write("\n".join(lines) + "\n")

KEEP_DAYS = 30  # episodes older than this many days are removed from episodes/ and the feed

def prune(meta):
    files = sorted(f for f in os.listdir(os.path.join(ROOT, "episodes")) if f.endswith(".mp3"))
    if not files: return
    newest = dt.date.fromisoformat(files[-1][:10])
    for f in files:
        if (newest - dt.date.fromisoformat(f[:10])).days >= KEEP_DAYS:
            os.remove(os.path.join(ROOT, "episodes", f)); meta.pop(f, None); log("pruned", f)
    for f in list(meta):
        if not os.path.exists(os.path.join(ROOT, "episodes", f)): meta.pop(f)

def esc(s): return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def build_feed(meta):
    items = []
    for f in sorted(meta, reverse=True):
        p = os.path.join(ROOT, "episodes", f); d = dt.date.fromisoformat(f[:10])
        dur = int(float(subprocess.check_output(f"ffprobe -v error -show_entries format=duration -of csv=p=0 {p}", shell=True)))
        pub = email.utils.format_datetime(dt.datetime(d.year, d.month, d.day, 6, 0, tzinfo=dt.timezone(dt.timedelta(hours=-7))))
        desc = esc(meta[f].get("desc", ""))
        if meta[f].get("kind") == "weekend":
            title = f"Saturday Deep Dive — {d.strftime('%B')} {d.day}" + (f": {meta[f]['title']}" if meta[f].get("title") else "")
        else:
            title = f"Daily Briefing — {d.strftime('%A, %B')} {d.day}"
        items.append(f"""<item>
<title>{esc(title)}</title>
<description>{desc}</description>
<itunes:summary>{desc}</itunes:summary>
<enclosure url="{BASE}/episodes/{f}" length="{os.path.getsize(p)}" type="audio/mpeg"/>
<guid isPermaLink="false">{f}</guid>
<pubDate>{pub}</pubDate>
<itunes:duration>{dur}</itunes:duration>
<itunes:explicit>false</itunes:explicit>
</item>""")
    now = email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
<channel>
<title>Mile High News Daily</title>
<link>{BASE}/</link>
<language>en-us</language>
<description>Your drive-to-work news buddy: a lively 20-minute weekday news show from Denver. Two hosts break down the day in tech, markets, the economy, e-commerce and Colorado, with the Denver weather to start. On Saturdays, a deep-dive conversation on one big topic with a guest. Researched and written with AI from mainstream news sources, with AI-generated voices and AI guest characters.</description>
<itunes:author>Mile High News Daily</itunes:author>
<itunes:owner>
<itunes:name>Mile High News Daily</itunes:name>
<itunes:email>violetliu.boylan@gmail.com</itunes:email>
</itunes:owner>
<itunes:summary>Your drive-to-work news buddy: a lively 20-minute weekday news show from Denver. Two hosts break down the day in tech, markets, the economy, e-commerce and Colorado, with the Denver weather to start. On Saturdays, a deep-dive conversation on one big topic with a guest. Researched and written with AI from mainstream news sources, with AI-generated voices and AI guest characters.</itunes:summary>
<itunes:image href="{BASE}/cover-buddy.png"/>
<itunes:explicit>false</itunes:explicit>
<itunes:category text="News"/>
<lastBuildDate>{now}</lastBuildDate>
{chr(10).join(items)}
</channel>
</rss>
"""
    open(os.path.join(ROOT, "feed.xml"), "w", encoding="utf-8").write(feed)
    log(f"feed rebuilt with {len(items)} episodes")

if __name__ == "__main__":
    main(sys.argv[1])
