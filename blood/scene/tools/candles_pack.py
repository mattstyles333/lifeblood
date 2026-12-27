"""Packs the candles' bakes into the one picture host/baked.c reads, and writes shaders/candles_art.glsl with the
places the shader needs.

    python3 -P tools/candles_pack.py BAKE

2520 x 4060, every value the square root of its share of a most.
  rows    0..2760: seven cells of 360 x 460 a row: digit d of place p in cell p * 10 + d, the colon at four heights below.
                   r, g, b: the light of the three flicker groups; a: where wax is (linear).
  rows 2760..4060: the tray at x 0 (by night) and x 1080 (at dusk); at x 2160 and 2340 ten cells of 180 x 240: the five
                   glass cups, the red one, and the colon at four heights."""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from baked import BOTH, pack  # noqa: E402
import candles_layout as L  # noqa: E402

bake = Path(sys.argv[1])
W, TEX_H = 2520, 4060
CELLS_H = 6 * L.CELL_H
LIGHT_MOST, BG_MOST, CUP_MOST = 8.0, 0.6, 2.0


def load(name, shape):
    path = bake / f'{name}.npy'
    if not path.exists():
        print('missing', name)
        return np.zeros((*shape, 4), np.float32)
    return np.nan_to_num(np.load(path).astype(np.float32)).clip(0, None)


