# Lifeblood — the hub link

Lifeblood also talks to the owner's own hub (contract `opagent-hub-contract`, v1): an always-on
mirror of the phone that holds the home lines, config and an outbox. The phone syncs in the
background with WorkManager — no foreground service — and draws the lines the hub sends.

## Feed

Include `feed` in `pages.order` with a hub address and token saved. Feed is outside the
default order. It shows sales, Needs you, Updates and one Learn card. Opening the page
and background sync refresh the list. A full second in view marks a card seen. Done
clears it; opening a link or page leaves it in place.

`GET /v1/cards` (contract v2.2) reads up to 100 cards by default with the saved device token.
The phone restores `hub_feed.json` on startup and keeps it on a failed refresh. Disconnecting
or changing hubs clears it. Seen and dismissed changes travel as `card_state` events in
`POST /v1/sync` with only the card id and state in their data. Never log card text.

## Notebook

Typed notes, Hex transcripts and voice recordings wait in `noBackupFilesDir/notes/`, separated by hub address.
Each completed Hex segment replaces the private snapshot until save. The phone sends one joined
transcript to `/v1/notes` with `source: voice`, `duration_s` and `transcriber: hex`. Speech not
yet returned by Hex cannot be recovered after process death.
The phone keeps AAC frames in ADTS so a process interruption doesn't strand an unfinished MP4.
It packages complete frames as MPEG-4 for upload, without re-encoding. The phone posts to
`/v1/notes` or `/v1/notes/audio`. The hub transcribes through OpenAI and
stores the transcript, not the recording. Only a 201 or 200 with the same id clears the file.
Foreground and successful sync retry with increasing delays. After seven days tap Retry.
Disconnect leaves files for that hub. No note content, audio or search terms go to diagnostics.

## Weather and place as data

Nothing draws these yet. A phone sync reply may carry `weather` (contract v2.4). `WeatherPart`
keeps the last one in the private `folio_weather` prefs; a reply without it clears it. It is
unknown two hours after the hub fetched it (counted by the time since boot too, so a clock set back
keeps nothing longer), and on Disconnect or a new hub address. Its content is never logged.

`PlaceTracker.state()` answers at a saved place, out, unknown or not set up, from the fixes and
geofence events Lifeblood already gets. A verdict lasts 12 hours with background location and fences
registered, else 30 minutes. A fix too vague to clear a boundary, lost permission, Location switched off, a reboot or
changed places make it unknown.

## Settings › Places

Confirm a current fix to set Home, Work or Gym. `folio_places` holds it until the hub echoes
the `place_set` event, which syncs at once. Precise location allows a recent fix on resume; “Allow all the time”
also enables Play Services geofences and an unlock check. Changes queue `place` events and
sync as other phone events do (Background sync). Place ids filter lines even with **Behave by place** off.

That switch defaults on. Geofence arrivals require a two-minute dwell. A transition sets the
ringer once, except on a return within 30 minutes or during external DND. Silent falls back
to vibrate without policy access. Manual mode changes hold; a ring cap lasts throughout
the stay, including manual Sound. Leaving restores a capped level unless lowered by hand.
What would make calls louder (letting a cap go, or a looser one) waits while the phone is quiet, and
a cap met during external DND waits for its end. Both then happen on a ringer or DND broadcast, a
resume, a start, a sync or an inexact quarter-hour alarm; the level put back is the one from before
the first cap.
An available first-right page follows the active profile.

## Settings › Hub

- **Address and token**: the hub's https address (e.g. `https://hub.example`) and the device token,
  entered in Settings › Hub and stored only in `Prefs` (`hubAddress`, `hubToken`), with one stable
  random `hubDeviceId` made on the first connect. Neither the address nor the token is returned by
  any phone tool, settable through `settings_set`, logged or telemetered; the token is sent only in
  the `Authorization: Bearer` header to that saved address (plain https, no redirects).
