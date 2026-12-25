#!/bin/zsh
# usage: fetch.sh NN VIDEOID T   -> work/NN/{meta.json,subs,window.mp4}
if [ $# -lt 3 ]; then echo "usage: fetch.sh NN VIDEOID CITE_SEC  -> ~/agent/editing-taste-2026-12-20/work/NN/{window.mp4,window_start.txt,full.info.json,full.*.json3}"; exit 2; fi
NN=$1; VID=$2; T=$3
D=~/agent/editing-taste-2026-12-20/work/$NN; mkdir -p $D; cd $D || exit 1
find . -maxdepth 1 \( -name 'window*' -o -name 'full.*' -o -name analysis.json \) -delete  # yt-dlp keeps an old window.mp4; old sound hits would fit the wrong clip
URL="https://www.youtube.com/watch?v=$VID"
S=$(( T>60 ? T-60 : 0 )); E=$(( T+120 ))
yt-dlp -q --no-warnings --skip-download --write-info-json --write-auto-subs --write-subs --sub-langs "en.*,en" --sub-format json3 -o "full.%(ext)s" "$URL" >log.txt 2>&1 || echo "META_FAIL" >>log.txt
yt-dlp -q --no-warnings -f "bv*[height<=720]+ba/b[height<=720]/b" --merge-output-format mp4 \
  --download-sections "*$S-$E" --force-keyframes-at-cuts -o "window.%(ext)s" "$URL" >>log.txt 2>&1 || echo "DL_FAIL" >>log.txt
[ -f window.mp4 ] && echo "$S" > window_start.txt
ls -la $D | grep -E "window|json" ; tail -3 log.txt
