"""The pilot's seat: the cockpit round Voyage's window, modelled and path traced by this script. No scan, photograph,
downloaded texture or AI picture goes into it.

    nice -n 10 ~/.local/opt/blender-5.3/blender -b --factory-startup -t 24 -P tools/seat_scene.py -- OUT \
        [--samples 96] [--scale 1.0] [--only main|counter] [--crop x,y,w,h]

One unit is 1000 art pixels. The cockpit is 1140 x 2340 (30 px of margin each side, for the lean), the counter 1060 x
400. Each light is rendered alone, linear: what a frame shows is their sum, weighted as the sun moves (seat_pack.py and
shaders/voyage_3.frag). `id` holds how warm the material is (red) and what is drawn over the pilot (green)."""
import math
import random
import sys

import bpy
import bmesh
from mathutils import Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
OUT = args[0]
SAMPLES = int(args[args.index("--samples") + 1]) if "--samples" in args else 96
SCALE = float(args[args.index("--scale") + 1]) if "--scale" in args else 1.0
ONLY = args[args.index("--only") + 1] if "--only" in args else None
CROP = [int(v) for v in args[args.index("--crop") + 1].split(",")] if "--crop" in args else None

W, H = 1140, 2340
CW, CH = 1060, 400
DIST = 3.2
rng = random.Random(1969)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def at(x, y, z=0.0):
    """The point at depth z that the camera sees at art pixel (x, y)."""
    k = (DIST - z) / DIST
    return Vector(((x - W / 2) / 1000 * k, (H / 2 - y) / 1000 * k, z))


# ---- materials -------------------------------------------------------------------------------------------------------
MATS = []


def node(nt, kind, **values):
    n = nt.nodes.new(kind)
    for key, value in values.items():
        setattr(n, key, value)
    return n


def math_(nt, op, a, b=None, clamp=True):
    n = node(nt, "ShaderNodeMath", operation=op, use_clamp=clamp)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[0]


def noise(nt, co, scale, detail=6.0, rough=0.6, stretch=(1, 1, 1)):
    m = node(nt, "ShaderNodeMapping")
    nt.links.new(co, m.inputs["Vector"])
    m.inputs["Scale"].default_value = stretch
    n = node(nt, "ShaderNodeTexNoise")
    nt.links.new(m.outputs[0], n.inputs["Vector"])
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    n.inputs["Roughness"].default_value = rough
    return n.outputs["Fac"]


def span(nt, v, lo, hi):
    n = node(nt, "ShaderNodeMapRange", clamp=True, interpolation_type="SMOOTHSTEP")
    nt.links.new(v, n.inputs["Value"])
    n.inputs["From Min"].default_value = lo
    n.inputs["From Max"].default_value = hi
    return n.outputs["Result"]


def mix(nt, fac, a, b):
    n = node(nt, "ShaderNodeMix", data_type="RGBA")
    nt.links.new(fac, n.inputs[0]) if not isinstance(fac, (int, float)) else setattr(n.inputs[0], "default_value", fac)
    for i, v in ((6, a), (7, b)):
        if isinstance(v, tuple):
            n.inputs[i].default_value = (*v, 1.0)
        else:
            nt.links.new(v, n.inputs[i])
    return n.outputs[2]


