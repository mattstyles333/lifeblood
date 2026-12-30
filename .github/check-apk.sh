#!/usr/bin/env bash
# What the Blood home needs from a built APK; a miss would only show on the phone. Needs ANDROID_HOME and the NDK.
#   check-apk.sh APK              Opagent's minified APK: libraries, names native code looks up, HOME, version, files
#   check-apk.sh --next APK       the same for Opagent Next's minified APK: its package, version and HOME
#   check-apk.sh --libs-only APK  the libraries alone (a debug APK)
# Every failure is reported, then it exits 1.
set -euo pipefail

libs_only=
module=app package=com.lifeblood.launcher home=com.folio.launcher.MainActivity
if [ "${1:-}" = "--libs-only" ]; then libs_only=1; shift
elif [ "${1:-}" = "--next" ]; then module=next package=com.folio.launcher.next home=com.folio.launcher.next.HomeActivity; shift; fi
apk=${1:?usage: check-apk.sh [--next|--libs-only] APK}
test -f "$apk" || { echo "::error::no APK at $apk"; exit 1; }
root=$(cd "$(dirname "$0")/.." && pwd)
ndk=$(sed -n 's/^const val BLOOD_NDK = "\(.*\)"$/\1/p' "$root/buildSrc/src/main/kotlin/BloodLibraries.kt")
llvm="${ANDROID_HOME:?}/ndk/$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
tools=$(ls -d "$ANDROID_HOME"/build-tools/* | sort -V | tail -n 1)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

failed=0
fail() { echo "::error::$*"; failed=1; }

unzip -q "$apk" 'lib/*' 'classes*.dex' 'assets/*' -d "$work" || true

# --- The two libraries, with what the other side looks up in them.
exports() {
  local library=$1; shift
  local file="$work/lib/arm64-v8a/$library" names name
  if [ ! -f "$file" ]; then fail "the APK has no lib/arm64-v8a/$library"; return; fi
  names=$("$llvm/llvm-nm" -D --defined-only "$file" | awk '{print $3}')
  for name in "$@"; do
    grep -qx "$name" <<< "$names" || fail "$library does not export $name"
  done
  echo "$library: present, $# exports checked"
}
exports libnext.so JNI_OnLoad Java_com_folio_launcher_next_Bridge_drawn Java_com_folio_launcher_next_Bridge_flags \
  Java_com_folio_launcher_next_Bridge_row \
  blood_android_open blood_android_close blood_android_event blood_android_snapshot blood_android_reader \
  blood_android_editor
# What scene_jni.c looks up by name: a miss there only shows as a home without its scene.
exports libopagent_scene.so opagent_scene_create opagent_scene_destroy opagent_scene_set_surface \
  opagent_scene_set_state opagent_scene_set_quality opagent_scene_tick opagent_scene_pause \
  opagent_scene_resume opagent_scene_stats opagent_scene_touch opagent_scene_set_panels \
  opagent_scene_set_cache opagent_scene_prepare opagent_scene_set_pet \
  opagent_scene_stir opagent_scene_hurry opagent_scene_set_stage opagent_scene_set_ambience \
  opagent_scene_set_voyage_view opagent_scene_set_offscreen opagent_scene_read \
  Java_com_folio_launcher_next_SceneFigures_read

# --- Every library: arm64 only, 16 KB pages in the ELF and in the zip, stored so it loads from the APK.
for abi in "$work"/lib/*; do
  [ -d "$abi" ] || continue
  [ "$(basename "$abi")" = arm64-v8a ] || fail "the APK has libraries for $(basename "$abi"); only arm64-v8a ships"
done
while IFS= read -r file; do
  aligns=$("$llvm/llvm-readelf" -lW "$file" | awk '$1 == "LOAD" {print $NF}')
  [ -n "$aligns" ] || fail "${file#"$work"/} has no LOAD segment"
  for align in $aligns; do
    (( align >= 0x4000 )) || { fail "${file#"$work"/} has a LOAD segment aligned to $align, under 16 KB"; break; }
  done
done < <(find "$work/lib" -name '*.so' 2>/dev/null)
packed=$(python3 -I -c '
import sys, zipfile
for i in zipfile.ZipFile(sys.argv[1]).infolist():
    if i.filename.startswith("lib/") and i.compress_type != zipfile.ZIP_STORED: print(i.filename)
' "$apk")
[ -z "$packed" ] || fail "compressed libraries, which cannot be loaded from the APK: $packed"
"$tools/zipalign" -c -P 16 4 "$apk" > /dev/null || fail "the zip is not aligned for 16 KB pages (zipalign -c -P 16 4)"

if [ -z "$libs_only" ]; then
  # --- Names native code looks up: command.c, scene_jni.c, android/host/view_jni.inc and the Java_ exports.
  # class | method | signature | native (registered or exported) or java (called from native code)
  lookups='
com/folio/launcher/next/Bridge command ([B)V java
com/folio/launcher/next/Bridge panels ([F)V java
com/folio/launcher/next/Bridge drawn ()I native
com/folio/launcher/next/Bridge flags ()I native
com/folio/launcher/next/Bridge row ()J native
com/folio/launcher/next/Scene open (IF)J native
com/folio/launcher/next/Scene close (J)V native
com/folio/launcher/next/Scene surface (JLandroid/view/Surface;II)V native
com/folio/launcher/next/Scene state (JFFFZ)V native
com/folio/launcher/next/Scene touch (JFF)V native
com/folio/launcher/next/Scene quality (JFI)V native
com/folio/launcher/next/Scene tick (JJ)I native
com/folio/launcher/next/Scene shown (JZ)V native
com/folio/launcher/next/Scene size (J)J native
com/folio/launcher/next/Scene kind (JI)V native
com/folio/launcher/next/Scene panels (J[F)V native
com/folio/launcher/next/Scene pet (J[F)V native
com/folio/launcher/next/Scene agents (JI)V native
com/folio/launcher/next/Scene moved (J)J native
com/folio/launcher/next/Scene counted (ZI)V native
com/folio/launcher/next/Scene meter ([J)V native
com/folio/launcher/next/Scene cache (JLjava/lang/String;)V native
com/folio/launcher/next/Scene prepare (J)Z native
com/folio/launcher/next/Scene stir (J)V native
com/folio/launcher/next/Scene hurry (Z)V native
com/folio/launcher/next/Scene year (JI)V native
com/folio/launcher/next/Scene view (JZ)V native
com/folio/launcher/next/Scene ambience (J[F)V native
com/folio/launcher/next/Scene still ([FIILjava/nio/ByteBuffer;Ljava/lang/String;)Z native
com/folio/launcher/next/Scene memory (J[J)V native
com/folio/launcher/next/SceneFigures read (JII)J native
org/bloodlang/ui/BloodView open (Landroid/content/Context;[BZZ)J native
org/bloodlang/ui/BloodView typeface (JI)Landroid/graphics/Typeface; native
org/bloodlang/ui/BloodView close (J)V native
org/bloodlang/ui/BloodView window (JLandroid/view/Surface;IIF)Z native
org/bloodlang/ui/BloodView event (JIIIIJ[B[ZZZ)I native
org/bloodlang/ui/BloodView takeAnnouncements (J)[B native
org/bloodlang/ui/BloodView readerState (J)[B native
org/bloodlang/ui/BloodView editorState (J)[B native
org/bloodlang/ui/BloodView save (J)[B native
org/bloodlang/ui/BloodView lastFrameWaitNs (J)J native
org/bloodlang/ui/BloodView nextWakeDelayNs (J)J native
org/bloodlang/ui/BloodView frameRateHint (J)J native
'
  : > "$work/dex"
  for dex in "$work"/classes*.dex; do
    [ -f "$dex" ] || continue
    "$tools/dexdump" -l plain "$dex" | awk -F"'" '
      /Class descriptor/ { class = substr($2, 2, length($2) - 2) }
      /^      name  / { name = $2 }
      /^      type  / { type = $2 }
      /^      access  / && type ~ /^\(/ { print class, name, type, ($0 ~ /NATIVE/ ? "native" : "java"), ($0 ~ /STATIC/ ? "static" : "instance") }
    ' >> "$work/dex"
  done
  count=0
  while read -r class name type kind; do
    [ -n "$class" ] || continue
    count=$((count + 1))
    grep -qxF "$class $name $type $kind static" "$work/dex" ||
      fail "the dex has no static $kind $class.$name$type (R8 removed or renamed it, or it changed)"
  done <<< "$lookups"
  echo "dex: $count methods checked"
  # A class a library names but the list above does not is a lookup nobody added here.
  for file in "$work"/lib/arm64-v8a/lib{next,opagent_scene}.so; do
    [ -f "$file" ] || continue
    # grep says 1 for no match, which only the scene's library may: it looks no class up. libnext.so does, so none read
    # there, or a search that fails in either, must not pass with nothing checked.
    status=0
    named=$(grep -aoE '(com/folio/launcher|org/bloodlang)/[A-Za-z0-9_/$]+' "$file") || status=$?
    if (( status > 1 )) || { (( status == 1 )) && [[ $file == */libnext.so ]]; }; then
      fail "no class names could be read from $(basename "$file")"
      continue
    fi
    if ! classes=$(sort -u <<< "$named"); then
      fail "class names from $(basename "$file") could not be sorted"
      continue
    fi
    for class in $classes; do
      grep -q "^$class " <<< "$lookups" || fail "$(basename "$file") names $class, which check-apk.sh does not list"
    done
  done

  # --- What is read by file name, which nothing else would miss: fonts, quotes and the baseline profile.
  files=0
  # Opagent carries next/'s assets too: its build file names that folder.
  dirs=("$root/app/src/main/assets" "$root/next/src/main/assets")
  for dir in "${dirs[@]}"; do
    # A folder that is gone would be read as one with nothing to check.
    [ -n "$(ls -A "$dir" 2>/dev/null)" ] || { fail "no files in ${dir#"$root"/}"; continue; }
    while IFS= read -r file; do
      files=$((files + 1))
      cmp -s "$dir/$file" "$work/assets/$file" || fail "the APK has no assets/$file, or another one"
    done < <(cd "$dir" && find . -type f -printf '%P\n')
  done
  [ -s "$work/assets/dexopt/baseline.prof" ] || fail "the APK has no baseline profile"
  echo "assets: $files files checked"

  # --- One HOME activity, the same one as ever.
  "$ANDROID_HOME"/cmdline-tools/latest/bin/apkanalyzer manifest print "$apk" > "$work/manifest.xml"
  # Android makes each component by its name, so every class the manifest names must be in the dex under it.
  for dex in "$work"/classes*.dex; do "$tools/dexdump" "$dex" | sed -n "s/^ *Class descriptor *: 'L\(.*\);'$/\1/p"; done | tr / . > "$work/classes"
  python3 -I - "$work/manifest.xml" "$home" "$work/classes" "$module" <<'PY' || failed=1
