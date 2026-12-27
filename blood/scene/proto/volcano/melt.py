"""The figures of the melt as real geometry, path-traced one by one: a thick broken slab of crust with a figure-shaped
hole, and down in it the melt, a folded skin whose colour is its temperature and whose own light falls on the walls.

    nice -n 10 blender -b --factory-startup -P melt.py -- OUT_DIR FIGURES [--samples N]

FIGURES: such as 0,colon. For each figure N, at twice the cell's size (figures.py's cell):
  eN.png  what the melt's light makes (the melt itself, and it on the rock)
  mN.png  the same without the denoiser: the melt is taken from this one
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
import synth  # noqa: E402

CW, CH, W = F.CW, F.CH, F.W
S = 2                      # grid points an art pixel
TILT = math.radians(33)    # the eye stands this far below straight above
UNIT = 0.01                # Blender units an art pixel
THICK = 22.0               # the crust slab, art pixels: a fifth or so of a stroke


def fbm(px, py, size, seed, octaves=3):
    return F.fbm(px / size, py / size, seed, octaves)


def ramp(t):
    """Heat 0..1 to colour as seen: one ramp, hue from nowhere else."""
    at = [0, 0.12, 0.20, 0.30, 0.42, 0.68, 0.86, 1]
    stops = np.array([(.040, .018, .012), (.085, .026, .016), (.19, .030, .010), (.46, .045, .0), (.74, .11, .0),
                      (.99, .40, .0), (1.0, .64, .06), (1.0, .90, .58)])
    return np.stack([np.interp(t, at, stops[:, i]) for i in range(3)], -1).astype(np.float32)


def linear(c):
    return np.clip(c, 0, 1) ** 2.2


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
    wx = px + (fbm(px, py, 14, seed + 30) - 0.5) * 4
    wy = py + (fbm(px, py, 14, seed + 31) - 0.5) * 4
    bite = (F.noise(wx / 25, wy / 25, seed + 32) - 0.5) * 12 + (F.noise(wx / 9, wy / 9, seed + 33) - 0.5) * 0.8
    d = d0 - 0.35 * jut - 0.85 * bite + 1.0  # art pixels, inside the hole positive

    fy3, fx3 = np.mgrid[0:F.FH, 0:F.FW]
    d3 = F.outline(shape, F.X0 + (fx3 + 0.5) * 3 / W, F.Y0 + (fy3 + 0.5) * 3 / W, seed)
    cx_, cy_, _, _ = F.flow(shape, d3)
    gx, gy = px / 3 - 0.5, py / 3 - 0.5
    ang = 0.5 * np.arctan2(F.bilinear(2 * cx_ * cy_, gx, gy), F.bilinear(cx_ * cx_ - cy_ * cy_, gx, gy))
    vx, vy = np.cos(ang).astype(np.float32), np.sin(ang).astype(np.float32)
    s = F.bilinear(along_flow(shape, d3), gx, gy)

    # ---- the melt: photographs of glowing streams quilted along the flow (synth.py)
    deep = np.clip(d0 / (30.0), 0, 1)
    bulge = np.sqrt(np.clip(deep * (2 - deep), 0, 1)).astype(np.float32)
    ang2x = F.bilinear(cx_ * cx_ - cy_ * cy_, gx, gy).astype(np.float32)
    ang2y = F.bilinear(2 * cx_ * cy_, gx, gy).astype(np.float32)
    mask = d0 > -12
    bank = np.load(os.environ['BANK']).astype(np.float32)
    detail = synth.quilt(bank, ang2x, ang2y, s * S, mask, seed)
    # Folded as it goes: the threads are pushed about, a long wave and a short one.
    gx_w = xs * S + 24 * (fbm(px, py, 34, seed + 15) - 0.5) + 7 * (fbm(px, py, 11, seed + 16) - 0.5)
    gy_w = ys * S + 24 * (fbm(px, py, 34, seed + 17) - 0.5) + 7 * (fbm(px, py, 11, seed + 18) - 0.5)
    detail = F.bilinear(detail, gx_w.astype(np.float32), gy_w.astype(np.float32))
    detail = np.clip(detail + 0.5 * (detail - F.blur(detail, 3)), -2.5, 2.5)
    # A bright run wanders from bank to bank; darker skin by the banks.
    run = F.smooth(0.34, 0.66, fbm(px, py, 60, seed + 12))
    v = (0.62 * detail + 1.6 * F.smooth(1.0, 26.0, d0) * (0.6 + 0.8 * run) + 0.5 * run
         + 0.8 * (fbm(px, py, 16, seed + 14) - 0.5))
    # Ranked, so that the shares are the ones asked: under half black skin, a twentieth pale.
    ranked = np.sort(v[d0 > 0])
    q = np.searchsorted(ranked, v).astype(np.float32) / len(ranked)
    heat = np.interp(q, [0, 0.28, 0.45, 0.68, 0.91, 1], [0, 0.20, 0.42, 0.68, 0.86, 1]).astype(np.float32)
    seen = ramp(heat) * (1 + 0.22 * np.clip(detail, -1.5, 1.5) * (1 - F.smooth(0.15, 0.4, heat)))[..., None]
    seen = np.clip(seen, 0, 1) * (0.75 + 0.25 * F.smooth(0.0, 10.0, d0))[..., None]
    lump = fbm(px, py, 26, seed + 10)
    soft = F.blur(heat, 3)
    # Set skin stands up in folds; the hot runs lie low between them.
    zm = (-THICK + 4.0 + 5.0 * bulge + 4.0 * (lump - 0.5) - 6.0 * (soft - 0.5) - 2.0 * (heat - soft))
    shade = seen.astype(np.float32)
    K = 800 + 700 * heat

    # ---- the crust slab
    out = np.clip(-d, 0, None)
    rx = px + (fbm(px, py, 13, seed + 40) - 0.5) * 14 * F.smooth(2.0, 20.0, out)
    ry = py + (fbm(px, py, 13, seed + 41) - 0.5) * 14 * F.smooth(2.0, 20.0, out)
    # Old ropes on the crust, lying as the flow left them: nothing rings the hole.
    old, ow, _ = ropes(0.45 * px + 0.9 * py + (fbm(px, py, 55, seed + 42) - 0.5) * 120, seed + 43, 9, 20)
    zs = (4.5 * old * F.smooth(3.0, 14.0, out) + 5.0 * (fbm(rx, ry, 34, seed + 44) - 0.5) * 2
          + 4.5 * F.smooth(0.0, 4.0, out) * (1 - F.smooth(6.0, 24.0, out)) * F.noise(rx / 19, ry / 19, seed + 45)
          + F.smooth(3.0, 18.0, out) * (3.0 * (fbm(rx, ry, 8, seed + 46) - 0.5) + 1.0 * (fbm(rx, ry, 3, seed + 47) - 0.5)))
    # Slabs heaped about the break, each tipped its own way, black cracks between.
    near = 1 - F.smooth(4.0, 30.0, out)
    zs = (zs + (5.0 + 6.0 * F.smooth(0.42, 0.56, F.fbm(rx / 17, ry / 17, seed + 49))) * (1 - F.smooth(9.0, 17.0, out))
          - 7.0 * (1 - F.smooth(0.0, 7.0, out)) ** 2)
    block = F.fbm(rx / 22, ry / 22, seed + 48)
    zs = zs + near * F.smooth(1.0, 10.0, out) * (9.0 * F.smooth(0.44, 0.52, block) + 5.0 * F.smooth(0.55, 0.62, block) - 3.0)
    return dict(seen=shade, d=d, d0=d0, zm=zm.astype(np.float32), K=K.astype(np.float32), zs=zs.astype(np.float32),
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
                   dict(glow=linear(g['seen']).reshape(-1, 3), heat=heat.reshape(-1, 3),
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
        rough = ((F.fbm(ex / 20 + t * 1.3, ey / 20 + t * 1.0, seed + 51) - 0.5) * 5
                 + (F.noise(ex / 4.5 + t * 3.1, ey / 4.5 + t * 2.3, seed + 52) - 0.5) * 0.5
                 # Layers in the slab.
                 + (F.noise(np.full_like(ex, t * 4.5), ex * 0.01 + ey * 0.01, seed + 53) - 0.5) * 3)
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
    p.inputs['Base Color'].default_value = (0.004, 0.002, 0.0015, 1)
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
    red.inputs[1].default_value = (1.0, 0.45, 0.16)
    link(red.outputs[0], colour.inputs['A'])
    link(glow, colour.inputs['B'])
    strength = node(nt, 'ShaderNodeMapRange')
    link(ray, strength.inputs['Value'])
    strength.inputs['To Min'].default_value, strength.inputs['To Max'].default_value = 3.5, 1.0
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
    colour.inputs['A'].default_value = (0.008, 0.0065, 0.0055, 1)
    colour.inputs['B'].default_value = (0.062, 0.054, 0.048, 1)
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
    bg.inputs['Color'].default_value = (0.017, 0.013, 0.011, 1)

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
    sun(4.0, (0.95, 0.90, 0.85), (0.60, -0.55, -0.50), 0.2)
    sun(0.6, (1.0, 0.86, 0.72), (-0.2, -0.9, -0.33), 0.1)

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

    # The melt's light alone.
    bg.inputs['Strength'].default_value = 0.0
    for l in lamps:
        l.hide_render = True
    shot('e', samples)
    # The melt itself, sharp: the denoiser takes the threads out of it.
    shot('m', 8, denoise=False)
    # The sky's alone.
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
