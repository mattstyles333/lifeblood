#!/bin/sh
# Remakes the pictures Settings > Look shows, next/src/main/assets/looks/<look>.webp: each look's real Home, drawn on
# the desk (page_sheet.sh beside this) with made-up words and an empty dock. Needs Pillow with WebP.
#
#   look_stills.sh [--scene look=DIR]... [look]...
#   look_stills.sh --lock [file]...
#
# --lock remakes the lock screen's pictures, next/src/main/assets/lock/: each look's scene alone at 1080x2340, no clock,
# digits or words, and cast-night for "Day and night";
# then <look>-<pet>.webp, one clear layer for each pet (asleep in cast-night), set over it on the phone.
# Files named (cast-gimbal, say) are the only ones written; none named remakes them all.
# Build the desk first (blood/scene/tools/build.sh desk).
#
# look is signal, land, glass, strand, cast, world (Workshop) or voyage; none named means all of them. --scene draws that look's
# scene from another blood/scene directory, e.g. --scene cast=../other-tree/blood/scene. The interface over it is
# always this tree's. With none named it also makes auto.webp ("Day and night"): Strand's clock and scene, Cast's scene.
set -eu
# Voyage's sky goes by the date and the second: one moment, so that a remake comes out the same.
export VOYAGE_AT=64000
here=$(cd "$(dirname "$0")" && pwd)
out=$here/../../../next/src/main/assets/looks
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '{"slots":[]}' > "$work/dock.json"
if [ "${1:-}" = --lock ]; then
    shift
    only=" $* "
    wanted() { [ "$only" = "  " ] || case $only in *" $1 "*) true ;; *) false ;; esac; }
    out=$here/../../../next/src/main/assets/lock
    mkdir -p "$out"
    cd "$here/../../scene"
    # name, scene kind, time of day, the pet's state (0 awake, 1 asleep), his feet, extra stage words; his middle, his
    # height and the render's size where a look needs its own. Each look is drawn bare and then once with each pet.
    draw() { # png, kind, time, stage words, size; the pet comes from the environment
        KIND=$2 LAMPS=0 STAGE="views=1,0,0,0 clock=0,0,0,0 digits=____ $4" \
            build/render "$1" "$3" 0.2 0 1 "$5" 2 >/dev/null
    }
    shot() {
        size=${9:-1080x2340}
        draw "$work/bare.png" "$2" "$3" "$6" "$size"
        if wanted "$1"; then python3 -P "$here/lock_still.py" "$1" "$work/bare.png" "$out/$1.webp"; fi
        who=0
        for pet in bloody gimbal oxide; do
            if ! wanted "$1-$pet"; then who=$((who + 1)); continue; fi
            (
                tall=${8:-0.12}
                # Oxide is half as wide again as the others, so he is drawn smaller to clear the fingerprint mark.
                [ $who = 2 ] && tall=$(awk "BEGIN { print $tall * 0.70 }")
                export PET=$4,0,0,0,0,0,0 PET_AT=$5,$tall,0,${7:-0.80} PET_WHO=$who
                draw "$work/pet.png" "$2" "$3" "$6" "$size"
            )
            python3 -P "$here/lock_still.py" "$1" "$work/bare.png" "$out/$1-$pet.webp" "$work/pet.png" "$pet"
            who=$((who + 1))
        done
    }
    floor="mark=6,0,0.90,1,0.01"
    # Four floors lift the Workshop's window out from behind the phone's clock and leave it plain wall.
    floors="mark=6,0,0.0,1,0.02 mark=6,0,0.50,1,0.035 mark=6,0,0.74,1,0.13 mark=6,0,0.87,1,0.01"
    [ $# -gt 0 ] || rm -f "$out"/*.webp
    shot land 0 0.74 0 0.865 ""
    shot signal 1 0.90 0 0.865 ""
    shot glass 2 0.74 0 0.737 ""
    shot strand 3 0.50 0 0.68 "$floor night=1" 0.27 0.10
    shot cast 4 0.85 0 0.865 "$floor"
    shot cast-night 4 0.02 1 0.865 "$floor"
    # Drawn 15 % larger and cut from the bottom left, which takes the red cable clear of the clock's last figure.
    shot world 5 0.55 0 0.882 "$floors" 0.696 0.104 1242x2691
    shot voyage 6 0.74 0 0.865 ""
    du -cb "$out"/*.webp | tail -1
    exit 0
fi
scenes= looks=
while [ $# -gt 0 ]; do
    case $1 in
        --scene) scenes="$scenes $2"; shift 2 ;;
        signal|land|glass|strand|cast|world|voyage) looks="$looks $1"; shift ;;
        *) sed -n '2,10p' "$0"; exit 2 ;;
    esac
done
mkdir -p "$out"
for look in ${looks:-signal land glass strand cast world voyage}; do
    # The hour each look is at its most itself.
    case $look in strand) hour=22 ;; cast) hour=20.5 ;; signal) hour=22 ;; *) hour=17.7 ;; esac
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