import sys, xml.etree.ElementTree as ET
A = "{http://schemas.android.com/apk/res/android}"
root = ET.parse(sys.argv[1]).getroot()
app = root.find("application")
homes = [
    (node.tag, node.get(A + "name"))
    for node in app
    if node.tag in ("activity", "activity-alias")
    and any(c.get(A + "name") == "android.intent.category.HOME" for c in node.iter("category"))
]
if homes != [("activity", sys.argv[2])]:
    sys.exit(f"::error::HOME must be {sys.argv[2]} alone, not {homes}")
print(f"manifest: one HOME, {sys.argv[2]}")
named = {n.get(A + "name") for n in app if n.tag in ("activity", "service", "receiver", "provider")}
named |= {app.get(A + "name")} | {n.get(A + "targetActivity") for n in app.findall("activity-alias")}
named |= {m.get(A + "name") for m in app.iter("meta-data") if m.get(A + "value") == "androidx.startup"}
classes = set(open(sys.argv[3]).read().split())
missing = sorted(named - classes - {None})
if missing:
    sys.exit(f"::error::the manifest names classes the dex does not have: {missing}")
print(f"manifest: {len(named - {None})} classes it names are in the dex")
if sys.argv[4] == "app":
    back = [n for n in app.findall("activity") if n.get(A + "name") == "com.folio.launcher.face.ClassicHomeActivity"]
    if len(back) != 1 or back[0].get(A + "exported") != "false" or list(back[0].iter("intent-filter")):
        sys.exit("::error::the Classic home shortcut's activity must be there once, not exported, with no intent filter")
    if not any(m.get(A + "name") == "android.app.shortcuts" for m in root.iter("meta-data")):
        sys.exit("::error::MainActivity has no shortcuts, so a black Blood home has no way back")
    print("manifest: Classic home shortcut, not exported")
