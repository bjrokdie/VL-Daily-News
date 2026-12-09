#!/bin/bash
# Usage: mix.sh voice.wav music.wav out.mp3
# Music plays alone for 3 s, ducks under the voice, then fades out over 4 s. 64 kbps keeps a 20-min episode ~10 MB.
V="$1"; M="$2"; O="$3"
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$V")
T=$(python3 -c "print($D+7)"); FO=$(python3 -c "print($D+3)")
ffmpeg -loglevel error -y -i "$V" -stream_loop -1 -i "$M" -filter_complex \
"[0:a]aformat=channel_layouts=stereo,adelay=3000|3000,apad=pad_dur=4[v];\
[1:a]atrim=0:$T,volume=0.18,afade=t=in:d=2,afade=t=out:st=$FO:d=4[m];\
[v]asplit[v1][v2];[m][v2]sidechaincompress=threshold=0.03:ratio=4:attack=50:release=600[md];\
[v1][md]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[out]" -map "[out]" -t $T -b:a 64k "$O"
