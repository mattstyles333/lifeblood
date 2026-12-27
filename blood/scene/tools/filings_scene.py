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
    e[0].position, e[0].color = 0.0, (0.018, 0.016, 0.0145, 1)
    e[1].position, e[1].color = 0.6, (0.085, 0.080, 0.076, 1)
    for at, c in ((0.94, (0.34, 0.32, 0.30, 1)), (0.985, (0.95, 0.93, 0.90, 1))):
        k = e.new(at)
        k.color = c
    links.new(rnd, colour.inputs['Fac'])
    links.new(colour.outputs['Color'], bsdf.inputs['Base Color'])
    rough = nodes.new('ShaderNodeMapRange')
    rough.inputs['From Min'].default_value = 0.93
    rough.inputs['From Max'].default_value = 1.0
    rough.inputs['To Min'].default_value = 0.52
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
    """The magnet: old steel, dull in patches, scratched every way."""
    m, nodes, links = nodes_of('disc')
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Metallic'].default_value = 0.9
    coord = nodes.new('ShaderNodeTexCoord')

    def noise(scale, stretch=(1.0, 1.0, 1.0), turn=0.0, detail=8.0):
        at = nodes.new('ShaderNodeMapping')
        at.inputs['Rotation'].default_value = (turn * 0.7, turn, turn * 1.3)
        at.inputs['Scale'].default_value = stretch
        links.new(coord.outputs['Object'], at.inputs['Vector'])
        n = nodes.new('ShaderNodeTexNoise')
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = 0.7
        links.new(at.outputs['Vector'], n.inputs['Vector'])
        return n.outputs['Fac']

    def ramp(source, *stops):
        c = nodes.new('ShaderNodeValToRGB')
        e = c.color_ramp.elements
        e[0].position, e[0].color = stops[0]
        e[1].position, e[1].color = stops[1]
        for at, col in stops[2:]:
            e.new(at).color = col
        links.new(source, c.inputs['Fac'])
        return c.outputs['Color']

    def add(a, b):
        n = nodes.new('ShaderNodeMath')
        n.operation = 'MAXIMUM'
        links.new(a, n.inputs[0])
        links.new(b, n.inputs[1])
        return n.outputs['Value']

    patches = noise(2.6)
    colour = ramp(patches, (0.38, (0.035, 0.025, 0.018, 1)), (0.50, (0.16, 0.13, 0.10, 1)),
                  (0.66, (0.40, 0.36, 0.31, 1)))
    # thin bright scratches: the middle of a stretched noise, three ways round
    lines = None
    for turn in (0.2, 1.25, 2.3):
        one = ramp(noise(3.0, (1.0, 22.0, 22.0), turn, 1.0), (0.485, (0, 0, 0, 1)), (0.5, (1, 1, 1, 1)),
                   (0.515, (0, 0, 0, 1)))
        lines = one if lines is None else add(lines, one)
    mix = nodes.new('ShaderNodeMixRGB')
    links.new(lines, mix.inputs['Fac'])
    links.new(colour, mix.inputs['Color1'])
    mix.inputs['Color2'].default_value = (0.62, 0.58, 0.52, 1)
    links.new(mix.outputs['Color'], bsdf.inputs['Base Color'])
    rough = nodes.new('ShaderNodeMapRange')
    rough.inputs['From Min'].default_value = 0.35
    rough.inputs['From Max'].default_value = 0.65
    rough.inputs['To Min'].default_value = 0.78
    rough.inputs['To Max'].default_value = 0.42
    links.new(patches, rough.inputs['Value'])
    links.new(rough.outputs['Result'], bsdf.inputs['Roughness'])
    bump = nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.5
    bump.inputs['Distance'].default_value = 0.03
    links.new(noise(9.0), bump.inputs['Height'])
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

    def unit(v):
        return v / (np.linalg.norm(v) + 1e-9)

    def needle(base, way, to, long, thick, out0, sag):
        """A chain of slivers end to end: it leaves `base` along `way` and bends to `to`, thinning to a point."""
        p, d, gone = base.copy(), way.copy(), 0.0
        broken = rng.random() < 0.10
        snap = rng.uniform(0.45, 0.75)
        while gone < long:
            out = gone / long
            r = thick * (1.0 - 0.68 * out) * rng.uniform(0.72, 1.3)
            aspect = rng.uniform(1.9, 3.4)
            keep(p + noise3(rng) * r * 0.7, unit(d + noise3(rng) * 0.38), r, aspect, order(p[2], out0 + (1 - out0) * out))
            # a crumb caught on the needle's side
            if rng.random() < 0.10:
                keep(p + noise3(rng) * r * 2.6, noise3(rng), r * rng.uniform(0.45, 0.8), 1.3, order(p[2], out0))
            step = r * aspect * 1.25
            d = unit(d * 0.86 + to * 0.14 + noise3(rng) * 0.075 + np.array((0, 0, -sag * out)))
            p = p + d * step
            gone += step
            if broken and out > snap:
                broken = False
                p = p + noise3(rng) * 0.03
                d = unit(d + noise3(rng) * 0.9)

    length = len(pts) * 0.02 if not ball else 1.25 * len(lines)
    skin = core * 0.72
    # the body: fine crumbs packed round the stroke, so that it reads whole from far off
    for _ in range(int(length * 2300)):
        i = rng.integers(len(pts))
        n = outward(i)
        deep = rng.random() ** 0.45
        p = pts[i] + n * skin * deep + noise3(rng) * 0.018
        d = n * 0.5 + field(p, charges) * 0.9 + noise3(rng) * 0.5
        keep(p, d, rng.uniform(0.008, 0.017), rng.uniform(1.2, 2.8), order(p[2], 0.2 * deep))
    # the needles: spikes of a few chains from around one root that close to a point, and single hairs splayed off them
    for _ in range(int(length * 34)):
        i = rng.integers(len(pts))
        n = outward(i)
        base = pts[i] + n * skin * rng.uniform(0.65, 0.95)
        b = field(base, charges)
        b = b if np.dot(b, n) > 0 else -b
        lean = unit(n * 0.9 + b * 0.7 + np.array((0, 0, 0.35)) + noise3(rng) * 0.28)
        reach = 0.10 + 0.42 * rng.random() ** 1.6
        reach *= 1.0 + 0.25 * np.clip((base[2] - 2.6) / 1.2, 0.0, 1.0)
        reach *= 0.7 if ball else 1.0
        low = np.clip((0.55 - base[2]) / 0.55, 0.0, 1.0)
        reach *= 1.0 + 0.5 * low
        tip = base + unit(lean + b * 0.45) * reach
        for k in range(int(rng.integers(2, 6))):
            root = base + noise3(rng) * 0.048
            to = unit(tip - root)
            needle(root, unit(to + noise3(rng) * 0.30), to, reach * (1.0 if k == 0 else rng.uniform(0.45, 0.9)),
                   rng.uniform(0.0105, 0.0150) * (1.0 if k == 0 else 0.8), 0.35, 0.02 + 0.28 * low)
    for _ in range(int(length * 75)):
        i = rng.integers(len(pts))
        n = outward(i)
        base = pts[i] + n * skin * rng.uniform(0.8, 1.1)
        b = field(base, charges)
        b = b if np.dot(b, n) > 0 else -b
        way = unit(n + b * 0.6 + noise3(rng) * 0.5)
        needle(base, way, unit(way + b * 0.7), 0.05 + 0.19 * rng.random() ** 2, rng.uniform(0.0065, 0.0095), 0.3, 0.03)
    # some have fallen and lie slanting on the rest
    for _ in range(int(length * 34)):
        i = rng.integers(len(pts))
        n = outward(i)
        base = pts[i] + n * skin * rng.uniform(0.9, 1.25)
        way = np.cross(n, noise3(rng))
        way = unit(way + np.array((0, 0, -0.5)))
        needle(base, way, way, rng.uniform(0.06, 0.17), rng.uniform(0.008, 0.012), 0.2, 0.05)
    # loose dust between the needles
    for _ in range(int(length * 300)):
        i = rng.integers(len(pts))
        n = outward(i)
        p = pts[i] + n * (skin + abs(rng.normal(0, 0.085))) + noise3(rng) * 0.02
        keep(p, noise3(rng), rng.uniform(0.0035, 0.0075), rng.uniform(1.0, 2.0), order(p[2], 0.6))
    # the heap at each foot, running out onto the paper
    feet = []
    for line in lines:
        for x, z in line:
            if z < 0.55 and all(abs(x - f) > 0.45 for f in feet):
                feet.append(x)
    for x in feet:
        for _ in range(2600):
            a = rng.uniform(0, math.tau)
            far = abs(rng.normal(0, 0.22))
            high = abs(rng.normal(0, 0.13)) * math.exp(-far * far / 0.12) * 1.6
            p = np.array((x + math.cos(a) * far * 1.1, math.sin(a) * far * 0.8, high + 0.012))
            d = np.array((math.cos(a), math.sin(a), 0.2 + 2.0 * high)) + noise3(rng) * 0.5
            keep(p, d, rng.uniform(0.007, 0.015), rng.uniform(1.2, 2.8), float(rng.uniform(0.01, 0.08)))
        for _ in range(110):
            a = rng.uniform(0, math.tau)
            out = np.array((math.cos(a), math.sin(a) * 0.8, 0.0))
            base = np.array((x, 0.0, 0.03)) + out * rng.uniform(0.04, 0.24)
            way = unit(out + np.array((0, 0, rng.uniform(0.05, 1.1))))
            needle(base, way, unit(out + np.array((0, 0, 0.1))), rng.uniform(0.06, 0.28), rng.uniform(0.008, 0.012),
                   0.02, 0.22)
    return g


