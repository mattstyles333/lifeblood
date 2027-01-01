# Lifeblood — notes for coding agents

Lifeblood (`com.lifeblood.launcher`, from 3.0.0) is this repo's daily app. **Opagent** is the older app (`com.folio.launcher`,
2.24.x, its own signing key), installed beside it. The Kotlin namespace and class names stay `com.folio.launcher`;
the trial is still Opagent Next. The owner's hub is still the "Opagent hub", and stored and wire names are unchanged.

Sideloadable Android 12+ (API 31) home-screen launcher. Package `com.lifeblood.launcher`, label Lifeblood. Two homes: Blood (scenes drawn over 3D, the default) and Classic (idle is a print). No ads,
no account. Primary device: Galaxy S23, Android 14+ (One UI), 6.1" 1080×2340, 120 Hz AMOLED, centre punch-hole.

## Hard rules

- **No tests.** Write no test code (unit, instrumented, UI, screenshot, fixtures) and run none. Verify with `compileDebugKotlin`,
  `lintDebug` and CI, then read the diff. Existing test files are deleted only in their own PR.
- **No emulator.** Do not start, install to or drive an Android emulator or any virtual device (`adb` included) as proof. A
  change is seen on the owner's phone after release; say "not seen on a device" in reports until then.
- **Do not add** (full list and reasons: `docs/do-not-add.md`): car surfaces, widget host, icon packs,
  accounts, ads, microphone use outside Notebook voice notes (held, or tapped on and off with ✓ / ✕), only while Notebook is on screen and Lifeblood is in front, and Search (one spoken phrase through Hex, after a press), only while Search is on screen and Lifeblood is in front, network outside `docs/do-not-add.md`.
  No news or outside feeds (the Feed page shows only cards from the owner's own hub, `GET /v1/cards`).
- **OpenCode is the only server Lifeblood writes to, apart from the owner's hub and Google Firebase Cloud Messaging for push wake only** (owner ask 2026-12-21: "give opagent full access … expose em all to hub"). FCM is via Play services: the hub's sync reply may carry its public FCM client values at runtime, the phone gets an FCM registration token and sends it only to the hub (`device.push_token`), and a push carries only `{"t":"sync"}` — no content and no notification. No Firebase values or keys in the APK, repo or CI. Every OpenCode write is on a press — plain-https GETs (plus `/api/event` SSE while on screen) plus exactly four POSTs
  (`form/<id>/reply`, `permission/<id>/reply`, `/api/session`, `/api/session/<id>/prompt`), each sent once, never retried.
  Home lines come from the hub. The client-MCP WebSocket (`/api/experimental/client-mcp`) for phone tools is on by default, only while on screen, answering only the tools the owner left on; two tools change Lifeblood's own settings and layout, allowlisted; never the server pair, keys, updates, diagnostics or tool switches.
- **The hub (Settings › Hub) is the owner's own always-on mirror** (`docs/hub.md`, contract `opagent-hub-contract`): with its https address and device token saved, Lifeblood calls `GET /health`, `GET /v1/cards`, `POST /v1/sync`, the `/v1/notes` routes and `POST /v1/config` (Home lines edits to `lines` and `notes` only, v2.1). Plain https, token only in the Authorization header to that address. Lifeblood syncs in the background with WorkManager (no foreground service), and draws the lines it sends; a hub push (FCM data `{"t":"sync"}`) wakes one expedited sync without cancelling a running one; location is read in the background only with `ACCESS_BACKGROUND_LOCATION`; nothing of a session or notification text goes to the hub; no tool returns the hub address or token, and telemetry carries only status codes and counts. The hub's `do` outbox kind may run registered `phone/actions/` on this phone only with the phone-local Settings › Hub control switch on (owner ask 2026-12-21: "full access … expose em all to hub"): no money, messages/calls/Shizuku `shell` need the owner's tap on the phone for that exact text or command, the hub cannot turn on its own switches, no recipient/text/command in logs, and `capabilities` goes on every non-`ack` sync. Optional Accessibility (`power/a11y/`) and Shizuku (`power/shizuku/`) modules also need their own phone-local switches (off by default); Accessibility guards refuse input in messaging apps (incl. `CALL_PHONE`/`SEND_SMS` holders and telephony), protected apps, the owner's own apps (`data/OwnApps.kt`, which `screen_read` also refuses for the ones that are not Lifeblood) and SystemUI (`tap`, `type`, `scroll`), check coordinate gestures against the top window (refused while any approval shows or within 500 ms of a window change), and refuse `screen_read` in protected apps (browser-tab messaging is an accepted residual). Settings › Permissions declares and asks for every runtime group with Grant all plus each special access; the phone events `bt`, `power`, `call_missed`, `sms`, `activity` and `wifi` queue only while that master switch and the permission are on, carry names and types only (call_missed and sms never the number, sms never the text) and are never logged.
- **Never a sound, vibration or light by itself while quiet** (`quiet/Quiet.kt`: Do not disturb or the sleep window); every new source asks `quiet()`.
- **Never "always".** A permission sent to OpenCode is approved once (hold) or denied; "always" is never sent. Android grants for hub actions are given on the phone itself (Settings › Hub control and system dialogs); a send action still needs a tap for that exact text or command.
- **Nothing of a session's content is logged.** No titles, text, prompts or URLs; telemetry carries names, codes and statuses only.
- **Health Connect:** Gym Finish can write a strength session with its own grant. With the owner's grants in Settings › Health, the phone can show sleep, steps, heart, workouts, distance, calories, weight, body fat, blood oxygen, respiratory rate and VO2 max. Never log readings or send them to telemetry. Only existing snapshot fields go to the owner's hub; allowed agents get only existing readings, times and exercise titles and types (never notes or routes). Dashboard history stays on the phone.
- **One exported provider, on in Opagent's build only**, `handover/HandoverProvider` (`docs/hub.md`, Hand-over): it gives all of the owner's data and keys to Lifeblood and to nothing else. Every entry checks the caller's user, package and pinned certificate first; never loosen that, add a method without it, or declare its authority in another app.
- **No secrets in the build, the repo or prose.** Never build an API key or server credential, or any Firebase client value, into the APK, repo or CI (the hub sends its public FCM client config at runtime); never write
  the diagnostics URL in code, tests, docs or commits; the OpenRouter key and the OpenCode pair live only in `Prefs`. No cleartext.
- **Release only through a tag.** Never `gh release create` by hand. One exception: `mattstyles333/folio-launcher`, a small repo made when this one was renamed `lifeblood` (2026-12-26), holds one hand-made copy of the current Opagent 2.24.x only, so that phones find their way; nothing else is ever released there.

## Layout

One package per decision under `app/src/main/java/com/folio/launcher/`:

- `handover/` — the Opagent ↔ Lifeblood states and the `Handover.mayWork()` gate every work path asks; `handover/take/` is Lifeblood's import and way back (`docs/hub.md`).
- `home/` — print, Notebook and Sessions home, pass layout/motion, Pulse Rail, the peek docket (`SessionPeek.kt`, `SessionPeekParts.kt`), sheet, rail, long-press menus.
- `notebook/` — Hex or hub voice notes, typed notes, private queue and the owner's `/v1/notes` routes. No note content in logs or telemetry.
- `data/` — state and edges: prefs, the owner's own apps (`OwnApps.kt`: Opagent, the trial and Lifeblood, never acted on or read by an agent through another), ranking, Bing, quotes, OpenCode client/board, search brain, ringer and DND.
- `places/` — Play Services geofences, local fixes and transition-only profiles (Settings › Places, `docs/hub.md`).
- `hub/` — the owner's hub link: `HubClient`, `HubProtocol`, `HubSnapshot`, `HubStores` (events and state), `HubSync` (serial sync), `HubSyncPart` (config and allowlisted settings/layout outbox with Undo; registered in `FolioApp`), `PhoneEvents` (contract v2.3 phone events) and `HubScheduler` (WorkManager; push/ack wakes never cancel a sync in flight).
- `push/` — push wake only: `PushSetup` (runtime Firebase options from the hub, token and last-sent token in `folio_push`) and `WakeService` (FCM data `{"t":"sync"}` asks for an expedited sync; never posts a notification or logs contents).
- `search/` — search overlay, Ask overlay and the OpenCode Ask pane.
- `phone/` — phone-tool MCP server for the owner's agents: handler, tools, link, coordinator; `phone/actions/` is the hub-action registry (`PhoneActions`, executors, Settings › Hub control store).
- `power/a11y/`, `power/shizuku/` — optional Accessibility service + guarded actions (`screen_read`, `tap`, `type`, `scroll`, `global`) and Shizuku `UserService` + actions (`shell`, `force_stop`, `wifi_set`, `bt_set`).
- `health/` — Health Connect reader (`HealthReader.kt`) and its permissions-rationale activity.
- `feed/` — cached hub cards and pending seen/dismissed changes. Never log card text.
- `gym/` — cached plan and optimistic workout log over the hub event queue; `home/GymPage.kt`, `health/GymHealth.kt`.
- `routine/` — offline hub plan, wake and ticks, alarms and reminders; `home/DayPage.kt` shows the checklist and health.
- `limit/` — the scroll limit (owner ask 2026-12-26, off by default, vibration only): pure rules, one store, the Accessibility or Usage access edge (`docs/system.md`).
- `notify/` — Lifeblood posts notifications only for its routine reminders, the owner's hub `notify` items and send-approval notifications (plus `handover/`'s one notice), on its own sound channels (one per role, `notify/SoundChannels.kt`); `notify/Approvals.kt` + the non-exported no-UI `ApprovalActivity` handle Send/Cancel through nonce-checked `PendingIntent.getActivity`. No other notifications, no foreground service.
- `face/` — which home `MainActivity` draws (Classic or Blood): the ledger that counts Blood's failures, its watch on silent ones
  (including a blank frame) and the "Classic home" icon shortcut. Decided at process start (`docs/system.md`).
