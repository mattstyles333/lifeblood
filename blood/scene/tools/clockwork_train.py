"""The Clockwork movement's numbers: one going train, in art pixels (1080 wide, y down).

An 18,000 beats/h movement: barrel (56) -> centre pinion (7); centre wheel (56) -> third pinion (7); third wheel (45)
-> fourth pinion (6); fourth wheel (60) -> escape pinion (6); escape wheel (15) -> pallet fork -> balance. So the centre
wheel turns once an hour, the fourth once a minute and the escape wheel ten times a minute, at 2.5 Hz. The teeth are
coarser than a real watch of this size has, so that they read through the figures.

`clockwork_bake.py` models from these, `clockwork_pack.py` writes them into shaders/clockwork_art.glsl, and
`clockwork.blood` repeats the ratios and places (change all together).
"""
import math

ART_W, ART_H = 1080, 1440
# The middle of the time: the art is hung on the clock's box by this point.
CLOCK = (540, 800)

# name: (centre, wheel teeth, module px, pinion leaves, pinion module)
ARBORS = {
    'barrel': ((690, 920), 56, 60 / 7, 0, 0.0),
    'centre': ((475, 757), 56, 50 / 7, 7, 60 / 7),
    'third': ((320, 594), 45, 23 / 3, 7, 50 / 7),
    'fourth': ((508, 545), 60, 4.9, 6, 23 / 3),
}
ESCAPE = (610, 420)
ESCAPE_R = 62
ESCAPE_TEETH = 15
ESCAPE_PINION = (6, 4.9)
PALLET = (680, 365)
BALANCE = (770, 280)
BALANCE_R = 180
WINDOW_R = 228

# The milled edge of each cut is a picture of its own (clockwork_rims.py): CUT_W x CUT_H art pixels about a figure's
# middle, made for figures HIGH tall. 0-9, then the colon.
CUT_W, CUT_H, HIGH = 256, 448, 396
CUTS = 11

# The plate that hides it all: a disc with the balance's window in it.
PLATE = (590, 830, 800)
# Screws on the plate: centre, radius, the slot's angle.
PLATE_SCREWS = (((196, 262), 45, 0.55), ((500, 372), 29, -0.35), ((905, 1150), 47, 0.6), ((150, 1122), 21, 1.3))

# The screw Bloody stands on (clockwork.blood's SEAT).
SEAT_SCREW, SEAT_R = (905, 1150), 47

# Sprites of the movers: side in art pixels.
SPRITE = {'barrel': 504, 'centre': 424, 'third': 368, 'fourth': 320, 'escape': 152, 'pallet': 224, 'wind36': 208, 'wind24': 144, 'big': 336}
# The baked texture: one band of still layers, the dark set or the day set as the phone asks, then the movers. A still layer keeps only
# the rows that can show: (x in the texture, first art row, rows).
STILLS = {'plate': (0, 0, 1220), 'back': (ART_W, 40, 1040), 'front': (2 * ART_W, 40, 1040)}
BAND = 1220
# The cuts' edges stand side by side under the movers, from row CUT_TOP.
CUT_TOP = 2060
TEX_W, TEX_H = 3240, CUT_TOP + CUT_H
# A mover's two maps stand side by side at (x, y).
MOVERS = {'barrel': (0, 1220), 'centre': (1008, 1220), 'third': (1856, 1220), 'pallet': (2592, 1220),
          'escape': (2592, 1444), 'fourth': (0, 1724), 'big': (640, 1724), 'wind36': (1312, 1724),
          'wind24': (1728, 1724)}


def mesh_phase(angle, teeth, driven_leaves, direction):
    """The angle of a driven pinion when its driver (with `teeth`) stands at `angle`; `direction` is from the driver's
    centre to the driven one's, counterclockwise with y up. A tooth on the line of centres meets a space."""
    return direction + math.pi - math.pi / driven_leaves + (direction - angle) * teeth / driven_leaves


def toward(a, b):
    """The direction from art place a to art place b, y up."""
    return math.atan2(a[1] - b[1], b[0] - a[0])
