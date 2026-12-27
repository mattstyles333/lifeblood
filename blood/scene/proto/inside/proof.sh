#!/bin/sh
# proof.sh OUT_DIR   packs OUT_DIR/bake (bake.py) and builds the desk with Inside in Cast's place. After it:
#   cd OUT_DIR/scene && INSIDE_ATLAS=OUT_DIR/pack/dark.rgba KIND=4 STAGE="night=1 clock=0.06,0.25,0.88,0.13 digits=1405" build/render a.png
set -eu
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"
out=$(cd "$1" && pwd -P)
if git -C "$out" rev-parse --show-toplevel >/dev/null 2>&1; then
    echo "proof.sh: $out is inside a git tree; give a scratch folder" >&2
    exit 2
fi
python3 -P "$here/pack.py" "$out/bake" "$out/pack"
python3 -P "$here/proof.py" "$here/../.." "$out/scene" "$out/pack"
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
"$out/scene/tools/shaders.sh" cast
sh "$out/scene/tools/pet.sh" shaders
"$out/scene/tools/build.sh" desk
rm -f "$out/cast.kept"
