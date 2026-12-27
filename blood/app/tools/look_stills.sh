#!/bin/sh
# Remakes the pictures Settings > Look shows, next/src/main/assets/looks/<look>.webp: each look's real Home, drawn on
# the desk (page_sheet.sh beside this) with made-up words and an empty dock. Needs Pillow with WebP.
#
#   look_stills.sh [--scene look=DIR]... [look]...
#   look_stills.sh --lock [file]...
#
# --lock remakes the lock screen's pictures, next/src/main/assets/lock/: each look's scene alone at 1080x2340, no clock,
# digits or words, and cast-night for "Day and night";
# then <look>-bloody.webp, his clear layer (asleep in cast-night), set over it on the phone.
# Files named (cast-gimbal, say) are the only ones written; none named remakes them all.
# Build the desk first (blood/scene/tools/build.sh desk).
#
# look is a wire name in kit/themes.blood (or voyage-seat); none named means all the seven first ones. --scene draws that look's
# scene from another blood/scene directory, e.g. --scene cast=../other-tree/blood/scene. The interface over it is
# always this tree's. "Day and night" shows cast.webp.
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
        if wanted "$1-bloody"; then
            (
                export PET=$4,0,0,0,0,0,0 PET_AT=$5,${8:-0.078},0,${7:-0.80}
                draw "$work/pet.png" "$2" "$3" "$6" "$size"
            )
            python3 -P "$here/lock_still.py" "$1" "$work/bare.png" "$out/$1-bloody.webp" "$work/pet.png" bloody
        fi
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
    shot world 5 0.55 0 0.882 "$floors" 0.696 0.068 1242x2691
    shot voyage 6 0.74 0 0.865 ""
    # From the pilot's seat he sits in the couch (`SEAT_PET_*` of scene/voyage.blood).
    export VOYAGE_VIEW=seat; shot voyage-seat 6 0.74 0 0.527 "" 0.216 0.080; unset VOYAGE_VIEW
    shot jungle 13 0.74 0 0.466 "" 0.855 0.058
    shot window 9 0.917 0 0.478 "night=1" 0.83 0.042
    # Place themes by night, his feet and size as on Home. A clock box low down hangs Clockwork's and Desert's art clear
    # of the phone's clock; lock_still.py moves Inside and Deep down.
    shot clockwork 7 0.924 0 0.784 "night=1 clock=0.06,0.57,0.88,0.17" 0.838 0.059
    shot inside 8 0.917 0 0.464 "night=1" 0.909 0.059
    shot deep 10 0.917 0 0.44 "night=1" 0.85 0.047
    shot desert 12 0.917 0 0.556 "night=1 clock=0.06,0.55,0.88,0.17" 0.885 0.030
    shot ice 15 0.917 0 0.73 "night=1 clock=0.06,0.55,0.88,0.17" 0.76 0.038
    shot filings 18 0.917 0 0.393 "night=1" 0.915 0.034
    shot web 17 0.917 0 0.447 "night=1" 0.84 0.038
    shot nixie 16 0.917 0 0.638 "night=1 clock=0.03,0.30,0.94,0.55" 0.919 0.039
    shot candles 19 0.917 0 0.431 "night=1 clock=0.03,0.05,0.94,0.55" 0.88 0.029
    shot shore 11 0.587 0 0.527 "night=1 clock=0.03,0.55,0.94,0.20" 0.918 0.058
    shot city 20 0.917 0 0.4645 "night=1 clock=0.03,0.05,0.94,0.55" 0.872 0.037
    shot hive 21 0.917 0 0.452 "night=1" 0.915 0.050
    # The same picture twice is kept once: LockLook.kt reads the plain look's where a variant's is not there.
    for same in voyage-seat:voyage voyage-seat-bloody:voyage-bloody cast-night:cast; do
        if cmp -s "$out/${same%:*}.webp" "$out/${same#*:}.webp"; then rm "$out/${same%:*}.webp"; fi
    done
    du -cb "$out"/*.webp | tail -1
    exit 0
fi
scenes= looks=
while [ $# -gt 0 ]; do
    case $1 in
        --scene) scenes="$scenes $2"; shift 2 ;;
        *) grep -q "wire: \"${1%-seat}\"" "$here/../../kit/themes.blood" || { sed -n '2,10p' "$0"; exit 2; }; looks="$looks $1"; shift ;;
    esac
done
mkdir -p "$out"
# voyage-seat is Voyage from the pilot's seat.
for look in ${looks:-signal land glass strand cast world voyage voyage-seat}; do
    # The hour each look is at its most itself.
    case $look in strand | inside | deep | window | nixie | web | filings | candles | shore | city | hive) hour=22 ;; clockwork) hour=22.17 ;; cast) hour=20.5 ;; signal) hour=22 ;; *) hour=17.7 ;; esac
    scene=$here/../../scene
    for s in $scenes; do [ "${s%%=*}" = "$look" ] && scene=${s#*=}; done
    view=ship
    case $look in *-seat) view=seat ;; esac
    VOYAGE_VIEW=$view "$here/page_sheet.sh" "${look%-seat}" home --hour "$hour" --slice "dock=$work/dock.json" --scene "$scene" -o "$work/$look.png" >/dev/null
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
