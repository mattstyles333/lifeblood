# Lifeblood — updates, safe mode and diagnostics

What keeps the phone starting and up to date: the self-updater and its automatic rules, the crash-loop
guard, and the diagnostics that carry names and codes only.

## Architecture

| Area | Where |
|---|---|
| Safe mode | `safemode/` — `StartFactory` (the app's `AppComponentFactory`) and `BareActivity`, `StartLedger` (the start ledger: its own `folio_safe_mode` SharedPreferences, `commit()`, independent of DataStore, read and written first in `FolioApp.onCreate`), `decideStart` (the pure decision), `SafeModeHome` (the bare home) and `BareApps` (its own `LauncherApps`/`PackageManager` query). |
| Home face | `face/` — `FaceDecision` (pure: the judgement and the choice) and `FaceLedger` (the `folio_face` SharedPreferences, `commit()`, run in `FolioApp.onCreate` before `StartLedger`). |
| Diagnostics | `app/src/main/java/com/folio/launcher/telemetry/`, installed first in `FolioApp.onCreate` as service `folio`. Endpoint = release `BuildConfig.DIAGNOSTICS_URL` (from the release CI variable `FOLIO_DIAGNOSTICS_URL`; `""` in debug and local builds) unless Settings › Advanced › Diagnostics (`Prefs.diagnostics`, on by default) is off; `FolioApp.diagnosticsEndpoint`. Bare mode uses the Settings › Advanced › Diagnostics copy the last healthy start left in the safe-mode ledger. Events: `home.start` (start_ms), `safe_mode.enter` (failures), `bing.fetch_failed` (what + http_status), `jev.error` (call + http_status/type), `opencode.error` (call + http_status/type), `opencode.answer` (kind + result + http_status), `opencode.ask` (result + http_status; never the text or a project), `prefs.corrupt` / `usage.corrupt` (type: a store file that couldn't be parsed started over empty), `prefs.decode_failed` (type), crashes and previous exits (ANR, native). Uploads go 30 s after a warning or error, else every 15 minutes, at the end of a hub sync and on leaving the screen; crash files go at the next start. Reports carry event names, codes and stack traces, tagged with app version, phone model, Android version and a random install ID; local and debug builds have no endpoint and send nothing. Names and codes only — never typed text, answers, prompts, keys or URLs. |

### Updates

- `update/` — Settings › Updates (one "Automatic updates" switch, one status line and three icon
  buttons: check, download, install): `UpdateRules` (pure: the panel's status line and which button
  can run, tag/version rules, the Automatic decision, candidate and verify decisions),
  `ReleasesClient` (GitHub `releases/latest` of `mattstyles333/lifeblood` and the release's `lifeblood-X.Y.Z.apk`, https only, 60 MB
  cap), `ApkVerifier` (sha256, archive versions, signer), `ApkInstaller` (a PackageInstaller session
  for Lifeblood itself), `UpdateStore` (its own `folio_update` SharedPreferences, `commit()`), and one
  `UpdateController` (the panel's `StateFlow`) created in normal **and** bare mode.
- Two normal permissions support self-update: `REQUEST_INSTALL_PACKAGES` (Android asks once; the
  install button opens "Install unknown apps" for Lifeblood) and
  `UPDATE_PACKAGES_WITHOUT_USER_ACTION` (Lifeblood updating itself may install without the
  per-release dialog). Nothing installs unless the downloaded APK's SHA-256 matches the release's,
  its package name is Lifeblood's, its versionCode is higher, its versionName is the release tag's,
  and its signing certificate is Lifeblood's own.
- The switch is the whole automatic policy. On, Lifeblood checks on resume, at most every 6 hours (and on the first resume of a day),
  downloads and verifies a newer release, and installs it by itself when every rule-6 condition
  holds. Off, nothing runs by itself and the three buttons are the only way in.
- The check button asks GitHub at any time, whatever the switch says, with no 6-hour bar; the
  download button fetches and verifies the newer release it already knows; the install button
  installs the verified file (rule 8's recheck first), and the one-time "install unknown apps" allow
  is the only step it opens the system for. While a step runs, its button shows a spinner and none
  of the three responds.
- Automatic installs by itself when every rule-6 condition holds: the switch on, the verified
  candidate's tag first seen at least 6 h ago, `ACTION_SCREEN_OFF` received by the controller's
  runtime receiver (re-checked with `PowerManager.isInteractive` right before the commit), no
  automatic attempt ever made for that versionCode, no live session, and the install permission —
  one attempt per versionCode, ever.
- That check runs while a candidate is ready too: the candidate survives only while GitHub still
  names its tag with the same digest, a higher release replaces it (its 6 h starts then), and a
  pulled, changed or older release drops it silently without spending an attempt.
- The automatic trigger asks GitHub once more immediately before it installs (a failed ask waits 60
  minutes, stored).
- The system's "Tap to finish the update" sheet rechecks too: one `releases/latest` ask before it opens,
  and the tap launches it only while GitHub still names the tag and digest the session was built from
  (not whatever candidate is current), and only from a caller still at least started. A pulled or
  replaced release (a different tag or digest, or a 404) abandons the session, deletes the file and
  says "<version> was pulled; nothing installed."; a session the system won't abandon keeps the tap
  blocked ("Couldn't cancel the old update; try again."); an ask that fails (offline, 403) launches
  and abandons nothing and keeps the confirmation for another tap. A check that finds a newer
  candidate gives up the old session and confirmation before it downloads, and a resume whose session
  the system no longer has drops the waiting confirmation.
- The non-exported install-status receiver records the result, judged again at the next start.
- A non-exported `AfterUpdateReceiver` for the system's `MY_PACKAGE_REPLACED` starts MainActivity
  (explicit, with `AfterUpdateReceiver.EXTRA_AFTER_UPDATE`) only while Lifeblood is the default Home
  app, the screen is off, and `HomeInFront` says Lifeblood's home was the screen that went to sleep (its
  own small SharedPreferences flag: set in `MainActivity.onStop` when the display is off, cleared on
  every `onStart`, bare mode included, and written by the automatic install in `UpdateController` —
  from the in-memory `homeStarted` — immediately before it commits, so the disk beats the process
  kill; consumed by the start): an install force-stops Lifeblood and leaves no Home task, so that
  instance (marked by the extra plus a one-shot flag in the receiver, decided once at create from a
  null saved state) lives like any MainActivity until a create without the mark finishes it with
  `finishAndRemoveTask()`, and an `onNewIntent` carrying the system's own Home start clears the mark
  so it is never finished later. With the screen on, or with another app in front when the screen
  went off, nothing is started.
- The bare home's Update Lifeblood button is an explicit ask that checks, downloads, verifies and
  installs a newer release whatever the Updates mode is; if Lifeblood lacks the unknown-sources
  allow it opens that screen for Lifeblood first, otherwise it checks/downloads/installs in one ask
  (or finishes a waiting confirmation), with the same plain status line as Settings.
- Diagnostics aside, Settings › Updates is the only destination besides Bing, OpenRouter (only
  with a key) and the user's OpenCode server: GitHub sees the phone's address and that Lifeblood
  asked — no account, no data, no other URL. With Automatic off, nothing runs by itself; the Settings check, download and
  install buttons still contact GitHub when pressed, and the bare home's Update Lifeblood asks once
  too.

## Scroll limit

Owner ask 2026-12-26: vibrate when YouTube, X or Instagram (or an added app) stays open past a limit, longer each time.
Settings › Home and apps, off by default, not in the trial. `limit/Rules.kt` is the whole rule as a pure function
(elapsed time; 5 minutes away starts over; buzzes 0.3, 0.6, 1, 1.5, 2, 3 s, a minute apart). With Accessibility on,
window changes give the app in front and one handler timer the buzz. With Usage access only, history is read when
Lifeblood is left, on unlock and at one alarm, so an app reached from another can be missed. The vibration uses the alarm
usage: background touch vibrations are dropped, and ringtone and notification ones are silent on a silent ringer; Do not
disturb and calls are checked by hand. Nothing is logged or sent.

## Safe mode

- **Safe mode** is the crash-loop guard. The ledger is judged first in `FolioApp.onCreate`, before
  Telemetry and before anything else is constructed, and it can never itself cost a start: any
  failure, including a ledger write the disk refused, runs that start normally.
- An arm is taken at the process start and at every `MainActivity.onCreate`; a counted failure is a
  crash-kind death within 20 s of the latest arm — our uncaught-exception mark (chained in front of
  Telemetry's handler, which still runs) or an `ApplicationExitInfo` record for a crash, native
  crash, ANR or initialisation failure.
- A death later in the process's life never counts, nor do force-stop, a user or system kill, low
  memory, an update, a bound dependency dying or a normal background death, and a changed
  versionCode starts the count over.
- A start is healthy 20 s after an activity create with the process still alive (one process-wide
  tick, re-armed by each create and not cancelled on stop); that sets the count to 0 in normal mode
  and copies Settings › Advanced › Diagnostics into the ledger, so bare mode honours the switch
  without reading DataStore.
- Two counted failures in a row open the bare home (`SafeModeHome`: a plain dark screen with a
  search field over the installed apps and four actions — **Update Lifeblood**, **Try normal mode**,
  **App info** and **System settings**), which stays until "Try normal mode" (one failure counted,
  then the process restarts; if the ledger write fails the home stays up and says so) or a version
  update. When Lifeblood crashes, Android also clears it as the phone's default Home app, so the next
  Home press may ask which Home app to use — pick Lifeblood again; after two failed starts it opens
  in safe mode.
- The bare home does not depend on `MainActivity`. `StartFactory` is asked for every activity before it exists: for
  `MainActivity`'s component it builds `BareActivity` in safe mode, and also when building `MainActivity` throws
  anything (`LinkageError` included). That second case needs no earlier crash: the failure is reported
  (`home.construct_failed`, with the exception's type and frames) and marked in the ledger for the next start to count,
  and the healthy timer stops. If `MainActivity` is built later in the same process (an activity recreate), its
  `onCreate` takes that mark back and the timer runs as on any start. A restart Lifeblood asks for itself (the
  hand-over's) sets the count of earlier failures to 0, as it does on any start outside safe mode, but keeps the mark,
  so this failure still counts. Later starts try `MainActivity` again until two in a row make safe mode.
  A throw in `onCreate` or later still ends the process and is counted as above. A home Blood crashed is judged by the
  face ledger first: it gives Classic, and only Classic's crashes then count here.
- Bare mode composes `SafeModeHome` (in `BareActivity`) instead of the normal tree and touches no ViewModel or prefs;
  `FolioApp` starts only Telemetry, `RingerController`'s restore of the user's own DND policy and
  the updater (which checks and downloads there, and whose "Update Lifeblood" button — an explicit ask,
  whatever the mode — checks, downloads, verifies and installs a fixed release), so a crash loop can
  never leave the phone silenced and a fixed release can be ready. CI's "Version bump" step fails a PR whose versionName moved
  without a higher versionCode.

## Lifeblood's import at start

In Lifeblood `FolioApp.onCreate` puts a staged import in place (or removes a refused one) right after the hand-over
record is read and before any store, push or `hub.start()`, safe mode too. An unfinished commit or return is retried
with growing waits and a 15-minute wake alarm, under one notification. Leaving the Blood home is refused while
Lifeblood is not in charge (`docs/hub.md`).

## Home face: classic or Blood

Outside safe mode `MainActivity` draws classic or Blood. Blood is the home when the owner never chose.

- `folio_face` holds the owner's choice, the fallback flag, the "Blood open" marker (pid and time),
  death times, the openings count and the versionCode. It is judged in `FolioApp.onCreate` before any native library
  loads. No Vulkan 1.1, a fallback, a read that fails or a write the disk refused gives classic. A damaged file that
  Android loads as empty counts as never chosen.
- A death is a marker still set at the next start plus a crash, native crash, ANR, initialisation
  failure or self-exit recorded for that pid (or safe mode's crash mark), or a native crash of that pid
  within 10 s of Blood leaving the screen (its teardown). A marker or teardown with no record waits up
  to an hour for a late one.
- Two deaths within 60 s of opening, or four in an hour, give classic until an update or the owner's
  own choice, and classic says so once. So does a silent failure, at once: nothing drawn after 5 s,
  or Home pressed with no sign of life within 3 s.
- Four openings in a row that didn't last also give classic. An opening lasted when Blood was visible
  for 60 s (`elapsedRealtime`) or was left normally; either sets the count to 0. One that did neither
  counts at the next start for every exit reason and for none, a reboot included; only user requested,
  user stopped and an update don't count. This rule reads no clock.
- One judge: an exit counted as a death is not counted by safe mode. The openings count claims no
  exit, so safe mode judges those as it always has. Classic never sets the marker, so its deaths reach
  the bare home as before.
- The host calls `opening` (on every start, first before `loadLibrary`; false means draw classic),
  `drew`, `lasted`, `stopped` and `silentFailure`. `choose` saves the owner's home and restarts the process.
- The host is `next/`'s `BloodActivity`; `MainActivity` is built on it and, on a Blood start, takes its one
  state owner from `Services`. `face/FaceWatch` runs the 5 s and 3 s timers off the main thread; they start over
  while the screen is off, locked or covered.
- A frame that is presented with nothing in it (one flat colour) is a silent failure too: Blood's own surface, not the
  scene under it, is copied after 3 s and again 1 s later. A copy that fails says nothing and is tried three times in all.
  A working home always has the sheet's handle and the clock (or, with the clock off, the page marks) on it.
- A hang in giving the scene's surface up is an ANR with the marker still set, so it counts: Android destroys the
  surface in `Activity.performStop` before `onStop` clears the marker (not on a relaunch that keeps the window).
- The scene keeps its built GPU pipelines in `cache/scene.pipelines`, and one can crash the driver. `FaceLedger` deletes
  the file at a start that counts a new death or falls back (before any scene opens), in `silentFailure` and in `choose`. An
  update, a reboot or a stop by the owner keeps it. Land's mesh is kept beside it (`scene.pipelines.land`), told apart by the
  installed file it was worked out by.
- The "Classic home" shortcut on Lifeblood's icon is the way back that needs nothing drawn. It saves Classic as the
  owner's choice if the phone can save it, and ends the process if Blood is loaded in it.
- Known gap: a home that draws frames but ignores touch passes every watch. Only the shortcut gets out for good: a force stop starts the same home again.
- A tapped notice (`notify/NoticeOnce`) acts once, also when Android relaunches the activity with its old intent, and
  is dropped if Lifeblood leaves the screen or Home is pressed while it still waits for Blood's pages.
- Screens Blood doesn't draw open in `ClassicActivity`, which closes itself in a process that has not shown Blood. Settings is
  not one: every way in opens Blood's own.
- Choosing a home (Blood's Settings › Look › Use the classic home; classic Settings › New home, dimmed on a phone without
  Vulkan 1.1) waits up to 5 s for earlier switch writes (if one fails or is late, nothing restarts), drops the scene's pipeline cache, saves the choice with `commit()` and
  kills the process. A death before the save leaves the old choice; after it, the next start has the new one.