def material(name, base, rough, metal=0.0, warm=0.5, front=0.0, wear=0.0, chips=0.0, grime=0.5, under=(0.42, 0.41, 0.38),
             bump=0.0, bump_scale=300.0, spec=0.5, grain=0.12, scratch=0.5):
    """Paint or metal that has been in service: worn to the metal at its edges and in chips, grimed in its corners,
    scratched and faintly mottled."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial")
    b = node(nt, "ShaderNodeBsdfPrincipled")
    geo = node(nt, "ShaderNodeNewGeometry")
    co = geo.outputs["Position"]
    # Edges: where a rounded normal leaves the flat one.
    bev = node(nt, "ShaderNodeBevel", samples=6)
    bev.inputs["Radius"].default_value = 0.0085
    dot = node(nt, "ShaderNodeVectorMath", operation="DOT_PRODUCT")
    nt.links.new(bev.outputs["Normal"], dot.inputs[0])
    nt.links.new(geo.outputs["Normal"], dot.inputs[1])
    edge = span(nt, math_(nt, "SUBTRACT", 1.0, dot.outputs["Value"]), 0.004, 0.10)
    broken = span(nt, noise(nt, co, 90, 8, 0.72), 0.46, 0.62)
    worn = math_(nt, "MULTIPLY", math_(nt, "MULTIPLY", edge, broken), wear * 2.8)
    flake = span(nt, noise(nt, co, 38, 9, 0.75), 0.705 - 0.03 * chips, 0.72 - 0.03 * chips)
    patch = span(nt, noise(nt, co, 4.5, 3, 0.5), 0.45, 0.65)
    worn = math_(nt, "MAXIMUM", worn, math_(nt, "MULTIPLY", math_(nt, "MULTIPLY", flake, patch), 1.0 if chips else 0.0))
    # Mottle: hands, fluids, age.
    big = noise(nt, co, 7, 8, 0.68)
    fine = noise(nt, co, 420, 3, 0.6)
    tone = math_(nt, "ADD", math_(nt, "MULTIPLY", math_(nt, "SUBTRACT", big, 0.5, False), grain * 5.5, False),
                 math_(nt, "MULTIPLY", math_(nt, "SUBTRACT", fine, 0.5, False), grain * 1.5, False), False)
    tone = math_(nt, "ADD", tone, 1.0, False)
    mul = node(nt, "ShaderNodeVectorMath", operation="SCALE")
    mul.inputs[0].default_value = base
    nt.links.new(tone, mul.inputs["Scale"])
    col = mul.outputs[0]
    # Grime gathered where things meet.
    ao = node(nt, "ShaderNodeAmbientOcclusion", samples=8)
    ao.inputs["Distance"].default_value = 0.03
    dirt = math_(nt, "MULTIPLY", math_(nt, "SUBTRACT", 1.0, ao.outputs["AO"]),
                 span(nt, noise(nt, co, 26, 6, 0.7), 0.3, 0.6))
    col = mix(nt, math_(nt, "MULTIPLY", dirt, grime * 1.6), col, (0.028, 0.022, 0.014))
    # Scratches: two sets of long thin streaks.
    lines = []
    for turn, s in ((0.5, 1.0), (-1.1, 1.4)):
        rot = node(nt, "ShaderNodeVectorRotate", rotation_type="Z_AXIS")
        nt.links.new(co, rot.inputs["Vector"])
        rot.inputs["Angle"].default_value = turn
        fine_line = noise(nt, rot.outputs[0], 30 * s, 2, 0.5, (1, 26, 1))
        lines.append(math_(nt, "MULTIPLY", span(nt, fine_line, 0.68, 0.74), span(nt, noise(nt, co, 9 * s, 2), 0.5, 0.62)))
    scr = math_(nt, "MULTIPLY", math_(nt, "MAXIMUM", *lines), scratch)
    col = mix(nt, math_(nt, "MULTIPLY", scr, 0.55), col, (0.34, 0.33, 0.30))
    # Hairlines: many, short, seen only where the light rakes across them.
    hair = []
    for turn, size in ((0.15, 1.0), (1.25, 1.35), (2.2, 0.8)):
        rot = node(nt, "ShaderNodeVectorRotate", rotation_type="Z_AXIS")
        nt.links.new(co, rot.inputs["Vector"])
        rot.inputs["Angle"].default_value = turn
        hair.append(math_(nt, "MULTIPLY", span(nt, noise(nt, rot.outputs[0], 95 * size, 1, 0.4, (1, 14, 1)), 0.69, 0.73),
                          span(nt, noise(nt, co, 21 * size, 2), 0.48, 0.60)))
    hairs = math_(nt, "MULTIPLY", math_(nt, "MAXIMUM", hair[0], math_(nt, "MAXIMUM", hair[1], hair[2])), scratch)
    col = mix(nt, math_(nt, "MULTIPLY", hairs, 0.30), col, (0.36, 0.34, 0.31))
    col = mix(nt, worn, col, under)
    # Dust: specks everywhere, thicker in drifts and on what faces up.
    speck = math_(nt, "MULTIPLY", span(nt, noise(nt, co, 650, 1, 0.3), 0.715, 0.75), span(nt, noise(nt, co, 12, 4, 0.7), 0.42, 0.62))
    up = node(nt, "ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], up.inputs[0])
    lie = math_(nt, "MULTIPLY", span(nt, up.outputs["Y"], 0.35, 0.95), span(nt, noise(nt, co, 55, 6, 0.75), 0.40, 0.68))
    dust = math_(nt, "MAXIMUM", math_(nt, "MULTIPLY", speck, 0.65), math_(nt, "MULTIPLY", lie, 0.45))
    col = mix(nt, dust, col, (0.30, 0.265, 0.21))
    nt.links.new(col, b.inputs["Base Color"])
    r = math_(nt, "ADD", rough, math_(nt, "MULTIPLY", math_(nt, "SUBTRACT", noise(nt, co, 16, 6, 0.7), 0.5, False), 0.9, False))
    r = math_(nt, "SUBTRACT", r, math_(nt, "MULTIPLY", scr, 0.2))
    # Where hands have been it is polished, in smears.
    smear = span(nt, noise(nt, co, 14, 5, 0.65, (1, 3.2, 1)), 0.54, 0.70)
    r = math_(nt, "SUBTRACT", r, math_(nt, "MULTIPLY", smear, 0.16))
    r = math_(nt, "ADD", r, math_(nt, "MULTIPLY", dust, 0.4))
    nt.links.new(r, b.inputs["Roughness"])
    nt.links.new(math_(nt, "MAXIMUM", worn, metal), b.inputs["Metallic"])
    b.inputs["Specular IOR Level"].default_value = spec
    # Orange peel and chip depth.
    height = math_(nt, "SUBTRACT", math_(nt, "MULTIPLY", noise(nt, co, bump_scale, 4, 0.6), bump),
                   math_(nt, "ADD", math_(nt, "MULTIPLY", worn, 0.35), math_(nt, "MULTIPLY", scr, 0.12)), False)
    bm_ = node(nt, "ShaderNodeBump")
    bm_.inputs["Distance"].default_value = 0.002
    bm_.inputs["Strength"].default_value = 1.0
    nt.links.new(height, bm_.inputs["Height"])
    nt.links.new(bm_.outputs[0], b.inputs["Normal"])
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    # The id pass.
    em = node(nt, "ShaderNodeEmission")
    em.inputs["Color"].default_value = (warm, front, 0.0, 1.0)
    MATS.append((nt, out, b, em))
    return m


WALL = material("wall", (0.20, 0.21, 0.20), 0.58, warm=0.34, wear=0.8, chips=1.0, bump=0.35)
FRAME = material("frame", (0.115, 0.122, 0.122), 0.46, warm=0.30, wear=1.0, chips=0.8, bump=0.25)
RING = material("ring", (0.30, 0.29, 0.27), 0.34, metal=1.0, warm=0.46, wear=0.5, under=(0.6, 0.59, 0.56), scratch=1.0, grain=0.16)
STEEL = material("steel", (0.42, 0.40, 0.37), 0.30, metal=1.0, warm=0.52, wear=0.3, under=(0.65, 0.63, 0.6), grime=0.9, grain=0.2)
DARK = material("dark", (0.022, 0.022, 0.023), 0.50, warm=0.5, wear=0.9, chips=0.35, under=(0.30, 0.30, 0.29), bump=0.3)
PANEL = material("panel", (0.030, 0.032, 0.034), 0.52, warm=0.38, wear=1.0, chips=0.5, under=(0.32, 0.31, 0.29), bump=0.55,
                 bump_scale=520, scratch=0.8)
RUBBER = material("rubber", (0.012, 0.012, 0.012), 0.62, warm=0.5, grime=0.2, bump=0.5, scratch=0.15)
BRASS = material("brass", (0.36, 0.24, 0.095), 0.36, metal=1.0, warm=0.95, wear=0.6, under=(0.72, 0.52, 0.22), grime=1.0, grain=0.3)
LEATHER = material("leather", (0.075, 0.030, 0.016), 0.50, warm=1.0, front=0.0, wear=1.0, under=(0.20, 0.10, 0.05),
                   bump=2.2, bump_scale=130, grain=0.35, grime=0.8)
LEATHER_F = material("leather_front", (0.075, 0.030, 0.016), 0.50, warm=1.0, front=1.0, wear=1.0, under=(0.20, 0.10, 0.05),
                     bump=2.2, bump_scale=130, grain=0.35, grime=0.8)
BRASS_F = material("brass_front", (0.36, 0.24, 0.095), 0.34, metal=1.0, warm=0.95, front=1.0, wear=0.6,
                   under=(0.72, 0.52, 0.22), grime=1.0, grain=0.3)
STEEL_F = material("steel_front", (0.36, 0.35, 0.33), 0.33, metal=1.0, warm=0.52, front=1.0, wear=0.4,
                   under=(0.65, 0.63, 0.6), grime=0.9, grain=0.2)
LENS = material("lens", (0.10, 0.055, 0.02), 0.08, warm=0.9, grime=0.3, scratch=0.2, spec=1.0)
LENS_R = material("lens_red", (0.13, 0.006, 0.004), 0.08, warm=1.0, grime=0.3, scratch=0.2, spec=1.0)


# ---- shapes ----------------------------------------------------------------------------------------------------------
def link(ob, mat=None):
    if ob.name not in scene.collection.objects:
        scene.collection.objects.link(ob)
    if mat:
        ob.data.materials.clear()
        ob.data.materials.append(mat)
    return ob


def from_bm(bm, name, mat, bevel=0.0, segments=3, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = link(bpy.data.objects.new(name, me), mat)
    if bevel:
        mod = ob.modifiers.new("b", "BEVEL")
        mod.width, mod.segments, mod.limit_method, mod.angle_limit = bevel * rng.uniform(0.75, 1.5), segments, "ANGLE", math.radians(35)
        mod.harden_normals = False
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
        me.set_sharp_from_angle(angle=math.radians(38))
    return ob


def prism(points, depth, mat, name="prism", bevel=0.006):
    """A plate: `points` (3D, one plane) pushed back by `depth` along -z."""
    bm = bmesh.new()
    face = bm.faces.new([bm.verts.new(p + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)) * 0.0007) for p in points])
    ex = bmesh.ops.extrude_face_region(bm, geom=[face])
    bmesh.ops.translate(bm, vec=(0, 0, -depth), verts=[v for v in ex["geom"] if isinstance(v, bmesh.types.BMVert)])
    return from_bm(bm, name, mat, bevel)


def rounded(x0, y0, x1, y1, r, z, steps=8):
    """A rounded rectangle in art pixels, at depth z."""
    pts = []
    for cx, cy, a in ((x1 - r, y0 + r, 90), (x0 + r, y0 + r, 180), (x0 + r, y1 - r, 270), (x1 - r, y1 - r, 360)):
        for i in range(steps + 1):
            t = math.radians(a - 90 * i / steps) if False else math.radians((a - 90) + 90 * i / steps)
            pts.append(at(cx + r * math.cos(t), cy - r * math.sin(t), z))
    return pts


def lathe(profile, centre, mat, name="lathe", segments=180, bevel=0.0):
    """`profile` is (radius, z) pairs, turned round the axis towards the eye through `centre`."""
    bm = bmesh.new()
    rings = [[bm.verts.new((centre.x + r * math.cos(a), centre.y + r * math.sin(a), centre.z + z)) for r, z in profile]
             for a in (math.tau * i / segments for i in range(segments))]
    for i in range(segments):
        a, b = rings[i], rings[(i + 1) % segments]
        for j in range(len(profile) - 1):
            bm.faces.new((a[j], b[j], b[j + 1], a[j + 1]))
    return from_bm(bm, name, mat, bevel)


def cylinder(centre, r, h, mat, sides=48, bevel=0.0018, axis=(0, 0, 1), r2=None, name="cyl"):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=r, radius2=r if r2 is None else r2, depth=h)
    ob = from_bm(bm, name, mat, bevel)
    d = Vector(axis).normalized()
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d)
    ob.location = centre + d * (h / 2)
    return ob


def ball(centre, r, mat, squash=1.0):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=r)
    ob = from_bm(bm, "ball", mat)
    ob.location = centre
    ob.scale = (1, 1, squash)
    return ob


def tube(points, r, mat, name="tube"):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", r, 6, True
    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(len(points) - 1)
    for p, co in zip(sp.bezier_points, points):
        p.co = co
        p.handle_left_type = p.handle_right_type = "AUTO"
    ob = bpy.data.objects.new(name, cu)
    ob.data.materials.append(mat)
    scene.collection.objects.link(ob)
    return ob


def cut(ob, cutter, apply=True):
    mod = ob.modifiers.new("cut", "BOOLEAN")
    mod.operation, mod.object, mod.solver = "DIFFERENCE", cutter, "EXACT"
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.modifier_move_to_index(modifier="cut", index=0)
    bpy.ops.object.modifier_apply(modifier="cut")
    bpy.data.objects.remove(cutter)


def screw(p, r, mat=STEEL, kind="hex", normal=(0, 0, 1), washer=True):
    """A real screw: washer, head with a chamfer, and its socket or cross cut into it, turned as it was left."""
    n = (Vector(normal).normalized() + Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)) * 0.05).normalized()
    r *= rng.uniform(0.94, 1.06)
    if washer:
        cylinder(p, r * 1.38, r * 0.22, RING, 40, r * 0.07, n)
    head = cylinder(p + n * r * 0.18, r, r * 0.62, mat, 40, r * 0.16, n)
    turn = rng.uniform(0, math.tau)
    spin = Matrix.Rotation(turn, 4, "Z")
    q = Vector((0, 0, 1)).rotation_difference(n).to_matrix().to_4x4()
    top = p + n * r * 0.80
    for k in range(1 if kind == "hex" else 2):
        bm = bmesh.new()
        if kind == "hex":
            bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=r * 0.52, radius2=r * 0.52, depth=r * 0.8)
        else:
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.scale(bm, vec=(r * 1.25, r * 0.22, r * 0.6), verts=bm.verts)
        me = bpy.data.meshes.new("socket")
        bm.to_mesh(me)
        bm.free()
        c = link(bpy.data.objects.new("socket", me), mat)
        c.matrix_world = Matrix.Translation(top) @ q @ spin @ Matrix.Rotation(k * math.pi / 2, 4, "Z")
        cut(head, c)
    return head


def toggle(p, up, mat=STEEL, lever=RING, guard=True):
    """A bat-handle toggle on its hex nut, thrown `up` or down, between two guard loops."""
    cylinder(p, 0.026, 0.008, mat, 48, 0.002)
    cylinder(p + Vector((0, 0, 0.008)), 0.019, 0.010, mat, 6, 0.0022)
    cylinder(p + Vector((0, 0, 0.016)), 0.0125, 0.012, mat, 32, 0.002)
    d = Vector((0, 0.55 if up else -0.55, 1)).normalized()
    base = p + Vector((0, 0, 0.022))
    cylinder(base, 0.0058, 0.052, lever, 24, 0.001, d, r2=0.0086)
    ball(base + d * 0.052, 0.0088, lever)
    if guard:
        for side in (-0.042, 0.042):
            q = p + Vector((side, 0, -0.004))
            tube([q + Vector((0, -0.038, 0)), q + Vector((0, -0.030, 0.052)), q + Vector((0, 0.030, 0.052)),
                  q + Vector((0, 0.038, 0))], 0.0050, mat)


def knob(p, r, angle):
    cylinder(p, r * 1.35, 0.006, STEEL, 56, 0.002)
    cylinder(p + Vector((0, 0, 0.006)), r, 0.040, DARK, 22, 0.006)
    cylinder(p + Vector((0, 0, 0.046)), r * 0.72, 0.006, RING, 48, 0.0015)
    d = Vector((math.cos(angle), math.sin(angle), 0))
    tube([p + Vector((0, 0, 0.053)) + d * r * 0.15, p + Vector((0, 0, 0.053)) + d * r * 0.66], r * 0.07, DARK)


def jewel(p, red=False):
    """A pilot lamp: knurled bezel and a domed lens."""
    cylinder(p, 0.030 if red else 0.021, 0.010, STEEL, 40, 0.0025)
    cylinder(p + Vector((0, 0, 0.010)), 0.024 if red else 0.0165, 0.008, DARK, 28, 0.0015)
    ball(p + Vector((0, 0, 0.016)), 0.0185 if red else 0.0122, LENS_R if red else LENS, 0.7)


# Where things are, in art pixels. seat_pack.py and the shaders say the same.
WIN = (570, 900, 505)          # the pane: centre and radius
LAMPS = [(492 + 46 * i, 1455) for i in range(3)]
ASK_LAMP = (652, 1455)


def cockpit():
    cx, cy, wr = WIN
    centre = at(cx, cy, 0.0)
    r = wr / 1000
    # The wall with its hole, and the reveal through it to the pane.
    wall = prism([at(-260, -200, -0.06), at(1400, -200, -0.06), at(1400, 1560, -0.06), at(-260, 1560, -0.06)], 0.12, WALL,
                 "wall", 0.004)
    hole = cylinder(Vector((centre.x, centre.y, -0.4)), r + 0.07, 0.8, WALL, 180, 0)
    cut(wall, hole)
    # Frame: the outer flange, the step, the retainer and the seal.
    lathe([(r + 0.130, -0.065), (r + 0.128, -0.022), (r + 0.112, -0.012), (r + 0.052, -0.008), (r + 0.046, -0.026),
           (r + 0.030, -0.030), (r + 0.030, -0.09)], centre, FRAME, "flange", bevel=0.003)
    lathe([(r + 0.044, -0.05), (r + 0.042, 0.020), (r + 0.033, 0.030), (r + 0.010, 0.030), (r + 0.002, 0.018),
           (r - 0.004, -0.004), (r - 0.004, -0.05)], centre, RING, "retainer", bevel=0.0025)
    lathe([(r - 0.002 + 0.011 * math.cos(a), -0.020 + 0.011 * math.sin(a)) for a in (math.tau * i / 14 for i in range(15))],
          centre, RUBBER, "seal")
    lathe([(r - 0.010, -0.02), (r - 0.016, -0.15), (r - 0.028, -0.155), (r - 0.028, -0.17), (r + 0.032, -0.17)], centre,
          DARK, "reveal", bevel=0.003)
    for i in range(20):
        a = math.tau * (i + 0.37) / 20
        screw(centre + Vector((math.cos(a) * (r + 0.081), math.sin(a) * (r + 0.081), -0.011)), 0.0145)
    for i in range(32):
        a = math.tau * (i + 0.1) / 32
        screw(centre + Vector((math.cos(a) * (r + 0.0215), math.sin(a) * (r + 0.0215), 0.029)), 0.0058, STEEL, "cross", washer=False)
    # Clamp dogs that hold the pane, at three places.
    for deg in (32, 148, 270):
        a = math.radians(deg)
        u = Vector((math.cos(a), math.sin(a), 0))
        t = Vector((-u.y, u.x, 0))
        base = centre + u * (r + 0.082)
        pts = [base + t * sx * w_ + u * su + Vector((0, 0, 0.012)) for sx, su, w_ in
               ((-1, -0.055, 0.026), (1, -0.055, 0.026), (1, 0.038, 0.040), (-1, 0.038, 0.040))]
        prism(pts, 0.028, RING, "dog", 0.007)
        screw(base + u * 0.006 + Vector((0, 0, 0.012)), 0.016)
    # Plates and seams on the wall round it.
    for (x0, y0, x1, y1) in ((-60, -40, 250, 300), (900, 20, 1200, 330), (1080, 420, 1210, 1180), (-70, 380, 40, 1000)):
        prism(rounded(x0, y0, x1, y1, 30, -0.045), 0.03, FRAME, "plate", 0.005)
        for sx, sy in ((x0 + 34, y0 + 34), (x1 - 34, y0 + 34), (x0 + 34, y1 - 34), (x1 - 34, y1 - 34)):
            screw(at(sx, sy, -0.045), 0.011)
    label(at(1010, 302, -0.043), "O2 FLOW", 15)
    label(at(96, 262, -0.043), "WINDOW 2", 15)
    label(at(60, 905, -0.038), "SEAL", 13)
    # A conduit and two cables clipped along the top left.
    for off, rad in ((0, 0.016), (44, 0.009), (68, 0.009)):
        tube([at(-60, 420 - off * 0.2 + off, -0.02), at(96 + off * 0.3, 300 + off, -0.018), at(230 + off, 140 + off * 0.4, -0.02),
              at(330 + off, -60, -0.02)], rad, RUBBER if off else FRAME)
    for x, y in ((100, 304), (232, 150)):
        cylinder(at(x + 6, y + 8, -0.04), 0.03, 0.028, RING, 32, 0.004)
        screw(at(x + 6, y + 8, -0.012), 0.011)
    panel()
    seat()
    lever()


LEAN = math.radians(30)          # the console's foot comes toward the eye, so that it takes the sun from the window


def panel():
    before = set(scene.collection.objects)

    def p(x, y, lift=0.0):
        return at(x, y, 0.035 + lift)

    def plate(x0, y0, x1, y1, r_, lift, depth, mat, bevel=0.008):
        pts = [Vector(v) for v in rounded(x0, y0, x1, y1, r_, 0.0)]
        out = []
        for v in pts:
            px, py = v.x * 1000 + W / 2, H / 2 - v.y * 1000
            out.append(p(px, py, lift))
        return prism(out, depth, mat, "panel", bevel)

    plate(-60, 1405, 1200, 2700, 60, -0.004, 0.10, FRAME, 0.012)
    plate(12, 1500, 1128, 2700, 46, 0.014, 0.06, PANEL, 0.010)
    # The raised rail the lamps sit on.
    plate(458, 1420, 690, 1490, 20, 0.018, 0.05, DARK, 0.008)
    for x in (470, 678):
        screw(p(x, 1455, 0.019), 0.0085, STEEL, "cross")
    for i, (x, y) in enumerate(LAMPS):
        jewel(p(x, y, 0.018))
    jewel(p(*ASK_LAMP, 0.018), True)
    # Fasteners round the panel.
    for x in (52, 300, 570, 840, 1088):
        screw(p(x, 1540, 0.015), 0.0150, STEEL, "cross")
    for y in (1760, 2000, 2250):
        for x in (52, 1088):
            screw(p(x, y, 0.015), 0.0150, STEEL, "cross")
    for x, words in ((492, "1"), (538, "2"), (584, "3"), (652, "CALL")):
        label(p(x, 1506, 0.0155), words, 13)
    label(p(300, 1512, 0.0155), "CM PILOT  STA 2", 14)
    # Switches and a knob along the right, clear of the words.
    plate(712, 1420, 1100, 1492, 16, 0.016, 0.04, FRAME, 0.006)
    for i, x in enumerate((772, 880, 988)):
        toggle(p(x, 1458, 0.017), i != 2)
    for x, words in ((772, "CABIN"), (880, "COMM"), (988, "AUX")):
        label(p(x, 1511, 0.0155), words, 13)
    plate(930, 1600, 1062, 1850, 20, 0.026, 0.03, DARK, 0.006)
    knob(p(996, 1668, 0.027), 0.034, 2.2)
    toggle(p(996, 1786, 0.027), True, guard=False)
    for x, y in ((948, 1618), (1044, 1618), (948, 1832), (1044, 1832)):
        screw(p(x, y, 0.027), 0.0065, STEEL, "cross", washer=False)
    # A patch of hook tape, worn, and a second seam.
    plate(744, 1594, 896, 1640, 6, 0.020, 0.012, RUBBER, 0.003)
    pivot = bpy.data.objects.new("lean", None)
    scene.collection.objects.link(pivot)
    pivot.location = at(W / 2, 1420, 0.035)
    bpy.context.view_layer.update()
    for ob in set(scene.collection.objects) - before - {pivot}:
        ob.parent = pivot
        ob.matrix_parent_inverse = pivot.matrix_world.inverted()
    pivot.rotation_euler.x = -LEAN


def seat():
    """The co-pilot's couch at the lower left: headrest, back, and the near side bolster that is drawn over him."""
    def pad(x0, y0, x1, y1, r_, z, depth, mat, bevel):
        ob = prism(rounded(x0, y0, x1, y1, r_, z), depth, mat, "pad", bevel)
        ob.modifiers["b"].segments = 8
        return ob

    pad(-80, 1050, 150, 1440, 70, 0.060, 0.09, LEATHER, 0.040)
    pad(-60, 1090, 112, 1330, 56, 0.085, 0.05, LEATHER, 0.024)
    # Its stitched welt and the steel frame behind.
    welt = [at(x, y, 0.088) for x, y in ((-30, 1096), (60, 1092), (104, 1124), (112, 1220), (100, 1308), (50, 1330), (-30, 1328))]
    tube(welt, 0.0062, LEATHER)
    tube([at(150, 1110, 0.03), at(186, 1180, 0.035), at(186, 1420, 0.05)], 0.017, STEEL)
    for y in (1180, 1330):
        cylinder(at(186, y, 0.02), 0.026, 0.035, RING, 32, 0.004)
    # The near bolster and lap rail: in front of the pilot's feet.
    pad(-80, 1356, 340, 1452, 44, 0.120, 0.08, LEATHER_F, 0.036)
    tube([at(-40, 1372, 0.128), at(120, 1366, 0.128), at(300, 1376, 0.128)], 0.0048, LEATHER_F)
    for x in (40, 296):
        screw(at(x, 1412, 0.122), 0.014, STEEL_F)


