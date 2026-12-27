"""The figures of the melt as real geometry, path-traced one by one: a thick broken slab of crust with a figure-shaped
hole, and down in it the melt, a folded skin whose colour is its temperature and whose own light falls on the walls.

    nice -n 10 blender -b --factory-startup -P melt.py -- OUT_DIR FIGURES [--samples N]

FIGURES: such as 0,colon. For each figure N, at twice the cell's size (figures.py's cell):
  eN.png  what the melt's light makes (the melt itself, and it on the rock)
  sN.png  what the sky makes (grey)
  uN.png  red: temperature, (K - 700) / 800; green: melt seen (0 rock)
  aN.npy  how much of the cell covers the crust
"""
import math
import os
import sys

import bpy
import numpy as np

sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import figures as F  # noqa: E402

CW, CH, W = F.CW, F.CH, F.W
S = 2                      # grid points an art pixel
TILT = math.radians(33)    # the eye stands this far below straight above
UNIT = 0.01                # Blender units an art pixel
THICK = 17.0               # the crust slab, art pixels: a fifth or so of a stroke


def fbm(px, py, size, seed, octaves=3):
    return F.fbm(px / size, py / size, seed, octaves)


def ramp(K):
    """The melt's colour at a temperature (sRGB, 0..1): dark red, orange, yellow, yellow-white."""
    at = np.array([700, 850, 950, 1050, 1140, 1220, 1300, 1380, 1460], np.float32)
    col = np.array([[.07, .008, .004], [.25, .025, .008], [.45, .055, .008], [.70, .13, .005], [.93, .26, .0],
                    [1.0, .43, .0], [1.0, .62, .02], [1.0, .80, .14], [1.0, .93, .45]], np.float32)
    return np.stack([np.interp(K, at, col[:, i]) for i in range(3)], -1).astype(np.float32)


def linear(c):
    return np.clip(c, 0, 1) ** 2.2


def cracks(px, py, vx, vy, size, long, seed):
    """Plates of set skin drawn out along the flow: how far each point is from the crack between two, art pixels, and
    the plate's own number."""
    wx = px + (fbm(px, py, size * 1.3, seed + 1) - 0.5) * size * 1.5 + (fbm(px, py, size * 0.45, seed + 2) - 0.5) * size * 0.5
    wy = py + (fbm(px, py, size * 1.3, seed + 3) - 0.5) * size * 1.5 + (fbm(px, py, size * 0.45, seed + 4) - 0.5) * size * 0.5
    ix, iy = np.floor(wx / size), np.floor(wy / size)
    first = np.full(px.shape, 99.0, np.float32)
    second = first.copy()
    who = np.zeros(px.shape, np.float32)
    for dy in (-2, -1, 0, 1, 2):
        for dx in (-2, -1, 0, 1, 2):
            gx, gy = (ix + dx).astype(np.int64), (iy + dy).astype(np.int64)
            ox = ((ix + dx + F.hash2(gx, gy, seed + 5)) * size - wx).astype(np.float32)
            oy = ((iy + dy + F.hash2(gx, gy, seed + 6)) * size - wy).astype(np.float32)
            # Near along the flow counts for less: the cells are long that way.
            r = np.hypot((ox * vx + oy * vy) / long, ox * vy - oy * vx)
            near = r < first
            second = np.where(near, first, np.minimum(second, r))
            who = np.where(near, F.hash2(gx, gy, seed + 7), who)
            first = np.where(near, r, first)
    return (second - first) * 0.5, who


