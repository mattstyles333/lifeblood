#!/bin/sh
# tools/shaders.sh [land|signal|glass|flat]...   all of them without a name
# Compiles shaders/ into host/<kind>_spv.h with the glslc of the Android NDK. Run it after editing a shader. Each kind of
# scene has a header of its own, so work on one never touches another's.
set -eu
cd "$(dirname "$0")/.."
. tools/env.sh
mkdir -p build
[ $# -gt 0 ] || set -- land signal glass flat
for kind; do
    case "$kind" in
    land) names="ground.vert ground.frag water.vert water.frag sky.vert sky.frag" ;;
    signal) names="signal.vert signal.frag pulse.vert pulse.frag" ;;
    glass) names="glass_back.vert glass_back.frag glass.vert glass.frag" ;;
    flat) names="flat.vert copy.frag join.frag shrink.frag soften.frag panel.vert panel.frag" ;;
    *) echo "no such kind: $kind" >&2; exit 2 ;;
    esac
    out="build/${kind}_spv.h"
    {
        echo "// Made by tools/shaders.sh from shaders/. Do not edit."
        echo "#include <stdint.h>"
        for name in $names; do
            "$NDK/shader-tools/linux-x86_64/glslc" --target-env=vulkan1.1 -O -mfmt=c -o "build/$kind.inc" "shaders/$name"
            printf 'static const uint32_t SPV_%s[] =\n' "$(echo "$name" | tr '.a-z' '_A-Z')"
            cat "build/$kind.inc"
            echo ";"
        done
    } > "$out"
    mv "$out" "host/${kind}_spv.h"
done