def root(x, most, step):
    b = (np.sqrt(np.clip(x / most, 0, 1)) * 255 + 0.5).astype(np.uint16)
    return np.minimum((b + step // 2) // step * step, 255).astype(np.uint8)


def feather(a):
    """The light at a cell's border goes to nothing, so that no cell has an edge."""
    h, w = a.shape[:2]
    x = np.clip(np.minimum(np.arange(w), w - 1 - np.arange(w)) / 92.0, 0, 1)
    y = np.clip(np.minimum(np.arange(h), h - 1 - np.arange(h)) / 70.0, 0, 1)
    f = (x * x * (3 - 2 * x))[None, :] * (y * y * (3 - 2 * y))[:, None]
    out = a.copy()
    out[..., :3] *= f[..., None].astype(np.float32)
    return out


def light_cell(a):
    cell = np.zeros((*a.shape[:2], 4), np.uint8)
    cell[..., :3] = root(feather(a)[..., :3], LIGHT_MOST, 3)
    foot = np.clip((a.shape[0] - 1 - np.arange(a.shape[0])) / 24.0, 0, 1)[:, None]  # no hard edge where a cell ends
    cell[..., 3] = (np.clip(a[..., 3], 0, 1) * foot * 255 + 0.5).astype(np.uint8)
    return cell


def unsplat(cell, x0):
    """The digits were lit on a floor with other old wax on it (`oldmask`): fill those spots from the iron round them."""
    path = bake / 'oldmask.npy'
    if not path.exists():
        print('missing oldmask')
        return cell
    old = np.load(path).astype(np.float32)
    h, w = cell.shape[:2]
    m = np.zeros((h, w), bool)
    lo, hi = max(x0, 0), min(x0 + w, 1080)
    rows = old[L.CELL_TOP:L.CELL_TOP + h, lo:hi]
    m[:rows.shape[0], lo - x0:hi - x0] = rows > 0.04
    for _ in range(4):
        m = m | np.roll(m, 1, 0) | np.roll(m, -1, 0) | np.roll(m, 1, 1) | np.roll(m, -1, 1)
    m &= cell[..., 3] < 0.5  # candles stay as they are

    def box(a, reach):
        pad = [(reach + 1, reach), (reach + 1, reach)] + [(0, 0)] * (a.ndim - 2)
        c = np.pad(a.astype(np.float64), pad).cumsum(0).cumsum(1)
        n = 2 * reach + 1
        return (c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]).astype(np.float32)

    wax = cell[..., 3] > 0.05
    for _ in range(3):
        wax = wax | np.roll(wax, 1, 0) | np.roll(wax, -1, 0) | np.roll(wax, 1, 1) | np.roll(wax, -1, 1)
    keep = (~m & ~wax).astype(np.float32)  # filled from bare iron only, never from a candle
    light = cell[..., :3] * keep[..., None]
    filled, todo = cell[..., :3] * (~m)[..., None], m.copy()
    for reach in (3, 7, 15, 31):
        num, den = box(light, reach), box(keep, reach)
        ok = todo & (den > 6)
        filled[ok] = num[ok] / den[ok][:, None]
        todo &= ~ok
    out = cell.copy()
    out[..., :3] = filled
    return out


cells = np.zeros((CELLS_H, W, 4), np.uint8)
names = [f'd{p}_{d}' for p in range(4) for d in range(10)] 
for k, name in enumerate(names):
    y, x = (k // 7) * L.CELL_H, (k % 7) * L.CELL_W
    x0 = int(round(L.PLACES[k // 10] - L.CELL_W / 2))
    cells[y:y + L.CELL_H, x:x + L.CELL_W] = light_cell(unsplat(load(name, (L.CELL_H, L.CELL_W)), x0))

lower = np.zeros((L.BG_H, W, 4), np.uint8)
for i, name in enumerate(('bg_dark', 'bg_day')):
    lower[:, i * 1080:(i + 1) * 1080, :3] = root(load(name, (L.BG_H, 1080))[..., :3], BG_MOST, 3)
    lower[:, i * 1080:(i + 1) * 1080, 3] = 255
small = [f'agent{k}' for k in range(5)] + ['ask'] + [f'colon{k}' for k in range(4)]
for k, name in enumerate(small):
    y, x = (k // 2) * L.SMALL_H, 2160 + (k % 2) * L.SMALL_W
    a = load(name, (L.SMALL_H, L.SMALL_W))
    if name.startswith('colon'):
        lower[y:y + L.SMALL_H, x:x + L.SMALL_W] = light_cell(a)
    else:
        lower[y:y + L.SMALL_H, x:x + L.SMALL_W, :3] = root(feather(a)[..., :3], CUP_MOST, 3)


# ---- the places
def f(v):
    return f'{v:.2f}'


def vec3(t):
    return 'vec3(%s, %s, %s)' % tuple(f(v) for v in t)


WICK = 8.0   # a flame starts this far over the candle's rim
wicks = []
for px in L.PLACES:
    for i in range(L.COLS * L.ROWS):
        x, y, h = L.candle(i)
        wicks.append(L.screen(px + x, y, h + WICK))
cups = [L.screen(x, y, 30.0) for x, y in L.AGENTS] + [L.screen(*L.ASK, 30.0)]
colon = [L.screen(x, y, L.colon_high(k, i) + WICK) for k in range(4) for i, (x, y) in enumerate(L.COLON)]
cup_at = []
for x, y in list(L.AGENTS) + [L.ASK]:
    u, v, _ = L.screen(x, y, 0.0)
    cup_at.append((int(round(u)) - L.SMALL_W // 2, int(round(v)) - 170))
u, v, _ = L.screen(L.COLON_X, 0.0, 0.0)
colon_at = (int(round(u)) - L.SMALL_W // 2, int(round(v)) - 170)
masks = [sum(1 << i for i in L.cells(d)) for d in range(10)]
times = L.COLS * L.ROWS * 4
floors = [L.screen(0, 0, 0)]
(HERE.parent / 'shaders' / 'candles_art.glsl').write_text(f"""// Made by tools/candles_pack.py. Do not edit.
const vec2 ART_SIZE = vec2({W}.0, {TEX_H}.0);
const vec2 CELL_SIZE = vec2({L.CELL_W}.0, {L.CELL_H}.0);
const vec2 SMALL_SIZE = vec2({L.SMALL_W}.0, {L.SMALL_H}.0);
const float LIGHT_MOST = {LIGHT_MOST}, BG_MOST = {BG_MOST}, CUP_MOST = {CUP_MOST};
const float CELL_TOP = {L.CELL_TOP}.0, BG_TOP = {CELLS_H}.0, BG_H = {L.BG_H}.0;
const float CELL_LEFT[4] = float[]({', '.join(f'{round(p - L.CELL_W / 2)}.0' for p in L.PLACES)});
const int COLS = {L.COLS}, PER = {L.COLS * L.ROWS}, TIMES = {times};
const uvec2 GLYPH[10] = uvec2[]({', '.join(f'uvec2({m & 0xffffffff}u, {m >> 32}u)' for m in masks)});
// each wick: art x, row, scale: four places of {L.COLS * L.ROWS}
const vec3 WICKS[{len(wicks)}] = vec3[]({', '.join(vec3(w) for w in wicks)});
const vec3 CUP_WICK[6] = vec3[]({', '.join(vec3(w) for w in cups)});
const vec2 CUP_AT[6] = vec2[]({', '.join(f'vec2({x}.0, {y}.0)' for x, y in cup_at)});
// the colon's wicks at four heights, four candles each
const vec3 COLON_WICK[16] = vec3[]({', '.join(vec3(w) for w in colon)});
const vec2 COLON_AT = vec2({colon_at[0]}.0, {colon_at[1]}.0);
""")
size = pack([(BOTH, 0, cells), (BOTH, CELLS_H, lower)], HERE.parent / 'host' / 'candles_art.bin')
print('packed', size, 'bytes')