def lever():
    """The hand controller by his side: a slotted brass quadrant and a brass knob."""
    prism(rounded(336, 1330, 446, 1436, 20, 0.11), 0.07, BRASS_F, "quadrant", 0.012)
    prism(rounded(382, 1346, 400, 1420, 8, 0.116), 0.02, RUBBER, "slot", 0.003)
    for x, y in ((354, 1348), (428, 1348), (354, 1418), (428, 1418)):
        screw(at(x, y, 0.11), 0.0085, STEEL_F, "cross", washer=False)
    a, b = at(391, 1380, 0.10), at(362, 1258, 0.19)
    cylinder(a, 0.011, (b - a).length, STEEL_F, 24, 0.001, b - a, r2=0.0085)
    ball(b, 0.027, BRASS_F)
    cylinder(a + (b - a) * 0.80, 0.014, 0.02, BRASS_F, 32, 0.003, b - a)


# The counter: a milled housing with four windows for the drums and the colon between them.
DRUMS = [(150, 200), (362, 200), (698, 200), (910, 200)]     # window centres in the counter's picture
DRUM = (188, 292)                                           # a window's width and height
CX = 6.0                                                    # the counter stands aside, out of the cockpit's way


def cat(x, y, z=0.0):
    k = (DIST - z) / DIST
    return Vector((CX + (x - CW / 2) / 1000 * k, (CH / 2 - y) / 1000 * k, z))