def along_flow(shape, d3):
    """phi, 0 where the melt wells up and 1 where it drains: the coordinate its folds are counted along."""
    h, w = d3.shape
    ys, xs = np.mgrid[0:h, 0:w] + 0.5
    fx, fy = F.X0 + xs * 3 / W, F.Y0 + ys * 3 / W
    mask = d3 > -8
    fixed = np.full(d3.shape, np.nan)
    for value, spots in ((0.0, shape['source']), (1.0, shape['sink'])):
        for sx, sy in spots:
            fixed[mask & (np.hypot(fx - sx, fy - sy) < 0.07)] = value
    free = mask & np.isnan(fixed)
    u = np.where(np.isnan(fixed), 0.5, fixed)

    def around(a):
        p = np.pad(a, 1)
        return p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]
    deg = around(mask.astype(float)) + 1e-9
    for _ in range(5000):
        new = around(np.where(mask, u, 0.0)) / deg
        u = np.where(free, u + 1.85 * (new - u) * 0.5 + 0.0, u)
    # Carried out over the banks, so that the folds do not turn there.
    have = mask.copy()
    for _ in range(14):
        n = around(have.astype(float))
        v = around(np.where(have, u, 0.0)) / np.maximum(n, 1)
        grow = ~have & (n > 0)
        u = np.where(grow, v, u)
        have |= grow
    gy, gx = np.gradient(u)
    g = np.median(np.hypot(gx, gy)[d3 > 8]) / 3.0  # per art pixel
    return (u / g).astype(np.float32)              # about art pixels along the flow


def ropes(s, seed, least, most):
    """Folds across `s`: widths from `least` to `most`. Returns the fold's height 0..1, its width and its number."""
    rng = np.random.default_rng(seed)
    widths = np.exp(rng.uniform(math.log(least), math.log(most), 600)).astype(np.float32)
    edges = np.concatenate([[0.0], np.cumsum(widths)]).astype(np.float32)
    t = np.mod(s + 4000.0, edges[-1])
    i = np.clip(np.searchsorted(edges, t, side='right') - 1, 0, len(widths) - 1)
    u = np.clip((t - edges[i]) / widths[i], 0.0, 1.0)
    # Rolled over toward downstream: a long back and a short steep front.
    v = u ** 1.35
    return np.clip(np.sin(np.pi * v), 0.0, 1.0).astype(np.float32) ** 0.55, widths[i], i


