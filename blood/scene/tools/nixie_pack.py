"""Packs Nixie's bakes into the one picture host/baked.c reads, and writes shaders/nixie_art.glsl with the numbers the
shader needs.

    python3 -P tools/nixie_pack.py BAKE

2160 x 3190. Colours are square roots, to keep the dim end; coverage is linear.
  rows    0..1240 (dark or day): the instrument at x 0, art rows 180..1420; at x 1080 the tubes' back layers (710 rows,
                                 premultiplied, coverage in alpha) and under them the two lit lamps, 200 x 200 each.
  rows 1240..1950 (dark or day): the tubes' front mesh at x 0 (premultiplied), their glass at x 1080.
  rows 1950..3190 (both):        at x 0 what each tube's glow lays on the instrument, a channel a tube; at x 1080 what the
                                 glow lays on the back layers, the mesh and the glass (710 rows)."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from baked import BOTH, DARK, DAY, pack  # noqa: E402
import nixie_layout as L  # noqa: E402

bake = Path(sys.argv[1])
W, TEX_H = 2160, 3190
CASE_H, TUBE_H = int(L.ART_H), int(L.TUBE_H)
LUMA = np.array((0.2126, 0.7152, 0.0722), np.float32)


def load(name):
    return np.nan_to_num(np.load(bake / f'{name}.npy').astype(np.float32)).clip(0, None)


def root(x, most):
    return (np.sqrt(np.clip(x / most, 0, 1)) * 255 + 0.5).astype(np.uint8)


def rgb(a, step):
    """Square-rooted colour, coarsened: the grain of a bake is what does not pack."""
    b = root(a[..., :3], 1.0).astype(np.uint16)
    return np.minimum((b + step // 2) // step * step, 255).astype(np.uint8)


lights = [load(f'light{i}')[..., :3] @ LUMA for i in range(4)]
light_most = float(max(np.percentile(a, 99.9) for a in lights))
lit = [load(n)[..., :3] @ LUMA for n in ('lit_back', 'lit_mesh', 'lit_glass')]
lit_most = [float(np.percentile(a, 99.8)) for a in lit]

strips = []
for which, name in ((DARK, 'dark'), (DAY, 'day')):
    upper = np.zeros((CASE_H, W, 4), np.uint8)
    # the bake's lamps were set low: the exposure is raised here, the night's further
    gain = 2.6 if which == DARK else 1.0
    upper[:, :1080, :3] = rgb(load(f'case_{name}') * gain, 3)
    back = load(f'back_{name}')
    back[..., :3] *= 1.6 if which == DARK else 1.0
    upper[:TUBE_H, 1080:, :3] = rgb(back, 3)
    upper[:TUBE_H, 1080:, 3] = (np.clip(back[..., 3], 0, 1) * 255 + 0.5).astype(np.uint8)
    for i, lamp in enumerate(('lamp_amber', 'lamp_red')):
        upper[TUBE_H:TUBE_H + 200, 1080 + 200 * i:1280 + 200 * i, :3] = rgb(load(lamp), 2)
    lower = np.zeros((TUBE_H, W, 4), np.uint8)
    mesh = load(f'mesh_{name}')
    mesh[..., :3] *= 2.0 if which == DARK else 1.0
    lower[:, :1080, :3] = rgb(mesh, 2)
    lower[:, :1080, 3] = (np.clip(mesh[..., 3], 0, 1) * 255 + 0.5).astype(np.uint8)
    glass = load(f'glass_{name}')
    # the day's pass keeps a little of the room's own colour behind the glass: take it out
    glass[..., :3] = np.maximum(glass[..., :3] - np.median(glass[:40, :20, :3], axis=(0, 1)) * 1.05, 0)
    lower[:, 1080:, :3] = rgb(glass, 2)
    # the domes catch more than the straight walls: that is what says glass above a dark ground
    # a soft knee: no hard white line where a lamp lies on the glass edge on
    lum = glass[..., :3] @ LUMA
    glass[..., :3] /= (1.0 + 1.6 * lum)[..., None]
    rows = np.arange(TUBE_H, dtype=np.float32) + L.TUBE_TOP
    dome = 1.0 + 1.4 * np.clip((380.0 - rows) / 80.0, 0, 1)
    lower[:, 1080:, :3] = np.clip(lower[:, 1080:, :3] * dome[:, None, None], 0, 255).astype(np.uint8)
    strips += [(which, 0, upper), (which, CASE_H, lower)]

glow = np.zeros((CASE_H, W, 4), np.uint8)
for i, a in enumerate(lights):
    b = root(a, light_most).astype(np.uint16)
    glow[:, :1080, i] = np.minimum((b + 1) // 3 * 3, 255)
for i, a in enumerate(lit):
    b = root(a, lit_most[i]).astype(np.uint16)
    glow[:TUBE_H, 1080:, i] = np.minimum((b + 1) // 3 * 3, 255)
strips.append((BOTH, CASE_H + TUBE_H, glow))

(HERE.parent / 'shaders' / 'nixie_art.glsl').write_text(f"""// Made by tools/nixie_pack.py. Do not edit.
const vec2 ART_SIZE = vec2({W}.0, {TEX_H}.0);
const float LIGHT_MOST = {light_most:.5f};
const vec3 LIT_MOST = vec3({lit_most[0]:.5f}, {lit_most[1]:.5f}, {lit_most[2]:.5f});
""")
print('light most', light_most, 'lit most', lit_most)
print('packed', pack(strips, HERE.parent / 'host' / 'nixie_art.bin'), 'bytes')
