#!/bin/sh
# tools/look_sheet.sh strand|cast|workshop|voyage [OUT.png]
# One sheet of a stage in its states, left to right and top to bottom: Home noon, Home night, needs you, 0 agents,
# 2 agents, 5 agents, Sessions, app sheet, calm, 130 % text. Build the desk first (tools/build.sh desk). Needs Pillow.
set -eu
cd "$(dirname "$0")/.."
case "${1:-}" in
strand) kind=3 ;; cast) kind=4 ;; workshop) kind=5 ;; voyage) kind=6 ;;
*) echo "usage: tools/look_sheet.sh strand|cast|workshop|voyage [OUT.png]" >&2; exit 2 ;;
esac
out=${2:-build/sheet_$1.png}
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
clock="clock=0.08,0.09,0.6,0.09"
working() { # how many marks of agents at work
    n=0 y=0.56
    while [ "$n" -lt "$1" ]; do
        printf ' mark=2,0.08,%s,0.84,0.035' "$y"
        n=$((n + 1)) y=$(awk "BEGIN { print $y + 0.04 }")
    done
}
floor=" mark=6,0,0.76,1,0.01"
# name time calm agents stage
shot() {
    PET=0,0,0,0,0,0,0 KIND=$kind LAMPS=$4 STAGE="$clock $5" \
        build/render "$dir/$1.png" "$2" 0.2 0 "$3" 1080x2340 2 >/dev/null
}
shot 0 0.5 0 2 "$(working 2)$floor"
shot 1 0.02 0 2 "night=1$(working 2)$floor"
shot 2 0.5 0 2 "needs=1 mark=1,0.08,0.5,0.84,0.05 mark=5,0.55,0.59,0.35,0.04 mark=2,0.08,0.65,0.84,0.035$floor"
shot 3 0.5 0 0 "$floor"
shot 4 0.5 0 2 "$(working 2)$floor"
shot 5 0.5 0 5 "$(working 5)$floor"
shot 6 0.5 0 2 "views=0,1,0,0$(working 2)"
shot 7 0.5 0 2 "views=0,0,1,0"
shot 8 0.5 1 2 "$(working 2)$floor"
shot 9 0.5 0 2 "text=1.3 clock=0.08,0.09,0.76,0.117$(working 2)$floor"
python3 -P - "$dir" "$out" <<'PY'
import sys
from PIL import Image
sheet = Image.new("RGB", (360 * 5 + 16, 780 * 2 + 4), (255, 0, 255))
for i in range(10):
    shot = Image.open(f"{sys.argv[1]}/{i}.png").convert("RGB").resize((360, 780))
    sheet.paste(shot, (364 * (i % 5), 784 * (i // 5)))
sheet.save(sys.argv[2])
PY
echo "$out"
