"""Jungle's scene: rainforest after rain, built in Blender from CC0 scans and modelled leaves, rendered one layer at a time.

    blender -b --factory-startup -P tools/jungle_scene.py -- ASSETS OUT [--only a,b] [--scale 0.5] [--samples 48]

Every place is said in art pixels of a 1080 x 2340 phone, y down, and a depth: 0 is the plane the time stands in,
positive is farther. ASSETS comes from tools/jungle_assets.py. OUT gets <layer>.png (straight alpha) and layers.json."""
import bpy, bmesh, sys, math, random, json
import numpy as np
from pathlib import Path
from mathutils import Vector, Matrix, noise
sys.path.insert(0, str(Path(__file__).resolve().parent))
from jungle_leaf import Shape, curve, N

argv = sys.argv[sys.argv.index('--') + 1:]
ASSETS, OUT = Path(argv[0]), Path(argv[1])
OPT = dict(zip(argv[2::2], argv[3::2]))
SCALE = float(OPT.get('--scale', '1'))
SAMPLES = int(OPT.get('--samples', '48'))
ONLY = OPT.get('--only', '').split(',') if OPT.get('--only') else None
OUT.mkdir(parents=True, exist_ok=True)

W, H, DIST = 1080, 2340, 6.0

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def k_at(d):
    return (DIST + d) / DIST


RIDES = {'mid_l', 'mid_c', 'mid_r', 'right', 'left', 'low_l', 'fern', 'creeper', 'branch'}


def P(px, py, d=0.0):
    k = k_at(d)
    if current in RIDES:
        py = py - 130
    return Vector(((px - W / 2) / 1000 * k, d, (H / 2 - py) / 1000 * k))


def S(px, d=0.0):
    return px / 1000 * k_at(d)


def px_of(v):
    k = k_at(v.y)
    return (v.x / k * 1000 + W / 2, H / 2 - v.z / k * 1000)


LAYERS = {}  # name -> list of objects
current = None


def layer(name, **info):
    global current
    current = name
    LAYERS[name] = {'objects': [], **info}


def put(o):
    sc.collection.objects.link(o)
    LAYERS[current]['objects'].append(o)
    return o


# ---------------------------------------------------------------- materials

def img(path, colour=True):
    i = bpy.data.images.load(str(path), check_existing=True)
    if not colour:
        i.colorspace_settings.name = 'Non-Color'
    return i


def node(t, kind, **inputs):
    n = t.nodes.new(kind)
    for k, v in inputs.items():
        n.inputs[k.replace('_', ' ')].default_value = v
    return n


def math_node(t, op, a, b=None):
    n = t.nodes.new('ShaderNodeMath')
    n.operation = op
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            t.links.new(v, n.inputs[i])
    return n.outputs[0]


def noise_tex(t, coord, scale, detail=3.0):
    n = node(t, 'ShaderNodeTexNoise', Scale=scale, Detail=detail)
    t.links.new(coord, n.inputs['Vector'])
    return n.outputs['Fac']


def ramp(t, fac, stops):
    n = t.nodes.new('ShaderNodeValToRGB')
    els = n.color_ramp.elements
    while len(els) < len(stops):
        els.new(0.5)
    for e, (at, c) in zip(els, stops):
        e.position, e.color = at, c if len(c) == 4 else (*c, 1)
    t.links.new(fac, n.inputs[0])
    return n.outputs[0]


def mix_rgb(t, mode, fac, a, b):
    n = t.nodes.new('ShaderNodeMix')
    n.data_type, n.blend_type = 'RGBA', mode
    for sock, v in ((n.inputs[0], fac), (n.inputs[6], a), (n.inputs[7], b)):
        if isinstance(v, (int, float, tuple)):
            sock.default_value = v
        else:
            t.links.new(v, sock)
    return n.outputs[2]


leaf_mats = {}


def leaf_material(strip, value=0.36, hue=0.51, through=0.42, rough=0.17, alpha=None, key=None):
    """A thin wet leaf: the scan's colour, glossy and broken on top, letting light through yellow-green."""
    key = key or (strip, value, hue, through, rough)
    if key in leaf_mats:
        return leaf_mats[key]
    m = bpy.data.materials.new('leaf')
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out = t.nodes.new('ShaderNodeOutputMaterial')
    uv = t.nodes.new('ShaderNodeUVMap').outputs[0]
    pos = t.nodes.new('ShaderNodeNewGeometry').outputs['Position']
    tex = t.nodes.new('ShaderNodeTexImage')
    tex.image = img(strip)
    tex.extension = 'EXTEND'
    t.links.new(uv, tex.inputs[0])
    hsv = node(t, 'ShaderNodeHueSaturation', Hue=hue, Saturation=1.08, Value=value)
    t.links.new(tex.outputs['Color'], hsv.inputs['Color'])
    # patches: no even green
    patch = ramp(t, noise_tex(t, pos, 4.0), [(0.3, (0.6, 0.68, 0.6)), (0.55, (0.9, 0.95, 0.9)), (0.8, (1.15, 1.12, 0.85))])
    col = mix_rgb(t, 'MULTIPLY', 1.0, hsv.outputs[0], patch)
    # dirt and brown specks
    spot = ramp(t, noise_tex(t, pos, 55.0, 2.0), [(0.71, (0, 0, 0)), (0.76, (1, 1, 1))])
    col = mix_rgb(t, 'MIX', spot, col, (0.035, 0.018, 0.004, 1))
    # torn and dead edges
    at = t.nodes.new('ShaderNodeAttribute')
    at.attribute_name = 'edge'
    brown = math_node(t, 'MULTIPLY', at.outputs['Fac'], ramp(t, noise_tex(t, pos, 22.0), [(0.45, (0, 0, 0)), (0.62, (1, 1, 1))]))
    col = mix_rgb(t, 'MIX', brown, col, (0.10, 0.045, 0.006, 1))
    # veins: midrib and side veins from the leaf's own coordinates
    vein = t.nodes.new('ShaderNodeAttribute')
    vein.attribute_name = 'st'
    sep = t.nodes.new('ShaderNodeSeparateXYZ')
    t.links.new(vein.outputs['Vector'], sep.inputs[0])
    along, side = sep.outputs[0], math_node(t, 'ABSOLUTE', sep.outputs[1])
    wob = math_node(t, 'MULTIPLY', math_node(t, 'SUBTRACT', noise_tex(t, pos, 14.0), 0.5), 0.35)
    ph = math_node(t, 'SUBTRACT', math_node(t, 'MULTIPLY', along, 9.0), math_node(t, 'MULTIPLY', math_node(t, 'POWER', side, 1.35), 3.2))
    ph = math_node(t, 'ADD', ph, wob)
    tri = math_node(t, 'ABSOLUTE', math_node(t, 'SUBTRACT', math_node(t, 'FRACT', ph), 0.5))
    wide = math_node(t, 'ADD', 0.015, math_node(t, 'MULTIPLY', math_node(t, 'SUBTRACT', 1.0, side), 0.05))
    secondary = math_node(t, 'MAXIMUM', 0.0, math_node(t, 'SUBTRACT', 1.0, math_node(t, 'DIVIDE', tri, wide)))
    midw = math_node(t, 'ADD', 0.008, math_node(t, 'MULTIPLY', math_node(t, 'SUBTRACT', 1.0, along), 0.035))
    mid = math_node(t, 'MAXIMUM', 0.0, math_node(t, 'SUBTRACT', 1.0, math_node(t, 'DIVIDE', side, midw)))
    veins = math_node(t, 'MAXIMUM', mid, math_node(t, 'MULTIPLY', secondary, 0.4))
    fine = t.nodes.new('ShaderNodeTexVoronoi')
    fine.feature = 'DISTANCE_TO_EDGE'
    fine.inputs['Scale'].default_value = 60.0
    t.links.new(pos, fine.inputs['Vector'])
    net = math_node(t, 'MAXIMUM', 0.0, math_node(t, 'SUBTRACT', 1.0, math_node(t, 'MULTIPLY', fine.outputs[0], 12.0)))
    col = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', veins, 0.65), col, (0.11, 0.15, 0.025, 1))
    height = math_node(t, 'ADD', math_node(t, 'MULTIPLY', veins, 1.0), math_node(t, 'MULTIPLY', net, -0.12))
    height = math_node(t, 'ADD', height, math_node(t, 'MULTIPLY', noise_tex(t, pos, 24.0), 0.8))
    bump = node(t, 'ShaderNodeBump', Strength=0.7, Distance=0.014)
    t.links.new(height, bump.inputs['Height'])
    pr = node(t, 'ShaderNodeBsdfPrincipled', IOR=1.45)
    pr.inputs['Specular IOR Level'].default_value = 0.8
    t.links.new(col, pr.inputs['Base Color'])
    wet = ramp(t, noise_tex(t, pos, 17.0, 4.0), [(0.40, (rough * 0.35,) * 3), (0.62, (rough * 1.8,) * 3)])
    t.links.new(wet, pr.inputs['Roughness'])
    t.links.new(bump.outputs[0], pr.inputs['Normal'])
    tr = t.nodes.new('ShaderNodeBsdfTranslucent')
    glow = mix_rgb(t, 'MULTIPLY', 1.0, col, (1.5, 2.2, 0.35, 1))
    glow = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', veins, 0.6), glow, (0.02, 0.05, 0.004, 1))
    glow = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', net, 0.5), glow, (0.03, 0.07, 0.006, 1))
    t.links.new(glow, tr.inputs['Color'])
    t.links.new(bump.outputs[0], tr.inputs['Normal'])
    mx = node(t, 'ShaderNodeMixShader')
    mx.inputs[0].default_value = through
    t.links.new(pr.outputs[0], mx.inputs[1])
    t.links.new(tr.outputs[0], mx.inputs[2])
    end = mx.outputs[0]
    if alpha:
        a = t.nodes.new('ShaderNodeTexImage')
        a.image = img(alpha, False)
        t.links.new(uv, a.inputs[0])
        clear = t.nodes.new('ShaderNodeBsdfTransparent')
        cut = node(t, 'ShaderNodeMixShader')
        t.links.new(math_node(t, 'GREATER_THAN', a.outputs['Color'], 0.5), cut.inputs[0])
        t.links.new(clear.outputs[0], cut.inputs[1])
        t.links.new(end, cut.inputs[2])
        end = cut.outputs[0]
    t.links.new(end, out.inputs[0])
    leaf_mats[key] = m
    return m


