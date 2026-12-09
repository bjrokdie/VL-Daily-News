"""免费画绘本插画：用 Hugging Face 上公开的 FLUX.1-schnell 演示（不用注册、不花钱），
失败时退回 Pollinations 免费接口。不支持参考图，所以靠固定的人物描述 + 固定 seed 让人物尽量一致。

用法: ONLY="door stack" python kids-story/illustrate_free.py kids-story/art/wandou-gongzhu.json
输出到 kids-story/art/<名字>-free/<场景>.png，已有的图会跳过。
"""
import json, os, re, shutil, sys, time, urllib.parse, urllib.request
from PIL import Image

ONLY = [s for s in os.environ.get("ONLY", "").replace(",", " ").split() if s]
W, H = 1344, 768

# FLUX 不能看参考图，每一幕都把人物外观写全，尽量保持一致
CAST = {
    "PRINCE": "the prince (a kind young man, short golden hair, small gold crown, blue tunic with gold belt, red cape, brown boots)",
    "PRINCESS": "the princess (a gentle young woman, long wavy chestnut-brown hair, rosy cheeks, simple soft-pink dress)",
    "KING": "the king (a round jolly old man, fluffy white beard, gold crown, red velvet robe, purple cape)",
    "QUEEN": "the queen (a slender woman, dark hair in a bun, gold crown, lavender-purple gown)",
}
STYLE = ("children's picture book illustration, hand-painted gouache and colored pencil on textured paper, "
         "warm soft lighting, rich detail, cozy bedtime mood, cute rounded characters with big expressive eyes, "
         "painterly, no text, no letters, no watermark")


def prompt_for(scene):
    for k, v in CAST.items():
        scene = re.sub(rf"\b{k}\b", v, scene)
    scene = re.sub(r"(Leave|Show|Medium|Close|Split|Dramatic|Dreamy).*$", "", scene).strip() or scene
    return f"{STYLE}. {scene}"


def via_hf(prompt, seed, out):
    from gradio_client import Client
    c = Client("black-forest-labs/FLUX.1-schnell")
    res = c.predict(prompt=prompt, seed=seed, randomize_seed=False, width=W, height=H,
                    num_inference_steps=4, api_name="/infer")
    path = res[0] if isinstance(res, (list, tuple)) else res
    Image.open(path).convert("RGB").save(out)


def via_pollinations(prompt, seed, out):
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt)
           + f"?width=1024&height=576&seed={seed}&nologo=true")
    tmp = out + ".jpg"
    urllib.request.urlretrieve(url, tmp)
    im = Image.open(tmp).convert("RGB"); w, h = im.size
    im.crop((0, 0, w, int(h * 0.94))).resize((W, H)).save(out)  # 去掉角落可能有的小标志
    os.remove(tmp)


def main():
    spec_path = sys.argv[1]
    spec = json.load(open(spec_path, encoding="utf-8"))
    outdir = os.path.splitext(spec_path)[0] + "-free"
    os.makedirs(outdir, exist_ok=True)
    failed = []
    for i, (name, scene) in enumerate(spec["scenes"].items()):
        out = os.path.join(outdir, f"{name}.png")
        if os.path.exists(out) or (ONLY and name not in ONLY):
            continue
        p = prompt_for(scene); seed = 1000 + i
        print(name, flush=True)
        ok = False
        for fn in (via_hf, via_pollinations):
            for attempt in range(2):
                try:
                    fn(p, seed, out); ok = True
                    print(f"  ok via {fn.__name__}", flush=True); break
                except Exception as e:
                    print(f"  {fn.__name__} failed: {str(e)[:200]}", flush=True); time.sleep(50)
            if ok: break
        if not ok: failed.append(name)
        time.sleep(5)
    if failed: print("没画成功:", failed)


if __name__ == "__main__":
    main()
