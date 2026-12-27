"""Models and path traces Filings' art: iron filings standing on black paper (tools/filings_pack.py packs it).

    blender -b --factory-startup -t 24 -P tools/filings_scene.py -- OUT [name ...]

Names are d0..d9, colon and ground; without any, all of them. Every grain is geometry: jagged, flat faceted slivers of
dark steel, chained along a field. One unit is 100 art px at the figures' plane; art (540, 900) is where that plane meets
the paper under the middle of the window (a 1080 x 2340 one)."""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import filings_layout as L  # noqa: E402

ARGS = sys.argv[sys.argv.index('--') + 1:]
OUT, ONLY = ARGS[0], ARGS[1:]
os.makedirs(OUT, exist_ok=True)
SUPER = 2
SAMPLES = int(os.environ.get('SAMPLES', '48'))

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


# ---- grains ----

def icosahedron():
    p = (1 + 5 ** 0.5) / 2
    v = np.array([(-1, p, 0), (1, p, 0), (-1, -p, 0), (1, -p, 0), (0, -1, p), (0, 1, p), (0, -1, -p), (0, 1, -p),
                  (p, 0, -1), (p, 0, 1), (-p, 0, -1), (-p, 0, 1)], float)
    v /= np.linalg.norm(v[0])
    f = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2),
                  (10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11),
                  (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    return v, f


class Grains:
    """Every grain of one picture, as one mesh: place, long axis, thickness, length, the order it arrives in (or how far
    along its trail), and its trail."""

    def __init__(self):
        self.p, self.d, self.r, self.long, self.order, self.mark = [], [], [], [], [], []

    def add(self, p, d, r, long, order, mark=0):
        self.p.append(p)
        self.d.append(d)
        self.r.append(r)
        self.long.append(long)
        self.order.append(order)
        self.mark.append(mark)

    def build(self, name, rng, material):
        base, faces = icosahedron()
        n = len(self.p)
        p = np.array(self.p)
        d = np.array(self.d)
        d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9
        r = np.array(self.r)
        long = np.array(self.long)
        side = np.cross(d, np.where(np.abs(d[:, 2:]) < 0.9, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)))
        side /= np.linalg.norm(side, axis=1)[:, None]
        other = np.cross(d, side)
        # jagged: every grain's corners pushed in and out on their own
        v = base[None] * (1.0 + rng.uniform(-0.55, 0.55, (n, 12, 1)))
        turn = rng.uniform(0, math.tau, n)
        a = side * np.cos(turn)[:, None] + other * np.sin(turn)[:, None]
        b = np.cross(d, a)
        flat = rng.uniform(0.45, 1.0, n)
        v = (v[..., 0:1] * (a * r[:, None])[:, None] + v[..., 1:2] * (b * (r * flat)[:, None])[:, None]
             + v[..., 2:3] * (d * (r * long)[:, None])[:, None]) + p[:, None]
        me = bpy.data.meshes.new(name)
        me.vertices.add(n * 12)
        me.vertices.foreach_set('co', v.reshape(-1).astype(np.float32))
        idx = (faces[None] + (np.arange(n) * 12)[:, None, None]).reshape(-1)
        me.loops.add(len(idx))
        me.loops.foreach_set('vertex_index', idx.astype(np.int32))
        me.polygons.add(n * 20)
        me.polygons.foreach_set('loop_start', np.arange(n * 20, dtype=np.int32) * 3)
        me.update()
        for key, value in (('order', self.order), ('rnd', rng.random(n)), ('mark', self.mark)):
            at = me.attributes.new(key, 'FLOAT', 'POINT')
            at.data.foreach_set('value', np.repeat(np.asarray(value, np.float32), 12))
        me.materials.append(material)
        ob = bpy.data.objects.new(name, me)
        scene.collection.objects.link(ob)
        return ob


# ---- materials ----

