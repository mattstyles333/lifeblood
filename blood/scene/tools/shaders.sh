#!/bin/sh
# tools/shaders.sh [land|signal|glass|flat|<stage kind>]...   all of them without a name
# Compiles shaders/ into host/<kind>_spv.h with the glslc of the Android NDK. Run it after editing a shader. Each kind of
# scene has a header of its own, so work on one never touches another's.
set -eu
cd "$(dirname "$0")/.."
. tools/env.sh
mkdir -p build
# A stage is any kind with a shaders/<kind>_0.vert.
[ $# -gt 0 ] || set -- land signal glass flat $(ls shaders/*_0.vert | sed 's|shaders/\(.*\)_0.vert|\1|')
# The weather's numbers are said once, in pet.blood: every shader gets them from there as PET_RAIN and so on.
weathers=$(sed -n 's/^pub const \(PET_\(RAIN\|SUN\|COLD\|SNOW\|CLOUD\|FOG\)\): u32 = \([0-9]*\)$/-D\1=\3/p' pet.blood)
[ "$(echo "$weathers" | wc -l)" -eq 6 ] || { echo "pet.blood: expected six PET_ weather constants" >&2; exit 1; }
for kind; do
    case "$kind" in
    land) names="ground.vert ground.frag sky.vert sky.frag cloud.frag" ;;
    signal) names="signal.vert signal.frag pulse.vert pulse.frag" ;;
    glass) names="glass_back.vert glass_back.frag glass.vert glass.frag" ;;
    flat) names="flat.vert copy.frag join.frag shrink.frag soften.frag panel.vert panel.frag" ;;
    *)
        [ -f "shaders/${kind}_0.vert" ] || { echo "no such kind: $kind" >&2; exit 2; }
        # A stage's pipeline n is shaders/<kind>_<n>.vert and .frag, 0 to 3; the table says which there are.
        names=""
        for n in 0 1 2 3; do
            [ -f "shaders/${kind}_$n.vert" ] && names="$names ${kind}_$n.vert ${kind}_$n.frag"
        done ;;
    esac
    out="build/${kind}_spv.h"
    {
        echo "// Made by tools/shaders.sh from shaders/. Do not edit."
        echo "#include <stdint.h>"
        for name in $names; do
            "$NDK/shader-tools/linux-x86_64/glslc" --target-env=vulkan1.1 -O $weathers -mfmt=c -o "build/$kind.inc" "shaders/$name"
            printf 'static const uint32_t SPV_%s[] =\n' "$(echo "$name" | tr '.a-z' '_A-Z')"
            cat "build/$kind.inc"
            echo ";"
        done
        case "$kind" in
        land | signal | glass | flat) ;;
        *)
            big=$(echo "$kind" | tr 'a-z' 'A-Z')
            echo "static const StageShader SHADERS_$big[STAGE_PIPES] = {"
            for n in 0 1 2 3; do
                [ -f "shaders/${kind}_$n.vert" ] || continue
                v="SPV_${big}_${n}_VERT" f="SPV_${big}_${n}_FRAG"
                echo "    [$n] = { $v, sizeof($v), $f, sizeof($f) },"
            done
            echo "};" ;;
        esac
    } > "$out"
    mv "$out" "host/${kind}_spv.h"
done
# no pipeline may pass more between its stages than every device allows
python3 -I tools/varyings.py