def build(n):
    shape = F.SHAPES[n]
    seed = 100 + 37 * n
    ys, xs = (np.mgrid[0:CH * S + 1, 0:CW * S + 1].astype(np.float32)) / S
    px, py = xs, ys
    x, y = F.X0 + px / W, F.Y0 + py / W
    d0 = F.outline(shape, x, y, seed)
    jut = F.jut(x, y, seed)
    # The break: slabs snapped off leave straight bites, slabs still on stand out as corners.
    wx = px + (fbm(px, py, 9, seed + 30) - 0.5) * 7
    wy = py + (fbm(px, py, 9, seed + 31) - 0.5) * 7
    bite = (F.noise(wx / 25, wy / 25, seed + 32) - 0.5) * 12 + (F.noise(wx / 9, wy / 9, seed + 33) - 0.5) * 3
    d = d0 - 0.35 * jut - 0.85 * bite + 1.0  # art pixels, inside the hole positive

    fy3, fx3 = np.mgrid[0:F.FH, 0:F.FW]
    d3 = F.outline(shape, F.X0 + (fx3 + 0.5) * 3 / W, F.Y0 + (fy3 + 0.5) * 3 / W, seed)
    cx_, cy_, _, _ = F.flow(shape, d3)
    gx, gy = px / 3 - 0.5, py / 3 - 0.5
    ang = 0.5 * np.arctan2(F.bilinear(2 * cx_ * cy_, gx, gy), F.bilinear(cx_ * cx_ - cy_ * cy_, gx, gy))
    vx, vy = np.cos(ang).astype(np.float32), np.sin(ang).astype(np.float32)
    s = F.bilinear(along_flow(shape, d3), gx, gy)

    # ---- the melt
    inner = F.blur(np.clip(d0, 0, None).astype(np.float32), 8 * S)
    bulge = np.clip(inner / 30.0, 0, 1)
    # Pushed cloth: the middle runs ahead of the banks, so the folds bow; and they wander.
    sw = s + 55 * bulge ** 1.5 + (fbm(px, py, 52, seed + 1) - 0.5) * 80 + (fbm(px, py, 20, seed + 2) - 0.5) * 24
    big, bw, bi = ropes(sw, seed + 3, 16, 30)
    mid, mw, mi = ropes(sw * 1.07 + (fbm(px, py, 30, seed + 4) - 0.5) * 30, seed + 5, 9, 16)
    fine, _, _ = ropes(sw + (fbm(px, py, 8, seed + 6) - 0.5) * 9, seed + 7, 4.0, 7.0)
    which = F.smooth(0.40, 0.60, fbm(px, py, 38, seed + 8))  # where the folds are broad and where fine
    fold = big * (1 - which) + mid * which
    # Where the skin is only stretched it is smooth, drawn in long strands.
    pushed = F.smooth(0.36, 0.56, fbm(px, py, 34, seed + 25))
    fold = 0.55 + (fold - 0.55) * pushed
    width = bw * (1 - which) + mw * which
    # Skin drawn out along the flow.
    src = F.noise(px / 3.2, py / 3.2, seed + 9)
    drawn = F.stretched(F.streak(src, vx, vy, 14, 2.0 * S, px * S, py * S)).astype(np.float32)
    lump = fbm(px, py, 26, seed + 10)
    zm = (-THICK + 2.0 + 4.0 * bulge + 6.0 * (lump - 0.5) + fold * np.minimum(width * 0.36, 7.0)
          + 0.6 * fine * fold * pushed + (3.0 + 4.0 * (1 - pushed)) * (drawn - 0.5) + 0.7 * (fbm(px, py, 3.5, seed + 11) - 0.5))

    # ---- heat: thin in the creases and the tears, cool on the backs of the folds
    rng = np.random.default_rng(seed)
    crest = np.clip(bulge * (0.4 + 0.6 * fold), 0, 1)
    torn, core = F.openings(rng, np.where(d0 > 0, d0, -1) * S, vx, vy, crest.astype(np.float32), S)
    torn, core = F.blur(torn, 1), F.blur(core, 2)
    # The net of bright tears in stretched skin: small openings drawn out along the flow.
    net = F.noise((px + 2.6 * fbm(px, py, 6, seed + 20) * 6) / 4.6, py / 4.6, seed + 21)
    net = F.stretched(F.streak(net, vx, vy, 5, 1.6 * S, px * S, py * S))
    # The hot run of the channel wanders from bank to bank.
    heat = F.smooth(0.34, 0.68, fbm(px + 18 * vx, py, 44, seed + 12))
    hot = heat * F.smooth(0.15, 0.8, bulge)
    K = 1070 + 270 * hot
    crease = 1 - F.smooth(0.10, 0.60, fold)
    back = F.smooth(0.50, 0.97, fold)
    K = K + (150 + 60 * hot) * crease - (170 + 30 * hot) * back
    K = K + (240 + 260 * (1 - pushed)) * (drawn - 0.5) + 130 * (F.smooth(0.42, 0.70, net) - 0.45) + 90 * (fbm(px, py, 5, seed + 13) - 0.5)
    K = K + (1450 - K) * F.smooth(0.20, 0.75, torn) * (0.45 + 0.45 * hot) + 30 * core
    # The skin: set into small dark plates with bright cracks between, broad and dense where it is cooler, torn thin
    # and gone where it runs hot.
    gap, who = cracks(px, py, vx, vy, 8.5, 2.3, seed + 90)
    gap2, who2 = cracks(px, py, vx, vy, 4.2, 1.8, seed + 100)
    cool = 1 - F.smooth(1190.0, 1330.0, K + 190 * (fbm(px, py, 20, seed + 26) - 0.5))
    cover_ = cool * (0.45 + 0.55 * F.smooth(0.30, 0.55, fbm(px, py, 30, seed + 27)))
    plates = F.smooth(0.35, 1.5, gap + 0.8 * (fbm(px, py, 3, seed + 28) - 0.5)) * F.smooth(0.1, 0.7, gap2)
    set_ = 960 + 150 * (who - 0.5) + 60 * (who2 - 0.5) + 130 * (1 - F.smooth(0.5, 3.0, gap)) + 0.15 * (K - 1100)
    crack_ = np.maximum(K + 110, 1250)
    K = K + (crack_ + (set_ - crack_) * plates - K) * cover_
    zm = zm + 1.5 * plates * cover_ * F.smooth(0.0, 3.0, gap)
    # Near the edge the skin stands still, thick and dark, broken into plates with bright seams between.
    ex = px + (fbm(px, py, 11, seed + 14) - 0.5) * 18
    ey = py + (fbm(px, py, 11, seed + 15) - 0.5) * 18
    pn = F.fbm(ex / 17, ey / 17, seed + 16)
    far_ = 1 - F.smooth(10.0, 30.0, d0)
    plate = F.smooth(0.555, 0.575, pn) * far_
    seam = F.smooth(0.52, 0.55, pn) * far_ * (1 - plate)
    K = K + 260 * seam
    K = K + (880 + 170 * (fbm(px, py, 4, seed + 17) - 0.5) - K) * plate
    zm = zm + plate * (4.0 + 3.0 * fbm(px, py, 6, seed + 18))
    # Against the wall the melt is lit thin and hot where it wets the rock, in places.
    wet = (1 - F.smooth(1.0, 7.0, d)) * F.smooth(0.45, 0.70, fbm(px, py, 24, seed + 19))
    K = K + 210 * wet
    K = F.blur(K.astype(np.float32), 1)
    # The form of the folds, seen: a back turned from the upper left is darker.
    hy, hx = np.gradient(F.blur(zm.astype(np.float32), 1))
    hx, hy = hx * S, hy * S
    face = (0.55 * hx + 0.70 * hy + 0.55) / np.sqrt(hx * hx + hy * hy + 1)
    shade = np.ones_like(K)
    K = (K - 260 * np.clip(0.62 - face, 0, 0.6) + 60 * np.clip(face - 0.62, 0, 0.4)).astype(np.float32)

    # ---- the crust slab
    out = np.clip(-d, 0, None)
    rx = px + (fbm(px, py, 13, seed + 40) - 0.5) * 14
    ry = py + (fbm(px, py, 13, seed + 41) - 0.5) * 14
    # Old ropes on the crust, running round the hole.
    old, ow, _ = ropes(np.clip(-d0, -20, 80) + (fbm(px, py, 40, seed + 42) - 0.5) * 46, seed + 43, 7, 17)
    zs = (8.0 * old * F.smooth(3.0, 14.0, out) + 5.0 * (fbm(rx, ry, 34, seed + 44) - 0.5) * 2
          + 4.5 * F.smooth(0.0, 4.0, out) * (1 - F.smooth(6.0, 24.0, out)) * F.noise(rx / 19, ry / 19, seed + 45)
          + 3.0 * (fbm(rx, ry, 8, seed + 46) - 0.5) + 1.0 * (fbm(rx, ry, 3, seed + 47) - 0.5))
    # Slabs heaped about the break, each tipped its own way, black cracks between.
    near = 1 - F.smooth(4.0, 30.0, out)
    zs = zs - 7.0 * (1 - F.smooth(0.0, 11.0, out))
    block = F.fbm(rx / 22, ry / 22, seed + 48)
    zs = zs + near * (9.0 * F.smooth(0.44, 0.52, block) + 5.0 * F.smooth(0.55, 0.62, block) - 3.0)
    return dict(shade=shade, d=d, d0=d0, zm=zm.astype(np.float32), K=K.astype(np.float32), zs=zs.astype(np.float32),
                px=px, py=py, seed=seed)


