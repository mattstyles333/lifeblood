#!/bin/sh
# proto/deep/render.sh [build|shot OUT.png [time]|...]: Deep, before it is wired in. A copy of the scene in $DEEP_DIR
# (/tmp/opencode/deep/scene) has Deep standing in Cast's place (KIND=4); nothing in the tree is touched.
# `render.sh build` copies and builds; then run $DEEP_DIR/build/render as the top of tools/render.c says.
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd)
dir=${DEEP_DIR:-/tmp/opencode/deep/scene}
mkdir -p "$dir"
for d in host shaders tools; do mkdir -p "$dir/$d"; cp -u "$here/$d"/* "$dir/$d/"; done
cp -u "$here"/*.blood "$here/package.blood" "$here/package.lock" "$dir/"
[ -d "$here/.blood" ] && cp -ru "$here/.blood" "$dir/" || true
rm -f "$dir/deep.blood" "$dir"/shaders/cast_[0-3].vert "$dir"/shaders/cast_[0-3].frag
sed -e 's/\bDeep\b/Cast/g' -e 's/\bDeep\./Cast./g' -e 's/\bdeep_plan\b/cast_plan/g' -e 's/\bdeep_mesh\b/cast_mesh/g' \
    -e 's/\bdeep_bake\b/cast_bake/g' "$here/deep.blood" > "$dir/cast.blood"
for n in 0 1 2 3; do
    for e in vert frag; do
        if [ -f "$here/shaders/deep_$n.$e" ]; then cp "$here/shaders/deep_$n.$e" "$dir/shaders/cast_$n.$e"; fi
    done
done
sed -i "s/kind == STRAND || kind == CAST || kind == WORKSHOP/kind == STRAND || kind == WORKSHOP/" "$dir/bedside.blood"
cd "$dir"
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
nice -n 10 tools/shaders.sh cast
nice -n 10 tools/build.sh desk
