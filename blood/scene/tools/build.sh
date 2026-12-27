#!/bin/sh
# tools/build.sh android   build/libopagent_scene.so for arm64 phones
# tools/build.sh desk      build/desk/libopagent_scene.so and build/render, which draws the scene to a PNG
set -eu
cd "$(dirname "$0")/.."
. tools/env.sh
python3 -I tools/varyings.py
mkdir -p build/desk build/include
case "${1:-}" in
android)
    # Blood finds the NDK's own compiler; one set for this host would be used instead of it.
    env -u BLOOD_CC "$BLOOD" build scene.tick --emit cdylib --target android-arm64 -o build/libopagent_scene.so
    ;;
desk)
    # The NDK's Vulkan headers are the same on every system.
    for dir in vulkan vk_video; do
        cp -r "$NDK/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/include/$dir" build/include/
    done
    "$BLOOD" build scene.tick --emit cdylib -o build/desk/libopagent_scene.so
    "${BLOOD_CC:-clang}" -std=c11 -O2 -Wall -Wextra -Werror -D_GNU_SOURCE tools/render.c build/desk/libopagent_scene.so \
        -Wl,-rpath,"$PWD/build/desk" -lm -o build/render
    ;;
*) echo "usage: tools/build.sh android|desk" >&2; exit 2 ;;
esac