def crounded(x0, y0, x1, y1, r, z, steps=8, seen_at=None):
    pts = []
    for ccx, ccy, a in ((x1 - r, y0 + r, 90), (x0 + r, y0 + r, 180), (x0 + r, y1 - r, 270), (x1 - r, y1 - r, 360)):
        for i in range(steps + 1):
            t = math.radians((a - 90) + 90 * i / steps)
            p = cat(ccx + r * math.cos(t), ccy - r * math.sin(t), z if seen_at is None else seen_at)
            pts.append(Vector((p.x, p.y, z)))
    return pts


def counter():
    body = prism(crounded(12, 16, CW - 12, CH - 16, 40, 0.02), 0.09, FRAME, "housing", 0.012)
    dw, dh = DRUM
    for x, y in DRUMS:
        hole = prism(crounded(x - dw / 2, y - dh / 2, x + dw / 2, y + dh / 2, 24, 0.2, seen_at=0.03), 0.5, DARK, "hole", 0.0)
        cut(body, hole)
        # Its bezel: a raised lip in bare metal.
        lip = prism(crounded(x - dw / 2 - 9, y - dh / 2 - 9, x + dw / 2 + 9, y + dh / 2 + 9, 30, 0.036), 0.03, DARK,
                    "lip", 0.006)
        hole = prism(crounded(x - dw / 2, y - dh / 2, x + dw / 2, y + dh / 2, 22, 0.2, seen_at=0.04), 0.5, DARK, "hole", 0.0)
        cut(lip, hole)
    for x in (37, CW - 37):
        for y in (50, CH - 50):
            screw(cat(x, y, 0.02), 0.0135)
    for x in (256, 804):
        for y in (37, CH - 37):
            screw(cat(x, y, 0.02), 0.0085, STEEL, "cross", washer=False)
    screw(cat(CW / 2, 38, 0.02), 0.010)
    screw(cat(CW / 2, CH - 38, 0.02), 0.010)
    for y in (158, 244):
        cylinder(cat(CW / 2, y, 0.02), 0.030, 0.010, DARK, 40, 0.003)
        ball(cat(CW / 2, y, 0.028), 0.022, material(f"colon{y}", (0.60, 0.55, 0.42), 0.35, warm=0.72, grain=0.2), 0.5)


