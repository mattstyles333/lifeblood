# Volcano

Black ropy pahoehoe at night (blue hour by day); the time is where the crust has broken open. Not wired in yet.

| File | What |
| --- | --- |
| `crust.py` | The crust as a height field: lobes of pahoehoe whose skin is pushed into folds by the flow under it, toes, broken slabs. |
| `render.py` | Blender 5.3: path-traces it from the shader's camera (night, blue hour, height, each figure's light). |
| `pack.py` | Packs those renders and the skin over the melt into `host/volcano_art.bin`, in Clockwork's format. |
| `figures.py` | Each figure and the colon baked on its own: shape, solved flow, folded skin, rock lip (numpy, about a minute a figure). |
| `synth.py` | Brightness detail cut out of USGS photographs along its own flow, quilted along a figure's flow. `python3 -P synth.py PHOTOS BANK.npy` (the two files in `../../docs/sources.md`). |
| `melt.py` | A figure as real geometry, path-traced (Blender 5.3): broken slab, folded melt from those photographs. **Not packed or wired yet** (`pack.py` must take the melt from `mN.png` as `still.py` does); `SCANS=... BANK=... blender -b --factory-startup -P melt.py -- OUT 0`. |
| `still.py` | One of `melt.py`'s figures over the baked crust, to judge it. |
| `proof.sh OUT` | Puts Volcano in Cast's place in a scratch copy and builds the desk renderer. |
| `../../volcano.blood`, `../../shaders/volcano*` | The kind: one picture pass and a small one over the pet. |

```sh
SCANS=/path/to/scans proto/volcano/proof.sh /tmp/volcano && cd /tmp/volcano/scene
KIND=4 STAGE="clock=0.035,0.25,0.93,0.135 digits=1405 night=1" PET=0,0,0,0,0,0,0 PET_AT=0.502,0.05,0,0.855 build/render still.png
```

## Sources

- Rock grain: ambientCG `Rock050` 2K (photogrammetry), CC0, <https://ambientcg.com/view?id=Rock050> (unzipped into `SCANS/r50/`).
- Rock relief: Poly Haven `dark_rock` 2K `diff`, `disp`, `rough`, CC0, <https://polyhaven.com/a/dark_rock> (into `SCANS/dr/` as `disp.jpg`, `rough.jpg`).
- Looked at, not shipped: Wikimedia Commons photographs of pahoehoe at Kilauea.
- No generated pictures.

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
- Pet: feet 0.502, height 0.05 (half the Home size, as asked), x 0.855 of the window. The kind draws again over him:
  the melt's warm light and his dark side.
