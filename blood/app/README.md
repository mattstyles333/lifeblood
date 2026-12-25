# Opagent Next's interface, in Blood

Built into `libnext.so` by the Gradle module `next/`; the shell there shows it in a `BloodView`.

| File | Holds |
|---|---|
| `app.blood` | the functions Android calls |
| `home.blood` | the screen |
| `bridge.blood` | what the shell and the interface say to each other, mirrored in `Bridge.kt` |
| `scene_jni.c` | the shell's calls into `libopagent_scene.so` (`../scene`), registered for `Scene.kt` |
| `drawn.c` | whether a frame has reached the screen since last asked, whether the numbers line shows, and where the row is; compiles `native_activity.c` with its present call wrapped |

By hand, with Blood 0.0.23 and an Android NDK (`ANDROID_NDK_HOME`):

```bash
~/.local/opt/blood-0.0.23/blood pkg fetch
~/.local/opt/blood-0.0.23/blood check .
~/.local/opt/blood-0.0.23/blood build next.load --emit cdylib --target android-arm64 -o /tmp/libnext.so
```

## Blood's own files

Copied unchanged from github.com/anomalyco/blood at tag `v0.0.23` (commit `f3fc22cb`), under the MIT licence in
`LICENSE-blood`. A Blood manifest can't compile C from outside its own package, so they have to be here:

- `android/` from `pkg/ui/android/` (`AndroidApp.h`, and `host/` without its tests, shader sources and `bootstrap_android.c`)
- `ui_*.h` from `pkg/ui/`, `mac/ui_types.h` from `pkg/ui/mac/`
- `next/src/main/java/org/bloodlang/ui/` from `pkg/ui/android/java/`

Raising Blood means copying all of these again from the new tag, `blood pkg update`, and the version in `package.blood`,
`next/build.gradle.kts` and `.github/workflows/ci.yml` (with the archive's SHA-256).
