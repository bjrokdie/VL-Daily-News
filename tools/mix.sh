#!/bin/bash
# Usage: mix.sh voice.wav music.wav out.mp3
# Music plays alone for 3 s, ducks under the voice, then fades out over 4 s. 64 kbps keeps a 20-min episode ~10 MB.
# The finished mix is loudness-normalized (two-pass loudnorm) to -14 LUFS, true peak about -1.5 dBTP,
# so episodes play at about the same volume as music in Apple Podcasts / CarPlay.
# Music level and ducking can be set with MUSIC_VOL, DUCK_THRESH, DUCK_RATIO (Saturday uses a quieter bed).
# Music bed is kept ~16 LU under the voices while they talk; normalization raises voice and music by the same amount, so the balance never changes.
set -e
V="$1"; M="$2"; O="$3"
MUSIC_VOL="${MUSIC_VOL:-0.13}"; DUCK_THRESH="${DUCK_THRESH:-0.03}"; DUCK_RATIO="${DUCK_RATIO:-4}"
TARGET_I="${TARGET_LUFS:--14}"; TARGET_TP=-1.5; TARGET_LRA=11
SR=$(ffprobe -v error -select_streams a:0 -show_entries stream=sample_rate -of csv=p=0 "$V")
D=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$V")
T=$(python3 -c "print($D+7)"); FO=$(python3 -c "print($D+3)")
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
ffmpeg -loglevel error -y -i "$V" -stream_loop -1 -i "$M" -filter_complex \
"[0:a]aformat=channel_layouts=stereo,adelay=3000|3000,apad=pad_dur=4[v];\
[1:a]atrim=0:$T,volume=$MUSIC_VOL,afade=t=in:d=2,afade=t=out:st=$FO:d=4[m];\
[v]asplit[v1][v2];[m][v2]sidechaincompress=threshold=$DUCK_THRESH:ratio=$DUCK_RATIO:attack=50:release=600[md];\
[v1][md]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[out]" -map "[out]" -t $T -c:a pcm_s16le "$TMP/mix.wav"
# Pass 1: measure loudness.
STATS=$(ffmpeg -hide_banner -nostats -i "$TMP/mix.wav" \
  -af "loudnorm=I=$TARGET_I:TP=$TARGET_TP:LRA=$TARGET_LRA:print_format=json" -f null - 2>&1 \
  | python3 -c "import sys,json;t=sys.stdin.read();j=json.loads(t[t.rindex('{'):t.rindex('}')+1]);print(j['input_i'],j['input_tp'],j['input_lra'],j['input_thresh'],j['target_offset'])")
read MI MTP MLRA MTH OFF <<< "$STATS"
# Pass 2: apply linear normalization with the measured values, then encode.
ffmpeg -loglevel error -y -i "$TMP/mix.wav" -af \
"loudnorm=I=$TARGET_I:TP=$TARGET_TP:LRA=$TARGET_LRA:measured_I=$MI:measured_TP=$MTP:measured_LRA=$MLRA:measured_thresh=$MTH:offset=$OFF:linear=true,alimiter=limit=0.84:level=false" \
  -ar "$SR" -b:a 64k "$O"
echo "loudness: measured $MI LUFS -> target $TARGET_I LUFS"