- **Connect**: checks `GET /health` (no token), then one `POST /v1/sync` with the typed values
  before anything is saved; only a 200 saves the pair, applies the reply and starts the background
  sync. Every failure says what happened and saves nothing: not an https address, missing token,
  refused token (401), not the hub, unreachable, no network, another status.
- **Sync now**: one foreground sync (location needs only fine permission).
- **Hub control**: opens Settings › Hub control (also linked from Settings): the phone-local master
  switch “Let the hub control this phone” (off when first introduced, kept across updates), the
  phone-local **Accessibility module** and **Shizuku module** switches (both off by default, with
  status, Android Accessibility / App info restricted-settings links, Shizuku Grant / Get Shizuku
  links and the reboot note), what the hub can do now with a grant button where one exists, the
  editable protected and messaging app lists (enforced by Accessibility and `force_stop`), and the
  last 50 actions with time, action id and result code only. The switches and lists live only in the
  phone's `folio_hub_control` prefs — never in `Prefs`, `settings_set` or device settings — so the
  hub cannot turn on its own control.
- **Status line**: `Synced 3 min ago · 2 lines`, `Hub refused the token`, `No network`,
  `Couldn't reach the hub` or `Hub answered <code>`.
- **Background location**: the row asks for fine location first; once granted, a tap opens App
  info where Android's "Allow all the time" grants `ACCESS_BACKGROUND_LOCATION`. Background syncs
  include location only when that permission is granted; foreground syncs use fine location.
- **Background wake**: shows whether Lifeblood is exempt from battery optimisation
  (`REQUEST_IGNORE_BATTERY_OPTIMIZATIONS`), and a tap fires
  `ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS` for Lifeblood. On Samsung it also says to add Lifeblood
  to “Never auto sleeping apps” (Settings › Battery › Background usage limits); the
  “Never auto sleeping apps” row opens the app's battery page (App info), never a private intent.
- **Push wake**: `Instant wake: on`, `Instant wake: off — hub has no push set up` or
  `Instant wake: waiting for first sync`.
- **Disconnect**: cancels the scheduled work, forgets the address, token, queued events, versions,
  stored config, push config/Firebase app and last status. The write that empties the pair also marks
  the clearing as owed, so one cut short is finished at the next start. If the push config can't be
  removed, the last status and the mark stay for that start.

## Settings › Permissions

Linked from Settings and Settings › Hub control. One row per runtime permission group (Contacts,
Phone and call log, SMS, Calendar, Activity, Nearby devices, Photos, Camera, Body sensors, Location,
Notifications) shows Granted or Not granted and each explains the permission in one line. **Grant
all** requests every missing runtime permission in one `RequestMultiplePermissions`; background
location stays a separate second step (fine first, then "Allow all the time" in App info). Special
access rows each open their own system page: notification listener, usage access, DND access,
display over other apps, modify system settings, exact alarms, battery optimisation (same intent as
Settings › Hub), default Home, and Health Connect (links to Settings › Health). Accessibility and Shizuku show their
live status and tap through to Settings › Hub control. New declarations under the owner's 2026-12-21 ask: runtime
`READ_CONTACTS`, `READ_CALL_LOG`, `READ_PHONE_STATE`, `CALL_PHONE`, `READ_SMS`, `RECEIVE_SMS`,
`SEND_SMS`, `WRITE_CALENDAR`, `ACTIVITY_RECOGNITION`, `BLUETOOTH_CONNECT`, `NEARBY_WIFI_DEVICES`
(`neverForLocation`), `READ_MEDIA_IMAGES`, `CAMERA`, `BODY_SENSORS`; normal `ACCESS_WIFI_STATE`;
special `WRITE_SETTINGS`, `SYSTEM_ALERT_WINDOW`. `READ_PHONE_STATE`, `READ_MEDIA_IMAGES`, `CAMERA`,
`BODY_SENSORS` and `SYSTEM_ALERT_WINDOW` are declared for the all-permissions ask with no caller yet.

## Background sync

