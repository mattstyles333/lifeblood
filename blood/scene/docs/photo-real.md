# Photo-real looks: model it, path-trace it, light the moving parts live

Proved 2026-12-26 on clockwork parts (`proto/photo/`). Nothing here is in a shipped look. No phone run.
Sheet: https://clips.s4l.link/lifeblood/2026-12-26/photo-real-proof.jpg · strip:
https://clips.s4l.link/lifeblood/2026-12-26/photo-real-strip.mp4

## Recipe

1. **Model every part exactly** in Python in Blender 5.3 (`~/.local/opt/blender-5.3`): outlines extruded with a polished
   chamfer (anglage), lathed screws and jewels, cycloidal wheel teeth and rounded pinion leaves, grain, perlage, stripes,
   scratches and lettering made by the script. No scan, photograph, downloaded texture or AI picture: nothing to licence.
2. **One room**: the same lamps (`LAMPS`) and soft boards for Cycles and for the shader, one set each for dark and day,
   and one tone curve (`tone` in both).
3. **Camera straight down, orthographic**, 1 art pixel = 1 screen pixel at 1080 wide.
4. **What stands still** is path-traced whole (colour and coverage), per mode: a layer under the movers and one over
   them. The lower one is blurred a little, as a lens would.
5. **What moves** keeps two maps, no light: (colour, coverage) and (normal x, normal y, path-traced occlusion,
   roughness). The shader turns the sprite, turns its normal with it, and lights it with anisotropic GGX (grain round the
   axis) plus the boards. Highlights stay where the lamps are while the part turns.
6. **What bends** (the hairspring) is a formula: an Archimedean spiral in the shader, inner end turning with the
   balance, outer end fixed.
7. **Shadows** of movers are their coverage read again, offset toward the lamp. Fast balance: 1 to 5 reads along its arc.

## Use it

```sh
proto/photo/proof.sh /tmp/opencode/photo --samples 48   # dark.png, day.png, strip.mp4; about 4 min
```

`bake.py` writes one raw RGBA8 atlas (2160 x 3770: four layers of 1080 x 1320, then the movers' maps; offsets are in
`bake.py` and repeated at the top of `photo.frag`). `proof.py` copies the scene to a scratch folder and puts the proof in
Cast's place there, so it is measured on the real stage path; this folder is not touched.

A theme builder: add parts as functions in `bake.py`; static ones go in `build_back` / `build_front`; each mover gets a
sprite in the atlas, a `part()` call in draw order, and its angle in `frame`. Then ship it as a stage of its own, with the
atlas packed like Cast's (planes, step from the left, deflate) but **not as a Blood array**: 4 MB is too much source, so
it needs an asset or a C blob the host inflates. That loader is not written.

## Costs (desk, llvmpipe, 1080 x 2340, loaded 96-core host; three runs each, rough)

| | proof | Cast | Workshop |
| --- | --- | --- | --- |
| frame, median (range) | 18.9 ms (15.5 to 19.4) | 24.3 (23.5 to 25.2) | 87.5 (67 to 117) |
| first frame | 353 to 401 ms | 346 to 385 | 561 to 632 |
| GPU memory, as the host counts | 63 MB (atlas 33) | 49 MB | 105 MB |

- One pass, one triangle, no depth, no multisampling. The proof's art covers 56 % of the screen and the rest returns at
  once: art over the whole screen would cost about 1.8 times as much. Scale these from Cast, not to milliseconds on a phone.
- APK: the atlas deflated is **4.1 MB** (lower layers 2.3, upper 1.1, movers 0.7; dark and day both). Art 2340 tall would
  be about 7 MB.
- First frame: the proof reads a raw file, so unpacking is missing (inflate alone about 115 ms here).
- Bake: about 4 min at 48 samples on 24 threads, CPU.

## Limits

- Movers must be flat and turn about an axis toward the eye. No tilting view (only layers sliding), nothing tumbling.
- Movers get no reflections of their neighbours, and still layers don't mirror the movers. Shadows are offset copies.
- Each mode doubles the still layers. More than about three full-height layers per mode passes 100 MB (try ASTC then).
- Untried: the circuit board. It should be easier (nearly all still; pulses as light run along a baked path map).

## What still looks fake (a watchmaker would laugh)

- The balance swings on nothing: no pallet fork, escape wheel or roller jewel.
- No bridges over the wheels' arbors; the second wheel and the ratchet wheel drive nothing and have no click.
- The hairspring is too even and flat, reads like grooves, and its outer end just stops: no stud, pins or overcoil.
- 1.25 Hz and 110 degrees, not 2.5 to 4 Hz and 270; the five-read blur shows ghost spokes in a still.
- Too clean and sharp: no dust, oil, wear or shallow focus. Perlage is regular as fish scales, the Geneva stripes are
  flat bands, the lettering looks printed (Blender's own font), and day looks more rendered than dark.
- The balance's shadow on the steel bridge reads as if the bridge were see-through.
