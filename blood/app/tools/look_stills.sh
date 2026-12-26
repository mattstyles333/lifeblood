#!/bin/sh
# Remakes the pictures Settings > Look shows, next/src/main/assets/looks/<look>.webp: each look's real Home, drawn on
# the desk (page_sheet.sh beside this) with made-up words and an empty dock. Needs Pillow with WebP.
#
#   look_stills.sh [--scene look=DIR]... [look]...
#
# look is signal, land, glass, strand, cast, world (Workshop) or voyage; none named means all but voyage. --scene draws that look's
# scene from another blood/scene directory, e.g. --scene cast=../other-tree/blood/scene. The interface over it is
# always this tree's. With none named it also makes auto.webp ("Day and night"): Strand's clock and scene, Cast's scene.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=$here/../../../next/src/main/assets/looks
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '{"slots":[]}' > "$work/dock.json"
scenes= looks=
while [ $# -gt 0 ]; do
    case $1 in
        --scene) scenes="$scenes $2"; shift 2 ;;
        signal|land|glass|strand|cast|world|voyage) looks="$looks $1"; shift ;;
        *) sed -n '2,10p' "$0"; exit 2 ;;
    esac
done
mkdir -p "$out"
for look in ${looks:-signal land glass strand cast world}; do
    # The hour each look is at its most itself.
    case $look in strand) hour=12 ;; cast) hour=20.5 ;; signal) hour=22 ;; *) hour=17.7 ;; esac
    scene=$here/../../scene
    for s in $scenes; do [ "${s%%=*}" = "$look" ] && scene=${s#*=}; done
    "$here/page_sheet.sh" "$look" home --hour "$hour" --slice "dock=$work/dock.json" --scene "$scene" -o "$work/$look.png" >/dev/null
    python3 - "$work/$look.png" "$out/$look.webp" <<'PY'
import io, sys
from PIL import Image
picture = Image.open(sys.argv[1]).convert("RGB").resize((360, 780), Image.LANCZOS)
for quality in range(90, 20, -5):
    data = io.BytesIO()
    picture.save(data, "WEBP", quality=quality, method=6)
    if data.tell() <= 44_000:
        break
open(sys.argv[2], "wb").write(data.getvalue())
print(f"{sys.argv[2].rsplit('/', 1)[1]}: {data.tell()} bytes, quality {quality}")
PY
done
[ -n "$looks" ] && exit 0
for look in strand cast; do
    case $look in strand) hour=12 ;; *) hour=20.5 ;; esac
    scene=$here/../../scene
    for s in $scenes; do [ "${s%%=*}" = "$look" ] && scene=${s#*=}; done
    "$here/page_sheet.sh" "$look" home --hour "$hour" --lines 0 --agents 0 --pet none --no-quote --scene "$scene" \
        --scene-only "$work/$look-scene.png" -o "$work/$look-bare.png" >/dev/null
done
python3 - "$work" "$out/auto.webp" <<'PY'
import sys
from PIL import Image
load = lambda name: Image.open(f"{sys.argv[1]}/{name}.png").convert("RGB")
day, night = load("strand-scene"), load("cast-scene")
day.paste(load("strand-bare").crop((0, 0, 800, 440)), (0, 0))  # Strand's clock is the interface's
# Cast's two columns part at 0.473 of the width; Strand grows until its clock parts there too, after "12:".
day = day.resize((1296, 2808), Image.LANCZOS).crop((0, 0, 1080, 2340))
day.paste(night.crop((511, 0, 1080, 2340)), (511, 0))
day.resize((360, 780), Image.LANCZOS).save(sys.argv[2], "WEBP", quality=90, method=6)
PY
