# Lifeblood — build and release

Toolchain, signing, the release build's constraints, and the tag flow that ships to the phone.

## Build

```bash
[ -n "${JAVA_HOME:-}" ] || { jdk=$(mise where java 2>/dev/null) || jdk=; [ -z "$jdk" ] && [ -x "$HOME/.local/opt/jdk-17/bin/java" ] && jdk="$HOME/.local/opt/jdk-17"; export JAVA_HOME="$jdk"; }
[ -n "${ANDROID_HOME:-}" ] || ANDROID_HOME="${ANDROID_SDK_ROOT:-$([ -d "$HOME/Android/Sdk" ] && echo "$HOME/Android/Sdk" || echo "$HOME/.android-sdk")}"
export ANDROID_HOME
./gradlew :app:compileDebugKotlin :app:lintDebug assembleDebug assembleRelease
```

JDK 17, AGP 9 (built-in Kotlin, no `kotlin-android` plugin), Gradle 9. minSdk 31 (Android 12+),
compileSdk 37 (latest AndroidX needs it), targetSdk 35. Release is signed with the Lifeblood release key, alias `lifeblood`, store and key password
the same (`keystore.properties` locally; in `release.yml` the secrets `LIFEBLOOD_KEYSTORE_BASE64` and
`LIFEBLOOD_KEY_PASSWORD`). The trial keeps Opagent's key. Output:
`app/build/outputs/apk/release/app-release.apk`. Release runs R8 (minify + resource shrink). Every
JSON decode uses the compile-time serializer (`decodeFromString<T>()`, or `T.serializer()`); keep it
that way — a reflective `serializer(KType)` lookup needs new keep rules. `profileinstaller` +
`src/main/baseline-prof.txt` precompile Lifeblood's code for sideloaded installs. Never commit
`keystore.properties` or the `.keystore`.

### The Blood home in Lifeblood's APK

