"""The drawer's plates, one entry a theme: a theme added here gets its picture; one without keeps the drawn arcs.

`lights` is what the plates reflect: (degrees round from the right, degrees up, half-width round, half-width up, colour,
strength, broken). The quarter on screen runs from 90 (the top, at the right edge) to 180 (the left). `build` makes the
four layers; `name` is the theme's wire name."""
import math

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
    # The hub's light caught in the edges of the two plates nearest the thumb.
    for k, strength in ((1, 0.55), (2, 0.14)):
        ring(m, layers[k], RADII[k] - 4, zt[k] + 0.3, 1.6, 1.0, m.principled(f"caught{k}", base=(0.02, 0, 0), emit=RED, strength=strength), round_=0.4, a0=136.0, a1=178.0)


def strand(m, layers):
    lacquer = m.principled("lacquer", base=(0.0008, 0.0007, 0.0007), rough=0.04, coat=0.3)
    plates(m, layers, [lacquer] * 4, thick=12.0, bevel=3.5, dome=0.5, dome_wide=20.0)
    zt = heights()
    red = m.principled("ribbon", base=(0.55, 0.004, 0.006), rough=0.08, coat=1.0, emit=(0.5, 0.0, 0.004), strength=0.5)

    def liquid(a, _r):
        return 3.2 * math.sin(a * 11.0) + 1.6 * math.sin(a * 27.0 + 1.3)

    # The one ribbon, poured along the second plate's edge; a hair of red at the hub.
    layers[1].append(m.revolve("ribbon", [(RADII[1] - 9, zt[1] + 0.2), (RADII[1] - 7, zt[1] + 3.6), (RADII[1] - 3, zt[1] + 4.2),
                                          (RADII[1] + 1, zt[1] + 1.2), (RADII[1] - 3, zt[1] - 1.0)], zt[1], red, wave=liquid))
    ring(m, layers[0], RADII[0] + 1, zt[0] + 1, 3.0, 3.0, red, round_=1.4)


def wood(m, name, dark, light):
    """Turned on a lathe: rings of grain round the centre, and the fine grooves the tool left."""
    mat = m.principled(name, rough=0.32, coat=0.35)
    n, links = m.nodes_of(mat)
    tree = mat.node_tree
    geo = n.new("ShaderNodeNewGeometry")
    flat = n.new("ShaderNodeVectorMath")
    flat.operation = "MULTIPLY"
    flat.inputs[1].default_value = (1, 1, 0)
    links.new(geo.outputs["Position"], flat.inputs[0])
    length = n.new("ShaderNodeVectorMath")
    length.operation = "LENGTH"
    links.new(flat.outputs[0], length.inputs[0])
    noise = n.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.6
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    links.new(geo.outputs["Position"], noise.inputs["Vector"])
    warp = m.math_node(tree, "ADD", length.outputs["Value"], m.math_node(tree, "MULTIPLY", noise.outputs["Fac"], 0.55))
    grain = m.math_node(tree, "SINE", m.math_node(tree, "MULTIPLY", warp, 52.0))
    fine = m.math_node(tree, "SINE", m.math_node(tree, "MULTIPLY", warp, 173.0))
    tone = m.math_node(tree, "ADD", m.math_node(tree, "ADD", m.math_node(tree, "MULTIPLY", grain, 0.28), 0.5), m.math_node(tree, "MULTIPLY", fine, 0.14))
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*dark, 1)
    ramp.color_ramp.elements[1].color = (*light, 1)
    links.new(tone, ramp.inputs["Fac"])
    p = n["Principled BSDF"]
    links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.006
    links.new(m.math_node(tree, "SINE", m.math_node(tree, "MULTIPLY", length.outputs["Value"], 70.0)), bump.inputs["Height"])
    links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return mat


def workshop(m, layers):
    w = wood(m, "walnut", (0.0035, 0.0012, 0.0005), (0.024, 0.009, 0.003))
    brass = m.principled("brass", base=(0.78, 0.52, 0.19), rough=0.22, metal=1.0)
    zt = heights()
    plates(m, layers, [w] * 4, thick=15.0, bevel=5.0, dome=2.0, dome_wide=30.0)
    for k in range(4):
        ring(m, layers[k], RADII[k] - 9, zt[k] + 0.6, 2.6, 2.0, brass, round_=0.9)
        ring(m, layers[k], RADII[k] - 17, zt[k] + 0.3, 1.0, 1.4, brass, round_=0.4)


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
    "land": {"build": land, "lights": [(140, 38, 22, 14, (0.85, 0.90, 0.86), 12, True), (105, 50, 30, 18, (1.0, 0.72, 0.45), 2.6, False),
                                       (135, 80, 60, 10, (0.75, 0.82, 0.85), 0.5, False)], "gleam": (222, 232, 214)},
}