def world(px, py, pz):
    """Art pixels (py down) and a height to Blender: seen from the eye, height 0 falls where it was drawn."""
    return np.stack([px * UNIT, -py * UNIT / math.cos(TILT), pz * UNIT], -1).astype(np.float32)


def mesh_of(name, co, quads, colours=None):
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(co))
    mesh.vertices.foreach_set('co', co.ravel())
    mesh.loops.add(quads.size)
    mesh.loops.foreach_set('vertex_index', quads.astype(np.int32).ravel())
    mesh.polygons.add(len(quads))
    mesh.polygons.foreach_set('loop_start', np.arange(0, quads.size, 4, dtype=np.int32))
    mesh.polygons.foreach_set('use_smooth', np.ones(len(quads), bool))
    mesh.update(calc_edges=True)
    for key, value in (colours or {}).items():
        rgba = np.ones((len(co), 4), np.float32)
        rgba[:, :3] = value
        mesh.attributes.new(key, 'FLOAT_COLOR', 'POINT').data.foreach_set('color', rgba.ravel())
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def grid_quads(h, w):
    idx = np.arange(h * w).reshape(h, w)
    return np.stack([idx[:-1, :-1], idx[1:, :-1], idx[1:, 1:], idx[:-1, 1:]], -1).reshape(-1, 4)