`app/` compiles `next/src/main` (shell, Blood's Java view, resources, fonts) beside its own sources, and `next/` still
compiles `app/src/main`: folder lists, not a module dependency. Both APKs get `libnext.so` and `libopagent_scene.so` from
the same task, `buildSrc/src/main/kotlin/BloodLibraries.kt`, so any APK build needs Blood 0.0.30 (at
`~/.blood/toolchains/v0.0.30/blood`, at `~/.local/opt/blood-0.0.30/blood`, or `BLOOD_BIN`) and NDK 30.0.16248370; without them it stops. Compile and lint need
neither. Lifeblood is arm64-v8a only. The manifest declares one of Next's activities, `ClassicActivity`; `MainActivity` is
the Blood host and loads the libraries only on a Blood start, the default when the owner never chose a home.

R8 cannot see what native code looks up by name, so `app/proguard-rules.pro` keeps `org.bloodlang.ui.**` whole and, of
`com.folio.launcher.next`, only the `Bridge`, `Scene` and `SceneFigures` members the libraries name. `.github/check-apk.sh <apk>` checks a release APK: both libraries, 16 KB pages in the
ELF and the zip, every looked-up method still in the dex, one HOME activity and the version. CI runs it on every PR (with
a key made for the run) and `release.yml` before publishing. A new native lookup goes into its list.

### Blood checks and Bandage

Blood's checks stay the authority on types, ownership and effects; Bandage 0.3.0 adds fast static checks beside them in
CI (`bandage .`, `bandage lint .`) and locally. Run `blood check .` and `blood lint .` in `blood/` and `blood/scene/`,
and the same pair with `bandage` in each workspace (`blood/bandage.toml`, `blood/scene/bandage.toml`). Before deleting a
symbol use `bandage trace --cut <symbol>`; preview safe lint fixes with `bandage lint --fix --dry-run .`. CI downloads
the SHA-256-pinned `bandage-linux-x86_64.tar.gz` from the `v0.3.0` release.

### Raising Blood

Do all of it in one change, from the repo root, on a tree that already holds every branch meant to ship with it. `OLD` is
the pin now, `NEW` the release. Leave the machine's default Blood alone: other worktrees may still be on `OLD`.

```bash
OLD=0.0.24 NEW=0.0.25
export BLOOD_TOOLCHAIN=local
B=$HOME/.blood/toolchains/v$NEW/blood          # `blood toolchain install $NEW` puts it there
git grep -l "${OLD//./\\.}" | xargs sed -i "s/${OLD//./\\.}/$NEW/g"
(cd blood && $B pkg update)
(cd blood/scene && $B pkg update)
(cd blood && $B rewrite --to $NEW --from $OLD)  # read the preview and the release's notes first
(cd blood && $B rewrite --to $NEW --from $OLD --apply --allow-dirty)
(cd blood/scene && $B rewrite --to $NEW --from $OLD --apply --allow-dirty)
(cd blood && $B check .)
(cd blood/scene && $B check .)
```

- The `git grep` also finds this section and any history that names `OLD`: put those back.
- `blood/scene` is its own workspace (`blood/scene/workspace.blood`, `members: ["."]` with `toolchain`): the `git grep` +
  `sed` updates its `toolchain` too, and `blood/scene/package.blood` carries no `toolchain` field (root-only).
- `.github/actions/blood/action.yml`: set `BLOOD_SHA256` to the linux-x86_64 archive's, from the release's `SHA256SUMS.txt`.
- The rewrite skips local members under `pkg/`; this repo has none, so the two runs above cover it. Read its notes for
  what it can't change, such as a new variant in an exhaustive `match`.
- Blood's own files (`blood/app/README.md`, "Blood's own files"): diff them between the two tags, copy all of them from
  `NEW`, put back the local lines that README lists, and set the tag and commit it names.
- After merging another branch in later, run the two `rewrite` previews and both `check`s again: they are empty and `ok` when
  nothing of the branch needs changing, and its new files are rewritten by the same `--apply` lines.
- Before the PR: `check`, both libraries, `:app` and `:next` compile and lint, one `:app:assembleDebug`, and desk
  pictures (`blood/app/tools/page_sheet.sh`) of each look against the old compiler's (`OPAGENT_BLOOD`). Voyage's picture
  differs from run to run below the header, so compare it with a second run of the old one.

## Ship

The S23 is installed from **GitHub Releases**, not from a local `adb` on this machine. Do not `gh
release create` by hand (one exception, in `AGENTS.md`: the small `mattstyles333/folio-launcher` repo's copy of the current Opagent 2.24.x). Settings › Updates can also take a release once on the phone: with
"Automatic updates" on, Lifeblood checks GitHub once a day, downloads and verifies the release APK,
and installs it by itself at the first screen-off after the release has been known 6 hours; with the
switch off, the check, download and install buttons do each step by hand (the bare home's Update
Lifeblood button covers a crash loop). A phone that stored Ask before this release reads it as off.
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
rules), signs `lifeblood-X.Y.Z.apk` with the release key, fails unless the APK's certificate and package (`com.lifeblood.launcher`)
are the ones `release.yml` pins, and publishes the GitHub Release plus a
SHA-256 and R8's map, `lifeblood-X.Y.Z-mapping.txt`; retrace a diagnostics stack trace with that
release's map (`retrace <map> <trace>`, cmdline-tools). Local `assembleRelease` needs
`keystore.properties` (see `keystore.properties.example`).

### Release channel

Lifeblood is `app/` of branch `feat/opagent-3` (package `com.lifeblood.launcher`), released from that branch by tag, and
each release becomes latest, so phones take it.

`.github/release-channel` holds one word, and `release.yml` reads it from the tagged commit. It says `stable`:

- `stable`: the release is published as above and can become latest.
- `prerelease`: a test build, published as a prerelease and not latest. No phone's updater sees it; install the APK by
  hand from the release page. Set the channel back to `stable` in the next commit.

Anything else, or no file, stops the run before the build. A commit whose `release.yml` predates this file (a 2.24.x
branch) always publishes a normal release, so never tag a 3.x version there.

Opagent 2.24.x (`com.folio.launcher`, its own key) is built from `main`, and from branch `opagent-2` once 3.0 is on
`main`; Lifeblood installs beside it, never over it. No 2.24.x tag belongs on a commit of this line, and every Opagent
release in this repo gets `--latest=false`.

### Pulling back

```bash
gh release edit vX.Y.Z --repo mattstyles333/lifeblood --prerelease --latest=false
```

Do not change the prerelease mark without `--latest` or `--latest=false`: GitHub then chooses what is latest.

Pulling back does not undo an install, and **Android refuses a downgrade**. The ways back are Classic home, a release with a
higher version, or making Opagent the Home app again.

- Classic home from Blood: Settings › Look › Use the classic home.
- When the Blood home is broken: Android Settings › Apps › Default apps › Home app › One UI Home, then hold Lifeblood's
  icon and choose **Classic home**. Then set Lifeblood as the Home app again.
- Known gap: a home that draws but ignores touch is not caught, so it does not fall back by itself. Use the shortcut.

## Ship Opagent Next

Opagent Next (`next/`) is its own app beside Lifeblood, with its own version and tag. Bump `versionCode` and `versionName` in
`next/build.gradle.kts`, push `main`, then:

```bash
git tag next-vX.Y.Z
git push origin next-vX.Y.Z
```

`next-release.yml` stops if the tag and `versionName` differ, or if `versionCode` is not above every earlier `next-v*` tag's. It
signs with Opagent's release key and publishes a prerelease with a SHA-256 and this APK:

`https://github.com/mattstyles333/lifeblood/releases/download/next-vX.Y.Z/opagent-next-X.Y.Z.apk`

Each one installs over the last. A debug build has another key, so uninstall that first. It does not update itself. It must stay
a prerelease and never be marked latest: Lifeblood's updater reads `releases/latest`.

The release variant exists only with `-Pnext.release=true`, so `release.yml`'s `assembleRelease` builds nothing here and needs
neither Blood nor the NDK for `next/` (it needs both for `app/`). A keystore alone does not turn it on, because `release.yml` has one too. To build it locally, set
`FOLIO_STORE_FILE`, `FOLIO_STORE_PASSWORD`, `FOLIO_KEY_ALIAS` and `FOLIO_KEY_PASSWORD`, then:

```bash
./gradlew :next:assembleRelease -Pnext.release=true
```

R8 and resource shrinking are on, with Lifeblood's own `app/proguard-rules.pro`. The libraries find some classes and methods by
name, which R8 cannot see and which would break only on the phone, so CI and `next-release.yml` check the built APK with
`bash .github/check-apk.sh --next APK`. A new lookup from native code goes in both the rules and that script. The release
also carries R8's map, `opagent-next-X.Y.Z.mapping.txt`. Lifeblood's `baseline-prof.txt` is linked into `next/`.