- `update/` — self-updater; `safemode/` — crash-loop ledger, decision, bare home.
- `settings/` — the one Settings screen, the OpenCode connect form and Settings › Permissions (`SettingsPermissions.kt`).
- `telemetry/`, `ui/`, `recents/`, `onboarding/` — diagnostics install, theme/icons, dock, first-run walk.
- `HomeViewModel.kt` is the only state owner: it builds the state and delegates to one coordinator per concern in `data/`
  (`OpenCodeCoordinator` poll and link, `DocketCoordinator` docket reads and sends, `AskCoordinator`, `SearchCoordinator`,
  `AppsRailCoordinator`, `RingerAccessCoordinator`, `MediaCoordinator`). `FolioApp.kt` builds the singletons; `MainActivity.kt` routes.
- `data/OpenCodeClient.kt` holds every request and all four POSTs; `OpenCodeBoardTick.kt` is the board read, `OpenCodeProbe.kt`
  the ask and to-do helpers, `OpenCodeParse.kt` the pure parsers.

Opagent Next, the trial home drawn by Blood (`com.folio.launcher.next`, ships as a prerelease, reads nothing of Lifeblood's):

- `next/` — its Android shell: `HomeActivity` (on `BloodActivity`, which `app`'s `MainActivity` is built on too), `Bridge.kt`, `StartLedger.kt` (no 3D scene after two quick deaths, the plain page after a third) and
  Blood's own Java view under `org/bloodlang/ui/` (vendored, don't edit). `:next:assembleDebug` needs Blood 0.0.30 and the NDK.
- `blood/scene/` — the living 3D background in Blood and Vulkan (`libopagent_scene.so`): the land and Signal; its `README.md` has the build.
- `blood/app/` — its interface in Blood, built into `libnext.so`; the vendored host files are listed in its `README.md`.

## The fast check

```bash
[ -n "${JAVA_HOME:-}" ] || { jdk=$(mise where java 2>/dev/null) || jdk=; [ -z "$jdk" ] && [ -x "$HOME/.local/opt/jdk-17/bin/java" ] && jdk="$HOME/.local/opt/jdk-17"; export JAVA_HOME="$jdk"; }
[ -n "${ANDROID_HOME:-}" ] || ANDROID_HOME="${ANDROID_SDK_ROOT:-$([ -d "$HOME/Android/Sdk" ] && echo "$HOME/Android/Sdk" || echo "$HOME/.android-sdk")}"
export ANDROID_HOME
./gradlew :app:compileDebugKotlin :app:lintDebug
```

JDK 17, AGP 9 (built-in Kotlin), Gradle 9, compileSdk 37, targetSdk 35, minSdk 31. CI runs the `Version bump` check (a changed
versionName needs a higher versionCode), `lintDebug`, `assembleDebug`, `assembleRelease` and `.github/check-apk.sh` on that
APK, and the same for Opagent Next in a second job; no tests.
An APK (not the fast check) needs Blood 0.0.30 and the NDK: `app/` carries the Blood home too, arm64 only, and compiles
`next/`'s sources beside its own. A build proves nothing on its own: read the diff.

Blood's own checks stay as they are and are additive with Bandage 0.3.0 (fast static checks; it does not replace `blood
check` or `blood lint`): in `blood/` (`blood/bandage.toml`) and `blood/scene/` (`blood/scene/bandage.toml`; its own
`blood/scene/workspace.blood`) run `bandage .` and `bandage lint .` beside `blood check .` and `blood lint .`. Use
`bandage trace --cut <symbol>` before deleting a symbol and `bandage lint --fix --dry-run .` to preview safe lint fixes.

## Ship

Lifeblood is `app/` of branch `feat/opagent-3` (package `com.lifeblood.launcher`). Bump `versionCode` / `versionName` in
`app/build.gradle.kts`, merge into that branch, then tag `vX.Y.Z` on it with the same numbers and push the tag. The workflow builds `lifeblood-X.Y.Z.apk`, signs it with the Lifeblood key (secrets `LIFEBLOOD_KEYSTORE_BASE64` and `LIFEBLOOD_KEY_PASSWORD`), stops unless the certificate and package are Lifeblood's, and publishes a GitHub Release with its SHA-256 and R8 map. Pull a bad
release by marking it prerelease (or deleting it); a phone drops it at its next check. Detail: `docs/build-and-release.md`.

`.github/release-channel` says `stable`: each release becomes latest and phones take it. `prerelease` is a test build no phone
takes by itself; anything else fails the run. 3.0 starts at `versionCode` 200 (the hub reads
it; never lower it). Lifeblood does not install over Opagent.

Opagent 2.24.x is built from `main`; once 3.0 is on `main`, its upkeep lives on branch `opagent-2`. Every Opagent
release in this repo gets `--latest=false`.

Opagent Next ships alone: bump both numbers in `next/build.gradle.kts`, push `main`, then push the tag `next-vX.Y.Z`. It becomes
a GitHub prerelease with `opagent-next-X.Y.Z.apk`. Never make one "latest": Lifeblood's updater reads `releases/latest` in `mattstyles333/lifeblood`.

## Gotchas

- Values that change every frame are read in layout/draw, never in composition (`SheetPull.px`, the pass motion).
- One shared `rememberInfiniteTransition` for the rail, and none when nothing is working or waiting.
- The photo home never scrolls; the Sessions page is a list. Swipe sideways to change pages.
- Safe mode touches no ViewModel and no prefs, and composes `SafeModeHome` from the ledger alone.
- Nothing an Activity or Service builds as a field may touch its context (it has none yet): use `by lazy`.
- A tap is a tap and a hold is a hold, never both. Sessions holds peek; slide up 72 dp and release to open in the OpenCode app, as does the docket's head. The docket ignores presses begun in its first 350 ms.
- Silent stashes the owner's DND policy in `folio_dnd` and restores it on every ringer/DND broadcast and resume.
- The OpenCode poll runs only while Lifeblood is on screen; without both address and password nothing is read.

## Pointers

- `docs/home.md` — panel and insets, print and Sessions home, touch contracts, accessibility.
- `docs/search-and-ai.md` — local ranking, Jev, Ask providers, what leaves the phone.
- `docs/opencode.md` — the edge, poll, board, docket and the four writes, Ask with OpenCode.
- `docs/health.md` — Health Connect read, permissions, rationale, Settings › Health and the `health` tool.
- `docs/hub.md` — the hub link, snapshot, lines and events, Settings › Hub and the background sync.
- `docs/system.md` — updater and its automatic rules, safe mode, diagnostics.
- `docs/build-and-release.md` — toolchain, R8, serializers, keystore, tag flow, pulling a release.
- `docs/hard-rules.md` — the two absolutes and where they came from.
- `docs/do-not-add.md` — the full non-goals list.
