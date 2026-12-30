# Rebuild: python3 build.py CONTACT_EMAIL (run inside kids-show/)
import os,subprocess,sys
from xml.sax.saxutils import escape as e
from email.utils import formatdate
B="https://bjrokdie.github.io/VL-Daily-News/kids-show"; EMAIL=sys.argv[1]; T="Long, Long Ago in China: Easy Chinese Stories for Kids"
D="""Easy Chinese stories for kids who are just starting to learn Chinese. Each short episode opens with a little English, teaches one Chinese phrase to say out loud, and then tells an old Chinese tale in simple, slow Mandarin.

Listen, laugh, and say it with Sister Star!

星星姐姐讲故事：给刚开始学中文的小朋友。每集一个简单的中国老故事，学一句中文，跟着大声说。

Stories are written with AI and narrated by an AI-generated voice."""
ED="""A tiny mouse wants to win the great animal race. But he is small, he is slow, and he is scared of water! Can his friend the ox help?

Tonight's Chinese words: 加油！(jiā yóu) Go, go, go!

十二生肖赛跑：小老鼠怎么得了第一？

Written with AI and narrated by an AI-generated voice."""
f="001-the-great-animal-race.mp3"; dur=round(float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f])))
open("feed.xml","w",encoding="utf-8").write(f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>{e(T)}</title><link>{B}/</link><atom:link href="{B}/feed.xml" rel="self" type="application/rss+xml"/><language>zh-cn</language>
<description>{e(D)}</description><itunes:author>Sister Star 星星姐姐</itunes:author>
<itunes:owner><itunes:name>Long, Long Ago in China</itunes:name><itunes:email>{e(EMAIL)}</itunes:email></itunes:owner>
<itunes:image href="{B}/cover.png"/><itunes:explicit>false</itunes:explicit><itunes:type>episodic</itunes:type>
<itunes:category text="Kids &amp; Family"><itunes:category text="Stories for Kids"/></itunes:category>
<item><title>The Great Animal Race 十二生肖赛跑</title><description>{e(ED)}</description><enclosure url="{B}/{f}" length="{os.path.getsize(f)}" type="audio/mpeg"/>
<guid isPermaLink="false">long-long-ago-001</guid><pubDate>{formatdate(usegmt=True)}</pubDate><itunes:duration>{dur}</itunes:duration><itunes:episode>1</itunes:episode><itunes:explicit>false</itunes:explicit></item>
</channel></rss>
''')
