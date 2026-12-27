#!/bin/sh
# proof.sh OUT_DIR   path-traces the crust, builds the scratch scene with Volcano in Cast's place and draws dark.png.
# `. OUT_DIR/env` then `cd OUT_DIR/scene` and build/render with KIND=4 draws any other state.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?usage: proof.sh OUT_DIR}
mkdir -p "$out/bake"
out=$(cd "$out" && pwd -P)
if git -C "$out" rev-parse --show-toplevel >/dev/null 2>&1; then
    echo "proof.sh: $out is inside a git tree; give a scratch folder" >&2
    exit 2
fi
# The crust takes some minutes and Blender 5.3: redone when its sources or an explicit FRESH=1 ask.
blender=${BLENDER:-$HOME/.local/opt/blender-5.3/blender}
if [ "${FRESH:-}" = 1 ] || [ ! -f "$out/bake/crust.npz" ] || [ "$here/crust.py" -nt "$out/bake/crust.npz" ]; then
    OMP_NUM_THREADS=6 nice -n 10 python3 -P "$here/crust.py" "$out/bake/crust.npz"
    rm -f "$out/bake/night.png"
fi
if [ ! -f "$out/bake/night.png" ] || [ "$here/render.py" -nt "$out/bake/night.png" ]; then
    : "${SCANS:?give SCANS=<folder with r50/ and dr/, see docs/sources.md>}"
    nice -n 10 "$blender" -b --factory-startup --python-exit-code 1 -P "$here/render.py" -- "$out/bake/crust.npz" \
        "$SCANS" "$out/bake" day,height,light0,light1,light2,light3,light4,night --samples 48 >/dev/null
    rm -f "$out/bake/art.bin"
fi
if [ ! -f "$out/bake/figures.npz" ] || [ "$here/figures.py" -nt "$out/bake/figures.npz" ]; then
    OMP_NUM_THREADS=8 nice -n 10 python3 -P "$here/figures.py" "$out/bake/figures.npz"
    rm -f "$out/bake/art.bin"
fi
if [ ! -f "$out/bake/art.bin" ] || [ "$here/pack.py" -nt "$out/bake/art.bin" ]; then
    python3 -P "$here/pack.py" "$out/bake" "$out/bake/figures.npz" "$out/bake/art.bin"
fi
python3 -P "$here/proof.py" "$here/../.." "$out/scene" "$out/bake/art.bin"
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
nice -n 10 "$out/scene/tools/shaders.sh" cast
nice -n 10 "$out/scene/tools/build.sh" desk