PY

  # --- The APK says the version the source says.
  code=$(sed -n 's/^ *versionCode = \([0-9][0-9]*\).*/\1/p' "$root/$module/build.gradle.kts" | head -n 1)
  name=$(sed -n 's/^ *versionName = "\([^"]*\)".*/\1/p' "$root/$module/build.gradle.kts" | head -n 1)
  badge=$("$tools/aapt2" dump badging "$apk" | sed -n '/^package:/p')
  want="package: name='$package' versionCode='$code' versionName='$name'"
  [[ -n "$code" && -n "$name" && "$badge" == "$want "* ]] || fail "the APK says $badge, not $want"
  echo "version: $name ($code)"
fi

size=$(stat -c %s "$apk")
# The updater refuses a bigger download, so no phone could take the release. ReleasesClient.MAX_APK_BYTES, the same sum.
# A debug APK (--libs-only) and Opagent Next are never downloaded by it.
if [[ -z "$libs_only" && "$module" == app ]] && (( size > 60 * 1024 * 1024 )); then
  fail "the APK is $size bytes, over the updater's limit of $((60 * 1024 * 1024)) (60 MB)"
fi
echo "size: $size bytes; libraries, unpacked:"
(cd "$work" && find lib -name '*.so' -printf '  %s %p\n' 2>/dev/null | sort -k2) || true
[ "$failed" = 0 ] || exit 1
echo "APK OK"
