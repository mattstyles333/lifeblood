# Lifeblood — search and AI

The Search screen, Jev under its rows, and the Ask overlay: routes, gating, and what leaves the phone.

## Architecture

| Area | Where |
|---|---|
| Search | `search/SearchOverlay.kt` (the screen, its pages, the pull that closes it), `SearchField.kt` (the typed words and the mic), `SearchTabs.kt` (the tab row), `SearchPages.kt` (Apps, the send button, projects), `SearchFound.kt` (what Apps shows), `SearchContours.kt` (Maps' still lines), `VoiceSearch.kt` (one spoken phrase through Hex). Empty = suggestions. `data/SearchPicks.kt` keeps, on the phone only, the app opened last for each search. Local matches (`data/Ranking.kt`, accents ignored): prefix, a word's start, initials, letters in order, then one slip (a letter wrong, missing or extra, or two swapped) from the start of the label or of one of its words, for 4+ letters (in four, a wrong last letter or one too many doesn't count: it leaves just a three-letter start, so "film" isn't My Files), never above the others ("spitify" finds Spotify); within a kind most-used first, then A–Z. Labels are folded and split once per app list (`Ranking.prepareSearch`, off the main thread as a list arrives), not per keystroke. |
| Search brain | `data/SearchBrain.kt` (Jev questions → one `SearchRoute`, confidence-gated), `data/OpenRouter.kt` (Jev `typesafe/jev-1.13` on `/api/v1/systemone`, DeepSeek V4.1 Flash `deepseek/deepseek-v4.1-flash` on chat completions, reasoning off). `HomeViewModel.think` runs it per keystroke; `searchHint` is its own StateFlow. `data/SearchCache.kt` keeps this session's Jev answers and DeepSeek lines (the 64 queries used last of each, by the query trimmed, lowercased and single-spaced) with the offer they were asked over (option names → packages and the music flag, compared by content: usage reordering keeps them); other apps on offer forget Jev's answers, another key (or removing it) forgets both. The offer itself (options and questions) is built once per app list and usage, and let go when a new app list arrives or the key is removed, so an old list's icons aren't kept. A call typing has moved past finishes into it; only the newest two of each kind are on their way at once, an older one is closed. |
| Ask providers | `data/AiApps.kt`: the installed AI apps (Grok, ChatGPT, Gemini, Claude, OpenCode). `Prefs.aiPackage` empty = never picked = the first installed AI app; an explicit pick (an app package) is respected while it is installed. Settings › Ask cycles them (`AiApps.cyclePackage`); Ask resolves to the stored app or the first installed (`AiApps.resolve`). |

## Search and the Ask overlay

- Search pill: tap. No search gesture. Long-press Search: Ask overlay for the chosen AI app.
- One large typed line, and above the keyboard a tab for each place the words can go: Apps, Google,
  Maps, the AI app chosen in Settings › Ask, OpenCode. A place that isn't installed has no tab
  (OpenCode has one when its app is installed or its server is connected). Search always opens on
  Apps. Tap a tab or swipe the page; the keyboard stays up, and changing tab never sends anything.
- Enter does what the page shows. Apps opens the top row: the first match when it is a sure one
  (`Ranking.opensOnEnter`), otherwise "Search Google" with the loose matches under it. The other tabs
  do what their button does. Enter never acts on rows for older text: it looks again first.
- Rows are ranked off the frame. Opening an app, by tap or Enter, is remembered for those words.
- Google, Maps and the AI app: a send that opens closes Search and clears the words; one that doesn't
  says "Couldn't open <name>" and keeps them. It never changes the AI app chosen in Settings.
- OpenCode: with its server connected, pick a project and Start session, by the Ask overlay's rules
  (`docs/opencode.md`). Not connected but installed: "Open OpenCode", with the words.
- The mic shows when Hex is on the phone. One phrase fills the line as it is heard; it never sends.
  Typing, sending, changing tab or closing Search turns it off.
- The line wraps and shrinks (44, 34, then 26 sp, three lines at most) and never holds a line break.
- Back or a pull down closes Search; TalkBack has "Close search" on the field.
- Instant local answers (`data/LocalAnswer.kt`): before calling Jev or OpenRouter, arithmetic
  (including percentages), common unit conversions (`km`/`mi`, `°C`/`°F`, `kg`/`lb`, etc.), and
  timezone lookups/conversions (`time in tokyo`, `9am est in uk`) are answered offline on-device,
  above the rows, with the keystroke that completes them.

- Search with a key (Settings → Advanced → Jev: copy an OpenRouter key, tap; hold to remove):
  opening search with a usable key opens OpenRouter's connection (one `GET /key`, no tokens; at most
  once a minute), so the first answer doesn't wait on DNS, TCP and TLS.
- On the Apps tab, once typing is 3+ characters and isn't an app's name (prefix or word prefix) — or has a space —
  Lifeblood asks Jev for an intent (open app / web / answer / ask / music if Spotify is installed) and
  which installed app (≤254, most-used first, plus `none`): at once if that query (any case or
  spacing) was answered this session or its call is still on its way, otherwise once typing has
  paused 280 ms.
- A call typing moves past isn't closed: it finishes, so its connection serves the next call and its
  answer (and, for an answer route, DeepSeek's line) is kept.
- Below 0.5 confidence nothing changes.
- What Jev finds goes under the rows already there, never moves them and never changes what Enter
  does: the app meant (e.g. "trains" → Trainline) unless it is already listed, one serif answer line
  from DeepSeek (SKIP → nothing), or "Play on Spotify". Its web and ask routes add nothing: both have
  a tab.
- A key OpenRouter refuses isn't saved; Jev goes on with the key already saved.
- Refused (401), out of credit (402) or over a spending limit (a 403 that names the limit) at
  runtime stops Jev until Settings (out of credit or over the limit: top up or raise it, then tap
  Jev); a 403 for one blocked request (moderation, a guardrail) says nothing about the key; too many
  calls (429) pauses it for a minute.
- No key: everything above but Jev's rows.
- What leaves the phone: to Jev, the typed text with the app list (labels and package names,
  most-used first); to DeepSeek, the typed text; when search opens, only the key (`GET /key`, at
  most once a minute); with a key and a new Bing print, to Jev the print's title and credit line's
  description (the photographer is left out) with the day's 60-quote shortlist, to pick the
  quote; no key, no OpenRouter calls.

- Triple-tap the print: Ask overlay.
- Double-tap is still the next print (Bing's, or the next of Your photos).
- Taps are timed from the last lift to the next touch, as the platform times them; a press held into
  the long-press is never a tap.
- Settings → Ask cycles Grok / ChatGPT / Gemini / Claude / OpenCode if installed.
- For an app the Ask overlay only launches it (with a prompt when it can).

- Tapping an answer in Search hands the typed text to the chosen AI app (Google when none is
  installed).
