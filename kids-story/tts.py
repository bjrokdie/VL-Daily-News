"""把一篇儿童故事稿用 Gemini TTS 读成 MP3（开头结尾加八音盒《小星星》）。

用法: python kids-story/tts.py kids-story/stories/xxx.txt out.mp3 [声音名]
需要环境变量 GEMINI_API_KEY。故事稿里用空行分段。

注意：每日新闻 (tools/build_episode.py) 主要用 gemini-3.8-flash-tts，
它的免费额度每天只有 10 次。这里优先用其他模型，各模型额度分开算，
尽量不占新闻的额度；3.8 只作最后的备选。
"""
import base64, io, json, os, re, subprocess, sys, time, urllib.request, urllib.error
import numpy as np
import soundfile as sf

SR = 24000
KEY = os.environ.get("GEMINI_API_KEY", "")
# 英文段落（每集开头给孩子的简短英文介绍）用英文的语气说明
STYLE_EN = ("a warm, gentle, cheerful big-sister voice talking to a six-year-old at bedtime, "
            "relaxed and unhurried pace, clear and friendly")
STYLE = ("温柔、亲切、有画面感的睡前故事语气，像妈妈给四到八岁的孩子讲故事，语速稍慢，"
         "角色说话时稍微变换语气，拟声词读得生动有趣")


def http(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "x-goog-api-key": KEY})
    return json.load(urllib.request.urlopen(req, timeout=600))


def is_english(text):
    import re
    return len(re.findall(r"[\u4e00-\u9fff]", text)) < len(re.findall(r"[A-Za-z]+", text))


def req_generate_content(model, text, voice):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    prompt = (f"Read the following aloud in {STYLE_EN}. Chinese words in it are read in natural Mandarin:\n\n{text}"
              if is_english(text) else f"请用{STYLE}的语气朗读以下内容（语速慢一点，每句话之间稍微停一下）：\n\n{text}")
    return http(url, {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}})


def req_interactions(model, text, voice):
    return http("https://generativelanguage.googleapis.com/v1beta/interactions", {
        "model": model,
        "input": [{"type": "user_input", "content": [{"type": "text", "text": text,
                   "annotations": [{"type": "speech_metadata", "style": STYLE_EN if is_english(text) else STYLE}]}]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]}})


# 2.5 的中文语速最接近想要的慢速（约每秒 2.4 字），放第一；3.1 读得偏快
METHODS = [("gemini-2.5-flash-preview-tts", req_generate_content),
           ("gemini-3.1-flash-tts-preview", req_generate_content),
           ("gemini-3.8-flash-tts", req_interactions)]
# 3.8 是每日新闻用的模型（每天只有 10 次免费额度），故事默认不用它，免得占掉新闻的额度；
# 真要用时在环境变量里设 ALLOW_NEWS_MODEL=1
if os.environ.get("ALLOW_NEWS_MODEL") != "1":
    METHODS = [m for m in METHODS if m[0] != "gemini-3.8-flash-tts"]


def find_audio(obj):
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
        data, _ = sf.read(io.BytesIO(raw), dtype="float32")
        return data if data.ndim == 1 else data.mean(1)
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0


def check_audio(audio, text):
    """模型偶尔会返回大段静音或半截音频：时长不合理或有超过 4 秒的静音就判为失败。"""
    import re
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    words = len(re.findall(r"[A-Za-z]+", text))
    est = cjk * 0.27 + words * 0.4  # 慢速讲故事大约的秒数
    dur = len(audio) / SR
    if cjk > 150:  # 长的中文正文：看实际语速。太快初学的孩子跟不上（约每秒 2.2 字时 一年级的初学者完全听得懂）
        cps = cjk / dur
        if cps > 2.9:
            return f"语速太快（每秒 {cps:.2f} 字，{dur:.0f} 秒）"
        if cps < 1.6:
            return f"语速太慢（每秒 {cps:.2f} 字，{dur:.0f} 秒）"
    elif dur > est * 1.8 + 10:
        return f"太长（{dur:.0f} 秒，预计约 {est:.0f} 秒）"
    if dur < est * 0.4:
        return f"太短（{dur:.0f} 秒，预计约 {est:.0f} 秒）"
    a = np.abs(np.asarray(audio, dtype=np.float32))
    win = int(SR * 0.1)
    if len(a) > win:
        lvl = a[: len(a) // win * win].reshape(-1, win).max(axis=1)
        quiet = lvl < 0.01 * (lvl.max() + 1e-9)
        run = best = 0
        for q in quiet:
            run = run + 1 if q else 0
            best = max(best, run)
        if best * 0.1 > 4:
            return f"中间有 {best*0.1:.0f} 秒静音"
    return ""


TARGET_CPS = 2.4  # 中文目标语速：每秒约 2.4 个汉字（含句间停顿）


def slow_down(audio, text):
    """中文读得太快时，用 ffmpeg atempo 放慢（音调不变），最多放慢到 0.85 倍。"""
    import re
    if is_english(text):
        return audio
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    dur = len(audio) / SR
    cps = cjk / max(dur, 1e-3)
    if cps <= TARGET_CPS * 1.06:
        return audio
    f = max(0.85, TARGET_CPS / cps)
    print(f"  语速 {cps:.2f} 字/秒，放慢到 {f:.2f} 倍")
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                          "-af", f"atempo={f:.3f}", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
                         input=np.asarray(audio, dtype=np.float32).tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32)


