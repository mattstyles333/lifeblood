#!/bin/sh
# clip.sh OUT_DIR: the 6 s proof, after proof.sh OUT_DIR. Two agents work, a message runs in, the view sweeps (standing
# in for a page swipe), the minute changes at 4 s and something needs you from 4.8 s. Frames go through a pipe.
set -eu
out=$(cd "$1" && pwd -P)
cp "$out/scene/cast.blood" "$out/cast.kept"
sed -i 's/out.shared.mood.z + 0.25/out.shared.mood.z + 0.8 * std.f32.sin(t * 1.25) + 0.25/' "$out/scene/cast.blood"
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
"$out/scene/tools/build.sh" desk >/dev/null
for needs in 0 1; do
    rm -f "$out/pipe" && mkfifo "$out/pipe"
    nice -n 10 ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s 1080x2340 -r 60 -i "$out/pipe" \
        -vf fps=30,scale=540:1170:flags=lanczos -c:v libx264 -crf 19 -pix_fmt yuv420p "$out/part$needs.mp4" &
    (cd "$out/scene" && AGENTS=2 FRAMES=1 INSIDE_ATLAS="$out/pack/dark.rgba" KIND=4 \
        STAGE="night=1 clock=0.06,0.234,0.88,0.13 digits=1405 needs=$needs then=2,1406" \
        PET=0,0,0,0,0,0,0 PET_AT=0.415,0.04,1,0.915 build/render "$out/pipe" 0.5 0 0 0 1080x2340 6)
    wait
done
ffmpeg -v error -y -i "$out/part0.mp4" -i "$out/part1.mp4" -filter_complex \
    "[0]trim=0:4.8,setpts=PTS-STARTPTS[a];[1]trim=4.8:6,setpts=PTS-STARTPTS[b];[a][b]concat=n=2" \
    -c:v libx264 -crf 20 -pix_fmt yuv420p -movflags +faststart "$out/inside-live.mp4"
rm -f "$out/pipe" "$out/part0.mp4" "$out/part1.mp4"
cp "$out/cast.kept" "$out/scene/cast.blood"