# ---- lettering -------------------------------------------------------------------------------------------------------
PAINT = None


def label(p, words, size):
    """Stencilled lettering, worn as the paint round it is; `size` is the capitals' height in art pixels."""
    global PAINT
    PAINT = PAINT or material("letter", (0.46, 0.43, 0.36), 0.6, warm=0.6, grime=1.2, under=(0.05, 0.05, 0.05), chips=1.0,
                              scratch=0.8, grain=0.3)
    cu = bpy.data.curves.new(words, "FONT")
    cu.body, cu.size, cu.align_x, cu.align_y = words, size / 1000 * 1.38, "CENTER", "CENTER"
    cu.space_character = 1.15
    ob = bpy.data.objects.new(words, cu)
    ob.data.materials.append(PAINT)
    scene.collection.objects.link(ob)
    ob.location = p
    ob.rotation_euler.z = math.radians(rng.uniform(-0.5, 0.5))
    return ob


# ---- light -----------------------------------------------------------------------------------------------------------
def lamp(kind, group, energy, loc, towards=None, size=0.1, angle=None, color=(1, 1, 1)):
    light = bpy.data.lights.new(group, kind)
    light.energy, light.color = energy, color
    if kind == "AREA":
        light.shape, light.size = "DISK", size
    elif kind == "SUN":
        light.angle = angle
    else:
        light.shadow_soft_size = size
    ob = bpy.data.objects.new(group, light)
    ob.location = loc
    if towards is not None:
        ob.rotation_mode = "QUATERNION"
        ob.rotation_quaternion = Vector(towards).to_track_quat("-Z", "Y")
    scene.collection.objects.link(ob)
    LIGHTS.setdefault(group, []).append(ob)
    return ob


