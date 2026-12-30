"""Rebuild feed.xml from episodes.json (only episodes listed there are public).
python3 build.py    Add a new entry WITHOUT "pub" and it is stamped with the current time."""
import json,os,re,subprocess
from xml.sax.saxutils import escape as e
from email.utils import formatdate
os.chdir(os.path.dirname(os.path.abspath(__file__)))
B="https://bjrokdie.github.io/VL-Daily-News/kids-show"; T="Long, Long Ago in China: Easy Chinese Stories for Kids"
EMAIL=re.search("<itunes:email>(.*?)<",open("feed.xml",encoding="utf-8").read())[1]
D="""Easy Chinese stories for kids who are just starting to learn Chinese. Each short episode opens with a little English, teaches one Chinese phrase to say out loud, and then tells an old Chinese tale in simple, slow Mandarin.

Listen, laugh, and say it with Sister Star!

星星姐姐讲故事：给刚开始学中文的小朋友。每集一个简单的中国老故事，学一句中文，跟着大声说。

Stories are written with AI and narrated by an AI-generated voice."""
eps=json.load(open("episodes.json",encoding="utf-8")); items=""
assert len({x["n"] for x in eps})==len(eps)==len({x["file"] for x in eps}), "duplicate episode"
for x in sorted(eps,key=lambda x:-x["n"]):
    x.setdefault("pub",formatdate(usegmt=True)); f=x["file"]
    dur=round(float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f])))
    items+=f'''<item><title>{e(x["title"])}</title><description>{e(x["desc"])}</description><enclosure url="{B}/{f}" length="{os.path.getsize(f)}" type="audio/mpeg"/>
<guid isPermaLink="false">long-long-ago-{x["n"]:03d}</guid><pubDate>{x["pub"]}</pubDate><itunes:duration>{dur}</itunes:duration><itunes:episode>{x["n"]}</itunes:episode><itunes:explicit>false</itunes:explicit></item>
'''
json.dump(eps,open("episodes.json","w",encoding="utf-8"),ensure_ascii=False,indent=1)
open("feed.xml","w",encoding="utf-8").write(f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>{e(T)}</title><link>{B}/</link><atom:link href="{B}/feed.xml" rel="self" type="application/rss+xml"/><language>zh-cn</language>
<description>{e(D)}</description><itunes:author>Sister Star 星星姐姐</itunes:author>
<itunes:owner><itunes:name>Long, Long Ago in China</itunes:name><itunes:email>{e(EMAIL)}</itunes:email></itunes:owner>
<itunes:image href="{B}/cover.png"/><itunes:explicit>false</itunes:explicit><itunes:type>episodic</itunes:type>
<itunes:category text="Kids &amp; Family"><itunes:category text="Stories for Kids"/></itunes:category>
{items}</channel></rss>
''')
print("feed:",len(eps),"episodes")
