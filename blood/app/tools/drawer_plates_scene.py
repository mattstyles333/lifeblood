"""The drawer's plates in Blender: run by drawer_plates.py, one render a layer.

    blender -b -t 16 -P drawer_plates_scene.py -- THEME OUTDIR SCALE SAMPLES [LAYER...]

The geometry is `arcs.blood`'s: centre, rims at 186, 318, 440 and 552 points. One unit here is 100 points. The camera
looks straight down, so a rim's top face stays a circle exactly where the drawer puts it; its thickness is shown by
shearing everything below the top face outward, up and to the left."""
import math
import sys

sys.dont_write_bytecode = True
import bpy
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
THEME, OUT, SCALE, SAMPLES = args[0], args[1], float(args[2]), int(args[3])
ONLY = [int(a) for a in args[4:]]

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from drawer_plates_themes import THEMES, RADII, LEFT, TOP, RIGHT  # noqa: E402

T = THEMES[THEME]
U = 0.01
SHEAR = T.get("shear", 0.55)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = SAMPLES
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.02
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8
scene.cycles.sample_clamp_indirect = 6.0
scene.render.film_transparent = True
scene.cycles.film_transparent_glass = False
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "Standard"

wide, high = LEFT + RIGHT, TOP
scene.render.resolution_x = round(wide * SCALE)
scene.render.resolution_y = round(high * SCALE)
cam = bpy.data.cameras.new("cam")
cam.type = "ORTHO"
cam.ortho_scale = max(wide, high) * U
cam_o = bpy.data.objects.new("cam", cam)
cam_o.location = ((RIGHT - LEFT) / 2 * U, high / 2 * U, 30)
scene.collection.objects.link(cam_o)
scene.camera = cam_o


def nodes_of(mat):
    mat.use_nodes = True
    n = mat.node_tree.nodes
    return n, mat.node_tree.links


