#!/bin/sh
# proof.sh [OUT_DIR] [--samples N]   bakes the atlas, builds the scratch scene and draws the proof:
# dark.png, day.png (1080x2340, the art in the top 1320) and strip.mp4 (2 s of the art). Needs Blender 5.3 and ffmpeg.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${1:-/tmp/opencode/photo}
[ $# -gt 0 ] && shift
blender=${BLENDER:-$HOME/.local/opt/blender-5.3/blender}
mkdir -p "$out/bake"
if [ ! -f "$out/bake/atlas.rgba" ] || [ $# -gt 0 ]; then
    nice "$blender" -b --factory-startup --python-exit-code 1 -P "$here/bake.py" -- "$out/bake" "$@" | grep '^BAKED'
fi
python3 -P "$here/proof.py" "$here/../.." "$out/scene" >/dev/null
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
"$out/scene/tools/shaders.sh" cast
"$out/scene/tools/build.sh" desk
export PHOTO_ATLAS="$out/bake/atlas.rgba" KIND=4
cd "$out/scene" # the desk library is found from here
for mode in dark:1 day:0; do
    STAGE="night=${mode#*:}" build/render "$out/${mode%:*}.png" 0.5 0 0 0 1080x2340 0.05
done
STAGE="night=1" FRAMES=1 build/render "$out/strip.raw" 0.5 0 0 0 1080x2340 2
ffmpeg -v error -y -f rawvideo -pix_fmt rgba -s 1080x2340 -r 60 -i "$out/strip.raw" -vf "crop=1080:1320:0:0,fps=30" \
    -c:v libx264 -crf 18 -pix_fmt yuv420p "$out/strip.mp4"
rm "$out/strip.raw"
echo "$out"
