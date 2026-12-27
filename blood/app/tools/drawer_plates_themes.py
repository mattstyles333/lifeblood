"""The drawer's plates, one entry a theme: a theme added here gets its picture; one without keeps the drawn arcs.

`lights` is what the plates reflect: (degrees round from the right, degrees up, half-width round, half-width up, colour,
strength, broken). The quarter on screen runs from 90 (the top, at the right edge) to 180 (the left). `build` makes the
four layers; `name` is the theme's wire name."""
import math
import random

# `arcs.blood`'s rims: the hub, then three plates outward.
RADII = [186, 318, 440, 552]
# What the picture covers, in points from the wheel's centre: to the left, up, and past it to the right.
LEFT, TOP, RIGHT = 460, 580, 20

WARM = (1.0, 0.80, 0.62)
RED = (1.0, 0.012, 0.008)
COOL = (0.55, 0.72, 1.0)


def heights(step=18.0):
    """The top of each layer: the hub highest."""
    return [3 * step, 2 * step, step, 0.0]


def glow(m, name, colour, strength, R, soft=70.0, floor=0.04):
    """A light lying under a hub: brightest just inside its rim, fading toward the centre."""
    mat = m.bpy.data.materials.new(name)
    n, links = m.nodes_of(mat)
    n.clear()
    tree = mat.node_tree
    geo = n.new("ShaderNodeNewGeometry")
    length = n.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    flat = n.new("ShaderNodeVectorMath")
    flat.operation = "MULTIPLY"
    flat.inputs[1].default_value = (1, 1, 0)
    links.new(geo.outputs["Position"], flat.inputs[0])
    links.new(flat.outputs[0], length.inputs[0])
    rad = m.math_node(tree, "MULTIPLY", length.outputs["Value"], 100.0)
    near = m.math_node(tree, "DIVIDE", m.math_node(tree, "SUBTRACT", rad, R - 10), soft)
    bell = m.math_node(tree, "EXPONENT", m.math_node(tree, "MULTIPLY", m.math_node(tree, "MULTIPLY", near, near), -1))
    e = n.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*colour, 1)
    links.new(m.math_node(tree, "MULTIPLY", m.math_node(tree, "ADD", bell, floor), strength), e.inputs["Strength"])
    out = n.new("ShaderNodeOutputMaterial")
    links.new(e.outputs[0], out.inputs["Surface"])
    return mat


def plates(m, layers, mats, thick=13.0, bevel=4.0, dome=2.0, dome_wide=46.0, zt=None):
    zt = zt or heights()
    for k in range(4):
        layers[k].append(m.revolve(f"plate{k}", m.slab(RADII[k], zt[k], thick, bevel, dome=dome, dome_wide=dome_wide), zt[k], mats[k]))


def ring(m, layer, R, zt, wide, tall, mat, round_=1.5, **kw):
    """A band from R - wide to R, `tall` high, its edges rounded."""
    layer.append(m.revolve(f"ring{R}", m.slab(R, zt, tall, round_, inner=R - wide, dome_wide=0.0), zt, mat, **kw))


def cast(m, layers):
    glass = [m.principled(f"glass{k}", base=(0.030, 0.022, 0.020), rough=0.06, trans=0.94, ior=1.5, coat=0.6) for k in range(4)]
    zt = heights(22.0)
    plates(m, layers, glass, thick=19.0, bevel=5.0, dome=2.8, dome_wide=50.0)
    # Red light inside the hub, and a little of it spilling under the first plate.
    layers[0].append(m.revolve("ember", [(0, zt[0] - 22), (RADII[0] - 6, zt[0] - 22), (RADII[0] - 6, zt[0] - 23), (0, zt[0] - 23)],
                               zt[0] - 22, glow(m, "ember", (1.0, 0.004, 0.002), 0.55, RADII[0], soft=34.0, floor=0.05), a0=30.0))
    ring(m, layers[0], RADII[0] + 1.5, zt[0] - 11, 2.4, 3.0, m.principled("hot", base=(0.02, 0, 0), emit=RED, strength=1.3), round_=0.8, a0=40.0)


def strand(m, layers):
    lacquer = m.principled("lacquer", base=(0.0008, 0.0007, 0.0007), rough=0.04, coat=0.3)
    plates(m, layers, [lacquer] * 4, thick=12.0, bevel=3.5, dome=0.5, dome_wide=20.0)
    zt = heights()
    red = m.principled("ribbon", base=(0.30, 0.002, 0.004), rough=0.04, coat=1.0, emit=(0.5, 0.0, 0.004), strength=0.16)

    # The same thin wet line of red at the hub and along the second plate's edge.
    ring(m, layers[1], RADII[1] + 1, zt[1] + 1, 3.0, 3.0, red, round_=1.4)
    ring(m, layers[0], RADII[0] + 1, zt[0] + 1, 3.0, 3.0, red, round_=1.4)


def wood(m, name, dark, light):
    """One board, turned: its grain runs across the plates in uneven lines, oiled matt."""
    mat = m.principled(name, rough=0.55)
    n, links = m.nodes_of(mat)
    tree = mat.node_tree
    geo = n.new("ShaderNodeNewGeometry")
    stretch = n.new("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    stretch.inputs[1].default_value = (0.22, 2.6, 1.0)
    links.new(geo.outputs["Position"], stretch.inputs[0])
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.7
    noise.inputs["Detail"].default_value = 7.0
    noise.inputs["Roughness"].default_value = 0.66
    noise.inputs["Distortion"].default_value = 0.8
    links.new(stretch.outputs[0], noise.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.40
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].position = 0.64
    ramp.color_ramp.elements[1].color = (*light, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], n["Principled BSDF"].inputs["Base Color"])
    return mat


def workshop(m, layers):
    w = wood(m, "walnut", (0.004, 0.0014, 0.0005), (0.075, 0.030, 0.010))
    brass = m.principled("brass", base=(0.78, 0.52, 0.19), rough=0.22, metal=1.0)
    zt = heights()
    plates(m, layers, [w] * 4, thick=15.0, bevel=5.0, dome=2.0, dome_wide=30.0)
    for k in range(4):
        ring(m, layers[k], RADII[k] - 10, zt[k] + 0.6, 2.4, 2.0, brass, round_=0.9)


def voyage(m, layers):
    metal = m.principled("steel", base=(0.62, 0.58, 0.52), rough=0.17, metal=1.0)
    gilt = m.principled("gilt", base=(0.85, 0.66, 0.36), rough=0.2, metal=1.0)
    zt = heights(8.0)
    for k in range(4):
        ring(m, layers[k], RADII[k], zt[k], 6.5 if k else 8.0, 12.0, metal, round_=2.6)
        ring(m, layers[k], RADII[k] - 11, zt[k] - 4, 1.2, 3.0, gilt if k == 0 else metal, round_=0.55)


def glass(m, layers):
    clear = m.principled("prism", base=(0.05, 0.065, 0.085), rough=0.03, trans=0.95, ior=1.52)
    plates(m, layers, [clear] * 4, thick=14.0, bevel=7.0, dome=1.0, dome_wide=40.0)