# ---- the paper ----

def trail_lines(rng):
    """Field lines over the paper from each figure's foot, as polylines of (x, y): y negative towards the eye."""
    charges = [(np.array((x, 0.0)), 1.0 if i % 2 == 0 else -1.0) for i, x in enumerate(L.FEET)]
    charges += [(np.array((L.DISC[0], L.DISC[1])), -0.8)]

    def flow(p):
        b = np.zeros(2)
        for at, q in charges:
            r = p - at
            b += q * r / (r @ r + 0.15) ** 1.4
        return b / (np.linalg.norm(b) + 1e-9)

    lines = []
    for i, x in enumerate(L.FEET):
        sense = 1.0 if i % 2 == 0 else -1.0
        for k in range(48):
            a = math.pi * (0.94 + 1.12 * (k + rng.uniform(0.1, 0.9)) / 48.0)
            p = np.array((x + 0.42 * math.cos(a), 0.3 * math.sin(a)))
            line = [p.copy()]
            long = int(rng.uniform(25, 130))
            for n in range(long):
                v = flow(p) * sense
                v = v + np.array((0.34 * math.cos(a) + 0.34 * math.sin(n * 0.045 + i), -0.30)) * min(n / 55.0, 1.0)
                p = p + 0.05 * v / np.linalg.norm(v)
                if p[1] > 0.15 or p[1] < -11.0 or abs(p[0]) > 6.5 or min(abs(p - c).sum() for c, _ in charges[:4]) < 0.2:
                    break
                line.append(p.copy())
            if len(line) > 14:
                lines.append(np.array(line))
    return lines