- `hub-sync`: one unique periodic WorkManager job every 30 minutes (and `hub-sync-charging` every
  15 while charging), network-connected constraint,
  exponential backoff from 30 s (the worker returns `Result.retry()` on no network, unreachable or
  a 5xx; never on 401). Scheduled whenever both address and token are saved. A periodic run does
  nothing if a sync succeeded in the last 10 minutes (the ringer cap is still refreshed), and reads
  the feed only when an hour has passed since the last feed read. The hub calls a phone fresh for
  90 minutes and uses its location for 6 hours, so 30 minutes stays inside both.
- `hub-sync-now`: one unique one-shot, expedited when Lifeblood comes to the front (at most once every
  five minutes, two with events queued) and scheduled 10 seconds after a home line is tapped or dismissed.
- **Push and ack wakes** (`push` from a hub push, `ack` reserved for after a `do` item runs): these
  never cancel a running or queued sync (`ExistingWorkPolicy.KEEP` plus a dirty flag). If a sync is
  running or queued when a wake arrives, `HubSync.sync` enqueues one more expedited sync after the
  lock is released. Ordinary triggers keep `REPLACE`.
- `hub-sync-events`: `place_set`, `sms` and `call_missed` sync at once; every other phone event
  (trigger `place`) is delayed 2 minutes, so a burst is one sync (`APPEND_OR_REPLACE`, at most 3
  retries; the queue is also sent by any other sync). It does not run if nothing is queued, or if only
  `place` and `line_state` events are and the current place is the one in the last accepted snapshot.
  The ringer follows a place at once, sync or not.
