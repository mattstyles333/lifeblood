# Finds the pinned Blood and the Android NDK. Sourced by the other scripts, from blood/scene. The host's own default
# Blood is left alone.
BLOOD="${OPAGENT_BLOOD:-$HOME/.blood/toolchains/v0.0.28/blood}"
[ -x "$BLOOD" ] || BLOOD="${OPAGENT_BLOOD:-$HOME/.local/opt/blood-0.0.28/blood}"
[ -x "$BLOOD" ] || { echo "no Blood 0.0.28 at $BLOOD: set OPAGENT_BLOOD" >&2; exit 1; }
SDK="${ANDROID_HOME:-$HOME/.android-sdk}"
NDK="${ANDROID_NDK_HOME:-$(ls -d "$SDK"/ndk/* 2>/dev/null | sort -V | tail -1)}"
[ -d "$NDK/toolchains" ] || { echo "no Android NDK under $SDK/ndk: set ANDROID_NDK_HOME" >&2; exit 1; }
export ANDROID_NDK_HOME="$NDK"
