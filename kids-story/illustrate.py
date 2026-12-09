"""用 Gemini 图像模型为一篇故事画绘本插画（16:9）。

用法: python kids-story/illustrate.py kids-story/art/wandou-gongzhu.json
需要环境变量 GEMINI_IMAGE_KEY（开了付费的 Google AI key；没有就用 GEMINI_API_KEY）。
先画一张角色设定图 _characters.png，之后每个场景都把它当参考图，保证人物长相一致。
已经存在的图片会跳过：想重画哪一张，就把那张删掉再运行。
"""
import base64, json, os, sys, time, urllib.request, urllib.error

KEY = os.environ.get("GEMINI_IMAGE_KEY") or os.environ.get("GEMINI_API_KEY", "")
ONLY = [s for s in os.environ.get("ONLY", "").replace(",", " ").split() if s]


def http(url, body, headers=None):
    h = {"Content-Type": "application/json", "x-goog-api-key": KEY}
    h.update(headers or {})
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=h)
    return json.load(urllib.request.urlopen(req, timeout=300))


def biggest_b64(obj):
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


def via_interactions(model, prompt, refs):
    items = [{"type": "text", "text": prompt}] + [
        {"type": "image", "mime_type": "image/png", "data": base64.b64encode(r).decode()} for r in refs]
    return http("https://generativelanguage.googleapis.com/v1beta/interactions",
                {"model": model, "input": items,
                 "response_format": {"type": "image", "aspect_ratio": "16:9", "image_size": "2K"}},
                {"Api-Revision": "2026-05-20"})


def via_generate_content(model, prompt, refs):
    parts = [{"text": prompt}] + [{"inlineData": {"mimeType": "image/png", "data": base64.b64encode(r).decode()}} for r in refs]
    return http(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"contents": [{"parts": parts}],
                 "generationConfig": {"responseModalities": ["IMAGE"],
                                      "imageConfig": {"aspectRatio": "16:9", "imageSize": "2K"}}})


METHODS = [("gemini-nano-banana-2.1", via_interactions),
           ("gemini-3.1-flash-image", via_generate_content),
           ("gemini-2.5-flash-image", via_generate_content)]
_good = None


def draw(prompt, refs, out):
    global _good
    order = ([_good] if _good else []) + [m for m in METHODS if m is not _good]
    for model, fn in order:
        for attempt in range(3):
            try:
                b64 = biggest_b64(fn(model, prompt, refs))
                if len(b64) < 5000: raise ValueError("响应里没有图片")
                data = base64.b64decode(b64)
                open(out, "wb").write(data)
                print(f"  ok {os.path.basename(out)} via {model} ({len(data)//1024} KB)", flush=True)
                _good = (model, fn)
                return True
            except urllib.error.HTTPError as e:
                msg = e.read().decode(errors="replace")[:300]
                print(f"  {model} HTTP {e.code}: {msg}", flush=True)
                if e.code in (401, 403): raise SystemExit("key 被拒绝，或这个 key 没开通付费（图像模型没有免费额度）")
                if (e.code == 429 or e.code >= 500) and attempt < 2: time.sleep(20); continue
                break
            except Exception as e:
                print(f"  {model} error: {e}", flush=True)
                break
    return False


def main():
    spec_path = sys.argv[1]
    spec = json.load(open(spec_path, encoding="utf-8"))
    outdir = os.path.splitext(spec_path)[0]
    os.makedirs(outdir, exist_ok=True)
    style = spec["style"]
    sheet = os.path.join(outdir, "_characters.png")
    if not os.path.exists(sheet):
        print("角色设定图")
        if not draw(spec["characters"] + "\n\nStyle: " + style.replace("Wide 16:9 composition; keep the bottom fifth of the frame calm and uncluttered (subtitles will go there).", ""), [], sheet):
            raise SystemExit("角色设定图失败")
    ref = open(sheet, "rb").read()
    failed = []
    for name, scene in spec["scenes"].items():
        out = os.path.join(outdir, f"{name}.png")
        if os.path.exists(out) or (ONLY and name not in ONLY):
            continue
        print(name)
        prompt = (f"Illustrate this scene from the fairy tale 'The Princess and the Pea' for a children's picture book.\n"
                  f"Scene: {scene}\n\nStyle: {style}\n\n"
                  f"The attached image is the character sheet: draw any character named in CAPITALS exactly as they look there "
                  f"(same face, hair, clothes and colors), but do not copy the sheet's layout or plain background.")
        if not draw(prompt, [ref], out):
            failed.append(name)
    if failed:
        print("这些没画成功，重跑一次会只补画它们:", failed)


if __name__ == "__main__":
    main()