def slow_down_by(audio, f):
    out = subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-",
                          "-af", f"atempo={f:.3f}", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-"],
                         input=np.asarray(audio, dtype=np.float32).tobytes(), capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float32)


def tts(text, voice, prefer=None):
    if is_english(text):
        # 英文开场用 3.1：语气更生动（比如 "LOUD noises!" 会读得很有感觉）；中文正文不受影响
        order = sorted(METHODS, key=lambda m: m[0] != "gemini-3.1-flash-tts-preview")
    else:
        order = sorted(METHODS, key=lambda m: m[0] != prefer)  # 先用这一集已经在用的模型，音色和语速保持一致
    for model, fn in order:
        near = None  # 只差语速的录音里，最接近目标的一条
        for attempt in range(3):
            try:
                b64 = find_audio(fn(model, text, voice))
                if len(b64) < 1000:
                    raise ValueError("响应里没有音频")
                audio = pcm_from_b64(b64)
                bad = check_audio(audio, text)
                if bad:
                    print(f"  {model} 音频异常：{bad}")
                    if bad.startswith("语速"):
                        gap = abs(len(re.findall(r"[\u4e00-\u9fff]", text)) / (len(audio) / SR) - 2.2)
                        if near is None or gap < near[0]:
                            near = (gap, audio)
                    if attempt < 2:
                        continue  # 同一模型再试一次
                    if near:
                        print(f"  语速没达标，用最接近的一条：{model}, {len(near[1])/SR:.1f}s")
                        return near[1], model
                    break
                print(f"  ok: {model}, {len(audio)/SR:.1f}s")
                return audio, model
            except urllib.error.HTTPError as e:
                print(f"  {model} HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
                if e.code in (401, 403):
                    raise SystemExit("API key 被拒绝")
                if (e.code == 429 or e.code >= 500) and attempt < 2:
                    time.sleep(30); continue
                break  # 400/404 或额度用完：换下一个模型
            except Exception as e:
                print(f"  {model} error: {e}")
                break
    raise SystemExit("所有 Gemini TTS 模型都失败了，看上面的日志")


def music_box():
    def note(f, dur=0.42):
        t = np.arange(int(SR * dur)) / SR
        return 0.18 * np.exp(-3.5 * t) * (np.sin(2*np.pi*f*t) + .3*np.sin(4*np.pi*f*t) + .1*np.sin(6*np.pi*f*t))
    C, D, E, F, G, A = 523.25, 587.33, 659.25, 698.46, 783.99, 880.0
    mel = [C, C, G, G, A, A, G, None, F, F, E, E, D, D, C]  # 《小星星》，公有领域
    return np.concatenate([note(f) if f else np.zeros(int(SR * .42)) for f in mel]).astype(np.float32)


def median_f0(audio):
    """人声的中位音高（Hz），用来发现两次生成之间声音不一致。"""
    x = np.asarray(audio, dtype=np.float32)
    fl, hop = int(SR * 0.04), int(SR * 0.02)
    lo, hi = SR // 400, SR // 110
    thr = 0.15 * (np.max(np.abs(x)) + 1e-9)
    f0 = []
    for i in range(0, len(x) - fl, hop * 3):
        fr = x[i:i + fl]
        if np.sqrt(np.mean(fr ** 2)) < thr * 0.3:
            continue
        ac = np.correlate(fr, fr, "full")[fl - 1:]
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.4 * ac[0]:
            f0.append(SR / k)
    return float(np.median(f0)) if f0 else 0.0


def voiced_rms(audio):
    x = np.asarray(audio, dtype=np.float32)
    win = int(SR * 0.05)
    lv = np.sqrt(np.mean(x[: len(x) // win * win].reshape(-1, win) ** 2, axis=1))
    return float(np.mean(lv[lv > 0.2 * lv.max()])) if len(lv) else 1.0


def main():
    import re
    src, out = sys.argv[1], sys.argv[2]
    voice = sys.argv[3] if len(sys.argv) > 3 else "Sulafat"
    if not KEY:
        raise SystemExit("没有 GEMINI_API_KEY")
    paras = [p.strip() for p in open(src, encoding="utf-8").read().split("\n\n") if p.strip()]
    # 中文正文尽量一次读完（CHUNK_CHARS 默认 1200 字）：分几次生成，每次的音色、音高会有差别，听起来像换了人
    chunks, cur = [], ""
    for p in paras:
        if is_english(p):  # 英文开场单独一段读，不影响后面中文的语速
            if cur: chunks.append(cur); cur = ""
            chunks.append(p + "\n\n"); continue
        if cur and len(cur) + len(p) > int(os.environ.get("CHUNK_CHARS", "1200")):
            chunks.append(cur); cur = ""
        cur += p + "\n\n"
    if cur: chunks.append(cur)

    audios, prefer, ref_f0 = [], None, None
    for i, c in enumerate(chunks, 1):
        print(f"第 {i}/{len(chunks)} 块 ({len(c)} 字)")
        audio, used = tts(c, voice, prefer)
        if not is_english(c):
            prefer = used
            f0 = median_f0(audio)
            if ref_f0 is None:
                ref_f0 = f0
            else:
                # 和第一段中文比音高，差太多（>7%）就重新生成，最多再试两次，留最接近的
                best = (abs(f0 - ref_f0) / ref_f0, audio)
                for _ in range(2):
                    if best[0] <= 0.07:
                        break
                    print(f"  音高 {f0:.0f} Hz，和前面 {ref_f0:.0f} Hz 差太多，重新生成")
                    a2, _m = tts(c, voice, prefer)
                    f0 = median_f0(a2)
                    best = min(best, (abs(f0 - ref_f0) / ref_f0, a2), key=lambda b: b[0])
                audio = best[1]
                print(f"  音高差 {best[0]*100:.0f}%")
        audios.append((c, audio))

    # 中文各段：音量对齐第一段，再用同一个倍数统一放慢（每段不同倍数也会听起来不一样）
    zh = [(c, a) for c, a in audios if not is_english(c)]
    if zh:
        ref = voiced_rms(zh[0][1])
        cjk = sum(len(re.findall(r"[\u4e00-\u9fff]", c)) for c, _ in zh)
        dur = sum(len(a) for _, a in zh) / SR
        cps = cjk / max(dur, 1e-3)
        factor = max(0.85, TARGET_CPS / cps) if cps > TARGET_CPS * 1.06 else 1.0
        print(f"中文语速 {cps:.2f} 字/秒，统一放慢倍数 {factor:.2f}")
    gap = np.zeros(int(SR * 0.8), dtype=np.float32)
    parts = []
    for c, a in audios:
        if not is_english(c):
            a = np.asarray(a, dtype=np.float32) * (ref / max(voiced_rms(a), 1e-6))
            if factor < 1.0:
                a = slow_down_by(a, factor)
        parts += [a, gap]
    if os.environ.get("INTRO", "musicbox") == "none":
        full = np.concatenate(parts)
    else:
        m = music_box()
        full = np.concatenate([m, np.zeros(int(SR * .4), dtype=np.float32), *parts, m * np.linspace(1, .3, len(m))])
    full = (full / np.max(np.abs(full)) * 0.9 * 32767).astype(np.int16)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-b:a", "128k", out],
                   input=full.tobytes(), check=True)
    print(f"完成: {out}  ({len(full)/SR:.0f} 秒)")


if __name__ == "__main__":
    main()
