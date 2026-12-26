# Opagent — build and release

Toolchain, signing, the release build's constraints, and the tag flow that ships to the phone.

## Build

```bash
[ -n "${JAVA_HOME:-}" ] || { jdk=$(mise where java 2>/dev/null) || jdk=; [ -z "$jdk" ] && [ -x "$HOME/.local/opt/jdk-17/bin/java" ] && jdk="$HOME/.local/opt/jdk-17"; export JAVA_HOME="$jdk"; }
[ -n "${ANDROID_HOME:-}" ] || ANDROID_HOME="${ANDROID_SDK_ROOT:-$([ -d "$HOME/Android/Sdk" ] && echo "$HOME/Android/Sdk" || echo "$HOME/.android-sdk")}"
export ANDROID_HOME
./gradlew :app:compileDebugKotlin :app:lintDebug assembleDebug assembleRelease
```

JDK 17, AGP 9 (built-in Kotlin, no `kotlin-android` plugin), Gradle 9. minSdk 31 (Android 12+),
compileSdk 37 (latest AndroidX needs it), targetSdk 35. Release is signed with the Opagent release key
(`keystore.properties` locally, GitHub Actions secrets in CI). Output:
`app/build/outputs/apk/release/app-release.apk`. Release runs R8 (minify + resource shrink). Every
JSON decode uses the compile-time serializer (`decodeFromString<T>()`, or `T.serializer()`); keep it
that way — a reflective `serializer(KType)` lookup needs new keep rules. `profileinstaller` +
`src/main/baseline-prof.txt` precompile Opagent's code for sideloaded installs. Never commit
`keystore.properties` or the `.keystore`.

### The Blood home in Opagent's APK

