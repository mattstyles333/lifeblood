# scene

Opagent's living wallpaper: a 3D scene with its own surface, meant to sit under the interface. It builds one library,
`libopagent_scene.so`. The interface to it is `host/scene.h`. `kind` in the state picks what it shows, at any time:

- Land (0): green hills, mist and a river under the sky of the hour, with sun, moon and stars where the time puts them.
- Signal (1): a dark field of 36,000 light points on slow waves. Each working agent is an orange pulse with a trail, up to
  eight.
- Glass (2): one glass form in coloured light.

`opagent_scene_touch` works in each: a ring in Signal, a gust over the land (`wind.blood`), what `glass.blood` makes of it.

- Blood owns the world: mesh, points, camera, light, motion, the hand-over (`handover.blood`), and whether a frame is due.
  `world.blood` calls the file of each scene. It is functions over a `World` that the host keeps, with no globals and no allocation.
- `library.blood` exports the C interface and passes each call to the host.
- `host/` is C and Vulkan. `scene.c` holds the lock, the window and recovery; `device.c` and `targets.c` draw, and `pet.c` draws the pet, Bloody (`pet.blood`, `pet_body.blood`); a `PetInput.kind` other than 0 draws nothing. His size on screen is set in `../app/pet.blood`.
  `PetInput.feel` colours idle, work and done: 1 dizzy, 2 sleepy, 3 lively, 4 trained (`pet_feel` in `pet.blood`); needing
  you, offline and asleep win over it. The sweatband gives way to snow.
- `shaders/` is GLSL. `host/<kind>_spv.h` is made from it and committed, so a build needs no shader compiler.

To change Signal, edit `signal.blood` (waves, camera, paths of the pulses, colours) and `shaders/signal.*`, `pulse.*`. For
the land, edit `terrain.blood`, `light.blood`, the camera in `world.blood` (`view`) and `shaders/`. The host
needs to know only the vertex and `Frame` layouts, which `host/world.h` mirrors.

## From one scene to another

A new `kind` hands over in 900 ms: a front runs out from the last touch, and on it the old scene breaks into grains of light
that settle as the new one (`shaders/join.frag`). Going back midway turns the front round. A third scene midway starts from
a kept picture of that moment, so nothing jumps. Both scenes are drawn only while it lasts; what the old one needed is freed
half a second later. Calm, a new surface and a return from pause skip it.

## Panels

`opagent_scene_set_panels` says where the interface's panels are. The scene under them is made a quarter of the size, then a
sixteenth, blurred there, and drawn back through each panel's rounded shape, softer and darker with its strength: up to half
as bright. Over a light picture (`StageFrame.paper`: Strand, and Workshop by day, mixed along a hand-over)
it does not darken, which would give grey: the picture is softened and drawn in towards its ground, a colour the scene gives (`StageFrame.ground`).
Only the part under the panels is blurred. Without panels a frame goes straight to the window as before.

## What a theme is told

All of it is in the shared block (`shaders/stage.glsl`, `Shared` in `stage.blood`) and in `Boards`, sprung, so no kind
tracks anything itself. A calm still takes each value at once.

| Word | Shader | Blood (`Boards`, `State`) |
|---|---|---|
| Battery level 0..1, 0 while not known | `f.power.x` | `b.power[0].x` |
| Charging 0..1, eased | `f.power.y` | `b.power[1].x` |
| Agents working, 0 to 8 | `f.counts.y` | `state.agents` (each working thing on screen is also a mark of kind 2) |
| Something needs you 0..1 | `f.mood.x` | `b.needs.x` |
| Light or dark: day 0 to night 1 | `f.who.w` (2 is the screen saver) | `b.dusk.x` |
| Home page position | `f.mood.y` | `state.page` |
| Tilt or finger, -1..1 | `f.mood.zw` | `state.pointer_x`, `pointer_y` |
| The minute's change | `f.digits`: now, before, progress 0..1; `time_distance` blends | `b.digits`, `b.before`, `b.blend` |

`f.who.w` follows "Light and dark" only for a look whose row has `days: true` (`../kit/themes.blood`); every other look is
told night.

## The stages: Strand, Cast and Workshop

Kinds 3 to 5 share one host path (`host/stage.c`) and one contract (`stage.blood`, `shaders/stage.glsl`). A stage is built
**only** in its own files, `<kind>.blood` and `shaders/<kind>_*` (`kind` is `strand`, `cast` or `workshop`). Each has a
working placeholder. The hooks, all in `<kind>.blood`:

| hook (Strand; the same for `Cast`/`cast_`, `Workshop`/`workshop_`) | what it does |
| --- | --- |
| `struct Strand`, `Strand.new()` | what the kind remembers (the whole `World` has 16 KB) |
| `Strand.advance(mut k, state, b, dt)` | motion; `b: Boards` is what the interface said, already sprung |
| `Strand.settle(mut k, state, b)` | the calm still, and the state to be shown again from |
| `Strand.touch(mut k, aspect, x, y)` | a finger |
| `strand_plan(mut p)` | once: 1 or 4 samples, mesh sizes, baked texture size, up to 4 pipelines (blend, mesh, depth, cull, strip), `half_pipe` |
| `strand_mesh(seed, vertices, indices)` | once: `vec4` attributes, 4 to 16 floats a vertex, `u32` indices (none for unindexed) |
| `strand_bake(seed, rgba)` | once: one RGBA8 texture |
| `Strand.frame(k, state, b, pet, mut out)` | each frame: `out.own` (256 bytes), `out.clear`, `out.add(pipe, first, count, instances)`, `out.half` |

