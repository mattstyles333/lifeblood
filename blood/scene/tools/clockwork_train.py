"""The Clockwork movement's numbers: one going train, in art pixels (1080 wide, y down).

An 18,000 beats/h movement: barrel (80) -> centre pinion (10); centre wheel (80) -> third pinion (10); third wheel (75)
-> fourth pinion (10); fourth wheel (70) -> escape pinion (7); escape wheel (15) -> pallet fork -> balance. So the centre
wheel turns once an hour, the fourth once a minute and the escape wheel ten times a minute, at 2.5 Hz.

`clockwork_bake.py` models from these, `clockwork_pack.py` writes them into shaders/clockwork_art.glsl, and
`clockwork.blood` repeats the ratios and places (change all together).
"""
import math

ART_W, ART_H = 1080, 1440
# The middle of the time: the art is hung on the clock's box by this point.
CLOCK = (540, 800)

# name: (centre, wheel teeth, module px, pinion leaves, pinion module)
ARBORS = {
    'barrel': ((690, 920), 80, 6.0, 0, 0.0),
    'centre': ((475, 757), 80, 5.0, 10, 6.0),
    'third': ((320, 594), 75, 4.6, 10, 5.0),
    'fourth': ((508, 545), 70, 4.2, 10, 4.6),
}
ESCAPE = (610, 420)
ESCAPE_R = 62
ESCAPE_TEETH = 15
ESCAPE_PINION = (7, 4.2)
PALLET = (680, 365)
BALANCE = (770, 280)
BALANCE_R = 180
WINDOW_R = 228

# The plate that hides it all: a disc with the balance's window in it.
PLATE = (590, 830, 800)
# Screws on the plate: centre, radius, the slot's angle.
PLATE_SCREWS = (((196, 262), 33, 0.55), ((500, 372), 23, -0.35), ((868, 1112), 29, 0.15), ((150, 1122), 18, 1.3))

# Sprites of the movers: side in art pixels.
SPRITE = {'barrel': 504, 'centre': 424, 'third': 368, 'fourth': 320, 'escape': 152, 'pallet': 224, 'wind36': 208, 'wind24': 144}
# The baked texture: dark's three still layers side by side, day's under them, then the movers.
TEX_W, TEX_H = 3240, 3704
STILLS = {'back': (0, 0), 'front': (ART_W, 0), 'plate': (2 * ART_W, 0)}  # day's: ART_H lower
# A mover's two maps stand side by side at (x, y).
MOVERS = {'barrel': (0, 2880), 'centre': (1008, 2880), 'third': (1856, 2880), 'pallet': (2592, 2880),
          'escape': (2592, 3104), 'fourth': (0, 3384),
          'wind36': (640, 3384), 'wind24': (1056, 3384)}


def mesh_phase(angle, teeth, driven_leaves, direction):
    """The angle of a driven pinion when its driver (with `teeth`) stands at `angle`; `direction` is from the driver's
    centre to the driven one's, counterclockwise with y up. A tooth on the line of centres meets a space."""
    return direction + math.pi - math.pi / driven_leaves + (direction - angle) * teeth / driven_leaves


def toward(a, b):
    """The direction from art place a to art place b, y up."""
    return math.atan2(a[1] - b[1], b[0] - a[0])
