# Volcano

Black ropy lava at night; the time is where the crust has broken open. Not wired in yet.

| File | What |
| --- | --- |
| `bake.c` | Models the crust (flow lobes, ropes laid one by one, wrinkles, cooling cracks, broken slabs) and writes its maps. No light is baked. |
| `pack.py` | Packs the maps into `host/volcano_art.bin`, in Clockwork's format. |
| `glyphs.py` | Six lamp places per figure, from the digit atlas, into `shaders/volcano_glyphs.glsl`. |
| `proof.sh OUT` | Puts Volcano in Cast's place in a scratch copy and builds the desk renderer. |
| `../../volcano.blood`, `../../shaders/volcano*` | The kind: pass 1 (half size) is the melt's light and rope shadows, pass 0 the picture. |

```sh
proto/volcano/proof.sh /tmp/volcano && cd /tmp/volcano/scene
KIND=4 STAGE="clock=0.035,0.25,0.93,0.135 digits=1405 night=1" PET=0,0,0,0,0,0,0 PET_AT=0.502,0.05,0,0.855 build/render still.png
```

## Sources

The crust is modelled by `bake.c`: no scans, no photographs, no generated pictures.
Figures: Barlow Semi Condensed Bold, SIL OFL 1.1 (`shaders/volcano-OFL.txt`),
<https://github.com/google/fonts/tree/main/ofl/barlowsemicondensed>:
`python3 tools/digits.py BarlowSemiCondensed-Bold.ttf volcano`.

## Wiring

- `VOLCANO` = scene kind 14 (`stage.blood`: kind list, `volcano_plan` / `_mesh` / `_bake`, the five hooks).
- `host/stage.c` KINDS row `{ SHADERS_VOLCANO, DIGITS_VOLCANO, ... }` with `digits_volcano.h`; art `volcano_art.bin`
  through the Clockwork loader (`inflate` needs `libs: ["z"]`), as `proof.py` does it.
- `tools/shaders.sh`: add `volcano` to the kinds.
- Wire name `volcano`, title "Volcano"; `docs/sources.md`: the Sources lines above.
- The stage is told no battery or charging, so heat is fixed at 0.5 (`own[1].x`).
- Pet: feet 0.502, height 0.05 (half the Home size, as asked), x 0.855 of the window. The kind draws itself again over him: the
  rope his feet are behind and the warm and dark sides.
