#!/bin/sh
# demo.sh OUT_DIR name=value... : after proof.sh, gives frame.blood's `proof:` inputs their values (a Blood expression of
# `t`, seconds) and builds the desk again. No names: back to the defaults.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
out=$1
shift
cast="$out/scene/cast.blood"
[ -f "$out/cast.kept" ] && cp "$out/cast.kept" "$cast" || cp "$cast" "$out/cast.kept"
for pair in "$@"; do
    name=${pair%%=*}
    value=${pair#*=}
    value=$(printf '%s' "$value" | sed 's/[&|\\]/\\&/g') # they mean something to sed
    grep -q "// proof:$name\b" "$cast" || { echo "demo.sh: no input $name" >&2; exit 2; }
    sed -i "s|let $name: f32 = .*// proof:$name\b.*|let $name: f32 = $value // proof:$name|" "$cast"
done
export PATH="$HOME/.local/opt/blood-0.0.23:$PATH" BLOOD_CC="${BLOOD_CC:-$HOME/.local/opt/llvm-20/bin/clang}"
"$out/scene/tools/build.sh" desk >/dev/null
