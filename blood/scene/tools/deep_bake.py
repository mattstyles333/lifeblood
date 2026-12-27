"""Deep's oral arms: modelled as frilled ribbons and path-traced by Cycles into flat pictures, one arm each.

    blender -b --factory-startup -t 16 -P tools/deep_bake.py -- OUT_DIR [samples]

An arm runs along +x from the bell (x 0) to its tip (x LONG), its two curtains folding out to +y and -y. A curtain's hem
is many times longer than its midrib, so it buckles: each cross line is carried round a loop as it goes along, more and
larger the nearer the hem, with two finer ruffles on top. The engine bends the finished picture along the trail.

What is written, straight alpha: R light let through from the bell's side, G soft light from the water, B the thick
frilled edge, A cover. No lamp's colour is baked: the shader says what is peach and what is lilac.
"""
import sys

import bpy
import numpy as np

LONG, TALL = 4.0, 1.0
W, H = 1024, 256
ARMS = 4
S, T = 2400, 96


def noise(x, seed):
    """Smooth 1D value noise, -1..1."""
    table = np.random.default_rng(seed).uniform(-1, 1, 512)
    i = np.floor(x).astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    return table[i % 512] * (1 - f) + table[(i + 1) % 512] * f


def curtain(arm, side, span=1.0, lean=0.0):
    """One side's points (S+1, T+1, 3) and how far across each is."""
    seed = 100 * arm + (7 if side > 0 else 31) + int(lean * 40)
    u = np.linspace(0, 1, S + 1)[:, None]
    w = (np.linspace(0, 1, T + 1) ** 0.85)[None, :]
    s = u * LONG
    root = np.clip(u / 0.05, 0, 1) ** 0.6
    wide = 0.27 * span * root * (1 - 0.72 * u) ** 0.85 * (1 + 0.28 * noise(s * 2.6, seed + 1) + 0.14 * noise(s * 6.0, seed + 2))
    # Phase runs unevenly, so no two folds are alike.
    ph = 2 * np.pi * (s * (5.0 + 0.5 * arm) + 0.55 * noise(s * 2.2, seed + 3) + 0.22 * noise(s * 5.0 + w * 1.5, seed + 4))
    ph2 = ph * 2.7 + 2.2 * noise(s * 7.0 + w * 2.0, seed + 5)
    ph3 = ph * 7.3 + 2.0 * noise(s * 19.0 + w * 4.0, seed + 6)
    big = wide * w ** 1.6 * (0.42 + 0.20 * noise(s * 3.1, seed + 8))
    mid = wide * w ** 3.0 * 0.15
    fine = wide * w ** 6.0 * 0.055
    x = s + big * 0.95 * np.cos(ph) + mid * 0.9 * np.cos(ph2) + fine * np.cos(ph3)
    y = wide * w * side * (1 + 0.16 * np.sin(ph * 0.5 + 1.0)) + big * 0.45 * np.sin(2 * ph) * side + mid * 0.6 * np.sin(ph2 * 0.5) + fine * 0.6 * np.sin(ph3 * 1.3)
    z = wide * w * 0.45 + big * 1.25 * np.sin(ph) + mid * np.sin(ph2) + fine * np.sin(ph3)
    # The whole arm twists slowly, showing a curtain now flat, now edge on; and the midrib wanders.
    turn = lean + 0.75 * noise(s * 1.1, 100 * arm + 9) + 0.25 * np.sin(s * 2.3 + arm)
    c, n = np.cos(turn), np.sin(turn)
    y, z = y * c - z * n, y * n + z * c
    y = y + 0.085 * noise(s * 1.7, 100 * arm + 11) * np.clip(u * 4, 0, 1)
    return np.stack([x, y, z], -1), np.broadcast_to(w, x.shape), np.broadcast_to(u, x.shape)


