#!/bin/sh
# proto/deep/render.sh [build|shot OUT.png [time]|...]: Deep, before it is wired in. A copy of the scene in $DEEP_DIR
# (/tmp/opencode/deep/scene) has Deep standing in Cast's place (KIND=4); nothing in the tree is touched.
# `render.sh build` copies and builds; then run $DEEP_DIR/build/render as the top of tools/render.c says.
set -eu
here=$(cd "$(dirname "$0")/../.." && pwd)
dir=${DEEP_DIR:-/tmp/opencode/deep/scene}
mkdir -p "$dir"
for d in host shaders tools; do mkdir -p "$dir/$d"; cp -u "$here/$d"/*.* "$dir/$d/"; done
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
# The art loader (feat/clockwork's host/baked.c), and Deep's art under the rows its bake fills. The wiring does this
# with a row in the host's table of kinds; here it is patched into the copy.
rm -f "$dir/host/stage.c"
python3 -P - "$here" "$dir" <<'PY'
import sys
here, dir = sys.argv[1:]
def edit(path, src, pairs):
    s = open(src).read()
    for a, b in pairs:
        assert a in s, (path, a)
        s = s.replace(a, b, 1)
    open(path, 'w').write(s)
edit(dir + '/host/stage.c', here + '/host/stage.c', [
    ('#include "cast_spv.h"\n', '#include "cast_spv.h"\n#include "baked.h"\n#pragma clang diagnostic ignored "-Wc23-extensions"\nstatic const uint8_t DEEP_ART[] = {\n#embed "deep_art.bin"\n};\n'),
    ('    return !plan->tex_w || maps_late(g, kind)\n',
     '    if (kind == SCENE_CAST && !baked_load(DEEP_ART, sizeof(DEEP_ART), to + offsets[1] + (size_t)576 * 1024 * 4, plan->tex_w, plan->tex_h - 576))\n        return false;\n    return !plan->tex_w || maps_late(g, kind)\n'),
])
edit(dir + '/package.blood', here + '/package.blood', [('"host/stage.c"]', '"host/stage.c", "host/baked.c"]'), ('libs: ["dl", "m"]', 'libs: ["dl", "m", "z"]')])
PY
# Bloody's light and skin in Deep go by Deep's own number; in the copy it stands in Cast's.
sed -i 's/const int DEEP = 10;/const int DEEP = 4;/' "$dir/shaders/pet.frag"
sed -i 's/priv const DEEP_KIND: u32 = 10/priv const DEEP_KIND: u32 = 4/' "$dir/pet_light.blood"
grep -q 'DEEP = 4;' "$dir/shaders/pet.frag" && grep -q 'DEEP_KIND: u32 = 4' "$dir/pet_light.blood"
cd "$dir"
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
nice -n 10 tools/shaders.sh cast
nice -n 10 sh tools/pet.sh shaders
nice -n 10 tools/build.sh desk
