"""按任务清单画图（免费的 Hugging Face 公开模型）。

用法: python kids-story/art_job.py kids-story/art/jobs/xxx.json
清单格式: {"probe": ["空间名", ...],   # 可选：打印这些空间的接口说明
           "jobs": [{"out": "kids-story/art/.../a.png", "prompt": "...", "engine": "schnell" | "kontext",
                     "input": "参考图路径（kontext 用）", "seed": 1, "w": 1344, "h": 768}]}
已存在的 out 会跳过。
"""
import json, os, sys, time, traceback, urllib.error
from PIL import Image

KONTEXT_SPACES = ["black-forest-labs/FLUX.1-Kontext-Dev"]
_clients = {}


def client(space):
    from gradio_client import Client
    if space not in _clients:
        tok = os.environ.get("HF_TOKEN") or None
        try:
            _clients[space] = Client(space, token=tok) if tok else Client(space)
        except TypeError:
            _clients[space] = Client(space, hf_token=tok)
    return _clients[space]


def first_image_path(res):
    if isinstance(res, str): return res
    if isinstance(res, dict): return res.get("path") or res.get("url")
    if isinstance(res, (list, tuple)):
        for r in res:
            p = first_image_path(r)
            if p and str(p).lower().split("?")[0].endswith((".png", ".jpg", ".jpeg", ".webp")): return p
        return first_image_path(res[0])
    return None


def schnell(job):
    c = client("black-forest-labs/FLUX.1-schnell")
    return c.predict(prompt=job["prompt"], seed=job.get("seed", 0), randomize_seed=False,
                     width=job.get("w", 1344), height=job.get("h", 768), num_inference_steps=4, api_name="/infer")


def kontext(job):
    from gradio_client import handle_file
    last = None
    for sp in KONTEXT_SPACES:
        try:
            c = client(sp)
            return c.predict(input_image=handle_file(job["input"]), prompt=job["prompt"], seed=job.get("seed", 0),
                             randomize_seed=False, guidance_scale=job.get("guidance", 2.5), steps=job.get("steps", 28),
                             api_name="/infer")
        except Exception as e:
            last = e; print(f"   {sp}: {str(e)[:300]}", flush=True)
    raise last


def klein(job):
    """Cloudflare Workers AI FLUX.2 [klein]：免费额度每天 1 万 neurons（约 40–50 张），最多 4 张参考图保持人物一致。"""
    import base64, io, uuid, urllib.request
    acct, tok = os.environ["CF_ACCOUNT_ID"], os.environ["CF_API_TOKEN"]
    model = job.get("model", "@cf/black-forest-labs/flux-2-klein-4b")
    fields = {"prompt": job["prompt"], "width": str(job.get("w", 1344)), "height": str(job.get("h", 768))}
    if "seed" in job: fields["seed"] = str(job["seed"])
    files = {}
    for i, ref in enumerate(job.get("refs", [])[:4]):
        im = Image.open(ref).convert("RGB"); im.thumbnail((500, 500))  # 参考图必须小于 512x512
        b = io.BytesIO(); im.save(b, "PNG"); files[f"input_image_{i}"] = b.getvalue()
    bd = uuid.uuid4().hex; body = b""
    for k, v in fields.items():
        body += f"--{bd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode()
    for k, v in files.items():
        body += f"--{bd}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{k}.png\"\r\nContent-Type: image/png\r\n\r\n".encode() + v + b"\r\n"
    body += f"--{bd}--\r\n".encode()
    req = urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}", data=body,
                                 headers={"Authorization": f"Bearer {tok}", "Content-Type": f"multipart/form-data; boundary={bd}"})
    try:
        resp = json.load(urllib.request.urlopen(req, timeout=300))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:400]}")
    img = (resp.get("result") or {}).get("image")
    if not img: raise RuntimeError(f"no image: {str(resp)[:300]}")
    path = f"/tmp/klein_{uuid.uuid4().hex}.png"
    open(path, "wb").write(base64.b64decode(img))
    return path


def main():
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    for sp in spec.get("probe", []):
        try:
            print(f"===== {sp}"); client(sp).view_api(print_info=True)
        except Exception as e:
            print(f"probe {sp} failed: {e}")
    ok = bad = 0
    for job in spec.get("jobs", []):
        out = job["out"]
        if os.path.exists(out): continue
        os.makedirs(os.path.dirname(out), exist_ok=True)
        print(os.path.basename(out), flush=True)
        done = False
        for attempt in range(2):
            try:
                res = {"kontext": kontext, "klein": klein}.get(job.get("engine"), schnell)(job)
                path = first_image_path(res)
                im = Image.open(path).convert("RGB")
                if "w" in job and job.get("engine") == "kontext":
                    im = im.resize((job["w"], job["h"]), Image.LANCZOS) if abs(im.width / im.height - job["w"] / job["h"]) < 0.05 else im
                im.save(out); print(f"  ok {im.size}", flush=True); done = True; ok += 1; break
            except Exception as e:
                msg = str(e)
                print(f"  failed: {msg[:400]}", flush=True)
                if "quota" in msg.lower() or "exceeded" in msg.lower() or "HTTP 429" in msg:
                    print("  GPU quota reached; stopping this run", flush=True)
                    print(f"done ok={ok} bad={bad + 1}"); return
                time.sleep(20)
        if not done: bad += 1
    print(f"done ok={ok} bad={bad}")


if __name__ == "__main__":
    main()
