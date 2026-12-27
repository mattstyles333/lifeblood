"""The numbers Desert's bake and packer share: the camera, the suns, the dune's ground and the atlas layout.

The picture is designed on 1080 x 2340. World units: a figure is 1.0 high. Z is up, the camera looks along +Y."""
import math

import numpy as np

W, H = 1080, 2340
FOCAL = 6600.0          # pixels: a figure at FIGURE_AWAY is 330 px high
CAM_Z = 0.92            # above the sand the figures stand on
HORIZON = 632.0         # the row of the horizon
FIGURE_AWAY = 20.0      # the row of figures

# The crest of the near dune, on the ground: screen points it passes through (x, row), far to near.
CREST_SCREEN = [(-200, 938), (20, 962), (180, 992), (330, 1045), (460, 1150), (650, 1340), (830, 1470), (1010, 1580),
                (1240, 1700)]

# The ridge the figures stand in: the row of their feet across the screen. It falls a little to the right, and the
# ground drops away just behind it.
RIDGE_SCREEN = [(-700, 850), (-60, 890), (150, 926), (372, 945), (540, 956), (708, 970), (925, 997), (1080, 1012),
                (1600, 1060)]

# the far dune's crest on screen: (x, row, distance)
FAR = [(-500, 960, 40), (-40, 850, 42), (130, 700, 44), (330, 640, 46), (520, 585, 47), (720, 540, 46), (900, 575, 43),
       (1150, 680, 40), (1600, 700, 40)]

# The part of the picture that is baked, rows.
TOP, BOTTOM = 430, 1750

# Where the four figures and the colon stand across, in pixels at FIGURE_AWAY.
SLOTS = [150, 372, 708, 925]
COLON = 540
SPRITE_W, SPRITE_H = 270, 420
SPRITE_FOOT = 370       # row of the sprite where the ridge is at the figure's foot


def ridge_row(x):
    """The feet's row at screen x, eased."""
    xs, rows = [p[0] for p in RIDGE_SCREEN], [p[1] for p in RIDGE_SCREEN]
    return sum(np.interp(x + d, xs, rows) for d in (-90, -45, 0, 45, 90)) / 5


def mound(dx, dy, much=1.0):
    """Sand banked against a figure's foot, world units from the middle of the foot: higher where the wind comes from."""
    lumps = 1 + 0.12 * np.sin(dx * 23 + 1.3 * np.sin(dx * 11)) + 0.05 * np.sin(dx * 61 + dy * 17)
    bank = (0.030 * np.exp(-(dx / 0.34) ** 4) + 0.052 * np.exp(-((dx + 0.16) / 0.14) ** 2)
            + 0.032 * np.exp(-((dx - 0.19) / 0.12) ** 2))
    return much * bank * lumps * np.exp(-((dy + 0.12) / 0.50) ** 2)


def away_at(row):
    return CAM_Z * FOCAL / (row - HORIZON)


def to_world(x, away):
    return (x - W / 2) * away / FOCAL


CREST = [(to_world(x, away_at(row)), away_at(row)) for x, row in CREST_SCREEN]

# Where the light comes from, unit vectors towards it (x right, y away, z up). The dune's low sun stands behind, so its
# shadows fall towards us and its slip face is black; the stones get it more from the side.
def direction(azimuth, height):
    """`azimuth` in degrees from straight behind the figures (+y), positive to the right."""
    a, h = math.radians(azimuth), math.radians(height)
    return (math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h))


DUNE_SUNS = {'evening': direction(-52, 11), 'morning': direction(52, 11), 'moon': direction(38, 26)}
STONE_SUNS = {'evening': direction(-108, 26), 'morning': direction(108, 26)}
# and the same low sun further behind, for the lit edge
STONE_RIMS = {'evening': direction(-62, 18), 'morning': direction(62, 18)}