LIGHTS = {}
# The sun comes in through the window from outside, high on the right; three hours of it. Its direction of travel:
SUNS = {"sun0": (-0.36, -0.89, 0.29), "sun1": (-0.20, -0.93, 0.30), "sun2": (0.02, -0.955, 0.30)}


def lights():
    for name, d in SUNS.items():
        lamp("SUN", name, 14.0, (0, 0, -3), d, angle=math.radians(0.6))
    # The lit world below the window, shining up and in.
    lamp("AREA", "world", 5.0, at(570, 1180, -0.32), (0.0, -0.05, 1.0), 0.75)
    lamp("AREA", "world", 1.4, at(-100, 900, 0.55), (0.75, -0.1, -0.65), 0.9)
    lamp("AREA", "world", 0.9, cat(CW / 2, -500, 0.35), (0.0, -0.8, -0.6), 0.5)
    # The cabin's own lamps: a shaded flood high on the left, one low on the right, and the counter's.
    lamp("AREA", "lamp", 3.0, at(-120, 120, 0.75), (0.55, -0.55, -0.63), 0.18)
    lamp("AREA", "lamp", 0.7, at(1190, 1250, 0.42), (-0.7, 0.45, -0.55), 0.10)
    lamp("AREA", "lamp", 0.55, at(830, 1360, 0.32), (-0.45, -0.75, -0.48), 0.07)
    lamp("AREA", "lamp", 1.3, cat(CW / 2 - 560, -90, 0.42), (0.68, -0.5, -0.53), 0.12)
    lamp("AREA", "lamp", 0.45, cat(CW / 2 + 560, 470, 0.38), (-0.7, 0.4, -0.55), 0.10)


