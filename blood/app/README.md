# Opagent Next's interface, in Blood

Built into `libnext.so` for the Gradle modules `next/` and `app/`; the shell in `next/` shows it in a `BloodView`.

| File | Holds |
|---|---|
| `app.blood` | the functions Android calls, and which event goes where |
| `frame.blood` | the pager, the app sheet, the layers, Back, routes |
| `finger.blood` | one finger, from down to up, and what it moves |
| `gesture.blood` | every threshold and spring, each named once; velocity, taps, hold to approve, rests |
| `screen.blood` | what a screen gets (`Ctx`) and may ask for (`Out`), touches, text fields |
| `screens.blood` | all 19 screens wired up, and where each lies |
| `model.blood` | the shared slices: home, apps, dock, pages, look |
| `icons.blood` | app icons, from bytes to images |
| `../kit` | the three themes and their parts; a dependency, through `../workspace.blood` |
| `bridge.blood` | codes and commands, mirrored in `Bridge.kt` |
| `settings.blood` | Settings' first page and the way one step in and out (Look is drawn here); the last page of the pager when the page order has none |
| `settings_data.blood`, `settings_day.blood`, `settings_agents.blood` | slice 23, and one file of groups per builder; their rows are `../kit/settings_rows.blood` |
| `handover.blood`, `settings_opagent.blood` | the screens of bringing everything over from Opagent, and Settings' way back; their slice and commands are in `next/.../pages/Import.kt` |
| `settings_access.blood` | what each access gives agents and the hub: the only place Settings words it |
| one file a screen | `home lines playback dock apps`, `sessions notebook feed day health gym settings`, `search ask docket menu ringer onboarding` |
| `command.c` | the call to `Bridge.command(byte[])` |
| `scene_jni.c` | the shell's calls into `libopagent_scene.so` (`../scene`), registered for `Scene.kt`, and the place between the pages |
| `hint.h` | Android's performance hints for the scene's thread, from API 33 (`BloodView` has its own for the interface's) |
| `drawn.c` | whether a frame has reached the screen since last asked, whether the numbers line shows, where the dock is and the smoothness meter; compiles `native_activity.c` with its event call wrapped |

## A screen

A screen is one file with one namespace, and a page builder edits only that file. `apps.blood` is the worked example:

```blood
namespace next.apps

pub enum Msg { Launch { key: str, at: u64 } }   // what its controls say
pub struct State {}                   // its own state; every field has a default

pub fn read(mut s: State, code: i32, data: [u8]) -> bool                 // a slice came; true if it was this screen's
pub fn draw(s: State, c: next.Ctx, mut v: ui.View<Msg>)                  // only from State and Ctx
pub fn on(mut s: State, c: next.Ctx, m: Msg, mut cmds: ui.Cmds<Msg>, mut out: next.Out)   // a control was used
pub fn grabs(s: State, c: next.Ctx, id: ui.Id, axis: next.gesture.Axis) -> bool   // take this drag from the frame?
pub fn touch(mut s: State, c: next.Ctx, t: next.Touch, mut out: next.Out)         // holds, grabbed drags, double taps, typing
pub fn actions(s: State, c: next.Ctx, mut list: Vec<ui.android.ReaderAction>)     // what TalkBack offers besides a tap
```

- **Slices.** The shared ones are typed in `Ctx.model`. A page's own (14 to 23) it types itself: a struct with
  `@derive(std.Json)` and a default for every field, then `next.decode<T>(data)` in `read`. On `.None` keep what you have.
- **Commands.** `out.send(.Hide { key })` queues one, `out.launch(key, id)` starts an app out of a node, `out.go(.Open {
  layer: .Menu })` moves the frame. Each happens once. Send only from `on` and `touch`, never from `draw`.
- **Ids.** `next.within(.Apps).child("grid")` is what the screen drew at its top as `"grid"`.
- **Theme changes** are the frame's: `kit.Shift` in `frame.blood` makes `c.look` each frame, so a screen draws from
  `c.look` and does nothing else. A screen's `kit.ask_panel` is keyed `"ask_panel"`, so that the scene softens what
  lies under it.
- **Looks.** Only through `c.look` and `kit.text`. Every control needs words for TalkBack, and at least 48 points.
- **Motion.** What follows a finger is a pinned track (`Frame.slide` shows it), never state that rebuilds the tree.
- **Text.** `c.fields.declare(mut v, "note", "Note", style)` inside a box of the screen; `out.go(.Focus { field: "note" })`
  puts the cursor there; `Edit` and `Submit` come to `touch`. Give the box at the bottom `c.keyboard` of room and key it
  `"docked"` at the top of the screen, and it rides on the keyboard. New fields are added in `Frame.new`.
- **A drag of its own.** Answer true in `grabs` for the control and the axis; then `Move`s come and one `End` or `Cancel`.
  `Cancel` has no speed and asks for nothing. The thresholds are in `gesture.blood`.
- `blood lint .` must end without a warning. `silent_catch` is allowed (`blood-lint.json`) because bad data from the shell is
  dropped on purpose, and never logged.
- Nothing of a slice, a text or a command is ever logged.

By hand, with Blood 0.0.30 and an Android NDK (`ANDROID_NDK_HOME`):

```bash
~/.blood/toolchains/v0.0.30/blood pkg fetch
~/.blood/toolchains/v0.0.30/blood check .
~/.blood/toolchains/v0.0.30/blood build next.load --emit cdylib --target android-arm64 -o /tmp/libnext.so
```

## A picture on a desk

`tools/page_sheet.sh` draws this interface, with made-up slices, over `../scene`'s desk render and writes one PNG at
1080x2340. The stage the interface collects, its panels and the pet's place go to the scene, as on the phone. Nothing of
it is in `libnext.so`: `tools/desk/` holds its `main`, built from a copy of the sources in this worktree's own folder, `/tmp/opencode/desk/<hash>/`; the picture goes there too
unless `-o` says otherwise, and its full path is printed.
Runs in one worktree take turns: a second one waits for the first.

```sh
export BLOOD_CC=$HOME/.local/opt/llvm-20/bin/clang                  # for the scene
tools/page_sheet.sh strand home                                     # /tmp/opencode/desk/<hash>/strand-home.png
tools/page_sheet.sh cast sessions --agents 8 --hour 23 -o /tmp/x.png
tools/page_sheet.sh world home --text 2.0 --music --lines 3 --long  # --calm-lines: none needs the owner
tools/page_sheet.sh glass apps                                      # pages: home sessions apps settings search
tools/page_sheet.sh all strand                                      # a labelled sheet of the usual cases
tools/page_sheet.sh --help                                          # pet, quote, ringer, clock off, sheet pull, pager place
tools/page_sheet.sh cast home --scene /path/to/worktree/blood/scene # another branch's scene
```

It needs Python with Pillow and fontTools, Mesa's software Vulkan, what `../scene` needs for its desk build, and a kit
in `~/.cache/opagent-desk` (`DESK_KIT`): wgpu-native and the desktop headers. On this host the first run copies it from
`/tmp/opencode/kit`. It is not the phone: Blood's Linux text host has no tracking or equal-width digits and draws other
hinting (it honours wrapped-line alignment as Android does); blur under panels is the scene's own; app icons are letters.

## The pictures in Settings > Look

`next/src/main/assets/looks/` holds each look's real Home, drawn by `tools/look_stills.sh`. They don't redraw themselves:
remake them in the same change as anything that alters how a Home looks (a scene or its shaders, the pet's size or
place, Home's layout, fonts or colours, a new theme), or the picker shows a Home that no longer exists. Name the looks to
remake only those; "Day and night" shows `cast.webp`.

## Blood's own files

Copied unchanged from github.com/anomalyco/blood at tag `v0.0.30` (commit `c28f09053cb2fdabfd3bd6ee6aa8222ad3614309`), under the MIT licence in
`LICENSE-blood`. A Blood manifest can't compile C from outside its own package, so they have to be here:

- `android/` from `pkg/ui/android/` (`AndroidApp.h`, and `host/` including `a11y_announce.h`, without its tests, shader sources and `bootstrap_android.c`)
- `ui_*.h` from `pkg/ui/` (including `ui_ime.h`), `mac/ui_types.h` from `pkg/ui/mac/`
- `next/src/main/java/org/bloodlang/ui/` from `pkg/ui/android/java/`

On the phone these split wrapped words into lines and set each as asked, so centred stays centred. Blood's Linux text
host, which a desk drawing uses, honours wrapped-line alignment as Android does: don't change the kit for what only a desk
drawing shows.

Raising Blood means copying all of these again from the new tag, among other things: the steps are in
`docs/build-and-release.md`, "Raising Blood".

Two changes of Opagent's own are in the vendored `next/src/main/java/org/bloodlang/ui/BloodView.java`. Keep both when the
file is copied again:

- The teardown that `onDetachedFromWindow` runs on the view's thread catches `RuntimeException`, so that a home being
  closed never ends the process.
- `FIELD_GIVES_UP_DRAGS` is false, so `onInterceptTouchEvent` takes nothing. From 0.0.24 Blood takes a sideways drag
  off a focused field once the field's text can't scroll that way, for its own sliders. No screen here has one under a
  field, and the drag would no longer move the cursor, or anything else.

One change of Opagent's own is in `android/host/vulkan_android.c` (with `incomplete` in `vulkan_text_android.[ch]`, `blood_android_vulkan_counts` for `drawn.c` and `scene_jni.c`, and the repeat-skip guard `!blood_android_vulkan_was_repeat(r)` around `s->view_presented = true` in `android/host/native_activity.c`); keep it
too. A draw list that is byte for byte the one
already on screen (same counts, arrays, text bytes and image table generation) is not drawn again: `blood_vk_present`
answers 1 without recording, acquiring or presenting. A resize (which every new window size goes through), new fonts, a
new image table, a dirty swapchain or lost surface, or a frame that did not reach the screen cleanly all draw again. A frame that left
something out (a glyph, an image, the colour plane, the card) is drawn again when handed over again: three times at
once, then once a second (`blood_android_text_atlas_missed` in `text_atlas_android.[ch]`). The two counts since the
process began go with `scene.smoothness` as `ui_frames` and `ui_repeats` (with `ui_draws`, draw calls recorded), and the meter times presented frames only. The mask atlas is 4096 by 2048
(8 MiB). The pictures are in one buffer for both
frame slots (`vk_ensure_pixels`), written after the GPU is idle, sized to the next MiB and shrunk once 4 MiB stands
empty; Blood keeps a copy in each slot's buffer, doubles it and never gives it back.

`drawn.c` also adapts `BloodView.event`: since 0.0.28 it carries a trailing `jboolean a11y`, so `next_view_event` takes and
forwards it, and the JNI registration uses `(JIIIIJ[B[ZZZ)I`.