def build(arm):
    verts, faces, across, along = [], [], [], []
    base = 0
    # Two broad curtains, and two narrower frills standing between them: a packed, ruffled cord.
    for side, span, lean in ((1, 1.0, 0.0), (-1, 1.0, 0.0), (1, 0.62, 1.35), (-1, 0.55, 1.75)):
        p, w, u = curtain(arm, side, span, lean)
        verts.append(p.reshape(-1, 3))
        across.append(w.ravel())
        along.append(u.ravel())
        i = base + np.arange((S + 1) * (T + 1)).reshape(S + 1, T + 1)
        faces.append(np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4))
        base += (S + 1) * (T + 1)
    verts, faces = np.concatenate(verts), np.concatenate(faces)
    mesh = bpy.data.meshes.new('arm')
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    for name, values in (('across', np.concatenate(across)), ('along', np.concatenate(along))):
        mesh.attributes.new(name, 'FLOAT', 'POINT').data.foreach_set('value', values.astype(np.float32))
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new('arm', mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(tissue())
    return obj


def tissue():
    """Emission worked out from the shape itself, over transparency: no noise, and every layer counts."""
    m = bpy.data.materials.new('tissue')
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    nodes.clear()

    def new(kind, **kw):
        node = nodes.new(kind)
        for k, v in kw.items():
            setattr(node, k, v)
        return node

    def math(op, a, b=None, clamp=False):
        node = new('ShaderNodeMath', operation=op, use_clamp=clamp)
        for slot, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                node.inputs[slot].default_value = v
            else:
                links.new(v, node.inputs[slot])
        return node.outputs[0]

    def attr(name):
        return new('ShaderNodeAttribute', attribute_name=name).outputs['Fac']

    def step(v, a, b):
        t = math('DIVIDE', math('SUBTRACT', v, a), b - a, True)
        return math('MULTIPLY', math('MULTIPLY', t, t), math('SUBTRACT', 3.0, math('MULTIPLY', t, 2.0)))

    across, along = attr('across'), attr('along')
    geo = new('ShaderNodeNewGeometry')
    facing = new('ShaderNodeVectorMath', operation='DOT_PRODUCT')
    links.new(geo.outputs['Normal'], facing.inputs[0])
    links.new(geo.outputs['Incoming'], facing.inputs[1])
    face = math('ABSOLUTE', facing.outputs['Value'])
    lamp = new('ShaderNodeVectorMath', operation='DOT_PRODUCT')
    links.new(geo.outputs['Normal'], lamp.inputs[0])
    lamp.inputs[1].default_value = (-0.72, 0.45, 0.53)
    lit = math('ABSOLUTE', lamp.outputs['Value'])
    ao = new('ShaderNodeAmbientOcclusion', samples=8)
    ao.inputs['Distance'].default_value = 0.14
    open_ = math('POWER', ao.outputs['AO'], 1.3)

    def noise_at(scale, detail=2.0):
        t = new('ShaderNodeTexNoise')
        t.inputs['Scale'].default_value = scale
        t.inputs['Detail'].default_value = detail
        links.new(geo.outputs['Position'], t.inputs['Vector'])
        return t.outputs['Fac']

    grain = noise_at(34.0, 1.0)
    cloud = noise_at(7.0, 4.0)
    # The hem is a thick, granular frill; the midrib a soft cord; between them the membrane is nearly clear.
    hem = math('MULTIPLY', step(across, 0.86, 0.985), math('ADD', math('MULTIPLY', step(grain, 0.34, 0.68), 0.34), 0.66))
    cord = math('SUBTRACT', 1.0, step(across, 0.02, 0.22))
    # Tissue seen along itself is thicker: that draws every fold.
    edge_on = math('POWER', math('SUBTRACT', 1.0, face, True), 2.5)
    veil = math('ADD', math('MULTIPLY', step(cloud, 0.35, 0.75), 0.18), 0.13)
    cover = math('ADD', veil, math('MULTIPLY', edge_on, 0.42))
    cover = math('ADD', cover, math('MULTIPLY', hem, 0.72))
    cover = math('ADD', cover, math('MULTIPLY', cord, 0.22))
    cover = math('MULTIPLY', cover, math('SUBTRACT', 1.0, step(along, 0.80, 1.0)), True)

    xyz = new('ShaderNodeSeparateXYZ')
    links.new(geo.outputs['Position'], xyz.inputs[0])
    deep = math('ADD', math('MULTIPLY', xyz.outputs['Z'], 1.5), 0.72, True)
    through = math('ADD', math('ADD', math('MULTIPLY', math('POWER', lit, 2.0), 1.15), 0.18), math('MULTIPLY', hem, 0.35))
    through = math('MULTIPLY', math('MULTIPLY', through, open_), math('ADD', math('MULTIPLY', deep, 0.55), 0.45), True)
    soft = math('ADD', math('MULTIPLY', open_, 0.55), math('MULTIPLY', edge_on, 0.35))
    soft = math('MULTIPLY', math('ADD', soft, math('MULTIPLY', math('SUBTRACT', grain, 0.5), 0.2)),
                math('ADD', math('MULTIPLY', deep, 0.6), 0.4), True)
    frill = math('MULTIPLY', hem, math('ADD', math('MULTIPLY', open_, 0.8), 0.2), True)

    colour = new('ShaderNodeCombineColor')
    for slot, v in enumerate((through, soft, frill)):
        links.new(v, colour.inputs[slot])
    emit = new('ShaderNodeEmission')
    links.new(colour.outputs[0], emit.inputs['Color'])
    clear = new('ShaderNodeBsdfTransparent')
    mix = new('ShaderNodeMixShader')
    links.new(cover, mix.inputs[0])
    links.new(clear.outputs[0], mix.inputs[1])
    links.new(emit.outputs[0], mix.inputs[2])
    out = new('ShaderNodeOutputMaterial')
    links.new(mix.outputs[0], out.inputs['Surface'])
    return m


def main():
    args = sys.argv[sys.argv.index('--') + 1:]
    out, samples = args[0], int(args[1]) if len(args) > 1 else 24
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.transparent_max_bounces = 96
    scene.cycles.max_bounces = 2
    scene.cycles.filter_width = 1.2
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = W * 2, H * 2
    scene.view_settings.view_transform = 'Raw'
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.render.dither_intensity = 0.0
    camera = bpy.data.cameras.new('c')
    camera.type = 'ORTHO'
    camera.ortho_scale = LONG
    eye = bpy.data.objects.new('c', camera)
    eye.location = (LONG / 2, 0, 5)
    scene.collection.objects.link(eye)
    scene.camera = eye
    for arm in range(ARMS):
        obj = build(arm)
        scene.render.filepath = f'{out}/arm{arm}.png'
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(obj)


main()