def runners(rng):
    """The long lines: out of each foot's front and on over the paper, turning all the while down and to the right."""
    lines = []
    for x in L.FEET:
        for k in range(19):
            a = math.pi * (1.02 + 0.96 * (k + rng.uniform(0.15, 0.85)) / 19.0)
            p = np.array((x + 0.42 * math.cos(a), 0.3 * math.sin(a)))
            start = a - math.tau
            end = math.radians(-46.0 + 40.0 * k / 19.0 + rng.uniform(-5.0, 5.0))
            line = [p.copy()]
            gone, long = 0.0, rng.uniform(3.5, 12.5)
            while gone < long:
                turn = start + (end - start) * (1.0 - math.exp(-gone / 2.8))
                turn += 0.05 * math.sin(gone * 1.3 + p[0] * 2.0)
                p = p + 0.06 * np.array((math.cos(turn), math.sin(turn)))
                gone += 0.06
                if p[1] < -11.0 or abs(p[0]) > 6.5 or (abs(p[0] - L.DISC[0]) < 0.8 and abs(p[1] - L.DISC[1]) < 0.7):
                    break
                line.append(p.copy())
            if len(line) > 40:
                lines.append(np.array(line))
    return lines


def pulse_order(shorts, longs):
    """Eight long lines spread over the front, first: the ones an agent's pulse runs along. The first is the most
    central one, so that a single agent is seen."""
    chosen = []
    for want in (-0.3, -2.4, 1.7, -1.3, 0.7, -3.4, 2.7, -1.9):
        best = min((i for i in range(len(longs)) if i not in chosen),
                   key=lambda i: abs(longs[i][min(len(longs[i]) - 1, 70), 0] - want) - 0.08 * min(len(longs[i]) * 0.06, 9.0))
        chosen.append(best)
    return ([longs[i] for i in chosen], [line for i, line in enumerate(longs) if i not in chosen], shorts)


