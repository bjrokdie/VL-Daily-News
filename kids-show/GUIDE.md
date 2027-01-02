# Long, Long Ago in China: how an episode is made

Listener: a first grader in the US, English speaker, second year of Chinese. The first story tried (kids-story/stories/nian-shou-full-sample.txt, 245 different characters) lost her after a minute or two; yutu-zai-nali.txt (63) was too easy. **Model to copy: kids-story/stories/shengxiao-saipao.txt: she understood all of it (December 30), so this is the right level. Keep it there.**

## Script
- Paragraphs separated by a blank line. Paragraph 1 is the English intro (35-42 words, ~20-25 s): "Hi friends! I'm Sister Star. Tonight's story is ... [one hook, a question] Tonight's Chinese words: X！ pinyin! It means: ... Say it with me: X！ Great! Let's begin!"
- Everything after it is Chinese only. 480-560 Chinese characters, 110-145 different ones. One or two short sentences per paragraph (aim for under 25 characters). Everyday words. No idioms, no literary words; if a hard word is needed, show it through action and repeat it.
- One phrase per episode (2-4 characters, fun to shout). It comes back at least 4 times inside the story, spoken by characters or with 小朋友，我们一起说. Not a phrase already used in episodes.json.
- A real plot with a problem and a turn, clear cause and effect, a warm or funny ending. No plot that depends on an abstract idea (reflections, metaphors), and check for logic slips.
- Ends like the model: 好啦，故事讲完了 + one easy question + 想一想…… + answer; 最后，我们来学一句话 with the phrase three times, each followed by 到你啦……; then the signature ending.
- **Signature ending: the last four paragraphs of EVERY episode, word for word (Violet asked for the same ending each time). It replaces the model's last line. Start the "night" music at 月亮出来了.**

      月亮出来了，星星也亮了。

      星星姐姐要回家了。

      明天，我们再讲一个，很久很久以前的故事。

      小朋友，晚安！做个好梦！

- Bedtime for six-year-olds: nothing cruel, frightening, about death, or preachy. Soften or skip.
- Traditional, public-domain tales only, retold in our own words. Not modern authored ones (小马过河, 小猫钓鱼, 神笔马良, 小蝌蚪找妈妈 ...).
- Never use the name Violet or Kinsey, or say "mom".

## Audio
- Voice Leda. Never change voices or models; never set ALLOW_NEWS_MODEL (that quota belongs to Mile High News Daily).
- The Chinese must be ONE take (one chunk in the log).
- Reading speed: about 2.2 Chinese characters a second, like episode 1. If the log says 语速没达标, record again once; if it still says so, don't publish.
- Music through mix.py. Sound effects only from sfx/ (real recordings), at most 4, only where the story clearly calls for one, never one that could confuse the plot. None is fine. Never the synthetic effects in soundscape.py: they sounded fake.
- 3 to 5 minutes in total.
- If a recording is over 5 minutes only because it was read slowly, and every other check passes, speed up the voice MP3 a little before mixing (ffmpeg atempo, 1.08 at most, never above about 2.2 Chinese characters a second), run mix.py and all the checks again, then publish. Tell her it was sped up. If it would need more than 1.08, treat it as a failed check.

## Story ideas (skip ones already in episodes.json)
**Next episode (Violet chose it, for January 2, 2027): 狐假虎威.** Use it for the next new episode; once it is in episodes.json, ignore this line.

年兽来了 (easy retelling, phrase 过年好; good for January before Lunar New Year, February 6, 2027), 猴子捞月, 曹冲称象, 司马光砸缸, 狐假虎威, 守株待兔, 井底之蛙, 拔苗助长, 画蛇添足, 掩耳盗铃, 刻舟求剑, 亡羊补牢, 愚公移山, 铁杵磨针, 叶公好龙, 对牛弹琴, 自相矛盾, 塞翁失马, 孔融让梨, 鲤鱼跳龙门, 后羿射日, 女娲补天, 盘古开天地, 夸父追日, 嫦娥和玉兔, 牛郎织女, 田螺姑娘, 花木兰, 东郭先生, 南辕北辙, 元宵的故事, 腊八粥的故事.