def principled(name, base=(0.02, 0.02, 0.02), rough=0.06, metal=0.0, trans=0.0, ior=1.5, coat=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    n, _ = nodes_of(m)
    p = n["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*base, 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = metal
    p.inputs["Transmission Weight"].default_value = trans
    p.inputs["IOR"].default_value = ior
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Coat Roughness"].default_value = 0.03
    if emit:
        p.inputs["Emission Color"].default_value = (*emit, 1)
        p.inputs["Emission Strength"].default_value = strength
    return m


def math_node(tree, op, a, b=None):
    n = tree.nodes.new("ShaderNodeMath")
    n.operation = op
    for i, v in enumerate([a, b]):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            n.inputs[i].default_value = v
        else:
            tree.links.new(v, n.inputs[i])
    return n.outputs[0]


def world():
    """What the plates reflect. A bevel turned by f from flat shows what stands 90-2f degrees up in the direction it
    faces, so light painted by direction puts each gleam where it is wanted along the rims."""
    w = bpy.data.worlds.new("w")
    scene.world = w
    w.use_nodes = True
    tree = w.node_tree
    tree.nodes.clear()
    coord = tree.nodes.new("ShaderNodeTexCoord")
    sep = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(coord.outputs["Generated"], sep.inputs[0])
    x, y, z = sep.outputs
    az = math_node(tree, "MULTIPLY", math_node(tree, "ARCTAN2", y, x), 180 / math.pi)
    el = math_node(tree, "MULTIPLY", math_node(tree, "ARCSINE", z), 180 / math.pi)
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0
    noise.inputs["Detail"].default_value = 2.0
    tree.links.new(coord.outputs["Generated"], noise.inputs["Vector"])
    broken = math_node(tree, "MAXIMUM", math_node(tree, "MULTIPLY", math_node(tree, "SUBTRACT", noise.outputs["Fac"], 0.45), 9.0), 0.07)

    def bell(value, at, spread):
        d = math_node(tree, "DIVIDE", math_node(tree, "SUBTRACT", value, at), spread)
        return math_node(tree, "EXPONENT", math_node(tree, "MULTIPLY", math_node(tree, "MULTIPLY", d, d), -1))

    total = None
    # Each light: where it stands (degrees round from the right, degrees up), how wide, its colour and strength, and
    # whether it is broken up along its length.
    for az0, el0, da, de, colour, power, cut in T["lights"]:
        lift = bell(el, el0, de)
        if T.get("prism"):
            split = tree.nodes.new("ShaderNodeCombineColor")
            for i, shift in enumerate([-T["prism"], 0, T["prism"]]):
                tree.links.new(bell(el, el0 + shift, de), split.inputs[i])
            lift_colour = split.outputs[0]
        else:
            lift_colour = None
        amount = math_node(tree, "MULTIPLY", bell(az, az0, da), power)
        if cut:
            amount = math_node(tree, "MULTIPLY", amount, broken)
        if lift_colour is None:
            amount = math_node(tree, "MULTIPLY", amount, lift)
        bg = tree.nodes.new("ShaderNodeBackground")
        if lift_colour is None:
            bg.inputs["Color"].default_value = (*colour, 1)
        else:
            mix = tree.nodes.new("ShaderNodeVectorMath")
            mix.operation = "MULTIPLY"
            mix.inputs[1].default_value = colour
            tree.links.new(lift_colour, mix.inputs[0])
            tree.links.new(mix.outputs[0], bg.inputs["Color"])
        tree.links.new(amount, bg.inputs["Strength"])
        if total is None:
            total = bg.outputs[0]
        else:
            add = tree.nodes.new("ShaderNodeAddShader")
            tree.links.new(total, add.inputs[0])
            tree.links.new(bg.outputs[0], add.inputs[1])
            total = add.outputs[0]
    out = tree.nodes.new("ShaderNodeOutputWorld")
    tree.links.new(total, out.inputs["Surface"])


def revolve(name, profile, zt, mat, a0=50.0, a1=200.0, steps=640, wave=None):
    """A solid of revolution round the drawer's centre: `profile` is (radius, height) points, run round from a0 to a1
    degrees, sheared below `zt` so that its side shows outward."""
    verts, faces = [], []
    n = len(profile)
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        for r, z in profile:
            if wave:
                r = r + wave(a, r)
            drop = (z - zt) * SHEAR
            verts.append(((r * math.cos(a) + drop) * U, (r * math.sin(a) - drop) * U, z * U))
    for i in range(steps):
        for j in range(n):
            k = (j + 1) % n
            faces.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.set_sharp_from_angle(angle=math.radians(40))
    mesh.materials.append(mat)
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    # Normals outward, whichever way the profile ran.
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return ob


def slab(R, zt, thick, bevel, inner=0.0, dome=0.0, dome_wide=40.0):
    """The profile of a plate with a rounded top edge and a top that falls off a little toward it."""
    pts = [(inner, zt - thick), (inner, zt)]
    if inner:
        for i in range(1, 9):
            f = math.radians(90 * (1 - i / 8))
            pts.append((inner + bevel - bevel * math.sin(math.radians(90 * i / 8)), zt - bevel + bevel * math.cos(math.radians(90 * i / 8))))
    start = R - bevel - dome_wide
    pts.append((max(inner + bevel, start), zt))
    for i in range(1, 13):
        t = i / 12
        pts.append((start + dome_wide * t, zt - dome * t * t))
    for i in range(1, 17):
        f = math.radians(90 * i / 16)
        pts.append((R - bevel + bevel * math.sin(f), zt - dome - bevel + bevel * math.cos(f)))
    pts.append((R, zt - thick + bevel * 0.5))
    pts.append((R - bevel * 0.5, zt - thick))
    out = []
    for p in pts:
        if not out or (abs(out[-1][0] - p[0]) > 1e-4 or abs(out[-1][1] - p[1]) > 1e-4):
            out.append(p)
    return out


world()
# layer 0 is the hub, on top; layer 3 the widest plate, lowest.
layers = [[] for _ in range(4)]
T["build"](sys.modules[__name__], layers)

for light in T.get("suns", []):
    direction, colour, power, angle = light
    d = bpy.data.lights.new("sun", "SUN")
    d.color, d.energy, d.angle = colour, power, math.radians(angle)
    o = bpy.data.objects.new("sun", d)
    o.rotation_euler = Vector(direction).normalized().to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(o)

for k in range(4):
    if ONLY and k not in ONLY:
        continue
    for j, obs in enumerate(layers):
        for ob in obs:
            ob.visible_camera = j == k
    # Only the box this layer's disc covers is rendered.
    R = RADII[k] + 20
    scene.render.use_border = True
    scene.render.use_crop_to_border = False
    scene.render.border_min_x = max(0.0, (LEFT - R) / wide)
    scene.render.border_max_x = 1.0
    scene.render.border_min_y = 0.0
    scene.render.border_max_y = min(1.0, R / high)
    scene.render.filepath = f"{OUT}/layer{k}.png"
    bpy.ops.render.render(write_still=True)
    print("LAYER DONE", k, flush=True)