Pipeline `n` is `shaders/<kind>_<n>.vert` and `.frag`; add or remove files and `tools/shaders.sh <kind>` picks them up.
Shaders include `stage.glsl`: the shared block (camera, time of day, touch, views, clock box, digits, needs, pet, weather,
night, theme colours, marks), your `own[16]`, and the textures `atlas` (digits), `baked` and `earlier`. The earlier pass is
the one pipeline named by `half_pipe` (1 + its number), drawn with `out.half` at half size and one sample; the others can
then sample `earlier`. Depth is cleared each frame; draws run in the order added. `out.after = n` puts the last
`n` draws over the pet (things that stand before him), in the same pass with the same depth and samples; 0, the default,
has him over everything. His picture is laid without depth, so it neither hides nor is hidden by depth there. `digit`, `time_distance` (with the
minute's blend) and `time_line` are ready. The digits come from `tools/digits.py FONT KIND [wght=700 ...]` into
`host/digits_<kind>.h`, packed; rerun it to change a face. Strand is Bricolage Grotesque, Cast M PLUS Rounded 1c Black (OFL,
`shaders/cast-OFL.txt`), Workshop Gabarito (OFL).

The interface's side is `opagent_scene_set_stage` (`OpagentStage` in `host/scene.h`). On a desk, `STAGE=...` sets every
field of it (see `tools/render.c`), and `tools/look_sheet.sh <kind>` draws one sheet of the ten states.

`OpagentPet.x` says where the pet stands across (0, the default, is the middle). A stage reads it as `f.counts.w` in
`shaders/stage.glsl` (0.5 with no pet); `f.pet.x` is the height of his feet.

### Strand

One poured ribbon, not a mesh. `strand.blood` says where it runs, how wide its flat face is and how it turns: ten points
per view, made into the twelve control points of a cubic B-spline (nine pieces) with no bend tighter than the ribbon is
wide, blended between views and breathed. On Home it comes in at the top right, crosses the end of the time's last
figure, bends out and back, and makes a shelf under the pet's feet; with a dock it leaves at the left edge above the page
marks, without one it runs out at the foot. It stays left of the column of words. On Sessions it keeps off the rows at one
even width, with one loose drop before each coming line or question (`drop_of`). It never ends in view.

**The Home path never jumps.** When the figures, the words or the dock change, each point goes to its new place on a slow
spring kept in `Strand` (`STRAND_EASE`, 0.7 s, no overshoot). The two points he stands on are eased from his feet, so the
shelf goes with him. The first picture, a return from another look, a resize and calm mode take the path where it is
going at once. The sun's cut behind the words fades and moves the same way (`own[13].zw`). The shaders draw it:

- `strand_0`: the page (black by night; oxblood with a window's sun by day) and, on Sessions, the loose drops.
- `strand_1`: one strip about the curve, drawn twice: its shadow on the wall, then the resin, with the time dimmed where
  it passes behind, and the pet's shadow and red reflection.
- `strand_2`: rain drops, only when it rains.
- `strand_3`: the bedside screen saver (`bedside.blood`).

No multisampling, no mesh, no baked texture. Not measured on a phone.

The figures are Bricolage Grotesque at `wght=800 opsz=12 wdth=84`: the full width makes them shorter than the design at
the same measure.

## Deep

`deep.blood`, kind 10: the time in sardines, a sea nettle over it, Bloody on a basalt ledge, black water by night and a
blue column in light mode. Agents at work make the figures fuller and quicker; only an ask draws the red line on the
bell. The arms and rock are a picture made off the phone (`tools/deep_bake.py`, `tools/deep_pack.py`, `host/deep_art.bin`),
unpacked under the rows `deep_bake` fills. It runs at 20 frames a second.

## Desert

`desert.blood`, kind 12: the time cut from sandstone, standing on a dune's crest. The sun goes over with the hour and the
figures' shadows go the other way, long when it is low; the moon takes the night, and light mode stays by day. A lantern
walks far off for each agent at work, up to four; an ask adds no red to the scene. On a new minute sand takes the old
stone and uncovers the new, and its shadow turns with it. The dune and stones are a picture made off the phone
(`tools/desert_dune.py`, `tools/desert_stones.py`, `tools/desert_pack.py`, `host/desert_art.bin`). It runs at 20 frames
a second.

## The Shore

Kind 11 (`shore`): a black beach under the moon, the time pressed into the sand and standing full of water. Baked
(`tools/shore_scene.py`, `shore_strokes.py`, `shore_pack.py`, `host/shore_art.bin`): the sand, the figures, the rocks and
headland, the cloud and the moon's face, the moon's light and the sky's in separate channels. Live
(`shaders/shore_0.frag`): the sea, its swells and glitter, lace foam with two tongues, wet sand and the moon's path on
it, rippled water in the figures, the moon's oval in the one nearest it, boats for agents at work and a red one when you
are asked. The app calls it "Beach". Bloody stands on the wet sand at the right and it holds their red. A new minute runs
a thin sheet over the changing figure and back (1.8 s). The drawer's plates: `app/tools/drawer_plates.py shore`.

## Black ice

`ice.blood`, kind 15: a frozen lake under a low sun, the time in air trapped in the ice. The sun goes by the hour, the
moon takes the night. Working agents send strings of bubbles up; an ask lights a soft red glow far down, which
the near cracks pick up. Snow outside
drifts past and lies thicker on the ice. The bubbles, the fractures (path traced as thin air gaps) and the far shore are
pictures made off the phone (`tools/ice_figures.py`, `tools/ice_cracks.py`, `tools/ice_lake.py`, `tools/ice_pack.py`,
`host/ice_art.bin`). It runs at 20 frames a second, 30 while it snows.

## Nixie

`nixie.blood`, kind 16: the time in four Nixie tubes on an old bench instrument, not ready yet. Each tube holds ten wire
cathodes, each at its own depth, drawn from their distances (`host/digits_nixie.h`, `tools/nixie_digits.py`); the lit one
glows and lights the mesh, glass, wires and metal about it. A new minute lets the old figure die as the new one strikes;
a new hour runs through all ten in 1.5 s, but not from 22:00 to 07:00. Only the next minute, seen as it
comes by a scene that has been drawing for 1.5 s with Home up, is shown as a change: on opening, a return, a rest, a
theme switch or a jump in time the right time stands there at once. On Home
they stand on the bar at the right end and are sized with the instrument (`seat` in `app/home_place.blood`, which
repeats the placing of `nixie.blood`: change both). Behind Sessions and the other pages the scene is black; behind the
app sheet it stays at 14 %. Amber lamps are agents (up to five), the red jewel
is an ask, the meter is the battery and trembles on the charger. Music makes the neon breathe, rain leaves drops on the
glass, tilt and page drags shift the layers. The instrument and tubes are path traced off the phone
(`tools/nixie_scene.py`, `tools/nixie_pack.py`, `host/nixie_art.bin`, `tools/nixie_layout.py` for the places). It rests
at 20 frames a second. `own`: said at the top of `shaders/nixie_0.frag`.

`web.blood`, kind 17 ("Dew"): the time in dew on a spider's web. The figures are drops of uneven size on their own
threads (`tools/web_layout.py`, `tools/web_pack.py`, `host/web_art.bin`; drop pictures `tools/web_drops.py`, grass
`tools/web_grass.py`). Only a watched change to the next minute falls and gathers; on opening, waking or a jump the
right time stands. A window wider than it is tall keeps the figures and drops the grass, all but an ear drawn under
Bloody, and hangs the ask's drop beside the figures. It rests at 20 frames a
second. `own`: said above the frame function in `web.blood`.

`filings.blood`, kind 18 ("Filings"): the time as standing bristles of iron filings on black paper, held by magnets.
The art is path traced (`tools/filings_layout.py`, `filings_scene.py`, `filings_pack.py`, `host/filings_art.bin`). Only
a watched change to the next minute slumps and stands; on opening, waking or a jump the right time stands. The sheet
ends above the words, and Bloody stands on the magnet at the right (`app/home_place.blood`). It rests at 20 frames a
second. `own`: said at the top of `filings.blood`.

## Candles

`candles.blood`, kind 19, wire `candles`: the time in wax candles on an iron tray. Only the candles of the
figure stand lit, set close along curved strokes (`tools/candles_layout.py`: the strokes, and each candle's height,
stoutness and lean); the colon is two pairs. `tools/candles_scene.py` path traces the tray and each digit of each place
with the light of three groups of flames kept apart; `shaders/candles_0.frag` weighs them as the flames flicker and keeps
the floor inside the figures dark, and `candles_1` draws every flame, its mirror in the iron (only where no candle stands
before it) and a wisp from one candle in three gone out. A minute watched coming is shown as a change (1.2 s): the old
figure goes out, then the new one catches; any other time simply stands there. A glass lamp at the back burns for each
working agent, one red lamp for an ask, the colon's candles burn down with the battery (three heights: full, a third,
a stump). Wind and music move the flames; rain is left out, as the tray stands indoors. Bloody stands on the tray's front rim at the right (`candles_seat` in
`app/home_place.blood`).

