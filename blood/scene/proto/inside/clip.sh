#!/bin/sh
# clip.sh OUT_DIR: 19 s of every signal in turn, each named on screen, after proof.sh OUT_DIR. Frames go through a pipe.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=$(cd "$1" && pwd -P)
"$here/demo.sh" "$out" \
    'working=if t < 3.0 { 0.0 } else if t < 5.0 { 1.0 } else if t < 7.0 { 3.0 } else { 0.0 }' \
    'message=if t >= 7.3 && t < 9.0 { t - 7.3 } else { -1.0 }' \
    'playing=std.num.clamp(4.0 * (t - 9.0), 0.0, 1.0) * std.num.clamp(4.0 * (11.0 - t), 0.0, 1.0)' \
    'charging=std.num.clamp(3.0 * (t - 11.0), 0.0, 1.0) * std.num.clamp(3.0 * (13.0 - t), 0.0, 1.0)' \
    'charge=if t < 13.0 { 0.8 } else { 0.1 }' \
    'need=std.num.clamp(3.0 * (t - 14.5), 0.0, 1.0)' \
    'turn=if t > 16.0 { std.f32.sin((t - 16.0) * 2.1) } else { 0.0 }'
name() { # text from to
    printf "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:text='%s':fontcolor=0xd8cbb4:fontsize=34:x=(w-tw)/2:y=850:enable='between(t,%s,%s)'" "$1" "$2" "$3"
}
rm -f "$out/pipe" && mkfifo "$out/pipe"
nice -n 10 ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s 1080x2340 -r 60 -i "$out/pipe" -vf "fps=30,scale=540:1170:flags=lanczos,\
$(name 'idle - one lonely pulse' 0 3),$(name '1 agent working' 3 5),$(name '3 agents working' 5 7),\
$(name 'a message arrives' 7 9),$(name 'music playing' 9 11),$(name 'charging' 11 13),$(name 'battery low' 13 14.5),\
$(name 'needs you - the minute changes' 14.5 16),$(name 'page swipe - depth' 16 19)" \
    -c:v libx264 -crf 21 -pix_fmt yuv420p -movflags +faststart "$out/inside-signals.mp4" &
(cd "$out/scene" && FRAMES=1 INSIDE_ATLAS="$out/pack/art.rgba" KIND=4 \
    STAGE="night=1 clock=0.06,0.234,0.88,0.13 digits=1405 then=4,1406" PET=0,0,0,0,0,0,0 PET_AT=0.438,0.04,1,0.91 \
    nice -n 10 build/render "$out/pipe" 0.5 0 0 0 1080x2340 19)
wait
rm -f "$out/pipe"
"$here/demo.sh" "$out"
