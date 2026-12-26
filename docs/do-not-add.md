# Lifeblood — non-goals

The full "do not add" list. The short form and its pointer are in `AGENTS.md`; this is the detail.

## Do not add

- Car surfaces: Android Auto, the car board and Call OpenCode were removed in 2.8.0. Do not bring
  them back, and do not add any of the things they needed: no widget host (nothing is ever drawn on
  the home screen), no foreground service, no media3, and no car templates or car voice search. Owner ask
  2026-12-21: "give opagent full access to all android permissions period - then expose em all to
  hub" — `SYSTEM_ALERT_WINDOW` is declared and asked for on Settings › Permissions; no overlay UI is
  drawn yet. No microphone use outside Notebook voice notes (held, or tapped on and off with ✓ / ✕), only while Notebook is on screen and Lifeblood is in front, and Search (one spoken phrase through Hex, after a press), only while Search is on screen and Lifeblood is in front.
  No audio background listening. The same owner ask allows the hub phone-event listeners (Bluetooth
  ACL, Wi-Fi NetworkCallback, missed-call call-log ContentObserver, `SMS_RECEIVED`, Activity
  Recognition transitions and charger power) only while Settings › Hub control is on and each
  permission is granted; they queue the event shapes in `docs/hub.md` (names and types only, never
  message text, and `call_missed`/`sms` carry the contact name or null, never the number) and never
  log them. Only Settings › Routine holds reminder alarms.
  Lifeblood posts notifications only for its routine reminders, the owner's hub `notify` items and send approvals, on its own sound channels (one per role, `notify/SoundChannels.kt`, and one silent one used while quiet). Quiet while you sleep (`quiet/Quiet.kt`) is phone-local: the hub and agents can neither switch it off nor change its times. No other notifications, no foreground service.
  Nudges default on; without
  exact alarm access the next check is armed at most ten minutes ahead. Settings says
  “Nudges can be up to ~10 min late — tap to allow exact times”. Android can defer a check
  longer in idle mode. Without notification access only home lines remain.
  There is no morning wake-up alarm. A session's title or
  text is never logged: the now-playing metadata comes from the system's notification listener, and
  session data goes nowhere beyond the OpenCode calls described below.
