#!/bin/sh
# Compiles shaders/ into host/shaders_spv.h with the glslc of the Android NDK. Run it after editing a shader.
set -eu
cd "$(dirname "$0")/.."
. tools/env.sh
out=build/shaders_spv.h
mkdir -p build
{
    echo "// Made by tools/shaders.sh from shaders/. Do not edit."
    echo "#include <stdint.h>"
    for name in ground.vert ground.frag water.vert water.frag sky.vert sky.frag signal.vert signal.frag \
        pulse.vert pulse.frag; do
        "$NDK/shader-tools/linux-x86_64/glslc" --target-env=vulkan1.1 -O -mfmt=c -o build/spv.inc "shaders/$name"
        printf 'static const uint32_t SPV_%s[] =\n' "$(echo "$name" | tr '.a-z' '_A-Z')"
        cat build/spv.inc
        echo ";"
    done
} > "$out"
mv "$out" host/shaders_spv.h
