#!/bin/sh
# tools/pet.sh shaders    after editing shaders/pet* or over*: makes host/pet_spv.h, which is committed
# tools/pet.sh build      the desk build of the scene (which has Bloody in it) and build/pet_render
# tools/pet.sh show       both of the above, then the sheet and the clip into build/pet/
set -eu
cd "$(dirname "$0")/.."
. tools/env.sh
mkdir -p build

shaders() {
    out=build/pet_spv.h
    {
        echo "// Made by tools/pet.sh shaders from shaders/. Do not edit."
        echo "#include <stdint.h>"
        for name in pet.vert pet.frag over.vert over.frag; do
            "$NDK/shader-tools/linux-x86_64/glslc" --target-env=vulkan1.1 -O -mfmt=c -o build/pet.inc "shaders/$name"
            printf 'static const uint32_t SPV_%s[] =\n' "$(echo "$name" | tr '.a-z' '_A-Z')"
            cat build/pet.inc
            echo ";"
        done
    } > "$out"
    mv "$out" host/pet_spv.h
    out=build/mech_spv.h
    {
        echo "// Made by tools/pet.sh shaders from shaders/. Do not edit."
        echo "#include <stdint.h>"
        for name in mech.vert mech.frag; do
            "$NDK/shader-tools/linux-x86_64/glslc" --target-env=vulkan1.1 -O -mfmt=c -o build/pet.inc "shaders/$name"
            printf 'static const uint32_t SPV_%s[] =\n' "$(echo "$name" | tr '.a-z' '_A-Z')"
            cat build/pet.inc
            echo ";"
        done
    } > "$out"
    mv "$out" host/mech_spv.h
}

build() {
    sh tools/build.sh desk
    "${BLOOD_CC:-clang}" -std=c11 -O2 -Wall -Wextra -Werror -D_GNU_SOURCE -Ibuild/include tools/pet_render.c \
        build/desk/libopagent_scene.so -l:libvulkan.so.1 -Wl,-rpath,"$PWD/build/desk" -o build/pet_render
}

case "${1:-}" in
shaders) shaders ;;
build) build ;;
show) shaders; build; python3 tools/pet_show.py ;;
*) echo "usage: tools/pet.sh shaders|build|show" >&2; exit 2 ;;
esac