- No news or outside feeds (the Feed page shows only cards from the owner's own hub, `GET /v1/cards`).
- Scroll limit (owner ask 2026-12-26: "is there an anti doom scroll feature we could build … send a vibrate and
  progressively more/longer vibrate?"): off by default, only vibrates; no blocking, overlay, notification, foreground
  service or polling, and no app name, time or count leaves the phone or reaches a log.
- Icon packs, accounts, ads, network beyond Bing wallpaper, GitHub's releases API and Lifeblood's own
  release APK (self-update only, Settings › Updates and its `update/` package), OpenRouter (Jev +
  DeepSeek, only with the user's own key), the user's own OpenCode server — only the https address
  and password entered in Settings → OpenCode, plain-https GETs (plus `/api/event` SSE while on
  screen) plus exactly four POSTs (a form answer, a permission decision once or reject — never
  "always" — a session create, and a prompt / follow-up prompt),
  only on a press: Send, Deny, a full approve-hold on the docket, Search's Start session, or Ask's Send with
  OpenCode chosen, with Basic auth; plus the client-MCP WebSocket (`/api/experimental/client-mcp`,
  wss, saved server only, saved pair only, only while Lifeblood is on screen, on by default and
  answering only the phone tools the owner has left on and permitted); the owner's own hub, which supplies home lines
  (Settings › Hub address and device token, `https` only, stored in `Prefs` only; `GET /health`, `GET /v1/cards` and
  `POST /v1/sync` plus `/v1/notes` and its audio and item routes with the token only in the Authorization header to that address;
  `POST /v1/config` (same device token, contract v2.1, `lines` and `notes` only) so Settings › Home lines can edit shared preferences;
  background sync
  with WorkManager, no foreground service, and background location only with
  `ACCESS_BACKGROUND_LOCATION`; the snapshot carries no notification or message text; lines go to
  `tidbits.json` and events stay in the phone's own `hub_events.json` queue until a 200);
  **Google Firebase Cloud Messaging via Play services for push wake only** (owner ask 2026-12-21:
  "give opagent full access … expose em all to hub"): the hub's `/v1/sync` reply carries its public
  FCM client values (`push`), kept in the phone's `folio_push` prefs and used to initialise Firebase
  at runtime — no Firebase values in the APK, repo or CI; the phone fetches its FCM token and sends
  it only to the hub as `device.push_token`; a push carries only `{"t":"sync"}`, no content, and
  posts no notification; `docs/hub.md` has the rules; and the diagnostics
  endpoint baked in by release CI (`FOLIO_DIAGNOSTICS_URL`; crash reports, errors and start-up time
  only, no content, no keys; off via Settings › Advanced › Diagnostics). Phone tools mostly read;
  two (`settings_set`, `layout_set`) change Lifeblood's own settings and layout through an explicit
  allowlist (`home_style`, `motion_speed`, `show_clock`, `ask_provider`, `pass_held`, the four dock
  pins and hidden apps). The connected hub (e.g. `https://hub.example`) can change Lifeblood's
  settings and layout through those same tools and allowlist, logged as Hub with Undo.
  `hub_receipts.json` keeps IDs, results, times, data/error and acknowledgement state, never a
  command payload; an approval's recipient, text or command lives only in its PendingIntent extras
  and posted notification, never in the receipt file. A `do` result's `data` (which may include SMS
  text from `sms_recent`) is kept in the receipt until acked and is never logged, telemetered or
  returned by `outbox_list`/`activity_list`.
  **Hub actions (contract v2.3; owner ask 2026-12-21: "I'd personally love to just give opagent full
  access to all android permissions period- then expose em all to hub to access/control … software in
  opagent hub is far easier to manage/control/update than on android").** With the phone-local
  Settings › Hub control master switch “Let the hub control this phone” on, the hub's `do` outbox
  kind may read phone state and act on other apps and Android settings through the actions
  registered in `phone/actions/`. Each action runs at most once under `NonCancellable` with its time
  limit (10 s), returns a code and ≤ 16 KB data (truncated by UTF-8 compact JSON with
  `"truncated":true`), and acks carry at most 128 KB of data per request (the rest waits for the
  next `ack` sync). No money: no payment actions; protected apps (by default wallets, PayPal, UK banks, money apps,
  password managers and authenticators, editable on the phone) are refused by the Accessibility and Shizuku modules. Messages and
  calls to people need the owner's tap on the phone for that exact text or command: send actions
  post an approval notification showing the recipient and exact text (or command), Cancel or expiry
  is `failed` `not_approved`, and Send opens a no-UI, non-exported activity through a
  random-nonce-checked `PendingIntent.getActivity`. The hub cannot turn on its own control: the
  Hub control switch, protected and messaging app lists, recent actions and the Accessibility and
  Shizuku module switches are phone-local only, off when first introduced and kept across
  updates, and never in the `settings_set` allowlist or device settings. Recent actions keep time,
  action id and result code only. No foreground service; never recipient, message or command text in
  logs or crash reports. Under the same owner ask ("full access … expose em all to hub"), the
  optional **Accessibility module** (`power/a11y/`, `isAccessibilityTool="false"`) needs both its
  phone-local switch and Android's accessibility toggle; when the switch is off it ignores
  everything. Its input actions (`tap`, `type`, `scroll`, `global`) refuse in messaging apps (the
  editable list, the default SMS and dialer holders, `com.android.phone`,
  `com.android.server.telecom` and any app granted `CALL_PHONE` or `SEND_SMS`)
  [`refused:messaging_app`], protected apps [`refused:protected_app`] and the owner's own apps
  (`data/OwnApps.kt`) [`refused:own_app`]; in `com.android.systemui`, `tap`, `type` and `scroll` are all refused
  [`refused:systemui`]. Coordinate gestures must land in the active window (checked top-down in
  `service.windows`), are refused while any approval is showing [`refused:approval_open`], and are
  refused within 500 ms of a window change [`refused:window`]. `screen_read` refuses only in
  protected apps and the owner's own apps other than Lifeblood. Guards are re-checked right before acting. Residual accepted by the owner:
  messaging inside a browser tab (e.g. WhatsApp Web, Gmail in Chrome) is not blocked. The optional
  **Shizuku module** (`power/shizuku/`, `dev.rikka.shizuku:api` + `provider`) needs its phone-local
  switch and Shizuku permission; `shell` is a **send** action (printable ASCII 0x20–0x7E, up to
  400 chars; runs only after the owner taps Send on an approval showing the exact command, 20 s
  limit), and `force_stop`, `wifi_set` and `bt_set` run fixed commands from validated args
  (`force_stop` refuses the owner's own apps and protected apps). Settings › Permissions declares every permission the actions and events use
  under the owner's all-permissions ask (contacts, call log, phone state, calls, SMS, calendar,
  activity, Bluetooth, nearby Wi-Fi, photos, camera, body sensors, Wi-Fi state, write settings and
  overlay; `READ_PHONE_STATE`, `READ_MEDIA_IMAGES`, `CAMERA`, `BODY_SENSORS` and
  `SYSTEM_ALERT_WINDOW` are declared for that ask with no caller yet). Read actions may return
  contact names, call logs and SMS text only in the `do` result, never in logs; sends still need the
  owner's tap; the hub cannot flip its own switches; no money.
  Apart from the hub actions above, no tool acts outside Lifeblood: no other app, no Android setting,
  no message, no money. Never settable by any tool, now or later: the OpenCode address or password,
  the hub address or token, any key, `automatic_updates` and anything under Updates, diagnostics,
  the phone-tools master switch and per-tool switches, the Hub control switch and app lists, and the
  Accessibility and Shizuku module switches. Phone tool results never reach logs, telemetry or
  prefs: only the tool's name and call time are stored, and no tool ever returns the OpenCode
  address or password, the hub address or token, the OpenRouter key or any token. Stored on the
  phone: lines an agent sends with `home_show` or the hub syncs in `tidbits.json` to be drawn, the
  hub's event queue and config in `hub_events.json`/`hub_config.json` and its sync state in
  `hub_state.json`, and the last 20 agent changes in their own `folio_agent_changes` DataStore
  (time, tool, a human line with setting names and app labels only, and undo data); none reach
  logs or telemetry. Health Connect is read on-device only, only with the owner's grants in
  Settings › Health: sleep, steps, heart and workouts never reach logs or telemetry, and only
  readings, times and an exercise session's own title and type go to the owner's own hub and
  allowed agents. Gym Finish can separately save the session times as strength training with
  `WRITE_EXERCISE`. The hub workout plan and open log are cached in `hub_gym.json`.
- Never write that URL in code, tests, docs or commits. Never build an API key or server credential
  into the APK or CI: the repo and its Releases are public.
- The OpenRouter key is pasted in Settings → Advanced → Jev and lives only in `Prefs`; the OpenCode
  address and password are entered in Settings → OpenCode and live only in `Prefs` too (Basic auth;
  any other scheme is refused before anything is saved); No cleartext anywhere:
  `res/xml/network_security_config.xml` is the `base-config cleartextTrafficPermitted="false"` rule
  alone (no `*.ts.net` exception).
- `ACCESS_NETWORK_STATE` is declared here in Lifeblood's own manifest and read by
  `data/Connectivity.kt` alone: the OpenCode poll stops while there is no network and backs off
  while the link fails. It reads the default network's capabilities only — no data, nothing logged.
- `ACCESS_BACKGROUND_LOCATION` is shared by Settings › Hub and Places: Play Services geofences
  notice arrivals and departures only with precise and background grants. The hub's background sync
  reads location only when "Allow all the time" is granted, never message text, and nothing is
  logged. The Settings › Hub row asks for fine location first, then opens App info for this.