Bake and pack: `blender -b --factory-startup -t 32 -P tools/candles_scene.py -- OUT`, then
`python3 -P tools/candles_pack.py OUT` and `tools/shaders.sh candles`. `CANDLES_SAMPLES=14` bakes a quick rough one.

`hive.blood`, kind 21 ("Honeycomb", not ready): the time as cells full of honey in a torn piece of wild comb, lit
from behind. The art is path traced (`tools/hive_layout.py`, `hive_scene.py`, `hive_bee.py`, `hive_pack.py`,
`host/hive_art.bin`). Only a watched change to the next minute drains and fills; on opening, waking or a jump the right
time stands. Each agent at work is a bee on the comb, never on a figure; an ask is one red cell; the battery fills
the outer cells. It rests at 20 frames a second. `own`: said at the top of `hive.blood`.

## How to add a theme

The table already has a row, a kind number and a host constant for every planned theme (Clockwork 7 to Ice 15). `<kind>`
below is the wire name. Paths are under `blood/`.

1. **Row**, `kit/themes.blood`: check `title`, `about`, `group`, `ground` and `day_ground`. `stage: .Place` wears the
   shared Home (`app/home_place.blood`); move things with `at: Place { clock_foot: 0.4 }` in the row. A new row also needs
   an arm in `enum Theme` (`kit/look.blood`), a longer `THEMES` and `TILES` (`app/settings.blood`), its `SCENE_` constant
   (`scene/host/scene.h`) and its constant in `scene/world.blood` (with the top kind in `world.blood` and `themes.blood`).
   Keep one row on one line: the Kotlin list is made from it, and a row it can't read fails the build.
   On `.Place` the words start at `clock_foot`, so set it under your art; the scene is told the box, and may place
   its time by the box's middle. A place theme wears Cast's colours, red button included, until it has an arm in
   `Look.of` (`kit/look.blood`; `inside` there is the pattern). `accent` marks what needs the owner. Give it a feel in
   `next/.../Feel.kt` (without one it is Signal's).
2. **Scene**, `scene/<kind>.blood`: a struct with `new()`, `advance`, `settle`, `touch`, `frame`, and `<kind>_plan`,
   `_mesh`, `_bake` (table above). The struct is `@repr(C)`, or the desk and phone builds refuse the whole `World`.
3. **Dispatch**: its state as a field of `World` (`scene/world.blood`), then one arm in each function of
   `scene/themes.blood`. Nothing else in `world.blood` or `stage.blood`. `theme_pace` needs an arm only if the look
   is the same at fewer than 30 frames a second.
4. **Shaders**: `scene/shaders/<kind>_0.vert` and `.frag` (up to `_3`), including `stage.glsl`; then
   `scene/tools/shaders.sh <kind>`. Never edit `host/<kind>_spv.h`.
5. **Digits**: `scene/tools/digits.py FONT <kind>` writes `scene/host/digits_<kind>.h`; keep the font's licence in
   `shaders/<kind>-OFL.txt`.
6. **Host row**, `scene/host/stage.c`: include both headers and add `ROW(SCENE_<KIND>, SHADERS_<KIND>, <KIND>),`. A kind
   without a row is never built. A picture baked off the phone is packed by
   `tools/baked.py` into `scene/host/<kind>_art.bin`, embedded beside its row and named with `BAKED(...)` instead of
   `ROW(...)`; `host/baked.c` unpacks it, `<kind>_bake` stays empty and the plan says the texture's size. Keep it under
   5 MB. A file packed before the lossless WebP form (a branch begun earlier) still loads; `python3 -P
   scene/tools/repack.py scene/host/<kind>_art.bin` writes it in the new form in place, having checked every pixel
   ("Packed pictures"). `python3 -P scene/tools/round.py scene/host/<kind>_art.bin [dark|day]` rounds
   a fresh pack by at most 2 a byte; it is lossy, so keep it only if the stills pass the limits in its header. A theme that draws its own figures borrows Cast's digits atlas in the row (skip step 5).
7. **Look and pictures**: render with `app/tools/page_sheet.sh <kind> home` (and `--sky light`, `--text 2.0`, `--calm-lines`;
   build the desk first), then `app/tools/look_stills.sh <kind>` for `next/src/main/assets/looks/<kind>.webp`.
8. **Ready**: `ready: true` in the row. It now shows in Settings, double tap goes to it, and the shell accepts its name.

It is told everything in "What a theme is told" above; calm holds it still (`settle` must draw a whole still picture),
and no frame may allocate. `days: true` means you draw a day version: the same place by day, ground still under 25 %
luminance, ivory words. Splash: `next/.../Services.kt` keeps the manifest's dark one unless you add a case.

## Jungle

Deep leaves in a shaft of light, the time among them (kind 13). The leaves are rendered with
Blender (`tools/jungle_scene.py`, `jungle_leaf.py`; `tools/jungle_still.py` is the picture aimed at), and
`tools/jungle_pack.py LAYERS` packs them into `host/jungle_art.bin` (1.5 MB) and `shaders/jungle_atlas.glsl`, and prints
how much of each figure a leaf can cover (keep it under 10 %). One triangle: `shaders/jungle_0.vert` turns the seven near leaves,
`jungle_0.frag` lays them over the forest. `own`: [0] art shift, art px per screen px, lean x, y; [1] seconds, spare,
the minute's change, calm; [2] moon, dark look, rain, dimming behind a page; [3] working agents (fireflies).
Bloody stands on the moss: the row in `kit/themes.blood` puts them there (`at`), and moves with the clock box, so change
`clock_top`, `clock_foot` and `pet_feet` together (feet = (1250 + the art's shift) / 2340 on a 1080 x 2340 window). The box
must stay at least 0.2 of the window high (`SHORTEST` in `home_cast.blood`). The lock screen's pair is `app/tools/look_stills.sh --lock jungle jungle-bloody`;
bedside wears Cast's.

## Cast time

The time on one line, four hollow digits of thick glass with two drops of it for the colon, part filled with red liquid, on a dark floor under one window.
`cast.blood` moves and lays it out; `shaders/cast.glsl` (places, the bake), `cast_1.frag` (the room) and `cast_0.frag`
(glass and liquid) draw it. No mesh, no ray march at run time: each digit, and a capsule, is rendered once as a hollow
round-section glass solid, and the shader reads back what a ray through it did (mirrored window and rim light at two
angles, where it leaves on the wall, how much air it crossed). Liquid is Beer's law on that depth below the level.

- **Liquid**: low at 06:00, full by midnight, draining through the night. It tips with the phone, is pushed by the pager and
  a finger (a slow spring), and waves after a new minute. A working agent is a stream of bubbles; "needs you" a slow pulse.
- **Views**: Sessions wears the digits down; its one low vessel is the heading's mark, which scrolls with the title. The
  app sheet sinks them to the bottom edge, out of focus, with a glass bar on each floor mark, and the pet is gone within
  the first third of its way; other pages keep window and floor.
- **The clock box**: off Home the interface tells none, so the digits are laid out from the last one that had a width.
- **Textures**: the bake and the atlas are made in two ticks (unpack, then upload), when Cast is first on screen; building
  ahead for a double tap compiles its pipelines only. They are freed once Cast is left, and after five minutes hidden
  (the shell ticks once while paused). The way back costs the unpack and upload again, about 60 to 90 ms and 25 to 35 ms
  on a loaded desk: a pause in the 3D ground, not measured on a phone.
- **Weather**: rain runs down the window, cloud, fog, snow and rain soften its light; night is moonlight and a low lamp.
- **Remake the glass**: `python3 -P tools/cast_bake.py MPLUSRounded1c-Black.ttf` (C tracer `tools/cast_bake.c`, about
  8 min on 96 cores) writes `cast_data.blood`: 1.1 MB deflated, unpacked into one 2688x1470 texture when the stage
  starts. `--repack` packs the last trace again. Then `tools/digits.py MPLUSRounded1c-Black.ttf cast` for the atlas the
  floor and shadows use; `CAST_LEFT`, `CAST_WIDE`, `CAST_INK` in `cast.blood` are the grown ink's measures.

### What a frame costs

Two passes, no depth test, no multisampling, nothing allocated per frame: one triangle at half size (room, floor,
shadows, reflections) and one at full size (glass, over that picture). On the glass a pixel reads the bake twice, the
wall once and, under the surface, the bake once more; a changing digit doubles the bake's reads. On the desk build
(llvmpipe, 1080x2340, loaded host, so rough) a frame took 123 to 144 ms against 76 to 105 ms for the bevel version
before it, and the GPU holds 58 MB (was 42; budget 60). The stripped arm64 library grew from 0.48 to 1.60 MB
gzipped. **Not measured on a phone.**

## The year

`OpagentSceneState.year` is one word made from the date alone (`next/Season.kt`): how far into spring, autumn and winter
(blended over 14 days; summer is the remainder and changes nothing), and the day. `year.blood` turns it into changes to
each look's own light, so 0 is the plain look to the byte and weather can be laid on top. No new pass, nothing on the pet.

| Look | What the seasons move | Special days that show |
| --- | --- | --- |
| Land | the ground, woods, water and far tops; sun, sky and mist | Halloween: thick mist |
| Signal | the colour of the field's points | each day has its own colour |
| Glass | the three lamps round the glass | each day has its own lamps |
| Cast | the light through the window, nothing else | Bonfire Night: orange firelight in the window |
| Strand | wired (`own[14..15]`), not drawn | none drawn |
| Workshop | wired, not drawn yet | none drawn |
| Voyage | none | none |

Land (`year_land` for light and air; `shaders/ground.frag` and `sky.frag` for the rest, from `Light.snow`, `turn`,
`fresh`):

- Winter: snow lies on what faces up, thin on steep ground, on ledges and drifts on rock; woods stand dark out of it,
  the river is near black, the far tops are patched white. A low pale sun from the side; blue only in shadow.
- Autumn: only the woods and patches of bracken turn; grass dries to straw. A low sun from the side, long shadows.
- Spring: new green in the valley bottom only; higher up is still last year's.
- Christmas, New Year, Easter, Bonfire Night and birthdays are left out of Land: none can be told from its season
  without a colour filter.

Cast's liquid is red on every day (red means "needs you") and its glass clear. Its other days are left out for the same
reason. Frost on the glass was tried and left out: over the liquid it read as scum.

For the dark looks of Strand and Workshop (`own[14].rgb` the light's change, `own[15].rgb` the material's, never a
lifted black):

- Strand: spring a brighter crimson under a faintly green light; autumn a russet lacquer in amber light; winter a wine
  lacquer in cold light; Christmas and birthdays a thin gold thread along the edge (`own[14].w`).
- Strand's other days: Halloween near-black plum, New Year old gold, Bonfire Night ember orange, Easter rose.
- Workshop: spring fresh leaves; autumn turned leaves and a long dusk low in the window (`own[13]`); winter dull leaves
  and snow banked in the window's corners (`own[14].w`); Halloween and Bonfire Night an orange glow low in the window.

`build/render` takes `YEAR=spring,autumn,winter[,day]`.

### Who owns which `own[]` slot

Each stage's 256 bytes (`own[0..15]`) are its own. Only the year writes over another file's kind (`year_stage`,
`year.blood`), after the kind's `frame`; weather and music reach the shaders in the shared block, and the suit
(`mech.c`) has its own block. A kind that wants a slot takes a free one and adds it here.

| slot | Strand (3) | Cast (4) | Workshop (5) | Voyage (6) |
|---|---|---|---|---|
| 0..3 | control points | the time's figures | anchors (0..2), machines shown (3) | planets, in pairs |
| 4..6 | control points; `.w` his feet, height, room | 4 liquid levels, 5 liquid and floor, 6 finger, night, cloud | 4 run, 5 turned, 6 button and him | planets, in pairs |
| 7 | control point | sky (`.x`), pulse, wet, bead rise | his feet and height | planets, in pairs |
| 8..9 | control points | 8 the time's box, 9 Sessions' mark | free | planets, in pairs |
| 10 | control points | views, there, unit | free | planets, in pairs |
| 11 | control point | free | free | planets, in pairs |
| 12 | time, his place across, feet, height | free | free | peel, working, road |
| 13 | his room, who, the sun's cut and how much | free | **year** (window's low colour) | light, road |
| 14 | **year** (paper's light, gold edge; not drawn) | **year** (window's light) | **year** (window's light, snow) | sun, dim |
| 15 | **year** (lacquer; not drawn) | the colon | **year** (leaves) | the ship |


Photo-real looks (baked parts, live light on what moves): [docs/photo-real.md](docs/photo-real.md).

## Packed pictures

`host/<kind>_art.bin` (`tools/baked.py`, read by `host/baked.c`) is the baked picture cut into strips of whole rows,
each a lossless WebP of its own (`exact`: the colour under alpha 0 holds data) with a CRC-32 of its bytes. Up to four
threads decode them. A picture is at least 8 strips and no strip unpacks to more than 1.8 MB, which keeps what the
threads hold at once small. A file without the `OPW1` mark is the older zlib form, read as before. The digit atlases
in `host/digits_<kind>.h` are each byte less what its left and upper neighbours predict, under zlib; `host/stage.c`
undoes them into the GPU's staging memory when a theme is loaded.

The decoder is [libwebp](https://chromium.googlesource.com/webm/libwebp) **1.6.0**, from
<https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.6.0.tar.gz> (SHA-256
`e4ab7009bf0629fd11982d4c2aa83964cf244cffba7347ecd39019a9e38c4564`, signed by the WebP release key
`6B0E6B70976DE303EDF2F601F9C3D6BDB8232B5D`). `host/webp/` holds only what the lossless decoder includes, unmodified,
with its `COPYING` (BSD 3-clause) and `PATENTS`; the two ship in `next/src/main/assets/licences/libwebp.txt`.
`host/webp.c` builds it as one file, and `host/webp_none.h` stands in for the lossy codec, YUV output and rescaling,
so none of those can decode. About 50 KB of arm64 code. To take a new release, copy the same files and build.

## Build

```sh
tools/build.sh android   # build/libopagent_scene.so, arm64
tools/build.sh desk      # the same code for this machine, and build/render
tools/shaders.sh         # after editing shaders/
tools/pet.sh shaders     # after editing shaders/pet* or over*
PET=2,0,0,0,1,0,0 build/render out.png   # with Bloody, busy; see the top of tools/render.c
build/render out.png 0.75 0.55   # time of day, where along the valley
AGENTS=2 build/render out.png    # Signal; the top of tools/render.c lists LAMPS, KIND, TO, PANELS, TOUCH, TILT, FRAMES and SWITCH
LAMPS=3 build/render out.png     # Land with 3 working agents: a warm light each, going along the valley
```

Needs Blood 0.0.25 at `~/.blood/toolchains/v0.0.25` or `~/.local/opt/blood-0.0.25` (or `OPAGENT_BLOOD`) and an Android NDK. The desk build also needs
clang 19 or newer (`BLOOD_CC` if it isn't on the path) and a Vulkan driver; Mesa's software one will do.

## What a frame of the land costs

Two passes. The first draws the bank of cloud alone (`shaders/cloud.frag`) into a picture half the size each way,
anew every frame, so nothing is kept that could go stale; the sky (`sky.frag`) lays it in and draws the rest at full
size. The picture takes 0.6 MB at render scale 0.5, 2.5 MB at 1. The second is one draw of 21,120 triangles: 19,200 of ground and 1,920 of trees. Trees, river and rock need no
pass, texture or blending of their own, and the sky is drawn last, only where no land is. The noise is worked out per
pixel: about twelve lookups on grass, thirteen on rock, up to 25 in the sky, just above the far ranges. Small patterns fade
out before they get smaller than two pixels, so nothing sparkles far away.

`stream` in `terrain.blood` is copied in `shaders/common.glsl`, and everything there has to repeat every `LOOP` units of z.

## What a frame of Signal costs

One pass, one sample per pixel, no depth test and no blur pass: 36,000 points, then 65 small glows for each pulse. At
1080x2340 each pixel is painted 1.6 times on average with no agents, 2.0 with two, 2.8 with five and 3.6 with eight; the
worst pixel about 39 times. Measured on the desk build, not on a phone.

## The suit (`host/mech.c`, `shaders/mech.*`)

With `OpagentPet.suit` above 0 the pet is drawn inside his metal suit. It adds 29,200 triangles (at most 95,600 in all,
in the Workshop), about 3.6 MB of GPU memory, and on the desk renderer at 1080x2340 a frame of 1.1 to 1.9 times the
plain pet's (Strand, the most: 33 ms to 63 ms). Desk figures, not a phone's. Without the suit nothing of it is made.

## When it draws

- Never while paused, without a surface, or after `SCENE_REST`. The caller stops asking for vsyncs then.
- Calm shows one frame, and another only when the size, scene, theme, panels, number of agents or, on the land, the
  five-minute time slot changes.
- Otherwise at most 30, 60 or 120 times a second. Render scale shrinks the buffers and the display scales them up.
  Where the GPU keeps time, each kind's scale steps down only when its frames take long and are in fact missed. It goes
  back up when 95 % of 600 frames at 60 a second or faster would fit a swipe at the larger scale, ten minutes or more
  after the last step, or at once where two steps don't shorten frames. Nothing is stored: a new process starts at the
  most.
- A lost surface or GPU is rebuilt after a growing pause. After five failures in a row it answers `SCENE_LOST` until the
  next `set_surface`.

## His world (kind 5)

`workshop.blood` draws a small porcelain workshop of our own making. The model and its light are made by
`tools/workshop_bake.py` (Blender, Cycles on the CPU; `_geo` and `_pieces` hold the shapes) into `workshop_data.blood`,
which is checked in. From `blood/scene`, after editing a shape:

```sh
blender -b --factory-startup -P tools/workshop_bake.py     # add -- --preview out.png --look for a Blender render
```

The flat walls and decks, where shadows fall, keep their light in a 512x460 map (sky, sun, lamps), squeezed into the
data and opened by `workshop_bake`; everything else keeps the three lights in its vertices. The shaders colour them by the
hour. Every height is held between two anchors, so the floors stand where the interface's words are with no seam. The
window stands on the top floor alone, so it keeps its shape; `WINDOW` in the bake and `WINDOW_HALF` in
`shaders/workshop.glsl` say the same opening. The wall and sky are drawn after what is built, at the far plane. With the
app sheet up the pet fades out (`StageFrame.hides`): its niches take the whole page.
The niches are behind the marked rows, which ride the sheet; with no row marked, the sheet raises a bare wall.

Budget, counted from the bake: 34,599 vertices and 54,732 triangles. Drawn, with 5 agents and 12 rows: Home 66,413,
half-way to Sessions 101,357, Sessions 50,535, half-way to the app sheet 101,741, the app sheet 43,135. Keep every view
under 120,000. On the GPU: 1.7 MB of vertices (48 bytes each), 0.7 MB of indices, the light map (0.9 MB), the shared
digit atlas, and the window-sized colour and depth at four samples. `workshop_data.blood` is 2.5 MB of source. The desk
build reports 129 MB of GPU memory at 1080x2340, over the 60 MB budget, nearly all of it the four-sample targets, which a
phone with lazily allocated memory need not back. Not measured on a phone.

## Voyage (kind 6)

A ship on its way past worlds, the time on one line of moon rock (never two rows, at any size). `voyage.blood` lays the
journey out from the date and the second. The one great world at the foot takes turns: a ringed gas giant, a rust
world, an ocean world, a cratered grey one; its evening lies low on the left, under the words.

- **One texture, 3072 x 2064.** NASA maps and the rock figures are JPEG inside the library (`host/art/`, unpacked by
  `host/art.c` with the vendored public-domain `host/stb_image.h`); `voyage_bake.blood` adds noise and the sun's face.
  The shaders light the maps live. The places in it are said in `art.c`, `voyage_bake.blood` and `voyage.glsl`.
- **First frame.** The texture is made on a thread; until it lands the shaders draw flat tones. A desk makes it at once
  unless `VOYAGE_COLD=1`. Nothing is kept on disk (an older `<cache>.voyage` is removed).
- **Pictures, all NASA.** Jupiter and the rings (Cassini), Earth (Blue Marble), Mars (Viking) and the Moon (LRO): links,
  credits and licence in [docs/sources.md](docs/sources.md). No other downloaded picture ships.
- **Making them.** `python3 tools/voyage_art.py <sources>` for the maps; `blender -b -noaudio -P tools/voyage_rock.py --
  <sources>` path traces the ten figures. The script headers name the source files.
- **Measured** (desk, llvmpipe, 1080 x 2340, very busy machine): 59.1 MB of GPU memory (limit 60), first frame 0.47 to
  0.77 s, median 0.57 (limit 0.6), a frame 0.75 to 1.0 times Cast's run back to back (limit 1.6), 2.2 MB of art in the
  library.
- **Pace.** 20 frames a second at rest, 30 while an escort peels off or a tapped ship hops.
- **Worlds by the words.** One small world, beside the next coming line. Weather, music, the season and the suit do not
  change Voyage yet.
- **Moment.** `VOYAGE_AT=<local seconds>` picks the desk's world, side and size; the stills use 64000.
- **Ship.** Ray marched, only where the ray meets a box round the hull; the pass in front of the pilot draws only the
  canopy's patch. It covers about 3 % of a 1080 x 2340 frame.
- **Light look.** `worlds_light`'s `daylight` is the seam: 0 is the night side, 1 the sunlit side. The sky stays black.

**The pilot's seat** (the second view, `scene_world_voyage_view(1)`; `VIEW=seat` on the desk). The same journey seen from
the couch: a cockpit round a round window, the time on mechanical number drums, Bloody in the couch with a hand by the
lever, an ask as the one red lamp and the working agents as small warm instrument lamps.

- **Cockpit.** Our own model, path traced by `tools/seat_scene.py` (each light alone) and packed by `tools/seat_pack.py`;
  `shaders/voyage_3` weighs the lights as the sun moves and draws the drums, lamps and glass. It hangs a little under the
  top, so the drum panel clears the status bar, and the words keep the foot of the screen.
- **Worlds.** The same NASA maps shown whole and small enough to be read near 1:1: one soft sun from the upper right, no
  sharpening, a thin haze at the limb. Jupiter has no rings from this seat.
- **Measured** (desk, llvmpipe, 1080 x 2340, busy machine, five alternating runs): 86.0 MB on the GPU (limit 90), a frame
  0.86 times Cast's (limit 1.6), first frame with `VOYAGE_COLD=1` 518 ms against Cast's 683, 3.4 MB of Voyage art in the
  library (limit 5). Without `VOYAGE_COLD=1` the desk makes the textures first: 224 ms over Cast (the ship view, 317).
  Not measured on a phone.

## Clockwork (kind 7)

A watch movement with the time cut through its plate. `clockwork.blood` turns the phone's state into the picture,
`shaders/clockwork_0.*` light and draw it; `tools/clockwork_*.py` model, bake and pack it.

- **State**: the balance beats at rest; each working agent (up to three) adds to the winding wheels' speed; an ask
  lights the balance's one ruby, the only red (every other stone is dark). No weather, no music yet.
- **Rates**: 15 frames a second at rest, 30 while wheels wind or a minute changes.
- **Views**: behind Sessions, the drawer and other pages the watch dims to a tenth.
- **Bloody** stands matt on the heat-blued screw under the figures.
- **Remake the art**: `blender -b --factory-startup -P tools/clockwork_bake.py -- BAKE --samples 48` (both modes); the
  figures' edges with `python3 -P tools/clockwork_field.py CUTS`, then `blender -b -P tools/clockwork_rims.py -- CUTS`;
  then `python3 -P tools/clockwork_pack.py BAKE CUTS` and `tools/shaders.sh clockwork`. The drawer's plates:
  `app/tools/drawer_plates.py clockwork`.

## Inside (kind 8)

The phone's own mainboard, the time in raised gold plate on it. `inside.blood` turns the phone's state into the picture,
`shaders/inside_0.*` light and draw it; `tools/inside/` models and bakes the board.

- **State**: each working agent sends words to memory and back; a message (an ask, or one more line showing on Home, which a shorter ask can also cause) runs one
  bright pulse from the antenna; an ask lights the one red LED; charging streams in from the foot, a low battery glows
  there; music lights the codec; a new minute's figures fill from their feeds; idle, one pulse every 10 to 20 s. No
  weather.
- **Rates**: 30 frames a second while something runs, 15 with only the lamps drifting. Calm draws one still picture.
- **Views**: behind Sessions, the app sheet and other pages the board dims to a tenth.
- **Remake the board** (Blender 5.3, about 10 min on a busy 96 cores), from `blood/scene`, into any scratch folder:
  `blender -b --factory-startup -P tools/inside/bake.py -- BAKE`, then `python3 -P tools/inside/pack.py BAKE OUT`, then
  copy `OUT/inside_art.bin` to `host/` and `OUT/inside_paths.glsl` to `shaders/`, and `tools/shaders.sh inside`.
  Places the shader knows (lenses, LED, routes, Bloody's lid) are also in `board.py`: change both.

## Window (kind 9)

A fogged pane at night, the time wiped into it with a finger, a wet street behind. `window.blood` times the minute and
moves 24 runs of water (grow, creep, stop, merge, rush); `shaders/window_0.*` put the pane together and `window_1.*`
draw the runs, one instanced quad each. `own[4..15]` carries the runs, two to a row.

The street is out-of-focus light computed by `tools/window_bokeh.py` (its three lamps are also in
`shaders/window.glsl`). The water a finger leaves along each figure's edge is solved as surface-tension caps in numpy by
`tools/window_water.py` (run in Blender, which gives the normals) and written to the same scratch directory. The sill is baked at a desk: `tools/window_sill.py` (Blender) into a scratch directory, then
`tools/window_pack.py <that directory>` writes `host/window_art.bin` and `shaders/window_art.glsl`.

It is told: minute (the fog comes back over the old figure, the new one is written), agents (a small warm light far up
the street each, up to 5), needs (a red lamp behind the glass), rain (drops outside), snow (flakes), lean and
page (street layers shift), battery (the water along the sill), light look (overcast morning). A car's lamps pass now
and then, hour (the lamps are turned down in the small hours). It rests at 20 frames a second. By day a stroke shows
the street dark and very soft, never near the mist's light beside it. The drawer's plates:
`app/tools/drawer_plates.py window`.

## Weather and music

`opagent_scene_set_ambience` (`OpagentAmbience`, `ambience.blood`) tells every look the weather and the music, with a pet
or without. A shader reads them from the shared block (`shaders/stage.glsl`): `sky` = rain, snow, cloud, fog; `air` = sun,
wind, music playing, its slow phase; `tune` = the artwork's colour (linear, luminance bounded) and how much of it. All are
eased, and all nothing draws exactly what was drawn before: keep each use behind an `if`. Black stays black, red stays on
what needs the owner and on the pet, and nothing claims to follow the beat. Seasons are separate inputs.

Cast in rain: beads and runs on the figures' glass that refract what is behind them (only on the glass), a colder window,
a darker wine, rain seen where the window's light falls, and a wet floor with rings and a long broken mirror. In music:
the liquid turns amber whatever the artwork's colour, a slow long wave runs through the figures, caustics cross the glass
and floor, and what is asked stays red. With reduced motion the music changes colour only. The floor stays dark under the
words.

Cast uses all of them, Inside the music alone. The others don't yet. What each should do, in its own material (Strand and Workshop as dark looks):

| Look | Rain | Snow, cloud, fog, sun | Music |
| --- | --- | --- | --- |
| Strand | beads strung on the strands, a drip at each sag | rime on top edges; light dimming in passes; far strands lost in mist; one hard rim light | the strands take the colour and carry a slow standing wave |
| Workshop | wet sheen on the metal, runs down the window light | snow on ledges; passing shade; haze only in the lamp's beam; a hard bar of sun | the lamp takes the colour; slow parts turn at the tempo |
| Glass | drops that stand and run on the sheets | frosted edges; dimmed light; misted lower sheets; a sharp caustic | the light inside the sheets takes the colour and travels slowly |
| Signal | rings spreading across the field | settling grain; dimmed field; lower contrast far off; warmer key | the lines take the colour and swell in place |
| Voyage | droplets on the canopy, streaking with speed | frost at the canopy's edge; passing dust shade; haze on the far worlds; a hard sun glint | the cockpit lamps and engine glow take the colour, swelling slowly |
| Land | wet ground, streaked sky, rings in water | white on the upper slopes; cloud shadows; fog in the valleys; low hard sun | the lamps and sky glow take the colour, swelling slowly |

## City (kind 20)

A night flight: through a worn window a coast and its city, the time as four lit districts. The land and figures are
NASA ISS night photographs (`docs/sources.md`): `tools/city_land.py` lays them in perspective and cuts each figure from
Istanbul's dense streets. `tools/city_scene.py` (Blender) makes the frame and sill, `tools/city_pack.py` packs both and
adds the pane's scratches. Bake order: scene, land, pack, then `tools/shaders.sh city`.
`own[0]` art place, [1] lean and time, [2] [3] figures now and before, [4] seconds since the change, agents, beacon, dim,
[5] the outer suburbs' share by battery
(also dims the land far from the figures). A change of minute takes 1.2 s; a jump, wake or open shows the time at once.
