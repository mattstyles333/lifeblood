#!/bin/sh
# tools/adreno.sh [theme|number|shader ...]   Adreno 740 statistics and an estimated cost per frame, without a phone.
#
# Needs a built Mesa Turnip and its noop drm-shim (see tools/adreno.py --help for how): ADRENO_MESA is its build folder.
# Needs lavapipe (the system's llvmpipe Vulkan) for the covered pixels, and builds build/render and the capture layer.
# A theme is a name of kit/themes (land, signal, glass, ... candles) or its number; a shader name (glass.frag) keeps only
# that shader's theme and lists its hot loops. No argument means every theme.
# ADRENO_OUT (build/adreno) gets <theme>.stats.jsonl, <theme>.draws.jsonl, the assembly in asm/ and report.md.
set -eu
cd "$(dirname "$0")/.."
: "${ADRENO_MESA:?set ADRENO_MESA to a Mesa build folder with Turnip and the freedreno noop drm-shim (tools/adreno.py --help)}"
TURNIP="$ADRENO_MESA/src/freedreno/vulkan/freedreno_devenv_icd.x86_64.json"
SHIM="$ADRENO_MESA/src/freedreno/drm-shim/libfreedreno_noop_drm_shim.so"
LVP="${ADRENO_LAVAPIPE:-/usr/share/vulkan/icd.d/lvp_icd.json}"
for f in "$TURNIP" "$SHIM" "$LVP"; do [ -f "$f" ] || { echo "adreno.sh: no $f" >&2; exit 1; }; done
exec python3 tools/adreno.py --turnip "$TURNIP" --shim "$SHIM" --lavapipe "$LVP" "$@"