def geometry(g):
    px, py, d, seed = g['px'], g['py'], g['d'], g['seed']
    h, w = d.shape
    # The melt: everywhere under the slab and the hole.
    K = g['K']
    heat = np.stack([np.clip((K - 700) / 800, 0, 1), np.ones_like(K), np.zeros_like(K)], -1)
    melt = mesh_of('melt', world(px, py, g['zm']).reshape(-1, 3), grid_quads(h, w),
                   dict(glow=(linear(ramp(K)) * g['shade'][..., None] ** 1.6).reshape(-1, 3), heat=heat.reshape(-1, 3),
                        skin=np.repeat(np.clip((1330 - K) / 300, 0, 1).reshape(-1, 1), 3, 1)))

    # The slab's top: the grid outside the hole, its edge vertices pulled onto the break.
    solid = d <= 0
    quads = grid_quads(h, w)
    keep = solid.ravel()[quads].sum(1) >= 1
    quads = quads[keep]
    gy_, gx_ = np.gradient(F.blur(d, 1))
    gy_, gx_ = gy_ * S, gx_ * S
    m2 = gx_ * gx_ + gy_ * gy_ + 1e-6
    step = np.where(~solid, np.clip(d / m2, 0, 3), 0)
    tx, ty = px - gx_ * step, py - gy_ * step
    top = world(tx, ty, g['zs']).reshape(-1, 3)
    used = np.unique(quads)
    remap = np.zeros(h * w, np.int64)
    remap[used] = np.arange(len(used))
    quads = remap[quads]
    co = top[used]
    # The edge: sides used by one quad only.
    a = quads.ravel()
    b = np.roll(quads, -1, axis=1).ravel()
    lo, hi = np.minimum(a, b), np.maximum(a, b)
    key = lo * (len(co) + 1) + hi
    _, inv, count = np.unique(key, return_inverse=True, return_counts=True)
    edge = count[inv] == 1
    ea, eb = a[edge], b[edge]
    rim = np.unique(np.concatenate([ea, eb]))
    at = used[rim]
    jj, ii = at // w, at % w
    # Only the hole's edge, not the sheet's own.
    inner = (ii > 1) & (ii < w - 2) & (jj > 1) & (jj < h - 2)
    rim = rim[inner]
    at = used[rim]
    ex, ey = tx.ravel()[at], ty.ravel()[at]
    n = np.hypot(gx_, gy_).ravel()[at] + 1e-6
    nx_, ny_ = gx_.ravel()[at] / n, gy_.ravel()[at] / n  # into the hole
    top_z = g['zs'].ravel()[at]
    slot = np.full(len(co), -1, np.int64)
    slot[rim] = np.arange(len(rim))
    good = (slot[ea] >= 0) & (slot[eb] >= 0)
    ea, eb = slot[ea[good]], slot[eb[good]]
    levels = 16
    rings = []
    # How the wall leans: out into the hole as a broken ledge in places, undercut in others.
    lean = (F.noise(ex / 31, ey / 31, seed + 50) - 0.42) * 17
    for l in range(levels + 1):
        t = l / levels
        z = top_z * (1 - t) + (-THICK - 9.0) * t
        rough = ((F.fbm(ex / 14 + t * 1.3, ey / 14 + t * 1.0, seed + 51) - 0.5) * 7
                 + (F.noise(ex / 4.5 + t * 3.1, ey / 4.5 + t * 2.3, seed + 52) - 0.5) * 1.4
                 # Layers in the slab.
                 + (F.noise(np.full_like(ex, t * 4.5), ex * 0.01 + ey * 0.01, seed + 53) - 0.5) * 5)
        off = lean * math.sin(math.pi * 0.5 * min(t * 1.5, 1.0)) + rough * min(t * 5, 1.0) + 1.5 * math.sin(math.pi * min(t * 3, 1.0))
        rings.append(world(ex + nx_ * off, ey + ny_ * off, z.astype(np.float32) if hasattr(z, 'astype') else z))
    base = len(co)
    wall = np.concatenate(rings[1:])
    m = len(rim)

    def vert(ring, i):
        return rim[i] if ring == 0 else base + (ring - 1) * m + i
    walls = [np.stack([vert(l, eb), vert(l, ea), vert(l + 1, ea), vert(l + 1, eb)], -1) for l in range(levels)]
    slab = mesh_of('slab', np.concatenate([co, wall]), np.concatenate([quads] + walls))
    return slab, melt