`app/` compiles `next/src/main` (shell, Blood's Java view, resources, fonts) beside its own sources, and `next/` still
compiles `app/src/main`: folder lists, not a module dependency. Both APKs get `libnext.so` and `libopagent_scene.so` from
the same task, `buildSrc/src/main/kotlin/BloodLibraries.kt`, so any APK build needs Blood 0.0.23 (at
`~/.local/opt/blood-0.0.23/blood`, or `BLOOD_BIN`) and NDK 30.0.16248370; without them it stops. Compile and lint need
neither. Opagent is arm64-v8a only. The manifest declares one of Next's activities, `ClassicActivity`; `MainActivity` is
the Blood host and loads the libraries only on a Blood start, the default when the owner never chose a home.

R8 cannot see what native code looks up by name, so `app/proguard-rules.pro` keeps `org.bloodlang.ui.**` whole and, of
`com.folio.launcher.next`, only the `Bridge` and `Scene` members the libraries name. `.github/check-apk.sh <apk>` checks a release APK: both libraries, 16 KB pages in the
ELF and the zip, every looked-up method still in the dex, one HOME activity and the version. CI runs it on every PR (with
a key made for the run) and `release.yml` before publishing. A new native lookup goes into its list.

## Ship

The S23 is installed from **GitHub Releases**, not from a local `adb` on this machine. Do not `gh
release create` by hand (one exception, in `AGENTS.md`: the old `folio-launcher` repo's copy of v2.24.4). Settings › Updates can also take a release once on the phone: with
"Automatic updates" on, Opagent checks GitHub once a day, downloads and verifies the release APK,
and installs it by itself at the first screen-off after the release has been known 6 hours; with the
switch off, the check, download and install buttons do each step by hand (the bare home's Update
Opagent button covers a crash loop). A phone that stored Ask before this release reads it as off.
`releases/latest` never lists a prerelease, so a bad release is pulled by marking it prerelease on
GitHub (or deleting it); it leaves `/latest`, and a phone that already downloaded it drops it at its
next daily check or at the automatic trigger's ask just before installing, whichever comes first. It
still installs from GitHub Releases first. After any change meant to be felt on the phone, bump
`versionCode` / `versionName` in `app/build.gradle.kts`, then:

```bash
git add -A && git commit && git push origin main
git tag vX.Y.Z
git push origin vX.Y.Z
```

The tag must match `versionName` (`v1.2.8` ↔ `1.2.8`). Actions builds (CI runs no tests; see Hard
rules), signs `folio-X.Y.Z.apk` with the release key, and publishes the GitHub Release plus a
SHA-256 and R8's map, `folio-X.Y.Z-mapping.txt`; retrace a diagnostics stack trace with that
release's map (`retrace <map> <trace>`, cmdline-tools). Local `assembleRelease` needs
`keystore.properties` (see `keystore.properties.example`).

### Release channel

`.github/release-channel` holds one word, and `release.yml` reads it from the tagged commit:

- `stable`: the release is published as above and can become latest, so phones take it.
- `prerelease`: published as a prerelease and not latest. No phone's updater sees it; install the APK by hand from the
  release page.

Anything else, or no file, stops the run before the build. A commit whose `release.yml` predates this file (a 2.24.x
branch) always publishes a normal release, so never tag a 3.x version there.

### Test release, then promote (Opagent 3.0)

3.0.0 has `versionCode` 200. A 2.24.x fix stays below 200, so 3.0 still installs over it.

1. Test: with the channel at `prerelease`, tag `v3.0.0` as above. Check that
   `gh api repos/mattstyles333/lifeblood/releases/latest --jq .tag_name` still names the 2.24 release. On the phone,
   download `folio-3.0.0.apk` from the `v3.0.0` release page and install it over 2.24. A later test build needs a new
   version and a higher code (3.0.1, 201), also installed by hand.
2. Promote, only on the owner's go. The same release and APK become latest, with no rebuild (use the tag that was tested):

   ```bash
   gh release edit v3.0.0 --repo mattstyles333/lifeblood --prerelease=false --latest
   ```

   Then set the channel to `stable` in the next commit, so later 3.x releases reach phones. Do not clear the prerelease
   mark any other way: without `--latest` or `--latest=false`, GitHub chooses what is latest.
3. Pull back:

   ```bash
   gh release edit v3.0.0 --repo mattstyles333/lifeblood --prerelease --latest=false
   ```

   Then set `.github/release-channel` back to `prerelease` in the next commit, or a later 3.0.1 goes straight to latest.
   Check `releases/latest` as in step 1.

| Phone | Before promoting | After promoting | After pulling back |
|---|---|---|---|
| 2.24.x | Sees the 2.24 release; 3.0.0 is never offered | Offered 3.0.0; with Automatic on, installs at a screen-off 6 hours after first seeing it | Not offered 3.0.0; a downloaded copy is deleted at the next check or just before installing |
| 3.0.0 | Nothing to take: latest is lower | Nothing to take: it has that version | Stays on 3.0.0; nothing to take |

Pulling back does not undo an install. **Android refuses a downgrade.** Going back to 2.24.x means uninstalling first,
which loses all Opagent data. The ways back that lose nothing are Classic home or a release with a higher version.

- Classic home from Blood: Settings › Look › Use the classic home.
- When the Blood home is broken: Android Settings › Apps › Default apps › Home app › One UI Home, then hold Opagent's
  icon and choose **Classic home**. Then set Opagent as the Home app again.
- Known gap: a home that draws but ignores touch is not caught, so it does not fall back by itself. Use the shortcut.

A 2.24.x fix published after the promotion comes from a branch without the channel file and may take latest from 3.0.0.
Run `gh release edit v3.0.0 --repo mattstyles333/lifeblood --latest` after it.

v1.2.7 and earlier were debug-signed. The first release-keyed APK will not overlay those installs —
uninstall Opagent on the phone, then install from the new Release and set Home again.

## Ship Opagent Next

Opagent Next (`next/`) is its own app beside Opagent, with its own version and tag. Bump `versionCode` and `versionName` in
`next/build.gradle.kts`, push `main`, then:

```bash
git tag next-vX.Y.Z
git push origin next-vX.Y.Z
```

`next-release.yml` stops if the tag and `versionName` differ, or if `versionCode` is not above every earlier `next-v*` tag's. It
signs with the Opagent release key and publishes a prerelease with a SHA-256 and this APK:

`https://github.com/mattstyles333/lifeblood/releases/download/next-vX.Y.Z/opagent-next-X.Y.Z.apk`

Each one installs over the last. A debug build has another key, so uninstall that first. It does not update itself. It must stay
a prerelease and never be marked latest: Opagent's updater reads `releases/latest`.

The release variant exists only with `-Pnext.release=true`, so `release.yml`'s `assembleRelease` builds nothing here and needs
neither Blood nor the NDK for `next/` (it needs both for `app/`). A keystore alone does not turn it on, because `release.yml` has one too. To build it locally, set
`FOLIO_STORE_FILE`, `FOLIO_STORE_PASSWORD`, `FOLIO_KEY_ALIAS` and `FOLIO_KEY_PASSWORD`, then:

```bash
./gradlew :next:assembleRelease -Pnext.release=true
```

R8 and resource shrinking are on, with Opagent's own `app/proguard-rules.pro`. The libraries find some classes and methods by
name, which R8 cannot see and which would break only on the phone, so CI and `next-release.yml` check the built APK with
`bash .github/check-apk.sh --next APK`. A new lookup from native code goes in both the rules and that script. The release
also carries R8's map, `opagent-next-X.Y.Z.mapping.txt`. Opagent's `baseline-prof.txt` is linked into `next/`.