def signal(m, layers):
    black = m.principled("anodised", base=(0.012, 0.013, 0.015), rough=0.34, metal=1.0)
    tick = m.principled("tick", base=(0.42, 0.44, 0.46), rough=0.45, metal=1.0, emit=(0.35, 0.38, 0.4), strength=0.16)
    zt = heights()
    plates(m, layers, [black] * 4, thick=12.0, bevel=2.2, dome=0.6, dome_wide=20.0)
    for k in range(4):
        R = RADII[k]
        step = 0.9 * 318 / R
        a, i = 90.0 - 8, 0
        while a < 190:
            long = 11.0 if i % 5 == 0 else 5.5
            layers[k].append(m.revolve("tick", [(R - 7 - long, zt[k] + 0.05), (R - 7, zt[k] + 0.05), (R - 7, zt[k] + 0.35), (R - 7 - long, zt[k] + 0.35)],
                                       zt[k], tick, a0=a, a1=a + 0.62 * 100 / R, steps=1))
            a += step
            i += 1


def land(m, layers):
    stone = m.principled("stone", rough=0.16, coat=0.6)
    n, links = m.nodes_of(stone)
    tree = stone.node_tree
    geo = n.new("ShaderNodeNewGeometry")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 9.0
    noise.inputs["Roughness"].default_value = 0.68
    links.new(geo.outputs["Position"], noise.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.38
    ramp.color_ramp.elements[0].color = (0.0025, 0.0028, 0.0026, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.022, 0.021, 0.018, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    p = n["Principled BSDF"]
    links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    wet = m.math_node(tree, "MAXIMUM", m.math_node(tree, "MULTIPLY", m.math_node(tree, "SUBTRACT", noise.outputs["Fac"], 0.45), 1.6), 0.05)
    links.new(wet, p.inputs["Roughness"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.8
    bump.inputs["Distance"].default_value = 0.05
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], p.inputs["Normal"])

    def rough_edge(a, _r):
        return 1.6 * math.sin(a * 23.0) + 1.1 * math.sin(a * 61.0 + 2.0) + 0.7 * math.sin(a * 143.0)

    zt = heights()
    for k in range(4):
        layers[k].append(m.revolve(f"rock{k}", m.slab(RADII[k], zt[k], 14.0, 5.0, dome=3.0, dome_wide=30.0), zt[k], stone, steps=1400, wave=rough_edge))


def clockwork(m, layers):
    """A watch's own steel: blackened plates with a polished brass bead at each rim and a fine second line inside it."""
    black = m.principled("blackened", base=(0.030, 0.022, 0.016), rough=0.34, metal=1.0)
    brass = m.principled("bead", base=(0.80, 0.52, 0.23), rough=0.14, metal=1.0, emit=(0.30, 0.19, 0.07), strength=0.06)
    zt = heights()
    plates(m, layers, [black] * 4, thick=14.0, bevel=3.0, dome=1.2, dome_wide=26.0)
    for k in range(4):
        ring(m, layers[k], RADII[k] - 3, zt[k] + 0.8, 4.2, 2.6, brass, round_=1.2)
        ring(m, layers[k], RADII[k] - 14, zt[k] + 0.4, 1.2, 1.0, brass, round_=0.45)


def inside(m, layers):
    """The board's own stuff: matt black solder mask, its cut edge, and one thin gold trace just inside each rim."""
    mask = m.principled("mask", base=(0.006, 0.0065, 0.006), rough=0.55)
    gold = m.principled("trace", base=(0.83, 0.58, 0.22), rough=0.28, metal=1.0, emit=(0.45, 0.27, 0.07), strength=0.10)
    zt = heights()
    plates(m, layers, [mask] * 4, thick=12.0, bevel=2.0, dome=0.0, dome_wide=0.0)
    for k in range(4):
        ring(m, layers[k], RADII[k] - 7, zt[k] + 0.7, 2.6, 1.4, gold, round_=0.6)


def shore(m, layers):
    """The beach itself: plates of wet black sand, rippled and grainy, a broken line of foam left along each rim and a
    few pebbles and bits of sea glass washed up with it."""
    sand = m.principled("wet_sand", base=(0.030, 0.026, 0.023), rough=0.30, coat=0.35)
    n, links = m.nodes_of(sand)
    geo = n.new("ShaderNodeNewGeometry")
    wave = n.new("ShaderNodeTexWave")
    wave.bands_direction = "DIAGONAL"
    wave.inputs["Scale"].default_value = 3.4
    wave.inputs["Distortion"].default_value = 5.0
    wave.inputs["Detail"].default_value = 2.0
    links.new(geo.outputs["Position"], wave.inputs["Vector"])
    ripple = n.new("ShaderNodeBump")
    ripple.inputs["Strength"].default_value = 1.0
    ripple.inputs["Distance"].default_value = 0.07
    links.new(wave.outputs["Fac"], ripple.inputs["Height"])
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 55.0
    noise.inputs["Detail"].default_value = 2.0
    links.new(geo.outputs["Position"], noise.inputs["Vector"])
    grain = n.new("ShaderNodeBump")
    grain.inputs["Strength"].default_value = 1.0
    grain.inputs["Distance"].default_value = 0.03
    links.new(noise.outputs["Fac"], grain.inputs["Height"])
    links.new(ripple.outputs["Normal"], grain.inputs["Normal"])
    links.new(grain.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])
    foam = m.principled("foam", base=(0.45, 0.50, 0.55), rough=0.35, emit=(0.60, 0.68, 0.75), strength=0.30)
    glass = m.principled("glass_sea", base=(0.10, 0.30, 0.26), rough=0.42, coat=0.3, emit=(0.14, 0.42, 0.36), strength=0.09)
    stone = m.principled("pebble", base=(0.050, 0.046, 0.042), rough=0.24, coat=0.5)

    def washed(a, _r):
        return 2.2 * math.sin(a * 9.0 + 0.6) + 1.3 * math.sin(a * 23.0 + 2.0) + 0.6 * math.sin(a * 71.0)

    zt = heights()
    rng = random.Random(11)

    def lump(k, name, r, at, size, flat, mat):
        profile = [(size * math.cos(t), size * flat * math.sin(t)) for t in (q * math.pi / 8.0 for q in range(5))]
        ob = m.revolve(name, [(0.0, 0.0)] + profile, 0.0, mat, a0=0.0, a1=360.0, steps=10)
        ob.location = (r * math.cos(at) * m.U, r * math.sin(at) * m.U, (zt[k] + 0.4) * m.U)
        layers[k].append(ob)

    for k in range(4):
        layers[k].append(m.revolve(f"sand{k}", m.slab(RADII[k], zt[k], 14.0, 5.0, dome=2.2, dome_wide=26.0), zt[k], sand, steps=1400, wave=washed))
        # The foam: bubbles of many sizes strung along the rim, thick in places, gone in others.
        for i in range(900):
            a = math.radians(rng.uniform(88.0, 182.0))
            deg = math.degrees(a)
            thick = 0.5 + 0.5 * math.sin(deg * 0.31 + k * 2.1) * math.sin(deg * 0.83 + k)
            if rng.random() > 0.25 + 0.75 * thick:
                continue
            back = abs(rng.gauss(0.0, 1.0)) * (1.5 + 4.5 * thick)
            r = RADII[k] - 3.0 - back + washed(a, 0.0)
            lump(k, f"foam{k}_{i}", r, a, 0.5 + 1.7 * rng.random() ** 3, 0.55, foam)
        for i in range(12):
            a = math.radians(rng.uniform(88.0, 182.0))
            size = 2.4 + 4.0 * rng.random() ** 2.0
            lump(k, f"washed{k}_{i}", RADII[k] - rng.uniform(12.0, 30.0), a, size, 0.45, glass if rng.random() < 0.35 else stone)


def desert(m, layers):
    """Weathered sandstone: bedded in thin strata, pitted, its edges worn uneven."""
    stone = m.principled("sandstone", rough=0.62)
    n, links = m.nodes_of(stone)
    tree = stone.node_tree
    geo = n.new("ShaderNodeNewGeometry")
    stretch = n.new("ShaderNodeVectorMath")
    stretch.operation = "MULTIPLY"
    stretch.inputs[1].default_value = (0.7, 2.2, 1.0)
    links.new(geo.outputs["Position"], stretch.inputs[0])
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 7.0
    noise.inputs["Detail"].default_value = 11.0
    noise.inputs["Roughness"].default_value = 0.76
    links.new(stretch.outputs[0], noise.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.38
    ramp.color_ramp.elements[0].color = (0.020, 0.008, 0.003, 1)
    ramp.color_ramp.elements[1].position = 0.66
    ramp.color_ramp.elements[1].color = (0.150, 0.066, 0.026, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    p = n["Principled BSDF"]
    links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.9
    bump.inputs["Distance"].default_value = 0.07
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], p.inputs["Normal"])

    def worn(a, _r):
        return 1.4 * math.sin(a * 17.0 + 1.0) + 0.9 * math.sin(a * 47.0) + 0.5 * math.sin(a * 131.0 + 3.0)

    zt = heights()
    # The worn lip the low sun catches, a thread just inside each rim.
    lip = m.principled("lip", base=(0.30, 0.13, 0.05), rough=0.7, emit=(0.55, 0.24, 0.08), strength=0.22)
    for k in range(4):
        layers[k].append(m.revolve(f"stone{k}", m.slab(RADII[k], zt[k], 15.0, 4.0, dome=1.6, dome_wide=20.0), zt[k], stone, steps=1400, wave=worn))
        layers[k].append(m.revolve(f"lip{k}", m.slab(RADII[k] - 2.0, zt[k] + 0.9, 2.0, 0.9, inner=RADII[k] - 4.6, dome_wide=0.0), zt[k] + 0.9, lip, steps=1400, wave=worn))


def ice(m, layers):
    """Plates of clear black ice: broken round their rims, frozen bubbles just under the face."""
    clear = m.principled("ice", base=(0.030, 0.070, 0.105), rough=0.07, coat=0.6, emit=(0.10, 0.22, 0.34), strength=0.10)
    milk = m.principled("frozen", base=(0.34, 0.40, 0.46), rough=0.45, emit=(0.45, 0.60, 0.75), strength=0.34)
    broken = m.principled("broken", base=(0.40, 0.50, 0.58), rough=0.22, emit=(0.55, 0.74, 0.90), strength=0.40)

    # (flakes off the edge: flat chords and sharp steps, no smooth wave)
    def chipped(a, _r):
        saw = abs((a * 23.0 + math.sin(a * 7.0)) % 2.0 - 1.0)
        fine = abs((a * 89.0) % 2.0 - 1.0)
        return 5.5 * saw * saw * (0.5 + 0.5 * math.sin(a * 5.0 + 2.0)) + 1.6 * fine - 2.0

    zt = heights()
    for k in range(4):
        layers[k].append(m.revolve(f"sheet{k}", m.slab(RADII[k], zt[k], 14.0, 2.5, dome=1.0, dome_wide=16.0), zt[k], clear, steps=1400, wave=chipped))
        layers[k].append(m.revolve(f"break{k}", m.slab(RADII[k] - 0.8, zt[k] + 0.7, 1.6, 0.6, inner=RADII[k] - 3.0, dome_wide=0.0), zt[k] + 0.7, broken, steps=1400, wave=chipped))

    # Bubbles frozen in just under each rim: flat pale discs in loose strings, few and of many sizes.
    rng = random.Random(15)
    for k in range(4):
        for _ in range(64):
            at = math.radians(rng.uniform(88.0, 182.0))
            r = RADII[k] - rng.uniform(8.0, 30.0)
            size = 1.4 + 5.5 * rng.random() ** 2.5
            for i in range(rng.choice((1, 1, 2, 3))):
                a, s = at + i * size * 1.5 / r, size * (1.0 - 0.22 * i)
                layers[k].append(m.revolve(f"bubble{k}_{_}_{i}", [(0.0, 0.0), (s, 0.0), (s * 0.6, s * 0.3), (0.0, s * 0.4)], 0.0,
                                           milk, a0=0.0, a1=360.0, steps=16))
                ob = layers[k][-1]
                ob.location = (r * math.cos(a) * m.U, r * math.sin(a) * m.U, (zt[k] + 0.2) * m.U)

def web(m, layers):
    """Dark wet bark, a dry grass stalk lying along each rim, and dew on it."""
    bark = m.principled("bark", base=(0.012, 0.009, 0.006), rough=0.30)
    straw = m.principled("straw", base=(0.23, 0.14, 0.050), rough=0.38)
    dew = m.principled("dew", base=(0.55, 0.60, 0.52), rough=0.04, metal=0.9, emit=(0.9, 0.72, 0.40), strength=0.06)
    n, links = m.nodes_of(bark)
    geo = n.new("ShaderNodeNewGeometry")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 11.0
    noise.inputs["Detail"].default_value = 6.0
    links.new(geo.outputs["Position"], noise.inputs["Vector"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.08
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def grain(a, _r):
        return 0.8 * math.sin(a * 37.0 + 2.0) * math.sin(a * 9.0) + 0.3 * math.sin(a * 131.0)

    zt = heights()
    rng = random.Random(17)
    for k in range(4):
        layers[k].append(m.revolve(f"bark{k}", m.slab(RADII[k], zt[k], 14.0, 3.0, dome=0.6, dome_wide=14.0), zt[k], bark, steps=1400, wave=grain))
        layers[k].append(m.revolve(f"stalk{k}", m.slab(RADII[k] - 1.0, zt[k] + 2.4, 3.6, 1.7, inner=RADII[k] - 4.8, dome_wide=0.0),
                                   zt[k] + 2.4, straw, steps=1400))
        # Dew: a few large drops among many small, on the stalk and just inside it.
        for i in range(70):
            at = math.radians(rng.uniform(88.0, 182.0))
            size = 1.0 + 4.6 * rng.random() ** 3.0
            r = RADII[k] - 3.0 - (rng.uniform(5.0, 20.0) if i % 3 == 0 else 0.0)
            profile = [(size * math.cos(t), size * 0.8 * math.sin(t)) for t in (j * math.pi / 16.0 for j in range(9))]
            ob = m.revolve(f"drop{k}_{i}", [(0.0, 0.0)] + profile, 0.0, dew, a0=0.0, a1=360.0, steps=20)
            ob.location = (r * math.cos(at) * m.U, r * math.sin(at) * m.U, (zt[k] + 3.0) * m.U)
            layers[k].append(ob)

def filings(m, layers):
    """Plates of worn steel, black paper on each face's middle, and iron filings standing along the rims."""
    paper = m.principled("paper", base=(0.006, 0.0055, 0.005), rough=0.78)
    steel = m.principled("worn", base=(0.17, 0.16, 0.145), rough=0.42, metal=1.0)
    iron = m.principled("iron", base=(0.30, 0.27, 0.23), rough=0.30, metal=1.0)
    for mat, scale, strength, deep_ in ((paper, 55.0, 1.0, 0.03), (steel, 70.0, 0.6, 0.02)):
        n, links = m.nodes_of(mat)
        geo = n.new("ShaderNodeNewGeometry")
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 6.0
        links.new(geo.outputs["Position"], noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = strength
        bump.inputs["Distance"].default_value = deep_
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def worn(a, _r):
        return 0.45 * math.sin(a * 47.0 + 1.0) * math.sin(a * 11.0) + 0.3 * math.sin(a * 191.0)

    zt = heights()
    rng = random.Random(18)
    for k in range(4):
        layers[k].append(m.revolve(f"sheet{k}", m.slab(RADII[k], zt[k], 14.0, 3.0, dome=0.3, dome_wide=10.0), zt[k], paper, steps=1400))
        layers[k].append(m.revolve(f"edge{k}", m.slab(RADII[k], zt[k] + 1.6, 3.8, 1.4, inner=RADII[k] - 7.0, dome_wide=0.0),
                                   zt[k] + 1.6, steel, steps=1400, wave=worn))
        # Each sliver is a thin spike of three sides. They point out from the plate, as the field would set them, and
        # gather in clumps with bare steel between.
        verts, faces = [], []
        clumps = [(rng.uniform(88.0, 182.0), rng.uniform(0.6, 2.6)) for _ in range(34)]
        for i in range(2600):
            if i % 4:
                at, wide = clumps[rng.randrange(len(clumps))]
                deg = rng.gauss(at, wide)
            else:
                deg = rng.uniform(88.0, 182.0)
            a = math.radians(deg)
            r = RADII[k] - abs(rng.gauss(2.0, 4.5))
            x, y, z = r * math.cos(a), r * math.sin(a), zt[k] + 2.6
            lean = a + rng.gauss(0.0, 0.45)
            long_, thick = 1.6 + 6.0 * rng.random() ** 2.0, rng.uniform(0.35, 0.8)
            tip = (x + long_ * math.cos(lean), y + long_ * math.sin(lean), z + long_ * rng.uniform(0.1, 0.8))
            base = len(verts)
            for j in range(3):
                t = j * math.tau / 3.0 + rng.random()
                verts.append(((x - thick * math.sin(lean) * math.cos(t)) * m.U, (y + thick * math.cos(lean) * math.cos(t)) * m.U,
                              (z + thick * math.sin(t)) * m.U))
            verts.append(tuple(v * m.U for v in tip))
            faces += [(base, base + 1, base + 3), (base + 1, base + 2, base + 3), (base + 2, base, base + 3), (base, base + 2, base + 1)]
        mesh = m.bpy.data.meshes.new(f"grains{k}")
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(iron)
        ob = m.bpy.data.objects.new(f"grains{k}", mesh)
        m.scene.collection.objects.link(ob)
        layers[k].append(ob)


def candles(m, layers):
    """The tray's own iron: dark hammered plates with a turned lip, and old wax run and set on them."""
    iron = m.principled("iron", base=(0.016, 0.012, 0.010), rough=0.46, metal=0.85)
    lip = m.principled("lip", base=(0.060, 0.040, 0.026), rough=0.34, metal=1.0)
    wax = m.principled("wax", base=(0.20, 0.105, 0.032), rough=0.22, coat=0.5, emit=(1.0, 0.36, 0.05), strength=0.004)
    for mat, scale, deep_ in ((iron, 16.0, 0.09), (lip, 40.0, 0.03), (wax, 9.0, 0.02)):
        n, links = m.nodes_of(mat)
        geo = n.new("ShaderNodeNewGeometry")
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 4.0
        links.new(geo.outputs["Position"], noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.8
        bump.inputs["Distance"].default_value = deep_
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def forged(a, _r):
        return 0.7 * math.sin(a * 23.0 + 1.3) * math.sin(a * 7.0) + 0.35 * math.sin(a * 97.0)

    zt = heights()
    rng = random.Random(19)
    for k in range(4):
        layers[k].append(m.revolve(f"tray{k}", m.slab(RADII[k], zt[k], 14.0, 3.5, dome=0.6, dome_wide=16.0), zt[k], iron, steps=1400))
        layers[k].append(m.revolve(f"lip{k}", m.slab(RADII[k], zt[k] + 3.0, 6.0, 2.6, inner=RADII[k] - 8.0, dome_wide=0.0),
                                   zt[k] + 3.0, lip, steps=1400, wave=forged))
        # Wax that ran over the lip and set: a few low pools, each with smaller drops beside it.
        for i in range(3):
            at = rng.uniform(94.0 + 28.0 * i, 116.0 + 28.0 * i)
            for j in range(5):
                big = j == 0
                size = rng.uniform(8.0, 12.0) if big else rng.uniform(1.8, 4.5)
                a = math.radians(at + (0.0 if big else rng.uniform(-6.0, 6.0) * 320.0 / RADII[k]))
                r = RADII[k] - (7.0 if big else rng.uniform(3.0, 22.0))
                profile = [(size * math.cos(t), size * 0.20 * math.sin(t)) for t in (q * math.pi / 16.0 for q in range(9))]
                ob = m.revolve(f"wax{k}_{i}_{j}", [(0.0, 0.0)] + profile, 0.0, wax, a0=0.0, a1=360.0, steps=28,
                               wave=lambda t, _r, s=size, p=rng.random() * 6.0: s * (0.24 * math.sin(t * 2.0 + p) + 0.14 * math.sin(t * 5.0 + p * 2.0)))
                ob.location = (r * math.cos(a) * m.U, r * math.sin(a) * m.U, (zt[k] + 3.0) * m.U)
                layers[k].append(ob)

def city(m, layers):
    """The cabin window: a dark scratched pane in a frame of worn aluminium with its rivets, the city's lamps behind."""
    pane = m.principled("pane", base=(0.004, 0.005, 0.007), rough=0.07, coat=0.5)
    alu = m.principled("alu", base=(0.42, 0.40, 0.37), rough=0.38, metal=1.0)
    scratch = m.principled("scratch", base=(0.20, 0.20, 0.20), rough=0.5)
    lamps = [m.principled(f"lamp{i}", base=(0.01, 0.006, 0.002), emit=c, strength=e)
             for i, (c, e) in enumerate([((1.0, 0.46, 0.08), 1.1), ((1.0, 0.64, 0.24), 1.8), ((0.85, 0.90, 1.0), 0.8)])]
    n, links = m.nodes_of(alu)
    geo = n.new("ShaderNodeNewGeometry")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 24.0
    noise.inputs["Detail"].default_value = 9.0
    noise.inputs["Roughness"].default_value = 0.75
    links.new(geo.outputs["Position"], noise.inputs["Vector"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.9
    bump.inputs["Distance"].default_value = 0.035
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def worn(a, _r):
        return 0.45 * math.sin(a * 37.0 + 2.0) * math.sin(a * 11.0) + 0.25 * math.sin(a * 151.0)

    def flat(name, r, deg, long_, wide, z, mat, layer):
        """A short stroke on a face, at radius r, `long_` points long."""
        span = math.degrees(long_ / r)
        layer.append(m.revolve(name, [(r - wide, z), (r, z), (r, z + 0.25), (r - wide, z + 0.25)], z, mat, a0=deg, a1=deg + span, steps=3))

    zt = heights()
    rng = random.Random(20)
    for k in range(4):
        layers[k].append(m.revolve(f"pane{k}", m.slab(RADII[k], zt[k], 14.0, 3.0, dome=1.4, dome_wide=40.0), zt[k], pane, steps=1400))
        layers[k].append(m.revolve(f"frame{k}", m.slab(RADII[k], zt[k] + 3.0, 6.0, 2.8, inner=RADII[k] - 12.0, dome_wide=0.0),
                                   zt[k] + 3.0, alu, steps=1400, wave=worn))
        # The seal between the frame and the pane: a second, finer lip.
        ring(m, layers[k], RADII[k] - 16.0, zt[k] + 0.9, 1.6, 1.2, alu, round_=0.6)
        for i in range(7):
            a = math.radians(93.0 + 13.0 * i + 3.0 * k)
            r = RADII[k] - 6.0
            head = m.revolve(f"rivet{k}_{i}", [(0.0, 0.0), (3.6, 0.0), (3.0, 1.6), (1.6, 2.3), (0.0, 2.5)], zt[k] + 2.8, alu, a0=0.0, a1=360.0, steps=24)
            head.location = (r * math.cos(a) * m.U, r * math.sin(a) * m.U, (zt[k] + 2.8) * m.U)
            layers[k].append(head)
        inner = RADII[k - 1] if k else 70.0
        # Lamps below the glass, gathered along a few streets.
        for street in range(5):
            at, out = rng.uniform(95.0, 175.0), rng.uniform(inner + 16.0, RADII[k] - 30.0)
            turn = rng.uniform(-0.5, 0.5)
            for i in range(16):
                a = math.radians(at + i * 0.9 * 320.0 / RADII[k])
                r = min(max(out + turn * i * 5.0 + rng.uniform(-2.0, 2.0), inner + 12.0), RADII[k] - 22.0)
                size = rng.uniform(0.6, 1.5)
                dot = m.revolve(f"lamp{k}_{street}_{i}", [(0.0, 0.0), (size, 0.0), (0.0, 0.4)], zt[k] + 1.6, lamps[rng.choice((0, 0, 0, 1, 2))], a0=0.0, a1=360.0, steps=8)
                dot.location = (r * math.cos(a) * m.U, r * math.sin(a) * m.U, (zt[k] + 1.6) * m.U)
                layers[k].append(dot)
        # Hair scratches, nearly all one way, as a pane is wiped.
        for i in range(60):
            flat(f"scratch{k}_{i}", rng.uniform(inner + 10.0, RADII[k] - 22.0), rng.uniform(92.0, 176.0), rng.uniform(3.0, 22.0), rng.uniform(0.15, 0.35), zt[k] + 1.7, scratch, layers[k])


def hive(m, layers):
    """Warm beeswax: plates of it with a soft pale lip, and capped cells in a honeycomb over each, no two alike."""
    wax = m.principled("beeswax", base=(0.070, 0.034, 0.008), rough=0.36, coat=0.35)
    lip = m.principled("waxlip", base=(0.30, 0.16, 0.035), rough=0.28, coat=0.5, emit=(1.0, 0.45, 0.05), strength=0.006)
    caps = [m.principled(f"cap{i}", base=c, rough=0.34, coat=0.4) for i, c in
            enumerate(((0.085, 0.040, 0.008), (0.120, 0.060, 0.012), (0.060, 0.026, 0.006), (0.150, 0.080, 0.018)))]
    for mat, scale, deep_ in [(wax, 22.0, 0.04), (lip, 30.0, 0.03)] + [(c, 26.0, 0.035) for c in caps]:
        n, links = m.nodes_of(mat)
        geo = n.new("ShaderNodeNewGeometry")
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 4.0
        links.new(geo.outputs["Position"], noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.7
        bump.inputs["Distance"].default_value = deep_
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def soft(a, _r):
        return 1.1 * math.sin(a * 17.0 + 0.7) * math.sin(a * 5.0) + 0.4 * math.sin(a * 53.0)

    zt = heights()
    rng = random.Random(21)
    cell = 17.0  # a cell's corner radius, points
    for k in range(4):
        layers[k].append(m.revolve(f"comb{k}", m.slab(RADII[k], zt[k], 14.0, 3.5, dome=0.6, dome_wide=16.0), zt[k], wax, steps=1400))
        layers[k].append(m.revolve(f"waxlip{k}", m.slab(RADII[k], zt[k] + 3.0, 6.0, 2.8, inner=RADII[k] - 8.0, dome_wide=0.0),
                                   zt[k] + 3.0, lip, steps=1400, wave=soft))
        inner = RADII[k - 1] if k else 0.0
        row = 0
        y = 0.0
        while y < RADII[k]:
            x = -RADII[k] - (row % 2) * cell * 0.866
            while x < cell:
                r = math.hypot(x, y)
                if inner + cell * 0.3 < r < RADII[k] - 8.0 - cell * 0.8:
                    size = cell * rng.uniform(0.86, 0.93)
                    high = rng.uniform(1.6, 3.0)
                    profile = [(size, 0.0), (size * 0.93, high * 0.55), (size * 0.70, high * 0.85), (size * 0.36, high), (0.0, high * 0.94)]
                    ob = m.revolve(f"cell{k}_{row}_{int(x)}", [(0.0, 0.0)] + profile, 0.0, caps[rng.randrange(4)], a0=30.0, a1=390.0, steps=6)
                    ob.location = (x * m.U, y * m.U, zt[k] * m.U)
                    layers[k].append(ob)
                x += cell * 1.732
            y += cell * 1.5
            row += 1


def nixie(m, layers):
    """The instrument's own case: plates of black crackle paint in worn aluminium rims, with a few slotted screws."""
    paint = m.principled("crackle", base=(0.007, 0.006, 0.0055), rough=0.42)
    alu = m.principled("alu", base=(0.36, 0.33, 0.29), rough=0.36, metal=1.0)
    slot = m.principled("slot", base=(0.015, 0.012, 0.01), rough=0.6)
    for mat, scale, strength, deep_ in ((paint, 34.0, 1.0, 0.05), (alu, 90.0, 0.25, 0.012)):
        n, links = m.nodes_of(mat)
        geo = n.new("ShaderNodeNewGeometry")
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 5.0
        links.new(geo.outputs["Position"], noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = strength
        bump.inputs["Distance"].default_value = deep_
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def worn(a, _r):
        return 0.5 * math.sin(a * 61.0 + 1.0) * math.sin(a * 13.0) + 0.3 * math.sin(a * 173.0)

    zt = heights()
    rng = random.Random(16)
    for k in range(4):
        layers[k].append(m.revolve(f"panel{k}", m.slab(RADII[k], zt[k], 14.0, 3.0, dome=0.4, dome_wide=10.0), zt[k], paint, steps=1400))
        layers[k].append(m.revolve(f"rim{k}", m.slab(RADII[k], zt[k] + 1.8, 4.0, 1.4, inner=RADII[k] - 9.0, dome_wide=0.0),
                                   zt[k] + 1.8, alu, steps=1400, wave=worn))
        for deg in ((104.0, 149.0), (121.0, 168.0), (96.0, 137.0), (112.0, 158.0))[k]:
            a, r = math.radians(deg), RADII[k] - 24.0
            head = m.revolve(f"screw{k}_{deg}", [(0.0, 0.0), (7.0, 0.0), (6.4, 2.6), (3.5, 3.6), (0.0, 3.8)], zt[k] + 0.4, alu, a0=0.0, a1=360.0, steps=40)
            head.location = (r * math.cos(a) * m.U, r * math.sin(a) * m.U, (zt[k] + 0.4) * m.U)
            turn = rng.uniform(0.0, 180.0)
            cut = m.revolve(f"slot{k}_{deg}", [(0.0, 0.0), (5.6, 0.0), (5.6, 0.7), (0.0, 0.7)], zt[k] + 4.2, slot, a0=turn - 9.0, a1=turn + 9.0, steps=4)
            other = m.revolve(f"slot2{k}_{deg}", [(0.0, 0.0), (5.6, 0.0), (5.6, 0.7), (0.0, 0.7)], zt[k] + 4.2, slot, a0=turn + 171.0, a1=turn + 189.0, steps=4)
            for ob in (cut, other):
                ob.location = (r * math.cos(a) * m.U, r * math.sin(a) * m.U, (zt[k] + 4.0) * m.U)
            layers[k] += [head, cut, other]


def deep(m, layers):
    """Deep's ledge turned on a lathe: dark basalt, wet, its edges worn and uneven."""
    stone = m.principled("basalt", rough=0.2, coat=0.7)
    n, links = m.nodes_of(stone)
    geo = n.new("ShaderNodeNewGeometry")
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.5
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Roughness"].default_value = 0.7
    links.new(geo.outputs["Position"], noise.inputs["Vector"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.40
    ramp.color_ramp.elements[0].color = (0.0018, 0.0024, 0.0032, 1)
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.016, 0.021, 0.027, 1)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], n["Principled BSDF"].inputs["Base Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 1.0
    bump.inputs["Distance"].default_value = 0.05
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def worn(a, _r):
        return 1.0 * math.sin(a * 19.0) + 0.7 * math.sin(a * 53.0 + 1.0) + 0.45 * math.sin(a * 131.0)

    zt = heights()
    for k in range(4):
        layers[k].append(m.revolve(f"basalt{k}", m.slab(RADII[k], zt[k], 14.0, 5.0, dome=3.0, dome_wide=30.0), zt[k], stone, steps=1400, wave=worn))


def jungle(m, layers):
    """Wet bark with moss on it: furrowed along the round, its edges uneven, cushions of moss along each rim."""
    bark = m.principled("bark", rough=0.28, coat=0.6)
    moss = m.principled("moss", rough=0.75)
    for mat, stretch, scale, low, high, deep_ in ((bark, (2.6, 0.7, 1.0), 5.0, (0.004, 0.0025, 0.001, 1), (0.040, 0.026, 0.010, 1), 0.07),
                                                  (moss, (1.0, 1.0, 1.0), 26.0, (0.004, 0.010, 0.0012, 1), (0.060, 0.135, 0.012, 1), 0.06)):
        n, links = m.nodes_of(mat)
        geo = n.new("ShaderNodeNewGeometry")
        along = n.new("ShaderNodeVectorMath")
        along.operation = "MULTIPLY"
        along.inputs[1].default_value = stretch
        links.new(geo.outputs["Position"], along.inputs[0])
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = scale
        noise.inputs["Detail"].default_value = 9.0
        noise.inputs["Roughness"].default_value = 0.68
        links.new(along.outputs[0], noise.inputs["Vector"])
        ramp = n.new("ShaderNodeValToRGB")
        ramp.color_ramp.elements[0].position = 0.40
        ramp.color_ramp.elements[0].color = low
        ramp.color_ramp.elements[1].position = 0.70
        ramp.color_ramp.elements[1].color = high
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], n["Principled BSDF"].inputs["Base Color"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 1.0
        bump.inputs["Distance"].default_value = deep_
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], n["Principled BSDF"].inputs["Normal"])

    def gnarled(a, _r):
        return 1.3 * math.sin(a * 13.0) + 0.9 * math.sin(a * 37.0 + 2.0) + 0.5 * math.sin(a * 101.0)

    def tufted(a, _r):
        clump = max(0.0, math.sin(a * 7.0 + 1.3) + 0.6 * math.sin(a * 17.0))
        return clump * (2.2 + 1.2 * math.sin(a * 89.0) + 0.8 * math.sin(a * 211.0)) - 0.6

    zt = heights()
    for k in range(4):
        layers[k].append(m.revolve(f"bark{k}", m.slab(RADII[k], zt[k], 14.0, 6.0, dome=3.5, dome_wide=30.0), zt[k], bark, steps=1400, wave=gnarled))
        layers[k].append(m.revolve(f"moss{k}", m.slab(RADII[k] - 3, zt[k] + 1.2, 3.2, 1.6, inner=RADII[k] - 11, dome_wide=0.0), zt[k] + 1.2, moss, steps=1400, wave=tufted))


def window(m, layers):
    """Old dark window wood, worn and painted over, its rims rounded, with water standing on them in drops."""
    import random

    import bmesh
    w = wood(m, "sash", (0.0012, 0.0011, 0.0010), (0.030, 0.022, 0.016))
    water = m.principled("water", base=(0.80, 0.86, 0.92), rough=0.015, trans=1.0, ior=1.33, coat=0.5)
    zt = heights()
    plates(m, layers, [w] * 4, thick=14.0, bevel=5.5, dome=2.6, dome_wide=26.0)
    rng = random.Random(9)
    for k in range(4):
        # the bead of the glazing just inside each rim
        ring(m, layers[k], RADII[k] - 13, zt[k] + 1.6, 3.0, 3.0, w, round_=1.4)
        a = 92.0
        while a < 184.0:
            big = rng.random() < 0.18
            size = rng.uniform(3.4, 5.6) if big else rng.uniform(1.0, 2.8)
            r = RADII[k] - rng.uniform(3.0, 11.0) - (rng.uniform(8.0, 30.0) if rng.random() < 0.2 else 0.0)
            mesh = m.bpy.data.meshes.new("drop")
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=4, radius=size * m.U)
            bm.to_mesh(mesh)
            bm.free()
            mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
            mesh.materials.append(water)
            ob = m.bpy.data.objects.new("drop", mesh)
            turn = math.radians(a)
            ob.location = (r * math.cos(turn) * m.U, r * math.sin(turn) * m.U, (zt[k] + size * 0.12) * m.U)
            ob.scale = (1.0, 1.18 if big else 1.0, 0.55)
            m.scene.collection.objects.link(ob)
            layers[k].append(ob)
            a += math.degrees((size * 2.0 + rng.uniform(1.0, 26.0)) / RADII[k])


def lights(warm=1.0, warm_colour=WARM, ember=RED, red=1.0):
    """Gleams on the upper left, red toward the thumb's end, and a faint second line along each plate's side."""
    return [
        (137, 34, 58, 6, warm_colour, 15 * warm, False),
        (139, 33, 11, 8, warm_colour, 190 * warm, True),
        (128, 52, 13, 9, warm_colour, 12 * warm, True),
        (117, 33, 5, 8, warm_colour, 80 * warm, False),
        (163, 31, 7, 9, warm_colour, 90 * warm, True),
        (150, 62, 24, 14, warm_colour, 1.6 * warm, False),
        (94, 31, 11, 10, ember, 24 * red, False),
        (112, 80, 40, 7, warm_colour, 0.14 * warm, False),
        (135, -28, 45, 8, warm_colour, 2.0 * warm, False),
    ]


THEMES = {
    "cast": {"build": cast, "lights": lights(), "gleam": (255, 226, 196)},
    "strand": {"build": strand, "lights": lights(warm=1.1, warm_colour=(1.0, 0.9, 0.86), red=0.7), "gleam": (255, 190, 180)},
    "world": {"build": workshop, "lights": [(135, 45, 50, 25, WARM, 2.6, False), (140, 30, 18, 9, WARM, 16, True), (100, 62, 40, 22, (1.0, 0.62, 0.36), 1.6, False),
                                            (135, 80, 60, 10, WARM, 0.35, False), (135, -30, 50, 10, WARM, 1.0, True)],
              "suns": [((0.55, 0.45, 0.62), (1.0, 0.70, 0.42), 0.9, 12)], "gleam": (255, 214, 150)},
    "voyage": {"build": voyage, "lights": [(45, 40, 40, 22, (1.0, 0.86, 0.62), 12, False), (128, 42, 26, 11, (1.0, 0.86, 0.62), 7, False),
                                           (100, 30, 16, 14, (1.0, 0.75, 0.45), 6, False), (170, 30, 14, 14, COOL, 1.6, False),
                                           (135, -28, 60, 12, COOL, 0.7, False), (135, 82, 80, 14, (0.7, 0.75, 0.85), 0.25, False)],
               "suns": [((0.7, 0.7, 0.5), (1.0, 0.84, 0.60), 2.6, 1.5)], "gleam": (255, 232, 184)},
    "glass": {"build": glass, "lights": [(136, 36, 24, 7, (1.0, 1.0, 1.0), 26, True), (104, 34, 16, 9, COOL, 18, False), (165, 30, 12, 10, COOL, 12, True),
                                         (112, 80, 45, 9, COOL, 0.35, False), (135, -30, 55, 9, (0.8, 0.9, 1.0), 3.0, True)],
              "prism": 5.0, "gleam": (214, 232, 255)},
    "signal": {"build": signal, "lights": [(135, 46, 28, 16, (0.82, 0.87, 0.92), 3.6, False), (100, 40, 16, 16, (0.82, 0.87, 0.92), 1.4, False),
                                           (130, 84, 50, 9, (0.8, 0.85, 0.9), 0.35, False)], "gleam": (222, 236, 244)},
    "clockwork": {"build": clockwork, "lights": [(137, 40, 36, 14, WARM, 5.0, False), (139, 33, 12, 8, WARM, 60, True), (117, 33, 5, 8, WARM, 30, False),
                                                 (163, 31, 7, 9, WARM, 30, True), (135, 80, 60, 10, (0.85, 0.88, 0.92), 0.4, False),
                                                 (135, -30, 55, 10, WARM, 1.4, False)], "gleam": (255, 222, 160)},
    "inside": {"build": inside, "lights": [(135, 45, 45, 26, WARM, 3.2, False), (138, 32, 16, 9, WARM, 12, False), (100, 55, 30, 20, (1.0, 0.72, 0.45), 1.5, False),
                                           (135, 80, 70, 10, (0.85, 0.88, 0.92), 0.5, False), (135, -30, 60, 12, WARM, 1.2, False)],
               "gleam": (255, 214, 140)},
    "desert": {"build": desert, "lights": [(140, 34, 34, 14, (1.0, 0.66, 0.36), 7.0, False), (168, 28, 12, 10, (1.0, 0.58, 0.28), 12, True),
                                           (105, 48, 30, 18, (1.0, 0.70, 0.44), 2.2, False), (135, 80, 60, 10, (0.80, 0.82, 0.90), 0.3, False)],
               "suns": [((-0.75, 0.35, 0.55), (1.0, 0.64, 0.34), 1.1, 8)], "gleam": (255, 204, 146)},
    "shore": {"build": shore, "lights": [(137, 40, 34, 13, (0.78, 0.86, 1.0), 6.5, False), (139, 33, 9, 8, (0.86, 0.92, 1.0), 44, True),
                                         (163, 31, 8, 9, (0.80, 0.90, 1.0), 26, True), (105, 50, 30, 16, (0.60, 0.72, 1.0), 1.8, False),
                                         (135, 80, 60, 10, (0.75, 0.82, 0.95), 0.4, False), (135, -30, 55, 10, (1.0, 0.72, 0.46), 0.7, False)],
              "gleam": (214, 230, 255)},
    "ice": {"build": ice, "lights": [(140, 36, 26, 10, (0.80, 0.90, 1.0), 14, True), (163, 30, 9, 9, (0.85, 0.93, 1.0), 60, True),
                                     (105, 48, 30, 14, (0.66, 0.80, 1.0), 2.4, False), (135, 80, 60, 10, (0.75, 0.84, 1.0), 0.35, False),
                                     (135, -30, 55, 9, (0.80, 0.90, 1.0), 2.0, True), (96, 32, 8, 8, (1.0, 0.70, 0.44), 14, False)],
            "gleam": (222, 240, 255)},
    "web": {"build": web, "lights": [(137, 40, 34, 14, (1.0, 0.80, 0.52), 6.0, False), (139, 33, 9, 8, (1.0, 0.86, 0.62), 36, True),
                                     (105, 52, 30, 16, (0.70, 0.84, 0.72), 2.0, False), (163, 31, 8, 9, (1.0, 0.70, 0.36), 26, True),
                                     (135, 80, 60, 10, (0.75, 0.85, 0.80), 0.4, False), (135, -30, 55, 10, (1.0, 0.66, 0.30), 1.0, False)],
            "gleam": (255, 224, 164)},
    "filings": {"build": filings, "lights": [(137, 40, 34, 14, (1.0, 0.78, 0.55), 6.0, False), (139, 33, 9, 8, (1.0, 0.82, 0.60), 34, True),
                                             (105, 52, 30, 16, (0.78, 0.82, 0.92), 2.2, False), (163, 31, 8, 9, (1.0, 0.72, 0.46), 24, True),
                                             (135, 80, 60, 10, (0.80, 0.83, 0.90), 0.4, False), (135, -30, 55, 10, (1.0, 0.70, 0.45), 1.0, False)],
                "gleam": (255, 226, 196)},
    "candles": {"build": candles, "lights": [(137, 40, 34, 14, (1.0, 0.62, 0.24), 6.0, False), (139, 33, 9, 8, (1.0, 0.66, 0.28), 36, True),
                                            (163, 31, 8, 9, (1.0, 0.52, 0.14), 20, True), (105, 50, 30, 16, (1.0, 0.60, 0.30), 1.8, False),
                                            (135, 80, 60, 10, (0.80, 0.82, 0.92), 0.3, False), (135, -30, 55, 10, (1.0, 0.50, 0.14), 1.2, False)],
                "gleam": (255, 196, 112)},
    "city": {"build": city, "lights": [(137, 40, 34, 14, (1.0, 0.78, 0.52), 5.0, False), (139, 33, 9, 8, (1.0, 0.80, 0.55), 32, True),
                                       (105, 52, 30, 16, (0.62, 0.74, 1.0), 2.2, False), (163, 31, 8, 9, (0.70, 0.80, 1.0), 18, True),
                                       (135, 80, 60, 10, (0.80, 0.84, 0.95), 0.4, False), (135, -30, 55, 10, (1.0, 0.66, 0.30), 1.0, False)],
             "gleam": (255, 224, 180)},
    "hive": {"build": hive, "lights": [(137, 40, 34, 14, (1.0, 0.66, 0.26), 6.0, False), (139, 33, 9, 8, (1.0, 0.74, 0.34), 30, True),
                                      (163, 31, 8, 9, (1.0, 0.54, 0.12), 18, True), (105, 50, 30, 16, (1.0, 0.68, 0.36), 2.4, False),
                                      (135, 80, 60, 10, (0.85, 0.82, 0.88), 0.4, False), (135, -30, 55, 10, (1.0, 0.54, 0.10), 1.2, False)],
             "gleam": (255, 204, 112)},
    "nixie": {"build": nixie, "lights": [(137, 40, 34, 12, (1.0, 0.84, 0.66), 5.0, False), (139, 33, 10, 8, (1.0, 0.80, 0.58), 34, True),
                                         (163, 31, 8, 9, (1.0, 0.48, 0.10), 40, True), (105, 50, 30, 16, (1.0, 0.72, 0.45), 1.8, False),
                                         (135, 80, 60, 10, (0.82, 0.84, 0.90), 0.4, False), (135, -30, 55, 10, (1.0, 0.56, 0.20), 1.2, False)],
              "gleam": (255, 190, 120)},
    "jungle": {"build": jungle, "lights": [(135, 40, 34, 14, (0.82, 0.95, 0.70), 8.0, False), (150, 30, 12, 10, (0.90, 1.0, 0.75), 16, True),
                                           (105, 55, 34, 16, (0.62, 0.85, 0.55), 2.4, False), (135, 80, 60, 10, (0.75, 0.85, 0.80), 0.4, False),
                                           (135, -30, 55, 10, (0.70, 0.90, 0.60), 1.0, False)], "gleam": (206, 238, 176)},
    "window": {"build": window, "lights": [(137, 38, 30, 12, WARM, 6.0, False), (139, 33, 10, 8, WARM, 40, True), (100, 55, 34, 16, (0.70, 0.80, 0.95), 2.2, False),
                                           (165, 32, 10, 9, (0.70, 0.80, 0.95), 14, True), (135, 80, 60, 10, (0.75, 0.82, 0.95), 0.4, False),
                                           (135, -30, 55, 10, WARM, 1.0, False)], "gleam": (206, 222, 240)},
    "deep": {"build": deep, "lights": [(112, 58, 34, 14, (0.55, 0.74, 0.90), 7.0, True), (135, 40, 22, 12, (0.55, 0.74, 0.90), 9.0, True),
                                       (100, 75, 50, 10, (0.45, 0.66, 0.85), 0.9, False)], "gleam": (188, 218, 238)},
    "land": {"build": land, "lights": [(140, 38, 22, 14, (0.85, 0.90, 0.86), 12, True), (105, 50, 30, 18, (1.0, 0.72, 0.45), 2.6, False),
                                       (135, 80, 60, 10, (0.75, 0.82, 0.85), 0.5, False)], "gleam": (222, 232, 214)},
}

# What the packing does to every render, so that it sits on black: along each rim the light is broken into a few short hot
# places (degrees up from the left, half-width, strength) with the lines all but gone between them, and the faces are
# taken down to black but for a faint reflection just inside the rim.
SPOTS = [
    [(41, 7, 1.5), (73, 4, 0.8)],
    [(33, 5, 1.6), (57, 3, 0.9), (81, 5, 0.6)],
    [(47, 5, 1.6), (22, 3, 0.9), (72, 4, 0.7)],
    [(37, 6, 1.5), (63, 3, 1.1), (17, 4, 0.7), (86, 4, 0.5)],
]
# `face` is what is left of a face (`hub` of the hub's), `lamp` what the wood has more under the lamp, `band` how far in
# from the edge the rim's work reaches, `dim` what is left of a line between its hot places.
FINISH = {"face": 0.09, "lamp": 0.0, "band": 9.0, "dim": 0.22, "hub": 0.8}
for name, own in {"strand": {"band": 13.0, "face": 0.06, "hub": 0.1}, "world": {"face": 0.05, "lamp": 0.32, "band": 14.0, "dim": 0.22, "hub": 0.2},
                  "voyage": {"face": 1.0, "band": 14.0, "hub": 1.0}, "glass": {"hub": 0.1}, "signal": {"face": 0.2, "band": 22.0, "hub": 0.2},
                  "land": {"face": 0.3, "dim": 0.3, "hub": 0.3},
                  "desert": {"face": 0.22, "band": 10.0, "dim": 0.6, "hub": 0.3},
                  "filings": {"face": 0.34, "band": 20.0, "dim": 0.6, "hub": 0.3},
                  "web": {"face": 0.34, "band": 24.0, "dim": 0.6, "hub": 0.3},
                  "candles": {"face": 0.36, "band": 20.0, "dim": 0.34, "hub": 0.3},
                  "city": {"face": 0.5, "band": 20.0, "dim": 0.5, "hub": 0.4},
                  "hive": {"face": 0.55, "band": 20.0, "dim": 0.45, "hub": 0.45},
                  "nixie": {"face": 0.34, "band": 14.0, "dim": 0.55, "hub": 0.3},
                  "ice": {"face": 0.30, "band": 30.0, "dim": 0.5, "hub": 0.3},
                  "shore": {"face": 0.75, "band": 20.0, "dim": 0.6, "hub": 0.45},
                  "jungle": {"face": 0.3, "band": 15.0, "dim": 0.6, "hub": 0.3},
                  "window": {"face": 0.3, "band": 16.0, "dim": 0.55, "hub": 0.3},
                  "deep": {"face": 0.4, "band": 14.0, "dim": 0.4, "hub": 0.3},
                  "clockwork": {"face": 0.2, "band": 17.0, "dim": 0.4, "hub": 0.3},
                  "inside": {"face": 0.34, "band": 14.0, "dim": 0.55, "hub": 0.3}}.items():
    THEMES[name]["finish"] = own
for theme in THEMES.values():
    theme["finish"] = {**FINISH, **theme.get("finish", {})}
