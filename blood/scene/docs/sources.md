# Where each theme's art comes from

One entry a theme: what was made here, what was taken from elsewhere and under what licence.

## Inside

- **The board** is modelled by `tools/inside/board.py` and lit by `tools/inside/bake.py` (Blender, Cycles). No scan,
  photograph, texture or third-party model goes into it; part sizes and layout are our own.
- **The ten figures** are drawn point by point in `tools/inside/glyphs.py`; no font.
- **Reference pictures** of real boards were looked at for material and light only. None is in the repo or the app.
- Nothing needs a licence or a credit.

## Deep

| Art | Used in | Source | Licence |
| --- | --- | --- | --- |
| Dark Rock, 1k colour and OpenGL normal | `host/deep_art.bin` (Deep's ledge), 512 square | https://polyhaven.com/a/dark_rock | CC0, https://polyhaven.com/license |

Deep's oral arms are our own: `tools/deep_bake.py` models and renders them in Blender 5.3, `tools/deep_pack.py` packs
them with the rock.