def material(name):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    return mat, mat.node_tree


def node(nt, kind, **props):
    n = nt.nodes.new(kind)
    for k, v in props.items():
        setattr(n, k, v)
    return n


def melt_material():
    mat, nt = material('melt')
    link = nt.links.new
    glow = node(nt, 'ShaderNodeAttribute', attribute_name='glow').outputs['Color']
    skin = node(nt, 'ShaderNodeAttribute', attribute_name='skin').outputs['Fac']
    p = node(nt, 'ShaderNodeBsdfPrincipled')
    p.inputs['Base Color'].default_value = (0.010, 0.004, 0.003, 1)
    p.inputs['IOR'].default_value = 1.55
    rough = node(nt, 'ShaderNodeMapRange')
    link(skin, rough.inputs['Value'])
    rough.inputs['To Min'].default_value, rough.inputs['To Max'].default_value = 0.6, 0.30
    link(rough.outputs[0], p.inputs['Roughness'])
    spec = node(nt, 'ShaderNodeMapRange')
    link(skin, spec.inputs['Value'])
    spec.inputs['To Min'].default_value, spec.inputs['To Max'].default_value = 0.0, 0.5
    link(spec.outputs[0], p.inputs['Specular IOR Level'])
    # To the eye it is its colour; to the rock round it, redder and many times as bright.
    ray = node(nt, 'ShaderNodeLightPath').outputs['Is Camera Ray']
    colour = node(nt, 'ShaderNodeMix', data_type='RGBA')
    link(ray, colour.inputs['Factor'])
    red = node(nt, 'ShaderNodeVectorMath', operation='MULTIPLY')
    link(glow, red.inputs[0])
    red.inputs[1].default_value = (1.0, 0.55, 0.3)
    link(red.outputs[0], colour.inputs['A'])
    link(glow, colour.inputs['B'])
    strength = node(nt, 'ShaderNodeMapRange')
    link(ray, strength.inputs['Value'])
    strength.inputs['To Min'].default_value, strength.inputs['To Max'].default_value = 6.0, 1.05
    link(colour.outputs['Result'], p.inputs['Emission Color'])
    link(strength.outputs[0], p.inputs['Emission Strength'])
    o = node(nt, 'ShaderNodeOutputMaterial')
    link(p.outputs[0], o.inputs['Surface'])
    return mat, strength, p


