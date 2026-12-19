"""Publish an episode that was held because its voices changed.
Usage: python tools/release_held.py YYYY-MM-DD"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_episode as b

name = sys.argv[1]
src = os.path.join(b.ROOT, "held", f"{name}.mp3")
if not os.path.exists(src): raise SystemExit(f"no held episode {src}")
entry = json.load(open(os.path.join(b.ROOT, "held", f"{name}.json")))
out = os.path.join(b.ROOT, "episodes")
old = sorted(f for f in os.listdir(out) if f.startswith(name) and f.endswith(".mp3"))
dst = os.path.join(out, f"{name}-v{len(old) + 1}.mp3" if old else f"{name}.mp3")
for f in old: os.remove(os.path.join(out, f))
shutil.move(src, dst); os.remove(os.path.join(b.ROOT, "held", f"{name}.json"))
b.publish(name, dst, entry)
print("released", dst)