def simple(name, colour, rough=0.5, **more):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (*colour, 1)
    p.inputs['Roughness'].default_value = rough
    for k, v in more.items():
        p.inputs[k.replace('_', ' ')].default_value = v
    return m


WATER = simple('water', (1, 1, 1), 0.0, IOR=1.333, Transmission_Weight=1.0)


def bead():
    """A drop's optics a small render misses: the dark rim, the light it gathers low down and one spark of sky."""
    t = WATER.node_tree
    p = t.nodes['Principled BSDF']
    normal = t.nodes.new('ShaderNodeNewGeometry').outputs['Normal']

    def toward(v):
        d = t.nodes.new('ShaderNodeVectorMath')
        d.operation = 'DOT_PRODUCT'
        d.inputs[1].default_value = Vector(v).normalized()
        t.links.new(normal, d.inputs[0])
        return d.outputs['Value']
    face = t.nodes.new('ShaderNodeLayerWeight')
    face.inputs['Blend'].default_value = 0.5
    t.links.new(ramp(t, face.outputs['Facing'], [(0.35, (1, 1, 1)), (0.9, (0.25, 0.3, 0.2))]), p.inputs['Base Color'])
    low = ramp(t, toward((0.3, -0.45, -0.85)), [(0.55, (0, 0, 0)), (0.95, (0.16, 0.24, 0.03))])
    spark = ramp(t, toward((-0.42, -0.72, 0.55)), [(0.975, (0, 0, 0)), (0.992, (2.2, 2.4, 2.2))])
    t.links.new(mix_rgb(t, 'ADD', 1.0, low, spark), p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = 1.0
STEM = simple('stem', (0.012, 0.020, 0.004), 0.3)

# ---------------------------------------------------------------- leaves

shapes = {}


def shape(kind, variant=0, **more):
    key = (kind, variant)
    if key not in shapes:
        shapes[key] = Shape(kind, seed=variant * 13 + 5, **more)
    return shapes[key]


def map_image(sh):
    name = f'veins-{sh.kind}-{sh.seed}'
    if name not in bpy.data.images:
        i = bpy.data.images.new(name, N, N, alpha=True, float_buffer=True)
        i.colorspace_settings.name = 'Non-Color'
        i.alpha_mode = 'CHANNEL_PACKED'
        i.pixels.foreach_set(sh.paint().ravel())
        i.pack()
    return bpy.data.images[name]


def leaf_material(sh, strip, tone=1.0, through=0.3, sheen=0.0, matt=False):
    """One wet leaf: our veins for shape, the scan for colour and grain, a broken film of water, light coming through."""
    key = (sh.kind, sh.seed, str(strip), tone, through, sheen, matt)
    if key in leaf_mats:
        return leaf_mats[key]
    m = bpy.data.materials.new('leaf')
    m.use_nodes = True
    t = m.node_tree
    t.nodes.clear()
    out = t.nodes.new('ShaderNodeOutputMaterial')
    pos = t.nodes.new('ShaderNodeNewGeometry').outputs['Position']

    def tex(image, uv_name, extension='EXTEND'):
        u = t.nodes.new('ShaderNodeUVMap')
        u.uv_map = uv_name
        n = t.nodes.new('ShaderNodeTexImage')
        n.image, n.extension = image, extension
        t.links.new(u.outputs[0], n.inputs[0])
        return n
    vm = tex(map_image(sh), 'veins')
    sep = t.nodes.new('ShaderNodeSeparateColor')
    t.links.new(vm.outputs['Color'], sep.inputs[0])
    major, net, height, cell = sep.outputs[0], sep.outputs[1], sep.outputs[2], vm.outputs['Alpha']
    scan_ = tex(img(strip), 'scan')
    lum = t.nodes.new('ShaderNodeRGBToBW')
    t.links.new(scan_.outputs['Color'], lum.inputs[0])
    grain = math_node(t, 'ADD', 0.62, math_node(t, 'MULTIPLY', lum.outputs[0], 3.2))
    col = ramp(t, noise_tex(t, pos, 6.0), [(0.32, (0.002, 0.008, 0.003)), (0.52, (0.004, 0.017, 0.004)), (0.72, (0.011, 0.030, 0.004))])
    col = mix_rgb(t, 'MULTIPLY', 1.0, col, ramp(t, math_node(t, 'MULTIPLY', grain, math_node(t, 'ADD', 0.6, math_node(t, 'MULTIPLY', cell, 0.8))),
                                                [(0.0, (0, 0, 0)), (1.0, (tone,) * 3)]))
    col = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', major, 0.7), col, (0.05 * tone, 0.10 * tone, 0.014 * tone, 1))
    col = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', net, 0.16), col, (0.035 * tone, 0.085 * tone, 0.012 * tone, 1))
    h = math_node(t, 'ADD', height, math_node(t, 'MULTIPLY', lum.outputs[0], 0.25))
    h = math_node(t, 'ADD', h, math_node(t, 'MULTIPLY', noise_tex(t, pos, 38.0, 2.0), 0.18))
    bump = node(t, 'ShaderNodeBump', Strength=0.3, Distance=0.007)
    t.links.new(h, bump.inputs['Height'])
    pr = node(t, 'ShaderNodeBsdfPrincipled', IOR=1.42)
    pr.inputs['Specular IOR Level'].default_value = 0.42
    t.links.new(col, pr.inputs['Base Color'])
    t.links.new(ramp(t, noise_tex(t, pos, 13.0), [(0.35, (0.27,) * 3), (0.68, (0.42,) * 3)]), pr.inputs['Roughness'])
    t.links.new(bump.outputs[0], pr.inputs['Normal'])
    t.links.new(ramp(t, noise_tex(t, pos, 9.0, 4.0), [(0.50, (0.0,) * 3), (0.66, (0.35,) * 3)]), pr.inputs['Coat Weight'])
    pr.inputs['Coat Roughness'].default_value = 0.09
    pr.inputs['Coat IOR'].default_value = 1.33
    if matt:  # the small hearts: a deep green skin, no film to turn it pale
        pr.inputs['Specular IOR Level'].default_value = 0.16
        for l in list(pr.inputs['Coat Weight'].links):
            t.links.remove(l)
        pr.inputs['Coat Weight'].default_value = 0.0
    # what comes through: yellow-green, the veins dark against it
    glow = ramp(t, noise_tex(t, pos, 8.0), [(0.3, (0.11, 0.25, 0.006)), (0.7, (0.30, 0.46, 0.012))])
    glow = mix_rgb(t, 'MULTIPLY', 1.0, glow, ramp(t, math_node(t, 'MULTIPLY', grain, math_node(t, 'ADD', 0.62, math_node(t, 'MULTIPLY', cell, 0.76))),
                                                  [(0.0, (0, 0, 0)), (1.0, (1.0,) * 3)]))
    glow = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', major, 0.82), glow, (0.018, 0.045, 0.002, 1))
    glow = mix_rgb(t, 'MIX', math_node(t, 'MULTIPLY', net, 0.55), glow, (0.035, 0.085, 0.003, 1))
    at = t.nodes.new('ShaderNodeAttribute')
    at.attribute_name = 'glow'
    t.links.new(glow, pr.inputs['Emission Color'])
    t.links.new(math_node(t, 'MULTIPLY', at.outputs['Fac'], ramp(t, noise_tex(t, pos, 5.0, 4.0), [(0.35, (0.08,) * 3), (0.75, (0.5,) * 3)])), pr.inputs['Emission Strength'])
    tr = t.nodes.new('ShaderNodeBsdfTranslucent')
    t.links.new(glow, tr.inputs['Color'])
    t.links.new(bump.outputs[0], tr.inputs['Normal'])
    mx = node(t, 'ShaderNodeMixShader')
    mx.inputs[0].default_value = through
    t.links.new(pr.outputs[0], mx.inputs[1])
    t.links.new(tr.outputs[0], mx.inputs[2])
    end = mx.outputs[0]
    if sheen:  # the sky lying broad and soft on the water: brightest where the blade turns to it, along the ribs
        sa = t.nodes.new('ShaderNodeAttribute')
        sa.attribute_name = 'sheen'
        turn = t.nodes.new('ShaderNodeVectorMath')
        turn.operation = 'DOT_PRODUCT'
        turn.inputs[1].default_value = Vector((0.30, -0.78, 0.55)).normalized()
        t.links.new(bump.outputs[0], turn.inputs[0])
        k = math_node(t, 'POWER', math_node(t, 'MAXIMUM', turn.outputs['Value'], 0.0), 9.0)
        k = math_node(t, 'MULTIPLY', k, math_node(t, 'ADD', 0.12, sa.outputs['Fac']))
        k = math_node(t, 'MULTIPLY', k, math_node(t, 'ADD', 0.75, math_node(t, 'MULTIPLY', cell, 0.5)))
        k = math_node(t, 'MULTIPLY', k, sheen)
        if sheen > 0.1:
            pr.inputs['Specular IOR Level'].default_value = 0.08
            for l in list(pr.inputs['Coat Weight'].links):
                t.links.remove(l)
            pr.inputs['Coat Weight'].default_value = 0.0
        em = t.nodes.new('ShaderNodeEmission')
        em.inputs['Color'].default_value = (0.24, 0.46, 0.34, 1)
        t.links.new(k, em.inputs['Strength'])
        add = t.nodes.new('ShaderNodeAddShader')
        t.links.new(end, add.inputs[0])
        t.links.new(em.outputs[0], add.inputs[1])
        end = add.outputs[0]
    t.links.new(end, out.inputs[0])
    leaf_mats[key] = m
    return m


def leaf(base, tip, width, strip, kind='ovate', variant=0, fold=0.14, curl=0.10, wave=0.05, twist=0.0, seed=0, drops=14,
         tipdrop=True, stalk=0, step=0.0065, glow=0.0, rim=0.0, tone=1.0, through=0.16, slits=0, holes=0, sheen=0.0, droop=0.0, matt=False, uneven=False):
    """One leaf from base (px, py, d) to tip; `width` px across at its widest.

    `glow` is light from behind: a number for the whole blade, or (side, strength) for one margin."""
    rng = random.Random(seed)
    sh = shape(kind, variant, slits=slits, holes=holes, uneven=uneven)
    b, e = P(*base), P(*tip)
    axis = e - b
    L = axis.length
    a = axis.normalized()
    view = (b + e) / 2 - Vector((0, -DIST, 0))
    side = a.cross(view).normalized()
    nrm = side.cross(a).normalized()
    if nrm.y > 0:
        nrm.negate()
    across = S(width, (base[2] + tip[2]) / 2) / 2 / (sh.ymax - 0.02)
    half = across * sh.ymax
    pts, faces, border = sh.mesh(step)
    x, y = pts[:, 0], pts[:, 1]
    f = np.maximum(sh.sdf(x, y), 0)
    relief = sh.sample(x, y)

    def lift_at(x, y, relief, f):
        h = np.maximum(sh.half(x, np.sign(y)), 1e-3)
        s = np.clip(y / h, -1, 1)
        xc = np.clip(x, 0, 1)
        lift = fold * half * np.abs(s) ** 1.5 * h / sh.ymax
        lift = lift + curl * L * (-np.sin(np.pi * xc) * 0.6 + xc ** 3 * 1.1)
        lift += wave * half * np.abs(s) ** 3 * np.sin(x * 21 + seed + np.where(s > 0, 2.0, 0.0)) * np.minimum(h * 8, 1)
        lift += 0.07 * half * np.sin(x * 4.3 + seed) * np.sin(s * 2.1 + seed * 0.7)
        lift += twist * half * s * (x - 0.4)
        lift -= 0.009 * L * relief
        if droop:  # each lobe hangs its own way and laps its neighbour
            num, sd_ = sh.lobe(x, y)
            own = np.sin(num * 2.4 + sd_ * 1.7 + seed)
            out_ = np.clip((np.abs(s) - 0.25) / 0.6, 0, 1)
            lift += droop * L * (own * 0.045 * out_ - 0.07 * out_ ** 2)
        lift += 0.006 * L * np.minimum(f / 0.05, 1) * (0.5 - relief)
        return lift + rim * 0.006 * L * np.exp(-(f / 0.012) ** 2)
    lift = lift_at(x, y, relief, f)
    O, A_, Sd, Nr = (np.array(v) for v in (b, a, side, nrm))
    co = O + np.outer(x * L, A_) + np.outer(y * across, Sd) + np.outer(lift, Nr)
    if droop:
        num, sd_ = sh.lobe(x, y)
        out_ = np.clip((np.abs(y) / np.maximum(sh.half(x, np.sign(y)), 1e-3) - 0.3) / 0.7, 0, 1) ** 2
        co[:, 2] -= droop * L * out_ * (0.03 + 0.02 * np.sin(num * 3.7 + sd_))
    n = len(co)
    # thickness: the margin and every hole turn a narrow wall away from the eye
    used = sorted({i for ed in border for i in ed})
    back = {v: n + k for k, v in enumerate(used)}
    co = np.vstack([co, co[used] - Nr * S(1.4, base[2])]) if used else co
    faces = faces + [(a_, back[a_], back[b_], b_) for a_, b_ in border]
    me = bpy.data.meshes.new('leaf')
    me.from_pydata(co.tolist(), [], faces)
    src = np.concatenate([np.arange(n), np.array(used, int)])
    u, v = sh.uv(x, y)
    h = np.maximum(sh.half(x, np.sign(y)), 1e-3)
    su, sv = 0.04 + 0.9 * np.clip(x, 0, 1), 0.5 + 0.47 * np.clip(y / h, -1, 1)
    loops = np.zeros(len(me.loops), int)
    me.loops.foreach_get('vertex_index', loops)
    for name, uu, vv in (('veins', u, v), ('scan', su, sv)):
        layer_ = me.uv_layers.new(name=name)
        layer_.data.foreach_set('uv', np.stack([uu[src][loops], vv[src][loops]], -1).astype(np.float32).ravel())
    if isinstance(glow, tuple):
        where, amount = glow
        if where == 'shaft':  # only along the edge that faces the light
            where = 1 if side.dot(P(640, 250, base[2]) - (b + e) / 2) > 0 else -1
            lit = amount * np.clip((where * y / h - 0.35) / 0.4, 0, 1) * np.exp(-f / 0.022)
        elif where:  # one margin
            lit = amount * np.clip((where * y / h - 0.1) / 0.7, 0, 1) ** 1.4
        else:  # all round, strongest at the margin
            lit = amount * (0.35 + 0.65 * np.exp(-f / 0.07))
    else:
        lit = np.full(n, float(glow)) * (0.55 + 0.45 * np.clip(x * 1.3, 0, 1))
    me.attributes.new('glow', 'FLOAT', 'POINT').data.foreach_set('value', lit[src].astype(np.float32))
    if sheen:
        broad = np.exp(-(sh.rib(x, y) / 0.03) ** 2) * np.clip(f / 0.04, 0, 1)
        me.attributes.new('sheen', 'FLOAT', 'POINT').data.foreach_set('value', broad[src].astype(np.float32))
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.materials.append(leaf_material(sh, strip, tone, through, sheen, matt))
    o = put(bpy.data.objects.new('leaf', me))

    def at(tx, s):
        xx = np.array([tx], float)
        yy = np.array([s * float(sh.half(tx, np.sign(s) or 1))])
        l_ = lift_at(xx, yy, sh.sample(xx, yy), np.maximum(sh.sdf(xx, yy), 0))[0]
        return b + a * (tx * L) + side * float(yy[0] * across) + nrm * float(l_)
    if stalk:
        stem([b - a * S(stalk) * 1.0 + nrm * -S(20), b - a * S(stalk) * 0.45, b + a * S(3)], S(width * 0.012 + 1.6))
    # water: mostly small, a few large, gathered in the grooves of the veins and toward the tip
    wet = np.flatnonzero((relief > 0.45) & (f > 0.015))
    put_, tries = [], 0
    while len(put_) < drops and tries < drops * 30:
        tries += 1
        if wet.size and rng.random() < 0.65:
            k = wet[rng.randrange(wet.size)]
            tx, ty = float(x[k]) + rng.gauss(0, 0.006), float(y[k]) + rng.gauss(0, 0.006)
        else:
            tx = rng.betavariate(2.2, 1.4)
            ty = rng.uniform(-0.8, 0.8) * float(sh.half(tx, 1))
        hh = float(sh.half(tx, np.sign(ty) or 1))
        if hh <= 0 or float(sh.sdf(np.array(tx), np.array(ty))) < 0.02:
            continue
        r = S(min(max(rng.lognormvariate(math.log(3.2), 0.65), 1.2), 13.0), base[2])
        p = at(tx, ty / hh)
        if any((p - q).length < (r + rr) * 1.1 for q, rr in put_):
            continue
        du, dv = at(min(tx + 0.01, 0.999), ty / hh) - p, at(tx, min(ty / hh + 0.04, 1)) - p
        nn = du.cross(dv).normalized()
        if nn.dot(nrm) < 0:
            nn.negate()
        put_.append((p, r))
        drop(p + nn * r * 0.22, r, nn.lerp(nrm, 0.3).normalized())
    if tipdrop:
        low = min((at(0.985, 0), at(0.5, 0.92), at(0.5, -0.92)), key=lambda v_: v_.z)
        hanging(low, S(rng.uniform(5.0, 7.5), base[2]))
    return o


def sphere_mesh():
    if 'ball' not in bpy.data.meshes:
        bead()
    if 'ball' in bpy.data.meshes:
        return bpy.data.meshes['ball']
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    me = bpy.data.meshes.new('ball')
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(WATER)
    return me


def drop(p, r, n):
    """A domed bead of water: it bends what is under it and throws no black shadow."""
    o = put(bpy.data.objects.new('drop', sphere_mesh()))
    o.location = p
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = n.to_track_quat('Z', 'Y')
    o.scale = (r, r, r * 0.62)
    o.visible_shadow = False


def hanging(p, r):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=4, radius=1.0)
    for v in bm.verts:
        z = v.co.z
        if z > 0:
            v.co.x *= (1 - z) ** 0.7 + 0.08
            v.co.y *= (1 - z) ** 0.7 + 0.08
            v.co.z *= 2.1
    me = bpy.data.meshes.new('tear')
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    me.materials.append(WATER)
    o = put(bpy.data.objects.new('tear', me))
    o.scale = (r, r, r)
    o.location = p + Vector((0, 0, -r * 1.9))
    o.visible_shadow = False