def nodes_of(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m, m.node_tree.nodes, m.node_tree.links


def attribute(nodes, name):
    a = nodes.new('ShaderNodeAttribute')
    a.attribute_name = name
    return a.outputs['Fac']


def steel():
    """Dark, rough iron; a few facets in a hundred are clean enough to throw a hard spark."""
    m, nodes, links = nodes_of('steel')
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Metallic'].default_value = 0.85
    rnd = attribute(nodes, 'rnd')
    colour = nodes.new('ShaderNodeValToRGB')
    colour.color_ramp.interpolation = 'LINEAR'
    e = colour.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.020, 0.017, 0.015, 1)
    e[1].position, e[1].color = 0.6, (0.11, 0.104, 0.098, 1)
    for at, c in ((0.93, (0.55, 0.52, 0.48, 1)), (0.975, (0.9, 0.89, 0.86, 1))):
        k = e.new(at)
        k.color = c
    links.new(rnd, colour.inputs['Fac'])
    links.new(colour.outputs['Color'], bsdf.inputs['Base Color'])
    rough = nodes.new('ShaderNodeMapRange')
    rough.inputs['From Min'].default_value = 0.9
    rough.inputs['From Max'].default_value = 1.0
    rough.inputs['To Min'].default_value = 0.46
    rough.inputs['To Max'].default_value = 0.14
    links.new(rnd, rough.inputs['Value'])
    links.new(rough.outputs['Result'], bsdf.inputs['Roughness'])
    return m


def data_material():
    """The order and the trail as plain emitted light, for the data pass."""
    m, nodes, links = nodes_of('data')
    nodes.remove(nodes['Principled BSDF'])
    out = nodes['Material Output']
    join = nodes.new('ShaderNodeCombineColor')
    links.new(attribute(nodes, 'order'), join.inputs['Red'])
    links.new(attribute(nodes, 'mark'), join.inputs['Green'])
    join.inputs['Blue'].default_value = 1.0
    e = nodes.new('ShaderNodeEmission')
    links.new(join.outputs['Color'], e.inputs['Color'])
    links.new(e.outputs['Emission'], out.inputs['Surface'])
    return m


