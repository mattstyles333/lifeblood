#!/bin/sh
# proof.sh OUT_DIR   bakes the crust (about 3 s), builds the scratch scene with Volcano in Cast's place and draws dark.png.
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
if [ ! -f "$out/bake/art.bin" ] || [ "$here/bake.c" -nt "$out/bake/art.bin" ] || [ "$here/pack.py" -nt "$out/bake/art.bin" ] \
    || [ "$here/glyphs.py" -nt "$out/bake/art.bin" ]; then
    rm -f "$out/bake/art.bin"
    ${CC:-gcc} -O3 -march=native -fopenmp -o "$out/bake/bake" "$here/bake.c" -lm
    OMP_NUM_THREADS=24 nice -n 10 "$out/bake/bake" "$out/bake" >/dev/null
    python3 -P "$here/pack.py" "$out/bake/crust.rgba" "$out/bake/art.bin"
fi
python3 -P "$here/proof.py" "$here/../.." "$out/scene" "$out/bake/art.bin"
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
nice -n 10 "$out/scene/tools/shaders.sh" cast
nice -n 10 "$out/scene/tools/build.sh" desk