# ---- render ----------------------------------------------------------------------------------------------------------
def camera(name, x, w, h):
    cam = bpy.data.cameras.new(name)
    cam.sensor_fit = "VERTICAL" if h > w else "HORIZONTAL"
    cam.sensor_height = cam.sensor_width = 36.0
    cam.lens = 36.0 * DIST / ((h if h > w else w) / 1000)
    ob = bpy.data.objects.new(name, cam)
    ob.location = (x, 0, DIST)
    scene.collection.objects.link(ob)
    return ob


def render(path, cam, w, h, samples, crop=None):
    scene.camera = cam
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, int(SCALE * 100)
    r.use_border = r.use_crop_to_border = bool(crop)
    if crop:
        x, y, cw, ch = crop
        r.border_min_x, r.border_max_x = x / w, (x + cw) / w
        r.border_min_y, r.border_max_y = 1 - (y + ch) / h, 1 - y / h
    scene.cycles.samples = samples
    r.filepath = path
    bpy.ops.render.render(write_still=True)


cockpit()
counter()
lights()

scene.render.engine = "CYCLES"
c = scene.cycles
c.device, c.use_denoising, c.use_adaptive_sampling, c.adaptive_threshold = "CPU", True, True, 0.015
c.max_bounces, c.diffuse_bounces, c.glossy_bounces = 6, 3, 4
c.sample_clamp_indirect = 4.0
scene.render.film_transparent = True
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (0, 0, 0, 1)
scene.world = world
scene.view_settings.view_transform = "Raw"
s = scene.render.image_settings
s.file_format, s.color_mode, s.color_depth = "PNG", "RGBA", "16"

CAMS = {"main": (camera("main", 0, W, H), W, H, CROP), "counter": (camera("counter", CX, CW, CH), CW, CH, None)}
for view, (cam, w, h, crop) in CAMS.items():
    if ONLY and view != ONLY:
        continue
    for group in ("sun0", "sun1", "sun2", "world", "lamp"):
        if view == "counter" and group in ("sun0", "sun2"):
            continue
        for name, obs in LIGHTS.items():
            for ob in obs:
                ob.hide_render = name != group
        render(f"{OUT}/{view}_{group}.png", cam, w, h, SAMPLES, crop)
    for nt, out, b, em in MATS:
        nt.links.new(em.outputs[0], out.inputs["Surface"])
    c.use_denoising = False
    render(f"{OUT}/{view}_id.png", cam, w, h, 16, crop)
    c.use_denoising = True
    for nt, out, b, em in MATS:
        nt.links.new(b.outputs[0], out.inputs["Surface"])
