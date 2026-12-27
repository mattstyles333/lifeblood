"""The melt's look, from photographs: patches of glowing streams cut along their own flow out of USGS pictures
(docs/sources.md) and quilted along a figure's flow, so that real folds run along and round the strokes.

    python3 -P synth.py PHOTO_DIR BANK.npy

A patch is taken in the coordinates of a streamline, in the photograph and on the figure alike, so the photograph's bends
and perspective are straightened out and the figure's are put in. Nothing is mirrored. Seams are least-error cuts.
"""
import math
import os
import sys

import numpy as np

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import figures as F  # noqa: E402

# Which part of which photograph, and how many of its pixels make one grid point (a grid point is half an art pixel).
SOURCES = [
    ('alae', (0.00, 0.42, 0.62, 0.90), 1.3),
    ('alae', (0.00, 0.08, 0.40, 0.55), 1.3),
    ('alae', (0.38, 0.40, 0.98, 0.80), 1.3),
    ('aloi', (0.08, 0.50, 0.86, 0.84), 1.6),
]
LU, LV = 112, 64        # a patch, grid points along and across
OU, OV = 36, 24         # overlaps


def lum(a):
    return a[..., 0] * 0.35 + a[..., 1] * 0.55 + a[..., 2] * 0.10


def sample(a, x, y):
    if a.ndim == 2:
        return F.bilinear(a, x, y)
    return np.stack([F.bilinear(a[..., i], x, y) for i in range(a.shape[2])], -1)


def lines(cos2, sin2, x, y, half, step, scale=1.0):
    """Streamlines through the points (x, y): `half` steps each way, `step` apart. Returns (n, 2 * half + 1, 2)."""
    a = 0.5 * np.arctan2(F.bilinear(sin2, x, y), F.bilinear(cos2, x, y))
    dx, dy = np.cos(a), np.sin(a)
    flip = np.where(dy < 0, -1.0, 1.0)
    dx, dy = dx * flip, dy * flip
    sides = []
    for way in (-1.0, 1.0):
        px, py, lx, ly = x.copy(), y.copy(), dx * way, dy * way
        got = []
        for _ in range(half):
            lx, ly = F.steer(cos2, sin2, px * scale, py * scale, lx, ly)
            px, py = px + lx * step, py + ly * step
            got.append(np.stack([px, py], -1))
        sides.append(got)
    return np.stack(sides[0][::-1] + [np.stack([x, y], -1)] + sides[1], 1)


def across(line):
    """Unit normals of streamlines."""
    t = np.gradient(line, axis=-2)
    t /= np.linalg.norm(t, axis=-1, keepdims=True) + 1e-9
    return np.stack([-t[..., 1], t[..., 0]], -1)