- Location in a snapshot: a push or manual sync asks for a fresh fix. Others use the last known fix
  if it is under 15 minutes old and not from before the last place change (2 minutes' slack), else
  ask. The snapshot's fix age is the real one. The agents' `location` tool always asks.
- One sync at a time (a `Mutex` in `HubSync`). The sync is safe to repeat.

## Push wake (contract v2.3)

Owner ask (2026-12-21): "give opagent full access … expose em all to hub". Push wake is FCM only
(no notification content, no Firebase values in the APK, repo or CI):

- The hub's `POST /v1/sync` response gains `"push":{"project_id","app_id","api_key","sender_id"}`
  when the hub has push set up (public client values only, never the service account). Absent means
  off. Lifeblood stores them in the phone's `folio_push` prefs; status is “Instant wake: on” or
  “Instant wake: off — hub has no push set up” (“waiting for first sync” until the first reply).
- On the next app start (`FolioApp.onCreate`, before the safe-mode return) and whenever the values
  change, Lifeblood initialises Firebase's default app at runtime with those values
  (`FirebaseApp.initializeApp` with `FirebaseOptions`; an already initialised app with different
  options is deleted first). No `google-services.json` or google-services plugin; Firebase's
  auto-init provider is removed and analytics/ad-id collection is off.
- Lifeblood fetches the FCM token (`FirebaseMessaging.token`) and includes it as `device.push_token`
  only when it changed since the hub last accepted it (200). A refreshed token (`onNewToken`) is
  stored and queues an expedited sync. Nothing is sent when Firebase is not configured.
- `WakeService` (manifest `com.google.firebase.MESSAGING_EVENT`) handles data `t == "sync"` by
  asking for `HubScheduler.enqueueWake(…, "push")` (contract v2.3's `enqueueNow(0, "push")` in
  KEEP-plus-dirty form so it never cancels a sync in flight). It never posts a notification and
  never logs message contents. A push contains only `{"t":"sync"}`; commands still travel in the
  outbox.
- Disconnecting forgets the push config and token and deletes the default Firebase app.

## Snapshot

Built from what Lifeblood already reads; every field optional, absent means unknown, never guessed:
status (`screen`, `battery`, `ringer`, `dnd`), `location` (permission rules above), `place`
(`placeSource`, the phone's current place if known), `calendar` (next 24 h, ≤ 10, titles and times only),
`notifications` (grouped by app and conversation title, `since` and `count`, **no message,
subject or notification text**, ≤ 20), `media` and `health` (today and yesterday only when Health
Connect grants steps, sleep, heart rate, resting heart rate, HRV, exercise and active calories;
background runs require background access too). Optional dashboard reads stay on the phone.
Every non-`ack` sync also sends the contract v2.3 `capabilities` part: `at`, `switches`
(`hub_control`, `accessibility` and `shizuku` from the phone-local switches), `modules`
(`accessibility: "on"|"off"`, `shizuku: "absent"|"denied"|"ready"`), and every registered action
(`id`, `kind`, `ok` = runnable now, `needs` missing grants/roles ≤ 8 strings ≤ 40 chars). An
`ack` sync omits the snapshot; the hub carries `capabilities` forward.
`trigger` is one of `periodic`, `unlock`, `place`, `charger`, `boot`, `manual`, `push` or `ack`
(`HubProtocol` accepts that list; anything else becomes `manual`).

## Lines, config and events

- `lines` in a reply (not null) replace the tidbit set: each line goes through
  `TidbitRules.accept` as a hub line (up to 36 hours ahead; an already-expired line is dropped)
  into `TidbitsStore.replace` (up to sixteen stored; at most three drawn in all, a quote in its
  own place among the three).
  New kinds `routine`, `gym`, `health`; actions `open_page:<home|sessions|day|health|gym|notebook|feed>` and
  `check:<id>`; `talk` is dropped with a note for now; `starts_at` waits, `place` draws only while
  the current place matches. `check:` on tap marks the line tapped and queues `routine_check` for
  the routine date in the hub's time zone. `hub_config.json` keeps the last readable config. Its `pages.order` orders available pages.
- **Settings › Routine** defaults on. The phone schedules from the saved plan offline, using one
  alarm for the next reminder or routine rollover, 90 minutes before the wake window (04:00
  without a routine or if the window starts before 01:30). Reminders expire at rollover.
  Android groups the `snd_<role>_v1` channels under Sounds. Reminders use Lifeblood · Nudge (`snd_nudge_v1`). Allow notifications
  to see nudges and exact times for punctual delivery. Done and `check:` update the same local ticks.
  After four hours away, a foreground counts as wake only from 90 minutes before the configured
  wake window through three hours after it. An in-band Health Connect sleep end takes priority,
  even if read later. The phone keeps 60 local days of ticks and wakes.
- A connected hub (e.g. `https://hub.example`) can change Lifeblood's settings and layout through
  the same allowlist as the phone tools. Changes appear under **Changed by an agent** with a Hub
  label and Undo. `hub_receipts.json` records IDs, results, times, data/error and acknowledgement
  state, never payloads; an approval's recipient, text or command lives only in its PendingIntent
  extras and posted notification, never in the receipt file. The next sync reports done or failed
  with optional `data` (JSON object ≤ 16 KB by UTF-8 bytes of compact JSON; larger is truncated and
  marked `"truncated":true` inside `data`) and `error` (a code, never free text); an interrupted
  command counts as failed rather than running twice. Disconnect retains receipts for replay
  protection. Expired items and unknown kinds get no acknowledgement.
- **`notify`**: title 1–60, text ≤ 160, optional channel, action and sound; posts one notification
  on its role's sound channel, tagged by outbox id so a repeat replaces it; its tap runs the action
  (`check:` opens Day without ticking) and a `check:` `Done` action ticks today's routine item and
  clears it. Notifications off or the channel disabled records `failed`; nothing of the title, text
  or action is logged.
- **`do` (contract v2.3)**: payload `{"action":"<[a-z0-9_]{1,40}>","args":{…}}`. Checks in order:
  master switch off → `failed` `off:hub_control`; unknown action → `unknown_action`; missing
  grant/role → `needs:<x>`; bad args → `bad_args`; then the action runs under
  `withContext(NonCancellable) { withTimeout(10_000) }` (timeout → `timeout`). While the phone is
  quiet (Do not disturb, the app's own Silent included, or the owner's sleep window: Settings ›
  Sounds, 23:00 until the wake time by default, phone-local) nothing sounds, buzzes or lights.
  What carries words still arrives, at once, as a notice on the silent channel with the screen dark,
  and its result has `quiet: true`: `notify`; `speak` (the text, `spoken: false`); `open_url` with
  the screen off (the link, opened by a tap). An action that would only sound, buzz, light or unmute
  fails `refused:quiet`: `vibrate`, `timer_start`, `torch` on, `media` play (and next/prev with
  nothing playing), `volume_set` up, any `alarm` stream change and any `ring` or `notification`
  level on a silent ringer, `ringer_set` and `dnd_set` towards louder, `open_app` with the screen
  off. Volume down, pause and torch off still run; `alarm_set` is allowed and returns `rings_at`.
  An outbox `notify` arrives silently, and a place profile never makes the ringer louder. Registered actions
  live in `phone/actions/` (one line each in `PhoneActions`): read `state`, `location` (8 s cap),
  `notifications_read {app?, limit?=20}`, `apps_list`, `usage_today`, `calendar_read {days?=1}`,
  `contacts_find {q, limit?=10}` (name, numbers, emails), `calls_recent {limit?=20}` (who, type, at,
  duration), `sms_recent {limit?=20, from?}` (who, body, at, incoming), `bt_devices` (name, kind,
  bonded/connected), `wifi_info` (SSID, signal, connected; needs `ACCESS_FINE_LOCATION`); act
  `ringer_set`, `dnd_set`,
  `volume_set`, `open_page`, `open_app`, `open_url` (https only, `ACTION_VIEW`), `notify`,
  `vibrate`, `torch`, `speak`, `media`, `timer_start`, `alarm_set`, `brightness_set {pct}`
  (`write_settings`), `calendar_add {title, start, end, location?}` (no attendees, primary writable
  calendar); send `notification_reply {key, text}` through the notification's RemoteInput action,
  `sms_send {to, text}` via `SmsManager` (`sendMultipartTextMessage` for long text) and `call_start
  {to}` (`ACTION_CALL` from the foreground `ApprovalActivity`). `to` may be a contact name, resolved
  to one number; ambiguity is `bad_args:ambiguous` and the approval shows the resolved name and
  number. Background starts (`open_page`, `open_app`, `open_url`, `timer_start`, `alarm_set`) need
  the Home role (`home_role`) or the active Accessibility module.
  **Accessibility module** (`power/a11y/`, `isAccessibilityTool="false"`): `screen_read {max_nodes?=200}`
  (refused in protected apps and in the owner's own apps other than Lifeblood; capped inside 16 KB), `tap {text?|id?|x,y}`, `type {text}`,
  `scroll {dir: up|down|left|right}` and `global {action: back|home|recents|notifications|quick_settings|lock}`.
  `tap`, `type`, `scroll` and `global` refuse in protected apps (`refused:protected_app`), the owner's
  own apps (`refused:own_app`: `data/OwnApps.kt`, Lifeblood, Opagent and the trial), messaging apps (`refused:messaging_app`: editable list, default SMS
  and dialer holders, `com.android.phone`, `com.android.server.telecom` and any app granted
  `CALL_PHONE` or `SEND_SMS`) and `com.android.systemui` (`tap`, `type` and `scroll` refused as
  `refused:systemui`). Coordinate gestures check the top window under the point(s) in
  `service.windows`, refuse while any approval is showing (`refused:approval_open`), and refuse
  within 500 ms of a window change (`refused:window`); node taps also verify the target node is in
  the active window. All guards are re-checked right before acting. Residual accepted by the owner:
  messaging inside a browser tab is not blocked.
  **Shizuku module** (`power/shizuku/`, `dev.rikka.shizuku:api` + `provider` 13.1.5): `shell {cmd}`
  is kind **send** (printable ASCII 0x20–0x7E, ≤ 400 chars, 20 s total budget; runs via a
  raw-`Binder` `UserService` only after the owner taps Send on an approval showing the exact
  command, returning `{exit, stdout, stderr}` inside 16 KB);
  `force_stop {package}` (validates package, refuses the owner's own apps and protected apps),
  `wifi_set {on}` and `bt_set {on}` run fixed commands. After a reboot, non-root Shizuku needs wireless debugging started
  again. `notifications_read` and `sms_recent` text appear only in the `do`
  result, never in logs.
- **Send approvals**: on delivery a send `do` item is stored as receipt `awaiting` (not acked) and
  posts one approval notification per outbox id showing the recipient and exact text or command,
  with `setTimeoutAfter(expires)` and Send/Cancel each through `PendingIntent.getActivity` into the
  exported=false, translucent no-UI `ApprovalActivity`. Each carries a random nonce in
  `hub_approvals.json` keyed by outbox id and cleared on finish; a tap at or after `expires` is
  refused. Send runs the action and records `done`/`failed` with data; Cancel records `failed`
  `not_approved`. Expiry is caught on the next sync: an `awaiting` item past `expires` is acked
  `failed` `not_approved`. Late acks are allowed; a re-delivered `awaiting` item never re-arms or
  re-runs, and its notification is posted again only when missing. When Send runs, the receipt is
  `running` (not acked, `pendingFor` null) so a sync during the run cannot ack it; a `running`
  receipt older than the action's time limit + 30 s becomes `failed` `interrupted`. A receipt
  resolved before a restart uses a `*` pending destination that the next sync swaps for the hub's
  destination. Acked receipts drop their `data`; receipts are pruned 24 h after expiry except
  `awaiting` and `running` ones.
- **Ack budget**: at most 128 KB of ack `data` per request; the rest waits for the next `ack` sync.
  The 256 KB request fallback counts acks and events: it drops the snapshot first, then trims queued
  events to fit. After the sync lock is released, any sync that ran or resolved a `do` item (or
  deferred acks) calls `HubScheduler.enqueueWake(context, "ack")` for one more expedited ack sync
  with no snapshot.
- **Phone events (contract v2.3)**: `bt {device, kind, state}` from manifest ACL
  connected/disconnected broadcasts (kind from `BluetoothClass`, at most one per device per 30 s);
  `power {charging}` from a runtime charger receiver in the long-lived process; `call_missed {who}`
  from a call-log `ContentObserver` (contact name or null, never the number); `sms {who}` from
  `SMS_RECEIVED` (contact name or null, never the number or text); `activity {type, transition}`
  from Activity Recognition's Transition API with a `FLAG_MUTABLE` PendingIntent, registered while
  the master switch is on and again on `BOOT_COMPLETED` and `MY_PACKAGE_REPLACED` through
  `BootReceiver`; `wifi {ssid}` from a `NetworkCallback(FLAG_INCLUDE_LOCATION_INFO)` gated on fine
  plus background location, emitting only when the SSID differs from the last emitted one (null
  only from `onLost` of the current network, at most one per SSID per 30 s). Every event needs
  Settings › Hub control on and its permission (power has no permission); names and text are never
  logged.
- Events: `line_state` (`shown` once per line id, reported by the visible home renderer — the rows
  actually drawn within its font-scale limit and the quote slot, keyed on the rendered line's id,
  on the home page while Lifeblood is in front; lines received in Settings, on another page or while
  locked wait until drawn, and a cold start before Prefs load replays what was drawn — and
  `tapped`/`dismissed`), `wake` and `routine_check`, file-backed in
  `hub_events.json` (≤ 500, oldest non-Gym event dropped; if all 500 are workout events,
  Gym asks for a sync before accepting another). Up to 200 go with the next sync and are removed only
  after a 200.

## What never leaves the phone

No session content, no notification text, no keys, and no hub address or token outside
the Authorization header to that address. Message text appears only in a `do` result when the hub
asks (`sms_recent`), never in events, logs or telemetry; phone events carry names and types only.
Telemetry (`hub.sync`) carries only the trigger, the result name, HTTP status codes and counts.

Not seen on a device until a release; no tests or emulator by repo rule.

## Hand-over to Lifeblood (`handover/`)

Only one of Opagent and Lifeblood does work at a time. `HandoverState.kt` is the pure transition table for both roles
(the role follows from the application id); `Handover.kt` owns the `handover` prefs file (`commit()`), one lock and the
gate `Handover.mayWork()`, true only in `ACTIVE`. A missing file is `ACTIVE` in Opagent and `NEW` in Lifeblood; a file
without a valid state is unreadable and does no work. Without Lifeblood an Opagent never writes the file.

- **Gate:** sync, connect, disconnect, config edits, event queueing, scheduling, push wake, outbox items (no receipt while
  closed), approval claims, routine alarms and ticks, places and ring limits, phone events and tools, gym and notebook
  writes. Updater and telemetry are exempt. A refused press says why.
- **Freeze:** an alarm ends it 10 minutes after the last call; a reboot always does. `stopWork` (repeatable) cancels jobs,
  reminders, approvals, geofences, transitions and a place's ring limit. Reminders taken off screen come back.
  `Unfreeze` names its epoch.
- **Restart:** every later change to `ACTIVE` restarts the process. From just before the save the gate stays shut and a
  press says so. The process ends about 2 s later, once the sync lock and both notes mutexes are free and no receipt is `running`; after
  60 s of waiting it ends anyway, and a receipt still running is later reported `failed:interrupted`, never re-run. An alarm
  that reaches the old process is set again and holds its broadcast, so a suspended phone still finishes the restart.
- **Return** (`HANDED` -> `ACTIVE` only): the first successful sync saves the hub's `server_time` before applying anything,
  omits the cached versions and sends the push token again. Until that sync, with a hub pair saved, `freeze` answers
  `busy` (and asks for a sync), so a `do` can't run twice. If the hub stays unreachable, Settings › Hub › Disconnect
  lifts it, at the cost of the unsent events; the screen says so. `do`, `settings_set` and `layout_set` items created at or
  before that time (and due by then) are recorded failed `moved`.
- Handed over with Lifeblood uninstalled, or the record unreadable: each process start posts one notification. A death
  inside the very first save is told apart by a marker file and leaves the app in its first state.

### Opagent's giving side (the exported provider)

Only Opagent does this, including the screens below.

`HandoverProvider`, authority `com.folio.launcher.handover`, is exported. Every entry first checks the caller: same user,
the uid's one package is `com.lifeblood.launcher`, and the pinned signing certificate; anything else gets a bare
`SecurityException`. `query`, `insert`, `update`, `delete` and `getType` do nothing more. `call` takes `state`, `freeze`,
`commit`, `release` and `unfreeze`; until `FolioApp.onCreate` has finished it says `busy`, and in safe mode only `state`
and `release` work. In any other application id the build gives the provider another authority and turns it off
(`app/build.gradle.kts`), so both apps can be installed.

- **Freeze** (`HandoverSnapshot`): reasons, `FROZEN`, the work locks, reasons again, every pending save to disk, a
  hashed copy in `noBackupFilesDir/handover_out/<epoch>/`, then `stopWork`. It checks that it is still `FROZEN` with its
  epoch after the locks, before `stopWork` and before answering. 10 s for each wait, 30 s in all; running
  out ends the freeze. Free space is checked first.
- **Commit:** from `FROZEN` only once that epoch's manifest has been returned (saved as `manifest_epoch`, so it holds
  if the process dies in between); a repeat from `HANDED` is always ok.
- **Late writes:** notes, events, gym sets, routine ticks, places, the Hub control app lists and tidbits set on the
  phone are checked and written or queued inside `Handover.ifWorking`. Sync, its cached files and Disconnect hold the sync
  lock. A half-typed note stays in Opagent. Settings (`prefs_json`), usage, search picks and pictures aren't gated: a change after the copy stays in Opagent.
- **Copy:** `openFile` gives a read-only pipe of a manifest item, only while frozen with that epoch. Prefs files move as
  typed JSON with named keys only; `was.json` says which permissions and switches were on.
- The copy holds keys and notes: it is deleted at commit, unfreeze, timeout and any process start without that freeze.
  Nothing of it is logged.
- **Screens** (`HandoverBanner`, Home, Settings and the safe-mode home): "Lifeblood is copying", or "Lifeblood is in
  charge" with "Open Lifeblood" and how to go back; with Lifeblood uninstalled, a hold of 800 ms takes over again.

### Lifeblood takes over (`handover/take/`)

Never in the trial. Every call to Opagent checks its package, pinned certificate and version first, on an unstable
provider client with a time limit. Only the package manager says "not installed"; no answer and an unreadable record
are neither, and a disabled Opagent is its own answer. Each import has a new epoch and sends `freeze` once. "Start fresh" asks `state()` first: refused while
Opagent is `HANDED` (any epoch), and not decided while it doesn't answer. The classic home of a Lifeblood that hasn't
taken over says so and offers the new home, which draws these screens. An item with an unknown name, `..` or an absolute path refuses the whole import; size
and SHA-256 are checked and each file is synced. Staging (`noBackupFilesDir/handover_in/`, it holds keys) is deleted at
every end. A journal beside it makes each step repeatable.

| Step | If it dies here: Lifeblood | Opagent |
| --- | --- | --- |
| 1 `BeginCopy` saved | `COPYING`, no journal: at next start unfreeze, staging deleted, `Abandon`, "failed" | still working |
| 2 `freeze` | the same | `FROZEN` until the unfreeze, 10 minutes or a reboot |
| 3 copy into staging (Stop possible) | the same | the same |
| 4 journal `staged`, own restart | next start puts it in place, before any store opens | the same |
| 5 put in place (hub pair last), journal `placed` | `COPYING`: repeated from the journal | the same |
| 6 `CopyDone` | `COPIED`: commit again, at every start and by wake alarm | `FROZEN`, or working once that ends |
| 7 `commit` | answer lost: `state()`; unsure, stays `COPIED` and asks again | `HANDED` |
| 8 `GiverSeen`, `ACTIVE`, restart | `ACTIVE`: leftover staging deleted | `HANDED` |

After `commit`, `state` and `epoch` decide, never `result`:

| Answer | Lifeblood |
| --- | --- |
| `HANDED`, our epoch | `ACTIVE` |
| refusal `busy`, `safe_mode`, `version` | keeps the copy, asks again |
| `ACTIVE`; `HANDED` or `FROZEN` with another epoch | copy removed |
| `FROZEN` with our epoch, `UNREADABLE`, unknown, timeout, no answer | keeps the copy, asks again |
| Opagent not installed | `ACTIVE` |

While `COPIED`, the wake alarm (15 minutes) runs one try even in a process that is still alive, holding its broadcast up
to 8 s. After two quiet tries the screen says what it waits for, with a way to Opagent or its App info. A `CopyDone`
that couldn't be saved is tried again the same way. A `COPIED` whose journal can't be read and whose commit is refused
removes every name an import can have put there.

A removal writes journal `remove` and restarts; the next process deletes the prefs blob (the hub pair) first, then
exactly the other listed items (the files and notes copied, the typed prefs files named, `folio_prefs`, `was.json`), then
`Abandon`. A death during removal repeats it. A file that can't be put in place is removed the same way.

Going back: one sync, `state()` must be `HANDED` with our epoch, `BeginReturn`, take the work locks, wait until no action is running (60 s, else later), stop work, `release`,
`Released`. A death
in `RETURNING` takes it up again at every start; if Opagent is already `ACTIVE` or gone, that ends it.

**Empty** (needed for an import and for "Start fresh") counts what the owner made: connections and keys, own
pictures, pins, hidden apps, notes, the hub's files (`tidbits.json` too), gym workout, routine switch, wake and ticks,
places, the hub notebook choice, the hub-control switches and edited protected or messaging lists. It doesn't count
what a start writes by itself, the accent (taken from the print), or theme and pet (never imported). Anything
unreadable counts. Typed files are filtered key by key on arrival, as the giver picks them.