def paper():
    m, nodes, links = nodes_of('paper')
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = (0.006, 0.0055, 0.005, 1)
    bsdf.inputs['Roughness'].default_value = 0.75
    bsdf.inputs['Specular IOR Level'].default_value = 0.06
    coord = nodes.new('ShaderNodeNewGeometry')
    fibre = nodes.new('ShaderNodeTexNoise')
    fibre.inputs['Scale'].default_value = 22.0
    fibre.inputs['Detail'].default_value = 6.0
    links.new(coord.outputs['Position'], fibre.inputs['Vector'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.35
    bump.inputs['Distance'].default_value = 0.05
    links.new(fibre.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m


def disc_metal():
    """The magnet: worn steel, scratched, its edge knocked about."""
    m, nodes, links = nodes_of('disc')
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Metallic'].default_value = 1.0
    coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = 3.0
    noise.inputs['Detail'].default_value = 9.0
    noise.inputs['Roughness'].default_value = 0.7
    links.new(coord.outputs['Object'], noise.inputs['Vector'])
    colour = nodes.new('ShaderNodeValToRGB')
    e = colour.color_ramp.elements
    e[0].position, e[0].color = 0.35, (0.22, 0.17, 0.13, 1)
    e[1].position, e[1].color = 0.68, (0.68, 0.64, 0.58, 1)
    links.new(noise.outputs['Fac'], colour.inputs['Fac'])
    links.new(colour.outputs['Color'], bsdf.inputs['Base Color'])
    rough = nodes.new('ShaderNodeMapRange')
    rough.inputs['To Min'].default_value = 0.55
    rough.inputs['To Max'].default_value = 0.22
    links.new(noise.outputs['Fac'], rough.inputs['Value'])
    links.new(rough.outputs['Result'], bsdf.inputs['Roughness'])
    scratch = nodes.new('ShaderNodeTexNoise')
    scratch.inputs['Scale'].default_value = 4.0
    scratch.inputs['Detail'].default_value = 4.0
    stretch = nodes.new('ShaderNodeMapping')
    stretch.inputs['Scale'].default_value = (1.0, 14.0, 14.0)
    links.new(coord.outputs['Object'], stretch.inputs['Vector'])
    links.new(stretch.outputs['Vector'], scratch.inputs['Vector'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.25
    bump.inputs['Distance'].default_value = 0.03
    links.new(scratch.outputs['Fac'], bump.inputs['Height'])
    links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
    return m


STEEL, DATA = steel(), data_material()


# ---- a figure ----

def noise3(rng):
    v = rng.normal(0, 1, 3)
    return v / np.linalg.norm(v)


def samples(lines, step=0.02):
    """Points along the strokes with their tangents."""
    pts, tan = [], []
    for line in lines:
        if len(line) == 1:
            pts.append(np.array((line[0][0], 0.0, line[0][1])))
            tan.append(np.zeros(3))
            continue
        for a, b in zip(line, line[1:]):
            a, b = np.array((a[0], 0.0, a[1])), np.array((b[0], 0.0, b[1]))
            long = np.linalg.norm(b - a)
            for i in range(max(int(long / step), 1)):
                pts.append(a + (b - a) * i / max(int(long / step), 1))
                tan.append((b - a) / long)
        pts.append(b)
        tan.append((b - a) / long)
    return np.array(pts), np.array(tan)


def poles(lines):
    """Charges where the strokes end (a closed one gets a pair across it): what bends the bristles together."""
    out = []
    sign = 1.0
    for line in lines:
        a, b = np.array((line[0][0], 0.0, line[0][1])), np.array((line[-1][0], 0.0, line[-1][1]))
        if len(line) > 1 and np.linalg.norm(a - b) < 0.1:
            top = max(line, key=lambda q: q[1])
            low = min(line, key=lambda q: q[1])
            a, b = np.array((top[0], 0.0, top[1])), np.array((low[0], 0.0, low[1]))
        out += [(a, sign), (b, -sign)]
        sign = -sign
    return out


def field(p, charges):
    b = np.zeros(3)
    for at, q in charges:
        r = p - at
        b += q * r / (np.linalg.norm(r) ** 3 + 0.05)
    return b / (np.linalg.norm(b) + 1e-9)


def figure(lines, core, rng, ball=False):
    g = Grains()
    pts, tan = samples(lines)
    charges = poles(lines)
    top = 4.2

    def outward(i):
        n = noise3(rng)
        t = tan[i]
        n -= t * np.dot(n, t)
        return n / (np.linalg.norm(n) + 1e-9)

    def keep(p, d, r, long, order):
        if p[2] < r:
            p = np.array((p[0], p[1], r * rng.uniform(0.5, 1.5)))
        g.add(p, d, r, long, order)

    def order(z, out):
        return float(np.clip(0.70 * z / top + 0.30 * out + rng.uniform(-0.04, 0.04), 0.01, 1.0))

    length = len(pts) * 0.02 if not ball else 1.25 * len(lines)
    # the dense body: grains packed round the stroke, most near its skin
    for _ in range(int(length * 2100)):
        i = rng.integers(len(pts))
        n = outward(i)
        deep = rng.random() ** 0.35
        p = pts[i] + n * core * deep + noise3(rng) * 0.02
        d = n * 0.6 + field(p, charges) * 0.8 + noise3(rng) * 0.6
        keep(p, d, rng.uniform(0.014, 0.027), rng.uniform(1.0, 2.6), order(p[2], 0.2 * deep))
    # the bristles: spikes of several chains from one place, leaving the skin and drawn together along the field
    for _ in range(int(length * 90)):
        i = rng.integers(len(pts))
        n = outward(i)
        base = pts[i] + n * core * rng.uniform(0.65, 0.92)
        b = field(base, charges)
        b = b if np.dot(b, n) > 0 else -b
        lean = n * 1.0 + b * 0.6 + np.array((0, 0, 0.55)) + noise3(rng) * 0.22
        lean /= np.linalg.norm(lean)
        reach = 0.07 + 0.24 * rng.random() ** 1.8 + (0.18 if rng.random() < 0.04 else 0.0)
        reach *= 1.0 + 0.35 * np.clip((base[2] - 2.6) / 1.2, 0.0, 1.0)
        reach *= 0.6 if ball else 1.0
        # at the foot they lie out along the paper
        low = np.clip((0.55 - base[2]) / 0.55, 0.0, 1.0)
        reach *= 1.0 + 0.6 * low
        tip = base + lean * reach
        for _ in range(int(rng.integers(2, 6))):
            p = base + noise3(rng) * 0.045
            long = reach * rng.uniform(0.6, 1.08)
            gone = 0.0
            thick = rng.uniform(0.013, 0.021)
            d = lean.copy()
            while gone < long:
                out = gone / long
                r = thick * (1.0 - 0.6 * out) * rng.uniform(0.75, 1.25)
                keep(p.copy(), d + noise3(rng) * 0.25, r, rng.uniform(1.8, 3.4), order(p[2], 0.35 + 0.65 * out))
                step = r * 2.4
                to = tip - p
                d = d * 0.7 + to / (np.linalg.norm(to) + 1e-9) * 0.3 + noise3(rng) * 0.13 + np.array((0, 0, -0.30 * low))
                d /= np.linalg.norm(d)
                p = p + d * step
                gone += step
    # the heap at each foot, running out onto the paper
    feet = []
    for line in lines:
        for x, z in line:
            if z < 0.55 and all(abs(x - f) > 0.45 for f in feet):
                feet.append(x)
    for x in feet:
        for _ in range(1300):
            a = rng.uniform(0, math.tau)
            far = abs(rng.normal(0, 0.24))
            high = abs(rng.normal(0, 0.16)) * math.exp(-far * far / 0.12) * 1.6
            p = np.array((x + math.cos(a) * far * 1.15, math.sin(a) * far * 0.8, high + 0.02))
            d = np.array((math.cos(a), math.sin(a), 0.25 + 2.0 * high)) + noise3(rng) * 0.5
            keep(p, d, rng.uniform(0.012, 0.024), rng.uniform(1.2, 2.8), float(rng.uniform(0.01, 0.08)))
    return g


# ---- the paper ----

def trail_lines(rng):
    """Field lines over the paper from each figure's foot, as polylines of (x, y): y negative towards the eye."""
    charges = [(np.array((x, 0.0)), 1.0) for x in L.FEET]
    charges += [(np.array((L.DISC[0], L.DISC[1])), -0.8)]

    def flow(p):
        b = np.zeros(2)
        for at, q in charges:
            r = p - at
            b += q * r / (r @ r + 0.15) ** 1.4
        return b / (np.linalg.norm(b) + 1e-9)

    lines = []
    for x in L.FEET:
        for k in range(21):
            a = math.pi * (0.98 + 1.04 * (k + rng.uniform(0.1, 0.9)) / 21.0)
            p = np.array((x + 0.45 * math.cos(a), 0.3 * math.sin(a)))
            line = [p.copy()]
            long = int(rng.uniform(40, 200))
            for n in range(long):
                v = flow(p)
                v = v + np.array((0.62, -0.42)) * min(n / 45.0, 1.0)
                p = p + 0.05 * v / np.linalg.norm(v)
                if p[1] > 0.15 or p[1] < -11.0 or abs(p[0]) > 6.5:
                    break
                line.append(p.copy())
            if len(line) > 14:
                lines.append(np.array(line))
    return lines


def pulse_order(lines):
    """Eight long lines spread over the front, first: the ones an agent's pulse runs along."""
    def reach(line):
        return float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum())

    chosen = []
    for want in (-3.6, 1.3, -1.2, 3.1, -2.4, 0.2, 2.2, -4.4):
        best = min((i for i in range(len(lines)) if i not in chosen),
                   key=lambda i: abs(lines[i][min(len(lines[i]) - 1, 45), 0] - want) - 0.12 * min(reach(lines[i]), 9.0))
        chosen.append(best)
    return [lines[i] for i in chosen] + [line for i, line in enumerate(lines) if i not in chosen]


def paper_grains(rng):
    g = Grains()
    lines = pulse_order(trail_lines(rng))
    for n, line in enumerate(lines):
        total = max(float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum()), 0.1)
        gone = 0.0
        mark = float(n + 1) / 255.0 if n < 8 else 9.0 / 255.0
        strength = 0.9 if n < 8 else rng.uniform(0.15, 0.7)
        for a, b in zip(line, line[1:]):
            t = (b - a) / (np.linalg.norm(b - a) + 1e-9)
            across = np.array((-t[1], t[0]))
            s = gone / total
            # heaped near the foot, thinning and breaking up further out
            here = strength * (0.35 + 2.4 * math.exp(-gone / 1.3))
            here *= 0.75 + 0.25 * math.sin(gone * 4.3 + n * 2.1) * math.sin(gone * 1.9 + n)
            for _ in range(rng.poisson(here * 6.0)):
                q = a + (b - a) * rng.random() + across * rng.normal(0, 0.007 + 0.010 * here)
                r = rng.uniform(0.008, 0.015) * (1.0 + 0.6 * math.exp(-gone / 0.8))
                up = max(rng.normal(0.05, 0.12), 0.0) * math.exp(-gone / 0.7)
                d = (t[0] + rng.normal(0, 0.10), t[1] + rng.normal(0, 0.10), up * 4.0)
                g.add((q[0], q[1], r * 0.7 + up * 0.5), d, r, rng.uniform(3.5, 7.0), min(s, 1.0), mark)
            gone += float(np.linalg.norm(b - a))
    # strays all over the sheet
    for _ in range(11000):
        x, y = rng.uniform(-6.0, 6.0), -11.0 * rng.random() ** 1.7 + 0.6
        r = rng.uniform(0.004, 0.011)
        g.add((x, y, r), (rng.normal(), rng.normal(), 0.0), r, rng.uniform(1.0, 3.0), 0.0, 10.0 / 255.0)
    # the three small tufts, each on a magnet of its own under the sheet: the ones that glow for an ask
    for x, y, size in L.TUFTS:
        for _ in range(int(200 * size / 0.3)):
            a = rng.uniform(0, math.tau)
            up = rng.random()
            d = np.array((math.cos(a) * (1.0 - 0.6 * up), math.sin(a) * (1.0 - 0.6 * up), up * 1.3 + 0.15))
            d /= np.linalg.norm(d)
            p = np.array((x, y, 0.02)) + np.array((d[0], d[1], 0)) * size * 0.15
            long = size * rng.uniform(0.45, 1.0)
            gone = 0.0
            while gone < long:
                r = 0.030 * (1.0 - 0.65 * gone / long)
                g.add(p.copy(), d + noise3(rng) * 0.3, r, rng.uniform(1.6, 2.8), 0.0, 1.0)
                p = p + d * r * 2.2
                gone += r * 2.2
    return g


def disc():
    """The worn disc magnet Bloody stands on."""
    x, y, radius, high = L.DISC
    bev = 0.07
    profile = [(0.001, 0.0), (radius - bev, 0.0), (radius, bev), (radius, high - bev), (radius - bev, high),
               (radius * 0.55, high + 0.005), (0.001, high)]
    n = 96
    rng = np.random.default_rng(7)
    verts, faces = [], []
    for k in range(n):
        a = math.tau * k / n
        for r, z in profile:
            knock = 1.0 + rng.normal(0, 0.004)
            verts.append((x + r * knock * math.cos(a), y + r * knock * math.sin(a), z))
    m = len(profile)
    for k in range(n):
        for i in range(m - 1):
            a, b = k * m + i, ((k + 1) % n) * m + i
            faces.append((a, b, b + 1, a + 1))
    me = bpy.data.meshes.new('disc')
    me.from_pydata(verts, [], faces)
    me.materials.append(disc_metal())
    ob = bpy.data.objects.new('disc', me)
    scene.collection.objects.link(ob)
    return ob


# ---- camera, lamps, renders ----

cam = bpy.data.cameras.new('cam')
camera = bpy.data.objects.new('cam', cam)
scene.collection.objects.link(camera)
scene.camera = camera
PITCH = math.radians(L.PITCH)
camera.location = Vector((0, -math.cos(PITCH), math.sin(PITCH))) * L.DISTANCE
camera.rotation_euler = (math.radians(90) - PITCH, 0, 0)
cam.sensor_fit = 'HORIZONTAL'
cam.sensor_width = 36.0
cam.dof.use_dof = True
cam.dof.focus_distance = L.DISTANCE


def frame(u0, v0, w, h, stop):
    cam.lens = 36.0 * L.DISTANCE * 100.0 / w
    cam.shift_x = (u0 + w / 2 - 540.0) / w
    cam.shift_y = -(v0 + h / 2 - 900.0) / w
    # the aperture as a length (one unit is 100 px), so that every framing blurs alike
    cam.dof.aperture_fstop = cam.lens / 1000.0 * 1.0 / stop if stop else 1.0
    cam.dof.use_dof = stop > 0
    scene.render.resolution_x = int(w * SUPER)
    scene.render.resolution_y = int(h * SUPER)


def sun(name, towards, colour, strength, angle):
    l = bpy.data.lights.new(name, 'SUN')
    l.color, l.energy, l.angle = colour, strength, math.radians(angle)
    ob = bpy.data.objects.new(name, l)
    scene.collection.objects.link(ob)
    ob.rotation_euler = Vector(towards).to_track_quat('Z', 'Y').to_euler()
    return ob


def area(name, pos, aim, size, colour, power):
    l = bpy.data.lights.new(name, 'AREA')
    l.size, l.color, l.energy = size, colour, power
    ob = bpy.data.objects.new(name, l)
    scene.collection.objects.link(ob)
    ob.location = pos
    ob.rotation_euler = (Vector(aim) - Vector(pos)).to_track_quat('-Z', 'Y').to_euler()
    return ob


WARM = (1.0, 0.76, 0.52)
world = bpy.data.worlds.new('w')
scene.world = world
world.use_nodes = True
background = world.node_tree.nodes['Background']
background.inputs['Color'].default_value = (0.5, 0.48, 0.46, 1)

scene.render.engine = 'CYCLES'
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.max_bounces = 6
scene.cycles.sample_clamp_indirect = 4.0
scene.render.threads_mode = 'FIXED'
scene.render.threads = 24
scene.render.film_transparent = True
scene.view_settings.view_transform = 'Standard'
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.image_settings.color_depth = '32'


def render(name, data=False):
    scene.cycles.samples = 12 if data else SAMPLES
    scene.cycles.use_denoising = False
    path = os.path.join(OUT, name + '.exr')
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path)
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)[::-1]
    # sampled twice as fine and averaged: sharper than a denoiser, which wipes out grains
    a = a.reshape(h // SUPER, SUPER, w // SUPER, SUPER, 4).mean((1, 3))
    np.save(os.path.join(OUT, name + '.npy'), a.astype(np.float16))
    bpy.data.images.remove(img)
    os.remove(path)
    print('DONE', name, flush=True)


def clear():
    for ob in list(scene.collection.objects):
        if ob != camera:
            bpy.data.objects.remove(ob)


def floor(material, catcher):
    bpy.ops.mesh.primitive_plane_add(size=60.0, location=(0, -10, 0))
    ob = bpy.context.object
    ob.data.materials.append(material)
    ob.is_shadow_catcher = catcher
    return ob


def shoot_figure(name, lines, ball):
    clear()
    rng = np.random.default_rng(100 + (10 if ball else int(name[1:])))
    ob = figure(lines, L.CORE * (1.3 if ball else 1.0), rng, ball).build(name, rng, STEEL)
    frame(540 - L.CELL_W / 2, L.CELL_TOP, L.CELL_W, L.CELL_H, L.STOP)
    catch = floor(paper(), True)
    background.inputs['Strength'].default_value = 0.06
    fill = sun('fill', (0.15, -1.0, 0.45), (0.85, 0.86, 0.9), 0.35, 30)
    rim = sun('rim', (-0.75, 0.55, 0.5), (1.0, 0.82, 0.6), 3.5, 6)
    # the low warm lamp at the left, and the same a little further round: tilting turns from one to the other
    for tag, towards in (('a', (-1.0, -0.40, 0.34)), ('b', (-0.85, -0.85, 0.52))):
        key = sun('key', towards, WARM, 11.0, 4)
        render(f'{name}_{tag}')
        bpy.data.objects.remove(key)
    catch.hide_render = True
    fill.hide_render = rim.hide_render = True
    ob.data.materials[0] = DATA
    background.inputs['Strength'].default_value = 0.0
    render(f'{name}_t', True)


def shoot_ground():
    clear()
    rng = np.random.default_rng(5)
    grains = paper_grains(rng).build('paper_grains', rng, STEEL)
    sheet = floor(paper(), False)
    magnet = disc()
    frame(0, L.GROUND_TOP, 1080, L.GROUND_H, L.STOP * 0.28)
    background.inputs['Strength'].default_value = 0.01
    sun('rim', (0.5, 0.8, 0.45), (0.82, 0.86, 1.0), 0.25, 8)
    for tag, at in (('a', (-7.5, -1.6, 2.4)), ('b', (-7.0, -4.6, 3.2))):
        key = area('key', at, (-0.6, -2.4, 0.0), 1.1, WARM, 1900.0)
        fill = area('soft', (-3.5, -9.0, 6.0), (0.0, -2.5, 0.0), 6.0, (1.0, 0.86, 0.72), 190.0)
        render(f'ground_{tag}')
        bpy.data.objects.remove(key)
        bpy.data.objects.remove(fill)
    # the data: how far along its line each grain is, and which line it is; the paper and the disc hide, unseen
    magnet.hide_render = True
    sheet.hide_render = True
    grains.data.materials[0] = DATA
    background.inputs['Strength'].default_value = 0.0
    render('ground_t', True)


for n in range(10):
    if not ONLY or f'd{n}' in ONLY:
        shoot_figure(f'd{n}', L.strokes(n), False)
if not ONLY or 'colon' in ONLY:
    shoot_figure('d10', L.colon(), True)
if not ONLY or 'ground' in ONLY:
    shoot_ground()
