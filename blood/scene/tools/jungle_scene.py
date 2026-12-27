"""Jungle's scene: rainforest after rain, built in Blender from CC0 scans and modelled leaves, rendered one layer at a time.

    blender -b --factory-startup -P tools/jungle_scene.py -- ASSETS OUT [--only a,b] [--scale 0.5] [--samples 48]

Every place is said in art pixels of a 1080 x 2340 phone, y down, and a depth: 0 is the plane the time stands in,
positive is farther. ASSETS comes from tools/jungle_assets.py. OUT gets <layer>.png (straight alpha) and layers.json."""
import bpy, bmesh, sys, math, random, json
from pathlib import Path
from mathutils import Vector, Matrix, noise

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
STEM = simple('stem', (0.012, 0.020, 0.004), 0.3)

# ---------------------------------------------------------------- leaves


def shape_half(kind, t):
    """Half width over length at t 0 (stalk) .. 1 (tip)."""
    if kind == 'ovate':  # broad, with a drip tip
        base = math.sin(math.pi * min(t / 0.93, 1.0) ** 0.72) ** 0.9 if t < 0.93 else 0.0
        return base * (1 - 0.35 * max(t - 0.55, 0) / 0.45) + 0.10 * max(0.0, 1 - abs(t - 0.9) / 0.1) * (1 - t) * 6
    if kind == 'lance':
        return math.sin(math.pi * t ** 0.8) ** 0.85 * (1 - 0.3 * t)
    if kind == 'monstera':
        return math.sin(math.pi * min(t * 0.9 + 0.07, 1.0) ** 0.75) ** 0.6 * (1 - 0.25 * t ** 3) if t < 0.995 else 0.0
    return math.sin(math.pi * t) ** 0.8


