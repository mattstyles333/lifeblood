"""Deep's oral arms: modelled as frilled ribbons and path-traced by Cycles into flat pictures, one arm each.

    blender -b --factory-startup -t 16 -P tools/deep_bake.py -- OUT_DIR [samples]

An arm runs along +x from the bell (x 0) to its tip (x LONG), its margins folding out to +y and -y. A margin's edge
is longer than its midrib, so it waves like a lettuce leaf: three sizes of wave, each rising towards the edge. The engine
bends the finished picture along the trail.

What is written, straight alpha: R light through the tissue (by the slope of each fold), G the gathered flesh along
the midrib, B fine speckle, A cover (how thick). No edge is drawn bright, and no lamp's colour is baked: the shader says
what is peach and what is lilac.
"""
import sys

import bpy
import numpy as np

LONG, TALL = 4.0, 1.0
W, H = 1024, 256
ARMS = 4
S, T = 2000, 80


def noise(x, seed):
    """Smooth 1D value noise, -1..1."""
    table = np.random.default_rng(seed).uniform(-1, 1, 512)
    i = np.floor(x).astype(int)
    f = x - i
    f = f * f * (3 - 2 * f)
    return table[i % 512] * (1 - f) + table[(i + 1) % 512] * f


def curtain(arm, side, span=1.0, lean=0.0):
    """One margin of a ribbon: points (S+1, T+1, 3), how far across each is, and how far along."""
    seed = 100 * arm + (7 if side > 0 else 31) + int(abs(lean) * 40)
    u = np.linspace(0, 1, S + 1)[:, None]
    w = np.linspace(0, 1, T + 1)[None, :]
    s = u * LONG
    root = np.clip(u / 0.07, 0, 1) ** 0.7
    wide = 0.34 * span * root * (1 - 0.55 * u ** 1.3) * (1 + 0.22 * noise(s * 1.6, seed + 1) + 0.08 * noise(s * 4.0, seed + 2))
    # The edge is longer than the midrib, so it waves: three sizes, each rising faster towards the edge. Phases wander,
    # so no two folds are alike, and no wave is steep enough along the arm to close into a loop.
    # Three sizes of wave along the margin: broad swells, the frill, and its crimped hem. Each grows faster towards the
    # edge, and they sweep back there, so no fold is a straight spoke.
    p1 = 2 * np.pi * (s * 1.9 + 0.55 * noise(s * 1.7, seed + 3) + 0.30 * w * w)
    p2 = 2 * np.pi * (s * 6.4 + 0.70 * noise(s * 3.6, seed + 4) - 0.35 * w * w)
    p3 = 2 * np.pi * (s * 17.0 + 0.80 * noise(s * 8.0, seed + 5) + 0.50 * w)
    a1 = wide * 0.40 * w ** 1.3 * (1 + 0.35 * noise(s * 2.1, seed + 13))
    a2 = wide * 0.20 * w ** 2.2 * (1 + 0.6 * noise(s * 4.3, seed + 12))
    a3 = wide * 0.060 * w ** 4.0
    z = a1 * np.sin(p1) + a2 * np.sin(p2) + a3 * np.sin(p3)
    # A little along the arm in quadrature: crests come round and troughs open, never so much as to close a loop.
    x = s + a1 * 0.45 * np.cos(p1) + a2 * 0.42 * np.cos(p2) + a3 * 0.4 * np.cos(p3)
    y = side * wide * w * (1 + 0.20 * w * np.sin(p1 + 1.9) + 0.10 * w ** 3 * np.sin(p2 * 0.5 + 1.0))
    # The whole ribbon twists slowly, showing a margin now flat, now edge on; and the midrib wanders.
    turn = lean + 0.25 * noise(s * 0.9, 100 * arm + 9) + 0.15 * np.sin(s * 1.9 + arm)
    c, n = np.cos(turn), np.sin(turn)
    y, z = y * c - z * n, y * n + z * c
    y = y + 0.12 * noise(s * 1.3, 100 * arm + 11) * np.clip(u * 4, 0, 1)
    return np.stack([x, y, z], -1), np.broadcast_to(w, x.shape), np.broadcast_to(u, x.shape)