def rock_material(scans):
    mat, nt = material('rock')
    link = nt.links.new
    coords = node(nt, 'ShaderNodeNewGeometry').outputs['Position']

    def scan(path, size, data=True):
        m = node(nt, 'ShaderNodeMapping')
        link(coords, m.inputs['Vector'])
        m.inputs['Scale'].default_value = (1 / size,) * 3
        t = node(nt, 'ShaderNodeTexImage', projection='BOX', projection_blend=0.3)
        t.image = bpy.data.images.load(path)
        if data:
            t.image.colorspace_settings.name = 'Non-Color'
        link(m.outputs[0], t.inputs['Vector'])
        bw = node(nt, 'ShaderNodeRGBToBW')
        link(t.outputs['Color'], bw.inputs[0])
        return bw.outputs[0]
    r50 = os.path.join(scans, 'r50', 'Rock050_2K-JPG_')

    def mul(a, v):
        n = node(nt, 'ShaderNodeMath', operation='MULTIPLY')
        link(a, n.inputs[0])
        n.inputs[1].default_value = v
        return n.outputs[0]

    def add(a, b):
        n = node(nt, 'ShaderNodeMath', operation='ADD')
        link(a, n.inputs[0])
        link(b, n.inputs[1])
        return n.outputs[0]
    height = add(mul(scan(r50 + 'Displacement.jpg', 1.6), 0.10), mul(scan(r50 + 'Displacement.jpg', 0.55), 0.035))
    bump = node(nt, 'ShaderNodeBump')
    bump.inputs['Distance'].default_value = 1.0
    link(height, bump.inputs['Height'])
    colour = node(nt, 'ShaderNodeMix', data_type='RGBA')
    link(mul(scan(r50 + 'Color.jpg', 1.3, False), 2.0), colour.inputs['Factor'])
    colour.inputs['A'].default_value = (0.008, 0.007, 0.007, 1)
    colour.inputs['B'].default_value = (0.055, 0.058, 0.066, 1)
    p = node(nt, 'ShaderNodeBsdfPrincipled')
    link(colour.outputs['Result'], p.inputs['Base Color'])
    link(bump.outputs['Normal'], p.inputs['Normal'])
    p.inputs['Roughness'].default_value = 0.30
    p.inputs['IOR'].default_value = 1.6
    o = node(nt, 'ShaderNodeOutputMaterial')
    link(p.outputs[0], o.inputs['Surface'])
    return mat


def flat_material():
    mat, nt = material('flat')
    heat = node(nt, 'ShaderNodeAttribute', attribute_name='heat').outputs['Color']
    e = node(nt, 'ShaderNodeEmission')
    nt.links.new(heat, e.inputs['Color'])
    o = node(nt, 'ShaderNodeOutputMaterial')
    nt.links.new(e.outputs[0], o.inputs['Surface'])
    return mat