def bank(folder, per=900, seed=1):
    """Patches (n, LV, LU, 3), linear light."""
    from PIL import Image  # Blender's Python has none: it reads the bank this wrote
    rng = np.random.default_rng(seed)
    out = []
    for name, box, scale in SOURCES:
        im = Image.open(f'{folder}/{name}.jpg').convert('RGB')
        w, h = im.size
        im = im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h)))
        im = im.resize((int(im.width / scale), int(im.height / scale)), Image.LANCZOS)
        l = lum(np.asarray(im, np.float32) / 255).astype(np.float32)
        high = l - F.blur(l, 6)
        detail = np.clip(high / (np.sqrt(F.blur(high * high, 14)) + 0.03), -2.5, 2.5).astype(np.float32)
        gy, gx = np.gradient(F.blur(l.astype(np.float32), 2))
        cos2 = F.blur((gy * gy - gx * gx).astype(np.float32), 9)   # along the streaks: across the gradient
        sin2 = F.blur((-2 * gx * gy).astype(np.float32), 9)
        n = per * 3
        x = rng.uniform(20, l.shape[1] - 20, n).astype(np.float32)
        y = rng.uniform(20, l.shape[0] - 20, n).astype(np.float32)
        line = lines(cos2, sin2, x, y, LU // 2, 1.0)[:, :LU]
        nor = across(line)
        v = np.arange(LV, dtype=np.float32) - LV / 2
        pts = line[:, None, :, :] + nor[:, None, :, :] * v[None, :, None, None] * 1.6
        inside = ((pts[..., 0] >= 0) & (pts[..., 0] < l.shape[1] - 1) & (pts[..., 1] >= 0)
                  & (pts[..., 1] < l.shape[0] - 1)).all((1, 2))
        pts = pts[inside][:per]
        px, py = pts[..., 0].ravel(), pts[..., 1].ravel()
        p = sample(detail, px, py).reshape(len(pts), LV, LU).astype(np.float32)
        q = sample(l, px, py).reshape(len(pts), LV, LU)
        # Only patches with folds in them: smooth glare and empty black say nothing.
        keep = (q.std((1, 2)) > 0.11) & ((q < 0.12).mean((1, 2)) < 0.45) & (q.mean((1, 2)) > 0.2)
        p = p[keep]
        # Drawn out along the flow: threads, not crumbs.
        out.append((p + np.roll(p, 2, 2) + np.roll(p, -2, 2) + np.roll(p, 4, 2) + np.roll(p, -4, 2)) / 3.4)
    return np.concatenate(out)


def cut(err):
    """The least-error path down an error strip (rows, cols): True on the far side of it (col >= path)."""
    cost = err.copy()
    for i in range(1, len(cost)):
        p = np.pad(cost[i - 1], 1, constant_values=1e9)
        cost[i] += np.minimum(np.minimum(p[:-2], p[1:-1]), p[2:])
    keep = np.zeros(err.shape, bool)
    j = int(np.argmin(cost[-1]))
    for i in range(len(cost) - 1, -1, -1):
        keep[i, j:] = True
        if i:
            lo = max(j - 1, 0)
            j = lo + int(np.argmin(cost[i - 1, lo:j + 2]))
    return keep


def quilt(patches, cos2, sin2, order, mask, seed):
    """Fills `mask` (grid points) with patches of detail along the field (cos2, sin2), upstream (`order`) first."""
    rng = np.random.default_rng(seed)
    h, w = mask.shape
    canvas = np.zeros((h, w), np.float32)
    have = np.zeros((h, w), np.float32)
    small = patches[:, ::4, ::4]
    used = np.zeros(len(patches))
    ys, xs = np.nonzero(mask)
    queue = np.argsort(order[ys, xs] + rng.uniform(0, 12, len(ys)))
    for q in queue:
        cy, cx = ys[q], xs[q]
        if have[cy, cx] > 0.5:
            continue
        x, y = np.array([cx], np.float32), np.array([cy], np.float32)
        # The patch hangs downstream of the place to fill.
        line = lines(cos2, sin2, x, y, LU, 1.0)[0]
        g = order[np.clip(line[:, 1].astype(int), 0, h - 1), np.clip(line[:, 0].astype(int), 0, w - 1)]
        if g[-1] < g[0]:
            line = line[::-1]
        line = line[LU - OU:LU - OU + LU]
        nor = across(line)
        v = np.arange(LV, dtype=np.float32) - LV / 2
        pts = line[None] + nor[None] * v[:, None, None]
        px, py = np.clip(pts[..., 0], 0, w - 1.01).ravel(), np.clip(pts[..., 1], 0, h - 1.01).ravel()
        old = sample(canvas, px, py).reshape(LV, LU)
        filled = sample(have, px, py).reshape(LV, LU) > 0.98
        diff = (small - old[::4, ::4]) ** 2
        cost = ((diff * filled[::4, ::4]).sum((1, 2)) / max(filled[::4, ::4].sum(), 1)
                + 0.25 * used + 0.05 * rng.random(len(patches)))
        best = int(np.argsort(cost)[rng.integers(0, 4)])
        used[best] += 1
        new = patches[best]
        err = (new - old) ** 2
        err = np.where(filled, err, 0.0)
        take = np.ones((LV, LU), bool)
        take[:, :OU] &= cut(err[:, :OU])
        take[:OV] &= cut(err[:OV].T).T
        take[-OV:] &= cut(err[-OV:][::-1].T).T[::-1]
        m = np.where(filled, F.blur(take.astype(np.float32), 2), 1.0).astype(np.float32)
        # Back onto the grid: every point near the line finds its place in the patch.
        lo = np.maximum(pts.reshape(-1, 2).min(0).astype(int), 0)
        hi = np.minimum(pts.reshape(-1, 2).max(0).astype(int) + 2, [w, h])
        gy, gx = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]].astype(np.float32)
        d2 = (gx[..., None] - line[:, 0]) ** 2 + (gy[..., None] - line[:, 1]) ** 2
        i = np.argmin(d2, -1)
        rx, ry = gx - line[i, 0], gy - line[i, 1]
        pv = rx * nor[i, 0] + ry * nor[i, 1] + LV / 2
        pu = i + rx * nor[i, 1] - ry * nor[i, 0]
        inside = (pu >= 0) & (pu <= LU - 1) & (pv >= 0) & (pv <= LV - 1) & (d2.min(-1) <= (LV / 2 + 1) ** 2)
        inside &= mask[lo[1]:hi[1], lo[0]:hi[0]]
        col = sample(new, pu, pv)
        win = np.s_[lo[1]:hi[1], lo[0]:hi[0]]
        k = np.where(inside, np.where(have[win] > 0.5, F.bilinear(m, pu, pv) * np.clip(np.minimum(np.minimum(pu, LU - 1 - pu), np.minimum(pv, LV - 1 - pv)) / 10, 0, 1),
                                  1.0), 0.0)
        canvas[win] = canvas[win] * (1 - k) + col * k
        have[win] = np.maximum(have[win], inside.astype(np.float32))
        have[cy, cx] = 1
    return canvas


if __name__ == '__main__':
    np.save(sys.argv[2], bank(sys.argv[1]).astype(np.float16))
