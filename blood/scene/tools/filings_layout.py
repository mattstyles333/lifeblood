"""What Filings' modeller and packer share. Art px are of a 1080 x 2340 window, v down; one unit of the model is 100 art
px at the figures' plane. `filings.blood` and `shaders/filings.glsl` say the same numbers."""
import math

PITCH = 18.0            # the camera looks down this much, degrees
DISTANCE = 34.0         # units from art (540, 900) on the paper
STOP = 1.0              # depth of field: the aperture's diameter in units

# A figure's cell, about its middle across: art rows CELL_TOP .. CELL_TOP + CELL_H.
CELL_W, CELL_H, CELL_TOP = 280, 540, 420
GROUND_TOP, GROUND_H = 640, 1040

# Where the four figures and the colon stand across, art px.
PLACES = (142.0, 344.0, 626.0, 828.0)
COLON = 485.0
FEET = tuple((x - 540.0) / 100.0 for x in PLACES)

DISC = ((988.0 - 540.0) / 100.0 * 0.975, -0.75, 0.72, 0.52)     # x, y, radius, height
TUFTS = ((1.55, -5.6, 0.50), (2.55, -4.9, 0.62), (3.35, -6.4, 0.36))

CORE = 0.165            # a stroke's dense body, radius
WIDE, TALL = 1.55, 3.55  # a figure's strokes' box; its foot stands at z FOOT
FOOT = 0.28


def _arc(cx, cy, rx, ry, a0, a1, n=20):
    """Degrees, 0 to the right, 90 down."""
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)),
             cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


def _wires(d):
    """The strokes of figure `d` in a box of 100 x 230, y down."""
    if d == 0:
        return [_arc(50, 62, 50, 62, 180, 360) + _arc(50, 168, 50, 62, 0, 180) + [(0, 62)]]
    if d == 1:
        return [[(14, 52), (62, 2), (62, 230)]]
    if d == 2:
        return [_arc(50, 60, 48, 58, 180, 375) + [(84, 108), (50, 156), (3, 228), (100, 228)]]
    if d == 3:
        return [_arc(48, 56, 46, 55, 205, 445) + [(36, 111)], [(36, 111)] + _arc(49, 170, 50, 60, 272, 515)]
    if d == 4:
        return [[(76, 230), (76, 2), (-4, 164), (108, 164)]]
    if d == 5:
        return [[(92, 3), (13, 3), (8, 108)] + _arc(48, 160, 51, 70, 227, 510)]
    if d == 6:
        return [[(80, 4), (50, 26), (20, 72), (4, 124), (1, 162)] + _arc(50, 162, 49, 66, 180, 535)]
    if d == 7:
        return [[(1, 3), (99, 3), (64, 82), (44, 150), (36, 230)]]
    if d == 8:
        return [_arc(50, 54, 40, 53, 90, 450), _arc(50, 169, 49, 61, 270, 630)]
    return [[(100 - x, 230 - y) for x, y in _wires(6)[0]]]


def strokes(d):
    """Figure `d` as lines of (x, z) in units, about its middle."""
    return [[((x / 100.0 - 0.5) * WIDE, FOOT + (1.0 - y / 230.0) * TALL) for x, y in line] for line in _wires(d)]


def colon():
    return [[(0.0, 1.15)], [(0.0, 2.65)]]