def paper_grains(rng):
    g = Grains()
    picked, longs, shorts = pulse_order(trail_lines(rng), runners(rng))
    for n, (line, run) in enumerate([(x, True) for x in picked + longs] + [(x, False) for x in shorts]):
        total = max(float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum()), 0.1)
        gone = 0.0
        mine = n < len(picked)
        mark = float(n + 1) / 255.0 if mine else 9.0 / 255.0
        strength = 1.0 if mine else rng.uniform(0.15, 0.75) if run else rng.uniform(0.1, 0.85)
        # single grains in a row, with gaps: close at the feet, breaking up further out
        for a, b in zip(line, line[1:]):
            long = float(np.linalg.norm(b - a))
            t = (b - a) / (long + 1e-9)
            across = np.array((-t[1], t[0]))
            s = gone / total
            here = strength * (1.5 + 2.2 * math.exp(-gone / 1.0))
            if run:
                # thinner and more broken the further it has run
                here = strength * (1.3 * math.exp(-gone / (14.0 if mine else 6.0)) + 2.0 * math.exp(-gone / 1.0))
            gaps = 0.7 + (0.5 * min(gone / 6.0, 1.0) if run and not mine else 0.0)
            here *= max(0.0, 0.8 + gaps * math.sin(gone * 7.3 + n * 2.1) * math.sin(gone * 2.9 + n))
            for _ in range(rng.poisson(here * 2.1 * long / 0.05)):
                q = a + (b - a) * rng.random() + across * rng.normal(0, 0.005 + 0.006 * here)
                r = rng.uniform(0.008, 0.018) * (1.0 + 0.3 * math.exp(-gone / 0.8))
                up = max(rng.normal(0.02, 0.08), 0.0) * math.exp(-gone / 0.6)
                d = (t[0] + rng.normal(0, 0.18), t[1] + rng.normal(0, 0.18), up * 4.0)
                g.add((q[0], q[1], r * 0.7 + up * 0.5), d, r, rng.uniform(1.6, 3.6), min(s, 1.0), mark)
            gone += long
    # behind the figures the dust thins away unevenly, so the sheet has no far edge
    for _ in range(5000):
        x, y = rng.uniform(-6.0, 6.0), abs(rng.normal(0, 0.9))
        r = rng.uniform(0.004, 0.011)
        g.add((x, y, r), (rng.normal(), rng.normal(), 0.0), r, rng.uniform(1.0, 2.6), 0.0, 10.0 / 255.0)
    # strays all over the sheet
    for _ in range(4500):
        x, y = rng.uniform(-6.0, 6.0), -11.0 * rng.random() ** 1.5 + 0.1
        r = rng.uniform(0.003, 0.0085)
        g.add((x, y, r), (rng.normal(), rng.normal(), 0.0), r, rng.uniform(1.0, 3.0), 0.0, 10.0 / 255.0)
    # the three small tufts, each on a magnet of its own under the sheet: the ones that glow for an ask
    for x, y, size in L.TUFTS:
        for _ in range(int(340 * size / 0.3)):
            a = rng.uniform(0, math.tau)
            up = rng.random()
            d = np.array((math.cos(a) * (1.0 - 0.6 * up), math.sin(a) * (1.0 - 0.6 * up), up * 1.3 + 0.15))
            d /= np.linalg.norm(d)
            p = np.array((x, y, 0.02)) + np.array((d[0], d[1], 0)) * size * 0.15
            long = size * rng.uniform(0.2, 1.0)
            gone = 0.0
            while gone < long:
                r = 0.021 * (1.0 - 0.65 * gone / long)
                g.add(p.copy(), d + noise3(rng) * 0.3, r, rng.uniform(2.0, 3.2), 0.0, 1.0)
                p = p + d * r * 3.0
                gone += r * 3.0
    return g


def disc():
    """The worn disc magnet Bloody stands on."""
    x, y, radius, high = L.DISC
    bev = 0.075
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
    rim = disc_metal()
    rim.name = 'rim'
    b = rim.node_tree.nodes['Principled BSDF']
    for link in list(rim.node_tree.links):
        if link.to_node == b and link.to_socket.name in ('Base Color', 'Roughness'):
            rim.node_tree.links.remove(link)
    b.inputs['Base Color'].default_value = (0.42, 0.37, 0.31, 1)
    b.inputs['Roughness'].default_value = 0.45
    b.inputs['Emission Color'].default_value = (0.9, 0.7, 0.5, 1)
    b.inputs['Emission Strength'].default_value = 0.025
    me.materials.append(rim)
    for i, face in enumerate(me.polygons):
        # the profile's third step from each end: the chamfers
        if i % (m - 1) == 3:
            face.material_index = 1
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
    frame(540 - L.CELL_W / 2, L.CELL_TOP, L.CELL_W, L.CELL_H, L.STOP * 0.6)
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
    frame(0, L.GROUND_TOP, 1080, L.GROUND_H, L.STOP * 0.24)
    background.inputs['Strength'].default_value = 0.01
    sun('rim', (0.55, 0.75, 0.40), (0.95, 0.90, 0.85), 0.7, 6)
    for tag, at in (('a', (-7.5, -1.6, 2.4)), ('b', (-7.0, -4.6, 3.2))):
        key = area('key', at, (-0.6, -2.4, 0.0), 1.1, WARM, 2600.0)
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
