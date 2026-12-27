"""What Nixie's modeller, packer and digit maker share. All places are art pixels of a 1080 x 2340 window: x across,
v down. `shaders/nixie.glsl` says the same numbers."""
import math

TILT = math.radians(7.0)     # the camera looks down this much
TUBES = [135.0, 365.0, 715.0, 945.0]   # the tubes' middles across
COLON_X = 540.0
GLASS_R = 110.0              # a tube's outer radius
GLASS_FOOT, GLASS_SHOULDER, GLASS_DOME, GLASS_PIP = 890.0, 340.0, 268.0, 222.0
DIGIT_V = 592.0              # the middle of a figure
DIGIT_W, DIGIT_H = 138.0, 320.0
# One digit's cell in the distance atlas, art px (1 texel = 1 art px).
CELL_W, CELL_H = 216, 400
DIST_MOST = 96.0             # the distance that reads 1.0; stored as its square root
# Back to front is +y to -y: the cathodes as they are stacked in an IN-18, front first.
STACK = [1, 6, 2, 7, 5, 0, 4, 9, 8, 3]
CATHODE_FRONT, CATHODE_STEP = -40.0, 8.6

# The baked rows.
ART_TOP, ART_H = 180.0, 1240          # the instrument: v 180..1420
TUBE_TOP, TUBE_H = 200.0, 710         # the tubes' own layers: v 200..910

# Lamps on the black panel.
AMBER = [(112.0, 1180.0), (196.0, 1180.0), (280.0, 1180.0), (364.0, 1180.0), (448.0, 1180.0)]
AMBER_R = 27.0
RED = (584.0, 1192.0)
RED_R = 36.0
METER = (845.0, 1225.0, 300.0, 210.0)    # middle, width, height
NEEDLE_PIVOT = (845.0, 1300.0)
NEEDLE_LONG = 132.0
NEEDLE_SWING = math.radians(46.0)        # to each side


def cathode_y(digit):
    return CATHODE_FRONT + CATHODE_STEP * STACK.index(digit)


# ---- the figures: each a few bent wires, in a box w x h, origin top left ----

def _arc(cx, cy, rx, ry, a0, a1, n=24):
    """Degrees, 0 to the right, 90 down."""
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def wires(d):
    """The strokes of figure `d` in its box of 100 x 232."""
    if d == 0:
        return [_arc(50, 62, 46, 56, 180, 360) + _arc(50, 170, 46, 56, 0, 180) + [(4, 62)]]
    if d == 1:
        return [[(56, 6), (56, 226)]]
    if d == 2:
        return [_arc(50, 58, 45, 52, 175, 372) + [(84, 98), (64, 128), (36, 164), (14, 200), (5, 225)] + [(97, 225)]]
    if d == 3:
        return [_arc(48, 58, 43, 52, 200, 450) + [(40, 110)],
                [(40, 110)] + _arc(48, 168, 47, 58, 270, 520)]
    if d == 4:
        return [[(72, 226), (72, 6), (4, 164), (98, 164)]]
    if d == 5:
        return [[(89, 7), (17, 7), (11, 104)] + _arc(48, 158, 47, 68, 228, 512)]
    if d == 6:
        return [[(82, 10), (58, 26), (34, 58), (16, 98), (7, 140)] + _arc(51, 165, 45, 61, 185, 545)]
    if d == 7:
        return [[(5, 7), (96, 7), (70, 72), (50, 134), (38, 226)]]
    if d == 8:
        return [_arc(50, 58, 39, 52, 90, 450), _arc(50, 170, 46, 60, 270, 630)]
    six = wires(6)[0]
    return [[(100 - x, 232 - y) for x, y in six]]


def stroke_points(d):
    """Figure `d` in art px about the figure's middle."""
    return [[((x / 100.0 - 0.5) * DIGIT_W, (y / 232.0 - 0.5) * DIGIT_H) for x, y in line] for line in wires(d)]