def leaf(base, tip, width, strip, kind='ovate', fold=0.18, curl=0.10, wave=0.05, twist=0.0, holes=0, slits=0, seed=0,
         drops=14, tipdrop=True, stalk=0, mat=None, nu=110, nv=72, drop_px=(3.0, 9.0)):
    """One leaf from base (px, py, d) to tip; `width` px across at its widest."""
    rng = random.Random(seed)
    b, e = P(*base), P(*tip)
    axis = e - b
    L = axis.length
    a = axis.normalized()
    view = (b + e) / 2 - Vector((0, -DIST, 0))
    side = a.cross(view).normalized()
    nrm = side.cross(a).normalized()
    if nrm.y > 0:
        nrm.negate()
    half = S(width, (base[2] + tip[2]) / 2) / 2
    cut_slits = [(0.2 + 0.62 * (i // 2) / max(slits // 2, 1) + rng.uniform(0, 0.08), (-1, 1)[i % 2], rng.uniform(0.45, 0.74), rng.uniform(0.022, 0.04)) for i in range(slits)]
    cut_holes = []
    for _ in range(holes):
        cut_holes.append((rng.uniform(0.18, 0.75), rng.choice((-1, 1)) * rng.uniform(0.14, 0.45), rng.uniform(0.028, 0.065), rng.uniform(0.06, 0.15)))

    def at(t, s):
        h = shape_half(kind, t)
        hw = half * h * (1 + 0.035 * noise.noise(Vector((t * 9, s * 2, seed))))
        p = b + a * (t * L) + side * (s * hw)
        lift = fold * half * abs(s) ** 1.3 * h
        lift += curl * L * (-math.sin(math.pi * t) * 0.6 + (t ** 3) * 1.1)
        lift += wave * half * s * s * math.sin(t * 17 + seed + (2.0 if s > 0 else 0.0))
        lift += 0.16 * half * noise.noise(Vector((t * 3.3, s * 1.7, seed * 3.1)))
        lift -= 0.045 * half * math.exp(-(s / 0.06) ** 2)
        lift += 0.022 * half * math.sin((t * 9 - abs(s) ** 1.35 * 3.2) * 2 * math.pi) * min(abs(s) * 4, 1)
        lift += twist * half * s * (t - 0.4)
        return p + nrm * lift

    def gone(t, s):
        for st, sg, depth, w in cut_slits:
            if s * sg > 1 - depth and abs(t - (st + (abs(s) - 0.3) * 0.30)) < w * (0.3 + 1.8 * max(0, abs(s) - (1 - depth))):
                return True
        for ht, hs, rt, rs in cut_holes:
            n = 0.25 * noise.noise(Vector((t * 40, s * 14, seed)))
            if ((t - ht - (s - hs) * 0.12) / rt) ** 2 + ((s - hs) / rs) ** 2 < 1 + n:
                return True
        # nibbles
        if abs(s) > 0.93 and noise.noise(Vector((t * 7, (s > 0) * 7.0, seed * 1.7))) > 0.62:
            return True
        return False

    verts, st, uvs = [], [], []
    for i in range(nu + 1):
        t = i / nu
        for j in range(nv + 1):
            s = j / nv * 2 - 1
            verts.append(at(t, s))
            st.append((t, s, 0))
            uvs.append((0.04 + 0.9 * t, 0.5 + 0.47 * s))
    faces, keep = [], set()
    for i in range(nu):
        for j in range(nv):
            if not gone((i + 0.5) / nu, (j + 0.5) / nv * 2 - 1):
                q = i * (nv + 1) + j
                faces.append((q, q + nv + 1, q + nv + 2, q + 1))
                keep.add((i, j))
    me = bpy.data.meshes.new('leaf')
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new()
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    attr = me.attributes.new('st', 'FLOAT_VECTOR', 'POINT')
    attr.data.foreach_set('vector', [c for v in st for c in v])
    edge = []
    for i in range(nu + 1):
        for j in range(nv + 1):
            near = 0.0
            for r in (1, 3):
                if any(0 <= i + di < nu and 0 <= j + dj < nv and (i + di, j + dj) not in keep for di in (-r, 0, r) for dj in (-r, 0, r)):
                    near = max(near, 1.0 if r == 1 else 0.5)
            if j < 3 or j > nv - 3:
                near = max(near, 0.55)
            edge.append(near)
    me.attributes.new('edge', 'FLOAT', 'POINT').data.foreach_set('value', edge)
    me.materials.append(mat or leaf_material(strip))
    o = put(bpy.data.objects.new('leaf', me))
    if stalk:
        stem([b - a * S(stalk) * 1.0 + nrm * -S(20), b - a * S(stalk) * 0.45, b + a * S(3)], S(width * 0.018 + 2))
    # midrib stands proud underneath and over
    stem([at(t / 12, 0) + nrm * S(1.0) for t in range(12)], S(width * 0.006 + 1.0), taper=0.15, mat=leaf_material(strip, 1.1, through=0.3, key=('rib', strip)))
    # water standing on it
    for _ in range(drops * 2 // 3):
        t, s = rng.uniform(0.08, 0.92), rng.uniform(-0.85, 0.85)
        if gone(t, s) or gone(t + 0.02, s) or gone(t - 0.02, s):
            continue
        p = at(t, s)
        r = S(rng.uniform(*drop_px) if rng.random() > 0.08 else drop_px[1] * 1.5, p.y)
        du, dv = at(t + 0.01, s) - p, at(t, s + 0.02) - p
        n = du.cross(dv).normalized()
        if n.dot(Vector((0, -DIST, 0)) - p) < 0:
            n.negate()
        drop(p + n * r * 0.35, r, n)
    if tipdrop:
        low = max((at(0.985, 0), at(0.9, 0.9), at(0.9, -0.9)), key=lambda v: -v.z)
        hanging(low, S(rng.uniform(6.0, 9.0), low.y))
    return o


def sphere_mesh():
    if 'ball' in bpy.data.meshes:
        return bpy.data.meshes['ball']
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
    me = bpy.data.meshes.new('ball')
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(WATER)
    return me


def glint(p, r):
    o = put(bpy.data.objects.new('glint', glint_mesh()))
    o.location = p
    o.scale = (r, r, r)


def glint_mesh():
    if 'glint' in bpy.data.meshes:
        return bpy.data.meshes['glint']
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    me = bpy.data.meshes.new('glint')
    bm.to_mesh(me)
    bm.free()
    m = simple('glint', (1, 1, 1), 0.3)
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Emission Color'].default_value = (0.85, 0.95, 0.9, 1)
    p.inputs['Emission Strength'].default_value = 1.6
    me.materials.append(m)
    return me


def drop(p, r, n):
    if random.random() < 0.45:
        glint(p + n * r * 0.55 + Vector((-0.28 * r, 0, 0.38 * r)), r * random.uniform(0.06, 0.14))
    o = put(bpy.data.objects.new('drop', sphere_mesh()))
    o.location = p
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = n.to_track_quat('Z', 'Y')
    o.scale = (r, r, r * 0.55)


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
    glint(o.location + Vector((-0.3 * r, -r, -0.15 * r)), r * 0.14)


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


def pinnate(base, tip, reach, strip, droop=0.12, n=15, seed=1, mat=None, lean=0.55):
    rng = random.Random(seed)
    b, e = Vector((base[0], base[1])), Vector((tip[0], tip[1]))
    d = e - b
    along = d.normalized()
    across = Vector((-along.y, along.x))

    def spine(t):
        q = b + d * t
        q.y -= droop * d.length * math.sin(math.pi * t) * 0.6
        return (q.x, q.y, base[2] + (tip[2] - base[2]) * t)

    stem([P(*spine(i / 10)) for i in range(11)], S(reach * 0.022), taper=0.2)
    for i in range(n):
        t = 0.05 + 0.93 * i / n
        ln = reach * (0.35 + 0.65 * math.sin(math.pi * min(t * 0.85 + 0.12, 1)) ) * (1 - 0.55 * t ** 3) * rng.uniform(0.85, 1.1)
        for side in (-1, 1):
            x, y, z = spine(t + (0.012 if side > 0 else 0))
            v = across * side * (1 - lean * 0.4) + along * lean
            v.normalize()
            end = (x + v.x * ln, y + v.y * ln + ln * 0.22 * rng.uniform(0.5, 1.4), z + rng.uniform(-0.04, 0.04))
            droop_y = ln * 0.10
            u = Vector((end[0] - x, end[1] - y))
            w = Vector((-u.y, u.x)).normalized()
            stem([P(x, y, z), P((x + end[0]) / 2, (y + end[1]) / 2 - droop_y, z), P(*end)], S(1.1), taper=0.2)
            m = 11
            for j in range(m):
                q = (j + 0.6) / (m + 0.5)
                cx, cy = x + u.x * q, y + u.y * q - droop_y * 4 * q * (1 - q)
                sz = ln * 0.2 * (1 - q) ** 0.55 + 3
                for hs in (-1, 1):
                    lv = w * hs + u.normalized() * 0.75
                    lv.normalize()
                    leaf((cx, cy, z), (cx + lv.x * sz, cy + lv.y * sz, z + rng.uniform(-0.02, 0.02)), ln / m * 0.95, strip, kind='lance',
                         seed=seed * 997 + i * 60 + j * 2 + hs, wave=0.1, curl=0.12, fold=0.2, drops=0, tipdrop=False, nu=5, nv=2, mat=mat)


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
         STRIP[rng.choice((0, 4, 6))], seed=100 + i, drops=0, tipdrop=False, nu=14, nv=8)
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
leaf((-70, 930, 1.3), (300, 1070, 1.1), 230, STRIP[4], seed=3, curl=0.16, stalk=80)
leaf((20, 520, 1.7), (240, 420, 1.5), 150, STRIP[0], seed=4, stalk=60)
layer('mid_c', depth=1.0, pivot=(520, 1400), sway=0.6)
leaf((520, 1120, 1.2), (250, 900, 0.9), 240, STRIP[6], seed=5, curl=0.2, stalk=260)
leaf((530, 1100, 1.4), (800, 880, 1.6), 220, STRIP[0], seed=6, curl=0.22, stalk=260)
leaf((540, 1180, 0.9), (690, 1000, 0.6), 170, STRIP[4], seed=7, stalk=200)
layer('mid_r', depth=0.9, pivot=(1100, 700), sway=0.5)
leaf((1150, 940, 0.9), (830, 1010, 0.7), 190, STRIP[0], seed=8, curl=0.18)
pinnate((1140, 300, 1.0), (770, 480, 0.8), 100, STRIP[0], droop=0.15, seed=12)

layer('deep', depth=2.0, pivot=(540, 1600), sway=0.3)
drng = random.Random(77)
for i in range(46):
    d = drng.uniform(1.6, 2.8)
    x, y = drng.uniform(40, 1040), drng.uniform(820, 1420)
    ang = drng.uniform(0.15, 3.0)
    ln = drng.uniform(110, 230)
    leaf((x, y, d), (x + math.cos(ang) * ln, y + math.sin(ang) * ln * 0.55, d + drng.uniform(-0.4, 0.3)), ln * drng.uniform(0.34, 0.5),
         STRIP[drng.choice((0, 4, 6))], seed=700 + i, curl=0.22, fold=0.3, drops=4, tipdrop=False, nu=40, nv=24)

# -- in front: the frame
layer('top_l', depth=-0.7, pivot=(-120, -40), sway=1.0, drip=True)
leaf((-90, 30, -0.6), (350, 500, -0.9), 450, STRIP[0], kind='monstera', holes=7, slits=7, seed=21, curl=0.12, fold=0.22, drops=46, stalk=120)
layer('top_c', depth=-0.35, pivot=(250, -100), sway=0.9, drip=True)
leaf((150, -120, -0.2), (400, 215, -0.5), 220, STRIP[6], seed=22, curl=0.14, drops=24, stalk=140)
leaf((300, -150, 0.3), (485, 100, 0.2), 140, STRIP[4], seed=23, twist=0.4, drops=12)
layer('top_r', depth=-0.8, pivot=(1150, -40), sway=1.0, drip=True)
leaf((1120, -60, -0.6), (760, 400, -1.0), 350, STRIP[4], seed=24, curl=0.13, fold=0.2, wave=0.07, holes=2, drops=40, stalk=120)
layer('right', depth=-0.55, pivot=(1160, 420), sway=1.1, drip=True)
leaf((1170, 390, -0.4), (720, 540, -0.6), 215, STRIP[6], seed=25, curl=0.12, fold=0.25, drops=26, stalk=90)
leaf((1150, 520, -0.7), (985, 800, -0.8), 100, STRIP[0], seed=26, curl=0.2, drops=8, kind='lance')

layer('left', depth=-1.3, pivot=(-140, 1150), sway=0.8, drip=True)
leaf((-120, 1350, -1.4), (70, 830, -1.5), 280, STRIP[6], seed=31, curl=0.15, drops=20)

layer('low_l', depth=-0.6, pivot=(-100, 1000), sway=0.8, drip=True)
leaf((-40, 1010, -0.45), (440, 1420, -0.75), 400, STRIP[0], kind='monstera', holes=5, slits=5, seed=32, curl=0.1, fold=0.14, drops=48, stalk=160)

layer('fern', depth=-0.45, pivot=(-80, 800), sway=1.4)
pinnate((-120, 900, -0.4), (430, 1175, -0.55), 165, STRIP[4], droop=0.22, seed=9, mat=leaf_material(STRIP[4], 0.75, through=0.6, key='fern'))

# the creeper hangs where the colon stands, its leaves between the figures
layer('creeper', depth=-0.3, pivot=(520, -200), sway=0.7, drip=True, hang=True)
VX = 48
vine = [(505, -200), (548, 90), (520, 300), (552, 470), (534, 640), (548, 780), (526, 880), (500, 960)]
vine = [(x + VX, y) for x, y in vine]
stem([P(x, y, -0.3) for x, y in vine], S(3.8), taper=0.45, mat=simple('vine', (0.022, 0.026, 0.006), 0.42))
for i in range(1, 8):
    for j in range(3):
        x, y = vine[i - 1]
        x2, y2 = vine[i]
        q = (j + 0.5) / 3
        leaf((x + (x2 - x) * q, y + (y2 - y) * q, -0.32), (x + (x2 - x) * q + (-1) ** (i + j) * 26, y + (y2 - y) * q + 14, -0.34), 16, STRIP[6], seed=600 + i * 3 + j, drops=0, tipdrop=False, nu=6, nv=4)
stem([P(x + 9 * math.sin(i * 2.1), y, -0.32 + 0.02 * math.cos(i * 2.1)) for i, (x, y) in enumerate(vine[:6])], S(2.0))
heart = A / 'LeafSet010/x/LeafSet010_2K-JPG_Color.jpg'
heart_a = A / 'LeafSet010/x/LeafSet010_2K-JPG_Opacity.jpg'


def card(cell, base, tip, width, seed, drops=6):
    """A scanned heart leaf: cell = (u0, v0, u1, v1) of the atlas, stalk down."""
    rng = random.Random(seed)
    u0, v0, u1, v1 = cell
    b, e = P(*base), P(*tip)
    a = (e - b).normalized()
    side = a.cross((b + e) / 2 - Vector((0, -DIST, 0))).normalized()
    nrm = side.cross(a).normalized()
    if nrm.y > 0:
        nrm.negate()
    L, half = (e - b).length, S(width, base[2]) / 2
    n = 24
    verts, uvs, st, faces = [], [], [], []
    for i in range(n + 1):
        t = i / n
        for j in range(n + 1):
            s = j / n * 2 - 1
            lift = half * (0.3 * abs(s) ** 1.4 - 0.55 * math.sin(math.pi * t) + 0.7 * t ** 3 + 0.25 * s * (t - 0.4) * rng.choice((1, 1.2)))
            verts.append(b + a * t * L + side * s * half + nrm * lift)
            uvs.append((u0 + (u1 - u0) * j / n, v0 + (v1 - v0) * t))
            st.append((max(t * 1.25 - 0.25, 0), s, 0))
    for i in range(n):
        for j in range(n):
            q = i * (n + 1) + j
            faces.append((q, q + n + 1, q + n + 2, q + 1))
    me = bpy.data.meshes.new('card')
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new()
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    me.attributes.new('st', 'FLOAT_VECTOR', 'POINT').data.foreach_set('vector', [c for v in st for c in v])
    me.attributes.new('edge', 'FLOAT', 'POINT').data.foreach_set('value', [0.0] * len(verts))
    me.materials.append(leaf_material(heart, 0.45, through=0.62, rough=0.2, alpha=heart_a, key='heart'))
    put(bpy.data.objects.new('card', me))
    for _ in range(drops):
        t, s = rng.uniform(0.35, 0.8), rng.uniform(-0.5, 0.5)
        r = S(rng.uniform(2.5, 5), base[2])
        drop(b + a * t * L + side * s * half + nrm * half * (0.3 * abs(s) - 0.5 * math.sin(math.pi * t) + 0.7 * t ** 3 + 0.3), r, nrm)


# atlas cells (u0, v0, u1, v1) of LeafSet010, stalk at v0
CELLS = json.loads((A / 'cells.json').read_text())
for i, (bx, by, tx, ty, wd) in enumerate([(578, 325, 530, 482, 132), (600, 470, 652, 560, 96), (582, 640, 542, 730, 80), (593, 760, 628, 858, 70), (563, 915, 510, 996, 66)]):
    stem([P(vine_x, by - 25, -0.3) for vine_x in (bx,)] + [P(bx + (tx - bx) * 0.04, by + 3, -0.32)], S(2.2))
    card(CELLS[i % len(CELLS)], (bx, by, -0.33), (tx, ty, -0.42 - 0.02 * i), wd, 40 + i)
# the big hanging leaf under the last figures
stem([P(588, 800, -0.3), P(660, 850, -0.4), P(725, 868, -0.45)], S(4.0))
leaf((722, 866, -0.45), (800, 1110, -0.55), 150, STRIP[4], seed=27, curl=0.14, fold=0.3, drops=16)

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
    cy = 1455 - 290 * t + 22 * math.sin(t * 7)
    r = (2.3 + 0.8 * t)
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
for tr in mrng.choices(tris, weights=areas, k=8000):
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
    s = S(mrng.uniform(24, 46)) / 0.03 * (0.7 + clump)
    q = tr.normal.to_track_quat('Z', 'Y').to_matrix().to_4x4() @ Matrix.Rotation(mrng.uniform(0, 6.3), 4, 'Z') @ Matrix.Rotation(mrng.uniform(-0.5, 0.5), 4, 'X')
    o.matrix_world = Matrix.Translation(p - tr.normal * S(3)) @ q @ Matrix.Diagonal((s, s, s, 1))
for _ in range(160):
    tr = mrng.choices(tris, weights=areas)[0]
    a, b, c = (me.vertices[i].co for i in tr.vertices)
    p = (a + b + c) / 3 + tr.normal * S(10)
    drop(p, S(mrng.uniform(1.5, 4.5)), tr.normal)
# hanging rootlets and drops under it
for i in range(26):
    t = mrng.uniform(0.05, 0.9)
    x, y = 330 + 860 * t, 1455 - 290 * t + 125
    stem([P(x, y, -0.2), P(x + mrng.uniform(-12, 12), y + mrng.uniform(20, 70), -0.22)], S(1.2), taper=0.2)
    if i % 4 == 0:
        hanging(P(x, y + 25, -0.3), S(5))
leaf((400, 1400, -0.35), (300, 1520, -0.4), 70, STRIP[0], seed=50, drops=4, tipdrop=False)

# ---------------------------------------------------------------- light and camera

world = bpy.data.worlds.new('w')
world.use_nodes = True
t = world.node_tree
tc = t.nodes.new('ShaderNodeTexCoord').outputs['Generated']
bg = t.nodes['Background']
t.links.new(ramp(t, noise_tex(t, tc, 3.5, 3.0), [(0.50, (0.003, 0.006, 0.004)), (0.62, (0.03, 0.05, 0.035)), (0.72, (0.5, 0.62, 0.5))]), bg.inputs['Color'])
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
sun((-0.12, -0.62, -0.78), 4.0, (1.0, 0.93, 0.68), 0.05)
area(-150, -250, 1.0, 45, 0.3, (0.95, 1.0, 0.75), look=(300, 600, -0.6))
area(1230, 100, 0.8, 35, 0.3, (0.95, 1.0, 0.75), look=(800, 600, -0.6))
# wet sheen from the open above and in front
area(850, -500, -2.2, 34, 0.55, (0.80, 0.90, 1.0))
area(-250, 300, -2.0, 6, 0.25, (0.85, 0.95, 0.9))
area(1350, 1100, -1.0, 7, 0.4, (1.0, 0.9, 0.65), look=(700, 1100, 0))
# the shaft itself on the deep forest and the moss
area(620, -350, 2.6, 90, 0.5, (1.0, 0.92, 0.66), look=(520, 1150, 2.4))
area(620, 620, -0.5, 14, 0.2, (1.0, 0.93, 0.7), look=(800, 1250, -0.2))

cam = bpy.data.cameras.new('cam')
cam.sensor_fit = 'VERTICAL'
cam.sensor_height = 36
cam.lens = 36 * DIST / (H / 1000)
cam.dof.use_dof = True
cam.dof.focus_distance = DIST - 0.35
cam.dof.aperture_fstop = 2.4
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
    bpy.ops.render.render(write_still=True)
    print('LAYER', name, flush=True)