def stem(points, radius, taper=0.5, mat=None):
    cu = bpy.data.curves.new('stem', 'CURVE')
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = '3D', radius, 3, True
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(points) - 1)
    for i, (bp, p) in enumerate(zip(sp.bezier_points, points)):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = 'AUTO'
        bp.radius = 1 - (1 - taper) * i / (len(points) - 1)
    cu.materials.append(mat or STEM)
    return put(bpy.data.objects.new('stem', cu))


# ---------------------------------------------------------------- scans

scans = {}


def scan(asset):
    if asset not in scans:
        with bpy.data.libraries.load(str(ASSETS / asset / f'{asset}.blend')) as (a, b):
            b.objects = a.objects
        scans[asset] = {o.name: o for o in b.objects if o.type == 'MESH'}
    return scans[asset]


def dress(o, through=0.45, value=0.8, rough=0.22):
    """A scanned plant's leaves made wet and thin."""
    for m in o.data.materials:
        if not m or m.get('dressed') or 'bark' in m.name or 'trunk' in m.name:
            continue
        m['dressed'] = True
        t = m.node_tree
        pr = next((n for n in t.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not pr or not pr.inputs['Base Color'].is_linked:
            continue
        out = next(n for n in t.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        base = pr.inputs['Base Color'].links[0].from_socket
        alpha = pr.inputs['Alpha'].links[0].from_socket if pr.inputs['Alpha'].is_linked else None
        dark = node(t, 'ShaderNodeHueSaturation', Value=value, Saturation=1.1)
        t.links.new(base, dark.inputs['Color'])
        t.links.new(dark.outputs[0], pr.inputs['Base Color'])
        for l in list(pr.inputs['Roughness'].links) + list(pr.inputs['Alpha'].links):
            t.links.remove(l)
        pr.inputs['Alpha'].default_value = 1
        pos = t.nodes.new('ShaderNodeNewGeometry').outputs['Position']
        t.links.new(ramp(t, noise_tex(t, pos, 14.0), [(0.4, (rough * 0.5,) * 3), (0.65, (rough * 2.2,) * 3)]), pr.inputs['Roughness'])
        tr = t.nodes.new('ShaderNodeBsdfTranslucent')
        t.links.new(mix_rgb(t, 'MULTIPLY', 1.0, dark.outputs[0], (1.4, 2.0, 0.4, 1)), tr.inputs['Color'])
        mx = node(t, 'ShaderNodeMixShader')
        mx.inputs[0].default_value = through
        t.links.new(pr.outputs[0], mx.inputs[1])
        t.links.new(tr.outputs[0], mx.inputs[2])
        end = mx.outputs[0]
        if alpha:
            clear = t.nodes.new('ShaderNodeBsdfTransparent')
            cut = node(t, 'ShaderNodeMixShader')
            t.links.new(alpha, cut.inputs[0])
            t.links.new(clear.outputs[0], cut.inputs[1])
            t.links.new(end, cut.inputs[2])
            end = cut.outputs[0]
        t.links.new(end, out.inputs['Surface'])


def plant(asset, name, at, size_px, rz=0.0, rx=0.0, ry=0.0, dressed=True):
    """A scanned plant, its bounds' middle at `at`, its largest size `size_px` on screen."""
    src = scan(asset)[name]
    if dressed:
        dress(src)
    o = put(bpy.data.objects.new(name, src.data))
    pts = [Vector(c) for c in src.bound_box]
    mid = sum(pts, Vector()) / 8
    big = max(src.dimensions)
    s = S(size_px, at[2]) / big
    rot = (Matrix.Rotation(ry, 4, 'Y') @ Matrix.Rotation(rz, 4, 'Z') @ Matrix.Rotation(rx, 4, 'X'))
    o.matrix_world = Matrix.Translation(P(*at)) @ rot @ Matrix.Diagonal((s, s, s, 1)) @ Matrix.Translation(-mid)
    return o


def frond(spine, reach, strip, n=24, seed=1):
    """One arching frond along `spine` (px, py, d), its leaflets bending and hanging one by one."""
    rng = random.Random(seed)
    xs = np.linspace(0, 1, len(spine))
    fx, fy, fd = (curve(list(zip(xs, [q[i] for q in spine]))) for i in range(3))

    def at(t):
        return float(fx(t)), float(fy(t)), float(fd(t))
    stem([P(*at(i / 24)) for i in range(25)], S(4.6), taper=0.12, mat=simple('rachis', (0.02, 0.045, 0.006), 0.35))
    for i in range(n):
        t = 0.06 + 0.92 * i / n
        ln = reach * (0.3 + 0.7 * math.sin(math.pi * min(t * 0.8 + 0.14, 1))) * (1 - 0.45 * t ** 3)
        for hs in (-1, 1):
            x, y, d = at(min(t + (0.018 if hs > 0 else 0), 1))
            x2, y2, _ = at(min(t + 0.03, 1))
            x1, y1, _ = at(max(t - 0.03, 0))
            ux, uy = x2 - x1, y2 - y1
            ul = math.hypot(ux, uy)
            ux, uy = ux / ul, uy / ul
            ang = math.radians(rng.uniform(52, 72)) * hs
            vx, vy = ux * math.cos(ang) - uy * math.sin(ang), ux * math.sin(ang) + uy * math.cos(ang)
            vy += rng.uniform(0.25, 0.75)  # gravity
            vl = math.hypot(vx, vy)
            l_ = ln * rng.uniform(0.82, 1.12)
            leaf((x, y, d), (x + vx / vl * l_, y + vy / vl * l_, d + rng.uniform(-0.16, 0.16)), l_ * 0.22, strip, kind='leaflet',
                 variant=i % 3, seed=seed * 97 + i * 2 + hs, step=0.011, fold=rng.uniform(0.1, 0.5), curl=rng.uniform(-0.05, 0.28),
                 twist=rng.uniform(-0.8, 0.8), drops=1 if rng.random() < 0.4 else 0, tipdrop=rng.random() < 0.1,
                 glow=rng.uniform(0.0, 0.35), tone=1.2, through=0.45)


# ---------------------------------------------------------------- the picture

A = ASSETS
STRIP = [A / f'strip{i}.png' for i in range(7)]
rng = random.Random(11)

# -- the far forest: opaque, one layer, out of focus
layer('far', depth=5.0, opaque=True)
bark = bpy.data.materials.new('bark')
bark.use_nodes = True
t = bark.node_tree
p = t.nodes['Principled BSDF']
tc = t.nodes.new('ShaderNodeTexCoord').outputs['Object']
bt = t.nodes.new('ShaderNodeTexImage')
bt.image = img(A / 'bark_willow/Diffuse.jpg')
bt.projection = 'BOX'
mp = t.nodes.new('ShaderNodeMapping')
mp.inputs['Scale'].default_value = (2.5, 2.5, 0.8)
t.links.new(tc, mp.inputs[0])
t.links.new(mp.outputs[0], bt.inputs[0])
t.links.new(mix_rgb(t, 'MULTIPLY', 1.0, bt.outputs[0], (0.45, 0.5, 0.35, 1)), p.inputs['Base Color'])
p.inputs['Roughness'].default_value = 0.35


def trunk(x0, x1, d, r0, lean=0.0):
    pts = [P(x0 + (x1 - x0) * i / 7 + rng.uniform(-18, 18) + lean * math.sin(i), -200 + 2300 * i / 7, d) for i in range(8)]
    stem(pts, S(r0, d), taper=1.0, mat=bark)


for x, d, r in [(70, 4.0, 46), (300, 7.0, 24), (395, 9.0, 16), (700, 6.0, 34), (790, 8.0, 20), (1000, 3.6, 52), (610, 11.0, 14), (190, 10.0, 18), (900, 10.0, 26)]:
    trunk(x, x + rng.uniform(-90, 90), d, r)
for _ in range(16):
    x, d = rng.uniform(-50, 1130), rng.uniform(3.0, 9.0)
    trunk(x, x + rng.uniform(-240, 240), d, rng.uniform(2.5, 7), rng.uniform(-40, 40))
stand = bark.copy()
t = stand.node_tree
p = t.nodes['Principled BSDF']
lw = t.nodes.new('ShaderNodeLayerWeight')
lw.inputs['Blend'].default_value = 0.35
t.links.new(ramp(t, lw.outputs['Facing'], [(0.25, (0.006, 0.018, 0.011)), (0.8, (0.09, 0.22, 0.12))]), p.inputs['Emission Color'])
p.inputs['Emission Strength'].default_value = 1.0
for x, d, r, lean in [(215, 3.2, 50, -60), (655, 5.0, 40, 45), (925, 2.9, 58, 70)]:
    stem([P(x + lean * i / 7 + 14 * math.sin(i * 1.3 + x), -200 + 2300 * i / 7, d) for i in range(8)], S(r, d), taper=1.0, mat=stand)
    for k in range(5):
        y = rng.uniform(200, 1300)
        stem([P(x + lean * y / 2300, y, d), P(x + rng.choice((-1, 1)) * rng.uniform(80, 190), y - rng.uniform(60, 220), d + 0.3)], S(r * 0.14, d), taper=0.3, mat=stand)
whole = [('anthurium_botany_01', f'anthurium_botany_{n}') for n in ('01_a', '01_b', '01_c', '04_d')] + [('pachira_aquatica_01', 'pachira_aquatica_01_leaves_c'), ('calathea_orbifolia_01', 'calathea_orbifolia_01_a')]
for a_, n_ in whole:
    dress(scan(a_)[n_], value=0.3, through=0.3, rough=0.3)
for i in range(55):
    d = rng.uniform(2.6, 8.5)
    x = rng.uniform(-80, 1160)
    y = rng.uniform(150, 1700)
    if 380 < x < 720 and y < 900 and d < 6:  # the shaft's way stays open
        x += 420 if x > 540 else -420
    a, n = rng.choice(whole)
    plant(a, n, (x, y, d), rng.uniform(170, 420), rz=rng.uniform(0, 6.3), rx=rng.uniform(-0.3, 0.7), ry=rng.uniform(-0.6, 0.6))
# canopy: leaves against the gap at the top
for i in range(150):
    d = rng.uniform(2.5, 6)
    x, y = rng.gauss(540, 340), rng.uniform(-60, 330)
    if abs(x - 560) < 110 and y < 200 and rng.random() < 0.75:
        continue
    ang = rng.uniform(0, 6.28)
    ln = rng.uniform(70, 170)
    leaf((x, y, d), (x + math.cos(ang) * ln, y + abs(math.sin(ang)) * ln, d + rng.uniform(-0.3, 0.3)), ln * rng.uniform(0.4, 0.6),
         STRIP[rng.choice((0, 4, 6))], variant=i % 3, seed=100 + i, drops=0, tipdrop=False, step=0.06, rim=0, through=0.45)
sky = bpy.data.materials.new('sky')
sky.use_nodes = True
t = sky.node_tree
t.nodes.clear()
o_ = t.nodes.new('ShaderNodeOutputMaterial')
em = t.nodes.new('ShaderNodeEmission')
pos = t.nodes.new('ShaderNodeNewGeometry').outputs['Position']
em.inputs['Color'].default_value = (0.75, 0.82, 0.45, 1)
sep = t.nodes.new('ShaderNodeSeparateXYZ')
t.links.new(pos, sep.inputs[0])
c = P(580, -40, 12)
dx = math_node(t, 'MULTIPLY', math_node(t, 'SUBTRACT', sep.outputs[0], c.x), 1.0)
dz = math_node(t, 'MULTIPLY', math_node(t, 'SUBTRACT', sep.outputs[2], c.z), 0.75)
r2 = math_node(t, 'ADD', math_node(t, 'POWER', dx, 2.0), math_node(t, 'POWER', dz, 2.0))
fall = math_node(t, 'POWER', 2.718, math_node(t, 'MULTIPLY', r2, -3.0))
speck = ramp(t, noise_tex(t, pos, 3.2, 5.0), [(0.46, (0.0,) * 3), (0.66, (1.0,) * 3)])
t.links.new(math_node(t, 'ADD', math_node(t, 'MULTIPLY', math_node(t, 'MULTIPLY', fall, speck), 4.0), 0.0012), em.inputs['Strength'])
t.links.new(em.outputs[0], o_.inputs[0])
me = bpy.data.meshes.new('sky')
me.from_pydata([P(-600, -600, 12), P(1700, -600, 12), P(1700, 2900, 12), P(-600, 2900, 12)], [], [(0, 1, 2, 3)])
me.materials.append(sky)
put(bpy.data.objects.new('sky', me))

# -- behind the time
layer('mid_l', depth=1.2, pivot=(0, 760), sway=0.5)
leaf((-70, 930, 1.3), (330, 1075, 1.1), 250, STRIP[4], variant=1, seed=3, curl=0.16, stalk=80, tone=0.55)
leaf((10, 540, 1.9), (230, 430, 1.7), 140, STRIP[0], kind='long', seed=4, stalk=60, tone=0.5)
layer('mid_c', depth=1.0, pivot=(520, 1400), sway=0.6)
leaf((520, 1120, 1.2), (250, 900, 0.9), 240, STRIP[6], variant=2, seed=5, curl=0.2, stalk=260, tone=0.55)
leaf((530, 1100, 1.4), (800, 880, 1.6), 220, STRIP[0], variant=3, seed=6, curl=0.22, stalk=260, tone=0.55)
leaf((540, 1180, 0.9), (690, 1000, 0.6), 170, STRIP[4], kind='heart', seed=7, stalk=200, tone=0.55)
layer('mid_r', depth=0.9, pivot=(1100, 700), sway=0.5)
leaf((1150, 940, 0.9), (830, 1010, 0.7), 210, STRIP[0], variant=1, seed=8, curl=0.18, tone=0.55)

layer('deep', depth=2.0, pivot=(540, 1600), sway=0.3)
drng = random.Random(77)
for i in range(40):
    d = drng.uniform(1.6, 2.8)
    x, y = drng.uniform(40, 1040), drng.uniform(850, 1420)
    ang = drng.uniform(0.15, 3.0)
    ln = drng.uniform(110, 230)
    leaf((x, y, d), (x + math.cos(ang) * ln, y + math.sin(ang) * ln * 0.55, d + drng.uniform(-0.4, 0.3)), ln * drng.uniform(0.4, 0.6),
         STRIP[drng.choice((0, 4, 6))], kind=('ovate', 'long', 'heart')[i % 3], variant=i % 4, seed=700 + i, curl=0.22, fold=0.3, drops=3, tipdrop=False, step=0.025, tone=0.55)

# -- in front: the frame, one great monstera on the left and one plain leaf on the right, dark between them
layer('top_l', depth=-0.6, pivot=(-120, -40), sway=1.0, drip=True)
leaf((-30, -30, -0.55), (415, 405, -0.7), 560, STRIP[0], kind='monstera', variant=8, slits=9, holes=5, seed=21, curl=0.11,
     fold=0.16, wave=0.07, twist=0.25, drops=90, stalk=120, rim=1.0, glow=('shaft', 6.0), step=0.0055, tone=0.2,
     through=0.03, sheen=0.3, droop=1.0)
layer('top_r', depth=-0.65, pivot=(1150, -40), sway=1.0, drip=True)
leaf((1185, -10, -0.5), (750, 415, -0.8), 390, STRIP[4], variant=4, seed=24, curl=0.13, fold=0.2, wave=0.08, drops=80, stalk=120,
     glow=('shaft', 6.0), step=0.0055, tone=0.2, through=0.03, sheen=0.3)

layer('left', depth=-1.3, pivot=(-140, 1150), sway=0.8, drip=True)
leaf((-120, 1350, -1.4), (70, 850, -1.5), 280, STRIP[6], variant=5, seed=31, curl=0.15, drops=30, tone=0.6)

layer('low_l', depth=-0.6, pivot=(-100, 1000), sway=0.8, drip=True)
leaf((-40, 1020, -0.45), (450, 1420, -0.75), 420, STRIP[0], kind='monstera', variant=6, uneven=True, slits=7, holes=4, seed=32, curl=0.1,
     fold=0.14, drops=90, stalk=160, rim=1.0, tone=0.6, step=0.0055, droop=1.0, sheen=0.04)

layer('fern', depth=-0.45, pivot=(-80, 800), sway=1.4)
frond([(-110, 1330, -0.3), (20, 1105, -0.4), (170, 975, -0.48), (330, 950, -0.52), (470, 1060, -0.55)], 165, STRIP[4], seed=9)

# the creeper hangs where the colon stands, its hearts between the figures
layer('creeper', depth=-0.3, pivot=(520, -200), sway=0.7, drip=True, hang=True)
vine = [(560, -200), (601, 80), (573, 275), (606, 390), (592, 465), (599, 545), (589, 640), (603, 735), (567, 828), (545, 885), (522, 975)]
bine = bpy.data.materials.new('bine')
bine.use_nodes = True
t = bine.node_tree
t.nodes.clear()
out_ = t.nodes.new('ShaderNodeOutputMaterial')
geo = t.nodes.new('ShaderNodeNewGeometry')
bark_ = ramp(t, noise_tex(t, geo.outputs['Position'], 26.0), [(0.36, (0.030, 0.021, 0.007)), (0.52, (0.022, 0.031, 0.008)), (0.66, (0.048, 0.046, 0.012))])
face = t.nodes.new('ShaderNodeVectorMath')
face.operation = 'DOT_PRODUCT'
face.inputs[1].default_value = Vector((0.90, -0.25, 0.35)).normalized()
t.links.new(geo.outputs['Normal'], face.inputs[0])
rim_ = ramp(t, face.outputs['Value'], [(0.55, (1, 1, 1)), (0.95, (4.5, 4.5, 3.0))])
em_ = t.nodes.new('ShaderNodeEmission')
t.links.new(mix_rgb(t, 'MULTIPLY', 1.0, bark_, rim_), em_.inputs['Color'])
t.links.new(em_.outputs[0], out_.inputs[0])
green = bine
vrng = random.Random(3)


def knotted(path, r0, r1, depth=-0.3):
    """A living stem: slight bends between its points, a swollen knot at each, thinner and thicker between."""
    pts, rad = [], []
    for i in range(len(path) - 1):
        (x0, y0), (x1, y1) = path[i], path[i + 1]
        bow = vrng.uniform(-5, 5)
        for j in range(6):
            u = j / 6
            whole = (i + u) / (len(path) - 1)
            pts.append(P(x0 + (x1 - x0) * u + bow * math.sin(math.pi * u), y0 + (y1 - y0) * u, depth))
            rad.append((r0 + (r1 - r0) * whole) * (1.55 if j == 0 else 1.0 + vrng.uniform(-0.18, 0.18)))
    pts.append(P(*path[-1], depth))
    rad.append(r1)
    cu = bpy.data.curves.new('bine', 'CURVE')
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = '3D', S(1), 4, True
    sp = cu.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for sp_, p_, r_ in zip(sp.points, pts, rad):
        sp_.co, sp_.radius = (*p_, 1), r_
    cu.materials.append(bine)
    put(bpy.data.objects.new('bine', cu))


knotted(vine, 6.6, 3.2)
# one thin tendril off the knot under the first hearts, curling
curl_ = [P(601, 80, -0.33)]
for i in range(1, 60):
    u = i / 59
    r_ = 26 * u * (1.15 - u)
    curl_.append(P(601 + 62 * u + r_ * math.sin(u * 19), 80 + 190 * u + r_ * math.cos(u * 19), -0.33))
stem(curl_, S(1.5), taper=0.45, mat=bine)
for i, (at_, base, tip, w) in enumerate([
        ((601, 80), (624, 108), (652, 252), 100),
        ((573, 275), (540, 300), (494, 420), 108),
        ((567, 828), (593, 862), (649, 985), 110),
        ((545, 885), (505, 925), (420, 1020), 100),
        ((522, 975), (521, 1000), (548, 1092), 72)]):
    stem([P(*at_, -0.3), P((at_[0] + base[0]) / 2, base[1] - 14, -0.33), P(*base, -0.34)], S(2.4), mat=bine)
    leaf((*base, -0.34), (*tip, -0.42), w, STRIP[4], kind='heart', variant=i, seed=40 + i, curl=0.12, fold=0.18,
         twist=(-1) ** i * 0.8, drops=12, glow=(0, 0.3), tone=0.55, through=0.3, matt=True, step=0.009)

# the great hanging leaf under the last figures
layer('hang', depth=-0.35, pivot=(580, 760), sway=0.8, drip=True, hang=True)
stem([P(564, 748, -0.3), P(645, 752, -0.38), P(704, 786, -0.43), P(721, 830, -0.45)], S(3.8), taper=0.8, mat=green)
leaf((720, 828, -0.45), (806, 1200, -0.55), 235, STRIP[4], variant=7, seed=27, curl=0.11, fold=0.2, wave=0.07, twist=0.3,
     drops=70, glow=0.55, through=0.3, step=0.0045)

# -- the branch he sits on
layer('branch', depth=-0.2, pivot=(1200, 1250), sway=0.15, drip=True)
limb = scan('dead_tree_trunk_02')['dead_tree_trunk_02_LOD0']
import numpy as np
co = np.array([v.co[:] for v in limb.data.vertices])
x0, x1 = co[:, 0].min(), co[:, 0].max()


def limb_point(v):
    """The scanned trunk laid from low left to high right, thinned."""
    t = (v.x - x0) / (x1 - x0)
    cx = 330 + 860 * t
    cy = 1500 - 290 * t + 22 * math.sin(t * 7)
    r = (2.3 + 0.8 * t) * 1.6
    c = P(cx, cy, -0.2 + 0.25 * (1 - t))
    k = S(120) * r
    return c + Vector((0, v.y * k, (v.z - 0.5) * k * 0.95))


me = limb.data.copy()
for v in me.vertices:
    v.co = limb_point(v.co)
ob = put(bpy.data.objects.new('limb', me))
for m in me.materials:
    t = m.node_tree
    p = next(n for n in t.nodes if n.type == 'BSDF_PRINCIPLED')
    for l in list(p.inputs['Roughness'].links):
        t.links.remove(l)
    pos = t.nodes.new('ShaderNodeNewGeometry').outputs['Position']
    t.links.new(ramp(t, noise_tex(t, pos, 20.0), [(0.4, (0.05,) * 3), (0.65, (0.3,) * 3)]), p.inputs['Roughness'])
    base = p.inputs['Base Color'].links[0].from_socket
    t.links.new(mix_rgb(t, 'MULTIPLY', 1.0, base, (0.13, 0.12, 0.08, 1)), p.inputs['Base Color'])
# moss: tufts of the scanned strands over what faces up
moss = [o for n, o in scan('moss_01').items() if n.endswith('_LOD0') and n.startswith('moss_01_')]
for o in moss:
    dress(o, through=0.6, value=1.6, rough=0.3)
me.calc_loop_triangles()
tris = [tr for tr in me.loop_triangles if tr.normal.z > 0.25]
areas = [tr.area for tr in tris]
mrng = random.Random(5)
for tr in mrng.choices(tris, weights=areas, k=12000):
    a, b, c = (me.vertices[i].co for i in tr.vertices)
    u, v = mrng.random(), mrng.random()
    if u + v > 1:
        u, v = 1 - u, 1 - v
    p = a + (b - a) * u + (c - a) * v
    clump = noise.noise(p * 6.0)
    if clump < -0.18:
        continue
    src = mrng.choice(moss)
    o = put(bpy.data.objects.new('moss', src.data))
    s = S(mrng.uniform(18, 62)) / 0.03 * (0.7 + clump)
    q = tr.normal.to_track_quat('Z', 'Y').to_matrix().to_4x4() @ Matrix.Rotation(mrng.uniform(0, 6.3), 4, 'Z') @ Matrix.Rotation(mrng.uniform(-0.5, 0.5), 4, 'X')
    o.matrix_world = Matrix.Translation(p - tr.normal * S(3)) @ q @ Matrix.Diagonal((s, s, s, 1))
for _ in range(160):
    tr = mrng.choices(tris, weights=areas)[0]
    a, b, c = (me.vertices[i].co for i in tr.vertices)
    p = (a + b + c) / 3 + tr.normal * S(10)
    drop(p, S(mrng.uniform(1.5, 4.5)), tr.normal)
# hanging rootlets and drops under it
thread = simple('thread', (0.02, 0.035, 0.006), 0.25)
for i in range(46):
    t = mrng.uniform(0.05, 0.9)
    x, y = 330 + 860 * t, 1500 - 290 * t + mrng.uniform(90, 160)
    x2, y2 = x + mrng.uniform(-16, 16), y + mrng.uniform(25, 150) * mrng.random() ** 0.5
    stem([P(x, y - 30, -0.2), P((x + x2) / 2 + mrng.uniform(-9, 9), (y + y2) / 2, -0.22), P(x2, y2, -0.22)], S(mrng.uniform(0.7, 1.5)), taper=0.25, mat=thread)
    if i % 3 == 0:
        hanging(P(x2, y2 + 3, -0.22), S(mrng.uniform(2.5, 5)))
leaf((400, 1420, -0.35), (290, 1540, -0.4), 80, STRIP[0], kind='long', seed=50, drops=6, tipdrop=False)

# ---------------------------------------------------------------- light and camera

world = bpy.data.worlds.new('w')
world.use_nodes = True
t = world.node_tree
tc = t.nodes.new('ShaderNodeTexCoord').outputs['Generated']
bg = t.nodes['Background']
t.links.new(ramp(t, noise_tex(t, tc, 3.5, 3.0), [(0.50, (0.003, 0.006, 0.004)), (0.62, (0.03, 0.05, 0.035)), (0.72, (0.17, 0.21, 0.17))]), bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.8
sc.world = world


def sun(direction, strength, colour, angle=0.03):
    l = bpy.data.lights.new('sun', 'SUN')
    l.energy, l.color, l.angle = strength, colour, angle
    o = bpy.data.objects.new('sun', l)
    o.rotation_euler = Vector(direction).normalized().to_track_quat('-Z', 'Y').to_euler()
    sc.collection.objects.link(o)
    return o


def area(px, py, d, power, size, colour, look=(540, 700, 0)):
    l = bpy.data.lights.new('area', 'AREA')
    l.energy, l.color, l.size = power, colour, size
    o = bpy.data.objects.new('area', l)
    o.location = P(px, py, d) if d > -DIST else P(px, py, 0)
    o.rotation_euler = (P(*look) - o.location).normalized().to_track_quat('-Z', 'Y').to_euler()
    o.visible_camera = False
    sc.collection.objects.link(o)
    return o


# the gap in the canopy: from above and behind, through the leaves
sun((-0.12, -0.62, -0.78), 2.2, (1.0, 0.93, 0.68), 0.12)
area(-150, -250, 1.0, 40, 0.6, (0.95, 1.0, 0.75), look=(300, 600, -0.6))
area(1230, 100, 0.8, 32, 0.6, (0.95, 1.0, 0.75), look=(800, 600, -0.6))
area(560, -100, 1.4, 14, 0.8, (0.9, 1.0, 0.6), look=(600, 900, -0.5))
# one patch of sky, broad and soft, for the sheen on wet blades
area(760, -700, -1.8, 30, 1.7, (0.80, 0.90, 1.0))
area(-300, 500, -2.0, 6, 0.8, (0.85, 0.95, 0.9))
area(1350, 1100, -1.0, 7, 0.6, (1.0, 0.9, 0.65), look=(700, 1100, 0))
area(250, -500, -1.6, 9, 0.9, (0.88, 0.95, 1.0), look=(300, 300, -0.6))
# the shaft itself on the deep forest and the moss
area(620, -350, 2.6, 80, 0.5, (1.0, 0.92, 0.66), look=(520, 1150, 2.4))
area(620, 620, -0.5, 14, 0.2, (1.0, 0.93, 0.7), look=(800, 1250, -0.2))

cam = bpy.data.cameras.new('cam')
cam.sensor_fit = 'VERTICAL'
cam.sensor_height = 36
cam.lens = 36 * DIST / (H / 1000)
cam.dof.use_dof = True
cam.dof.focus_distance = DIST - 0.35
cam.dof.aperture_fstop = 1.5
co_ = bpy.data.objects.new('cam', cam)
co_.location = (0, -DIST, 0)
co_.rotation_euler = (math.pi / 2, 0, 0)
sc.collection.objects.link(co_)
sc.camera = co_

r = sc.render
r.engine = 'CYCLES'
r.resolution_x, r.resolution_y = int(W * SCALE), int(H * SCALE)
r.film_transparent = True
r.threads_mode, r.threads = 'FIXED', 24
sc.cycles.samples = SAMPLES
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.cycles.transparent_max_bounces = 24
sc.cycles.sample_clamp_indirect = 4.0
r.use_persistent_data = True
r.image_settings.file_format = 'PNG'
r.image_settings.color_mode = 'RGBA'
sc.view_settings.view_transform = 'AgX'
sc.view_settings.look = 'AgX - High Contrast'

bpy.context.view_layer.update()
meta = {}
for name, info in LAYERS.items():
    meta[name] = {k: v for k, v in info.items() if k != 'objects'}
(OUT / 'layers.json').write_text(json.dumps(meta))

for name, info in LAYERS.items():
    if ONLY and name not in ONLY:
        continue
    for other, i in LAYERS.items():
        for o in i['objects']:
            o.visible_camera = other == name
    if info.get('opaque'):
        r.use_border = False
    else:
        xs, ys = [], []
        for o in info['objects']:
            for c in o.bound_box:
                v = o.matrix_world @ Vector(c)
                x, y = px_of(v)
                xs.append(x)
                ys.append(y)
        pad = 24
        r.use_border, r.use_crop_to_border = True, False
        r.border_min_x = max(0, (min(xs) - pad) / W)
        r.border_max_x = min(1, (max(xs) + pad) / W)
        r.border_min_y = max(0, 1 - (max(ys) + pad) / H)
        r.border_max_y = min(1, 1 - (min(ys) - pad) / H)
    r.filepath = str(OUT / f'{name}.png')
    if '--crop' in OPT:
        x0, y0, x1, y1 = (float(v) for v in OPT['--crop'].split(':'))
        r.use_border, r.use_crop_to_border = True, True
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H
    r.filepath = str(OUT / f'{name}.png')
    bpy.ops.render.render(write_still=True)
    print('LAYER', name, flush=True)

# -- the light shaft: real mist in a real lamp's way, rendered alone and added on top of what is behind the time
if ONLY is None or 'shaft' in ONLY:
    for o in sc.collection.objects:
        o.hide_render = True
    bg.inputs['Strength'].default_value = 0.0
    for l in list(bg.inputs['Color'].links):
        t = world.node_tree
        t.links.remove(l)
    bg.inputs['Color'].default_value = (0, 0, 0, 1)
    fog = bpy.data.materials.new('fog')
    fog.use_nodes = True
    t = fog.node_tree
    t.nodes.clear()
    out = t.nodes.new('ShaderNodeOutputMaterial')
    pos = t.nodes.new('ShaderNodeNewGeometry').outputs['Position']
    mp = t.nodes.new('ShaderNodeMapping')
    mp.inputs['Scale'].default_value = (1.6, 1.0, 1.0)
    t.links.new(pos, mp.inputs[0])
    vol = t.nodes.new('ShaderNodeVolumePrincipled')
    vol.inputs['Anisotropy'].default_value = 0.35
    vol.inputs['Color'].default_value = (0.9, 0.93, 0.82, 1)
    thick = ramp(t, noise_tex(t, mp.outputs[0], 2.6, 5.0), [(0.38, (0.03,) * 3), (0.72, (0.5,) * 3)])
    t.links.new(thick, vol.inputs['Density'])
    t.links.new(vol.outputs[0], out.inputs['Volume'])
    me = bpy.data.meshes.new('fog')
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(fog)
    box = bpy.data.objects.new('fog', me)
    box.scale, box.location = (3.2, 0.9, 3.4), (0, 0.6, 0.1)
    sc.collection.objects.link(box)

    def lamp(px, py, to, power, angle, blend):
        l = bpy.data.lights.new('beam', 'SPOT')
        l.energy, l.color, l.spot_size, l.spot_blend, l.shadow_soft_size = power, (1.0, 0.91, 0.62), math.radians(angle), blend, 0.04
        o = bpy.data.objects.new('beam', l)
        o.location = P(px, py, 0.75)
        o.rotation_euler = (P(*to, 0.55) - o.location).normalized().to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(o)
    lamp(800, -520, (380, 1150), 1100, 16, 0.85)
    lamp(690, -520, (590, 1000), 170, 5, 0.6)
    sc.view_settings.look = 'None'
    r.use_border = False
    r.resolution_x, r.resolution_y = int(W * 0.5), int(H * 0.5)
    sc.cycles.volume_step_rate = 0.5
    r.film_transparent = False
    r.filepath = str(OUT / 'shaft.png')
    bpy.ops.render.render(write_still=True)
    print('LAYER shaft', flush=True)