def build(arm):
    verts, faces, across, along = [], [], [], []
    base = 0
    # Two broad margins, and a narrower one folded over the midrib.
    for side, span, lean in ((1, 0.92, 0.50), (-1, 1.0, 0.40), (1, 0.66, -0.55)):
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

    def add(*vs):
        out = vs[0]
        for v in vs[1:]:
            out = math('ADD', out, v)
        return out

    def mul(*vs):
        out = vs[0]
        for v in vs[1:]:
            out = math('MULTIPLY', out, v)
        return out

    def attr(name):
        return new('ShaderNodeAttribute', attribute_name=name).outputs['Fac']

    def step(v, a, b):
        t = math('DIVIDE', math('SUBTRACT', v, a), b - a, True)
        return mul(t, t, math('SUBTRACT', 3.0, mul(t, 2.0)))

    def dot(a, b):
        node = new('ShaderNodeVectorMath', operation='DOT_PRODUCT')
        links.new(a, node.inputs[0])
        if isinstance(b, tuple):
            node.inputs[1].default_value = b
        else:
            links.new(b, node.inputs[1])
        return node.outputs['Value']

    across, along = attr('across'), attr('along')
    geo = new('ShaderNodeNewGeometry')
    # Cycles hands the normal of whichever side is seen: light raking from above left shows each fold as a soft slope.
    slope = dot(geo.outputs['Normal'], (-0.62, 0.66, 0.42))
    face = math('ABSOLUTE', dot(geo.outputs['Normal'], geo.outputs['Incoming']))
    ao = new('ShaderNodeAmbientOcclusion', samples=8)
    ao.inputs['Distance'].default_value = 0.11
    open_ = math('POWER', ao.outputs['AO'], 1.2)

    def noise_at(scale, detail=2.0):
        t = new('ShaderNodeTexNoise')
        t.inputs['Scale'].default_value = scale
        t.inputs['Detail'].default_value = detail
        links.new(geo.outputs['Position'], t.inputs['Vector'])
        return t.outputs['Fac']

    grain = noise_at(46.0, 1.0)
    cloud = noise_at(6.0, 3.0)
    # Light through it: a smooth ramp over each fold, brighter where the tissue is turned along the eye (thicker).
    lit = math('POWER', add(mul(slope, 0.5), 0.5), 2.0, True)
    thick = math('POWER', math('SUBTRACT', 1.0, face, True), 1.4)
    sep = new('ShaderNodeSeparateXYZ')
    links.new(geo.outputs['Position'], sep.inputs[0])
    deep = math('ADD', mul(sep.outputs['Z'], 1.6), 0.62, True)
    hem = step(across, 0.66, 0.93)
    # Canals running out from the midrib, sweeping back.
    canal = math('MULTIPLY', step(noise_at(15.0, 1.0), 0.50, 0.64), step(across, 0.2, 0.8), True)
    cord = math('SUBTRACT', 1.0, step(across, 0.0, 0.75))
    through = add(mul(lit, 1.20), mul(thick, 0.22), mul(hem, 0.40), mul(canal, 0.12), 0.06)
    through = math('MULTIPLY', mul(through, add(mul(open_, 0.65), 0.35), add(mul(deep, 0.55), 0.45)),
                   add(mul(cloud, 0.5), 0.75), True)
    # Gathered flesh along the midrib, where the lamp of the bell shows through.
    body = mul(math('SUBTRACT', 1.0, step(across, 0.0, 0.9)), add(mul(cloud, 0.7), 0.25))
    # Speckles and the fine veins that run out to the edge.
    fine = math('MULTIPLY', step(grain, 0.52, 0.72), add(mul(hem, 0.6), 0.4), True)

    cover = add(0.13, mul(cloud, 0.10), mul(thick, 0.30), mul(hem, 0.34), mul(cord, 0.14), mul(canal, 0.08))
    # The very edge thins away: a soft edge, never a drawn one.
    cover = mul(cover, math('SUBTRACT', 1.0, mul(step(across, 0.93, 1.0), 0.70)), math('SUBTRACT', 1.0, step(along, 0.72, 1.0)))
    cover = math('MULTIPLY', cover, 1.0, True)

    colour = new('ShaderNodeCombineColor')
    for slot, v in enumerate((through, body, fine)):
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
    ONLY = [int(a) for a in args[2:]] or range(ARMS)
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
    for arm in ONLY:
        obj = build(arm)
        scene.render.filepath = f'{out}/arm{arm}.png'
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(obj)


main()