def render(n, out, samples, scans):
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    g = build(n)
    slab, melt = geometry(g)
    lava, strength, shader = melt_material()
    rock = rock_material(scans)
    slab.data.materials.append(rock)
    melt.data.materials.append(lava)

    cam = bpy.data.cameras.new('cam')
    cam.type = 'ORTHO'
    cam.sensor_fit = 'HORIZONTAL'
    cam.ortho_scale = CW * UNIT
    camera = bpy.data.objects.new('cam', cam)
    far = 20.0
    # The point at art (CW/2, CH/2) of height 0 is the middle of the picture.
    target = world(np.float32(CW / 2), np.float32(CH / 2), np.float32(0))
    camera.location = (float(target[0]), float(target[1]) - far * math.sin(TILT), far * math.cos(TILT))
    camera.rotation_euler = (TILT, 0, 0)
    scene.collection.objects.link(camera)
    scene.camera = camera

    w = bpy.data.worlds.new('sky')
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.010, 0.014, 0.026, 1)

    lamps = []

    def sun(energy, colour, towards, angle):
        l = bpy.data.lights.new('sun', 'SUN')
        l.energy, l.color, l.angle = energy, colour, angle
        ob = bpy.data.objects.new('sun', l)
        import mathutils
        ob.rotation_euler = mathutils.Vector(towards).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(ob)
        lamps.append(ob)
    # Low from the upper left, and a cold one from far behind.
    sun(3.0, (0.95, 0.90, 0.85), (0.60, -0.55, -0.50), 0.2)
    sun(0.7, (0.62, 0.74, 1.0), (-0.2, -0.9, -0.33), 0.1)

    r = scene.render
    r.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.max_bounces = 3
    scene.cycles.sample_clamp_indirect = 6.0
    r.threads_mode = 'FIXED'
    r.threads = 24
    r.resolution_x, r.resolution_y = CW * S, CH * S
    r.image_settings.file_format = 'PNG'
    r.image_settings.color_depth = '8'
    r.dither_intensity = 0.5

    def shot(name, smp, view='Standard', denoise=True):
        scene.cycles.samples = smp
        scene.cycles.use_denoising = denoise
        scene.view_settings.view_transform = view
        r.filepath = os.path.join(out, f'{name}{n}.png')
        bpy.ops.render.render(write_still=True)

    edge_ = (np.abs(g['d'] + 2.0) < 0.5)
    ys_, xs_ = np.nonzero(edge_)
    rng = np.random.default_rng(g['seed'] + 80)
    order = rng.permutation(len(ys_))
    spots = []
    for k in order:
        q = (g['px'][ys_[k], xs_[k]], g['py'][ys_[k], xs_[k]])
        if all(math.hypot(q[0] - a_, q[1] - b_) > 16 for a_, b_ in spots):
            spots.append(q)
    glows = []
    for qx, qy in spots:
        l = bpy.data.lights.new('lip', 'POINT')
        l.energy = float(0.004 + 0.05 * rng.random() ** 3)
        l.color = (1.0, 0.22 + 0.2 * float(rng.random()), 0.01)
        l.shadow_soft_size = 0.02
        ob = bpy.data.objects.new('lip', l)
        ob.location = world(np.float32(qx), np.float32(qy), np.float32(1.5)).tolist()
        scene.collection.objects.link(ob)
        glows.append(ob)

    # The melt's light alone.
    bg.inputs['Strength'].default_value = 0.0
    for l in lamps:
        l.hide_render = True
    shot('e', samples)
    # The sky's alone.
    for l in glows:
        l.hide_render = True
    bg.inputs['Strength'].default_value = 1.0
    for l in lamps:
        l.hide_render = False
    for link_ in list(shader.inputs['Emission Strength'].links):
        lava.node_tree.links.remove(link_)
    shader.inputs['Emission Strength'].default_value = 0.0
    shot('s', max(samples // 2, 16))
    # Heat, and where the melt is seen.
    bg.inputs['Strength'].default_value = 0.0
    slab.data.materials[0] = flat_material()
    melt.data.materials[0] = slab.data.materials[0]
    shot('u', 8, 'Raw', False)

    # How far the cell covers the crust: whole round the hole, gone softly and raggedly a little way out.
    px, py = g['px'], g['py']
    out_ = -g['d'] + (F.fbm(px / 19, py / 19, g['seed'] + 60) - 0.5) * 22
    alpha = 1 - F.smooth(14.0, 42.0, out_)
    edge = np.minimum(np.minimum(px, CW - px), np.minimum(py, CH - py))
    alpha = alpha * F.smooth(0.0, 8.0, edge)
    a = alpha[:-1, :-1].astype(np.float32)
    np.save(os.path.join(out, f'a{n}.npy'), np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8))


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:]
    out = args[0]
    which = [10 if s == 'colon' else int(s) for s in args[1].split(',')]
    samples = int(args[args.index('--samples') + 1]) if '--samples' in args else 40
    scans = os.environ['SCANS']
    os.makedirs(out, exist_ok=True)
    for n in which:
        render(n, out, samples, scans)
        print('FIGURE', n, flush=True)
