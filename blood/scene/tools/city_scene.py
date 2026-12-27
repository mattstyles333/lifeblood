"""City's window: the worn aeroplane frame and sill under the glass, path traced.

    nice -n 10 blender -b --factory-startup -t 20 -P tools/city_scene.py -- BAKE [--samples 96]

A moulding is swept along the window's lower edge (RIM in city_land.py): the rubber seal, a metal bead, the reveal,
the ledge with its rounded front, and the panel below it going off into the dark. The camera looks straight on; one
world unit is an art px. Writes BAKE/frame.png, art u 0..1080 and v 660..1420, clear above the seal."""
import math
import random
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, __file__.rsplit('/', 1)[0])
from city_land import RIM, spline  # noqa: E402

args = sys.argv[sys.argv.index('--') + 1:]
OUT = args[0]
SAMPLES = int(args[args.index('--samples') + 1]) if '--samples' in args else 96
R = random.Random(20)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def material(name, base, metal=0.0, rough=0.5, wear=0.0, grain=0.0):
    """A surface with dust and rubbed patches (`wear`) and a fine moulded grain."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    n, link = m.node_tree.nodes, m.node_tree.links.new
    b = n['Principled BSDF']
    b.inputs['Base Color'].default_value = (*base, 1)
    b.inputs['Metallic'].default_value = metal
    b.inputs['Roughness'].default_value = rough
    at = n.new('ShaderNodeNewGeometry')

    def noise(scale, detail=6.0, rough_=0.65):
        t = n.new('ShaderNodeTexNoise')
        t.inputs['Scale'].default_value = scale
        t.inputs['Detail'].default_value = detail
        t.inputs['Roughness'].default_value = rough_
        link(at.outputs['Position'], t.inputs['Vector'])
        return t.outputs['Fac']

    def ramp(src, lo, hi, a, c):
        r = n.new('ShaderNodeMapRange')
        r.inputs['From Min'].default_value, r.inputs['From Max'].default_value = lo, hi
        r.inputs['To Min'].default_value, r.inputs['To Max'].default_value = a, c
        link(src, r.inputs['Value'])
        return r.outputs['Result']

    if wear > 0:
        def mix(fac, a, c):
            x = n.new('ShaderNodeMix')
            x.data_type = 'RGBA'
            link(fac, x.inputs['Factor'])
            if hasattr(a, 'is_linked'):
                link(a, x.inputs['A'])
            else:
                x.inputs['A'].default_value = (*a, 1)
            x.inputs['B'].default_value = (*c, 1)
            return x.outputs['Result']

        mottled = mix(ramp(noise(0.022), 0.42, 0.66, 0.0, 1.0), base, tuple(v * 1.8 for v in base))
        flaked = n.new('ShaderNodeMath')
        flaked.operation = 'MULTIPLY'
        link(ramp(noise(0.030, 8.0, 0.72), 0.565, 0.580, 0.0, wear), flaked.inputs[0])
        link(ramp(noise(0.009, 2.0), 0.54, 0.60, 0.0, 1.0), flaked.inputs[1])
        chips = mix(flaked.outputs[0], mottled, (0.34, 0.32, 0.29))
        specks = mix(ramp(noise(0.21, 2.0), 0.63, 0.68, 0.0, wear * 0.45), chips, (0.16, 0.15, 0.135))
        link(specks, b.inputs['Base Color'])
        link(ramp(noise(0.035), 0.3, 0.7, rough - 0.14, rough + 0.14), b.inputs['Roughness'])
    if grain > 0:
        bump = n.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = grain
        bump.inputs['Distance'].default_value = 1.4
        link(noise(0.42, 3.0), bump.inputs['Height'])
        link(bump.outputs['Normal'], b.inputs['Normal'])
    return m


rubber = material('rubber', (0.008, 0.008, 0.009), rough=0.38, grain=0.3)
bead = material('bead', (0.30, 0.27, 0.24), metal=1.0, rough=0.26, wear=0.25, grain=0.15)
reveal = material('reveal', (0.022, 0.020, 0.019), rough=0.55, wear=0.3, grain=0.5)
ledge = material('ledge', (0.020, 0.0185, 0.017), rough=0.40, wear=0.85, grain=0.75)
panel = material('panel', (0.020, 0.018, 0.017), rough=0.5, wear=0.2, grain=0.5)

q, s = spline(RIM, 5.0)


def sweep(name, profile, mat):
    """`profile` is (distance below the rim, how far toward the eye); the distance grows toward the right, where the
    ledge is wider."""
    verts, faces = [], []
    n, m = len(q), len(profile)
    for i in range(n):
        a, b = q[max(i - 1, 0)], q[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length  # into the wall, downward on the screen
        if ny < 0:
            nx, ny = -nx, -ny
        wide = 0.86 + 0.42 * min(max((q[i][0] - 300) / 700.0, 0.0), 1.0)
        for d, depth in profile:
            dd = d * (wide if d > 34 else 1.0)
            u, v = q[i][0] + nx * dd, q[i][1] + ny * dd
            verts.append((u, -depth, -v))
    for i in range(n - 1):
        for j in range(m - 1):
            k = i * m + j
            faces.append((k, k + 1, k + m + 1, k + m))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(mat)
    for p in mesh.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(ob)
    return ob


def bulge(d0, d1, base, high, steps=10):
    return [(d0 + (d1 - d0) * i / steps, base + high * math.sin(math.pi * i / steps) ** 0.7) for i in range(steps + 1)]


sweep('seal', bulge(-2, 15, 4, 11), rubber)
sweep('gap', [(15, 4), (20, -8), (24, 2)], rubber)
sweep('bead', bulge(23, 33, 6, 9, 8), bead)
sweep('reveal', [(33, 6), (38, -10), (46, 0), (52, 10)], reveal)
sweep('ledge', [(52, 10), (66, 34), (90, 62), (116, 88), (138, 104), (148, 108), (156, 104), (161, 94)], ledge)
sweep('lip', [(161, 94), (164, 66), (170, 62), (174, 72), (182, 70)], bead)
sweep('panel', [(182, 70), (215, 48), (270, 30), (380, 10), (520, -20)], panel)

# Screw heads sunk in the ledge's left end and along the panel.
for u, d, r in ((150, 108, 5.5), (640, 210, 5.0)):
    i = int(((q[:, 0] - u) ** 2).argmin())
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, location=(q[i][0], -(96 if d < 160 else 52), -(q[i][1] + d)))
    o = bpy.context.object
    o.scale = (1, 0.45, 0.7)
    o.data.materials.append(bead)

cam = bpy.data.cameras.new('c')
cam.type = 'ORTHO'
cam.ortho_scale = 1080.0
c = bpy.data.objects.new('c', cam)
c.location = (540, -3000, -1040)
c.rotation_euler = (math.radians(90), 0, 0)
cam.clip_end = 10000
scene.collection.objects.link(c)
scene.camera = c


def area(at, to, size, power, colour):
    light = bpy.data.lights.new('a', 'AREA')
    light.shape = 'DISK'
    light.size = size
    light.energy = power
    light.color = colour
    o = bpy.data.objects.new('a', light)
    o.location = at
    o.rotation_euler = (Vector(to) - Vector(at)).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(o)


# the city's warmth coming in from over the rim, a cabin lamp far to the left, a faint one for Bloody's end
area((560, -190, -640), (560, -40, -1100), 420, 3.2e6, (1.0, 0.68, 0.38))
area((-60, -330, -860), (170, -60, -1120), 120, 1.5e6, (1.0, 0.76, 0.52))
area((1230, -330, -760), (940, -80, -1060), 160, 1.6e6, (1.0, 0.80, 0.60))
area((500, -900, -700), (540, 0, -1150), 700, 1.3e6, (0.62, 0.72, 1.0))

scene.world = bpy.data.worlds.new('w')
scene.world.use_nodes = True
scene.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
scene.render.engine = 'CYCLES'
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.render.film_transparent = True
scene.render.resolution_x, scene.render.resolution_y = 1080, 760
scene.view_settings.view_transform = 'Standard'
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGBA'
scene.render.filepath = OUT + '/frame.png'
bpy.ops.render.render(write_still=True)
