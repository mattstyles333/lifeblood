"""The numbers Desert's bake and packer share: the camera, the suns, the dune's ground and the atlas layout.

The picture is designed on 1080 x 2340. World units: a figure is 1.0 high. Z is up, the camera looks along +Y."""
import math

W, H = 1080, 2340
FOCAL = 6600.0          # pixels: a figure at FIGURE_AWAY is 330 px high
CAM_Z = 0.92            # above the sand the figures stand on
HORIZON = 632.0         # the row of the horizon
FIGURE_AWAY = 20.0      # the row of figures

# The crest of the near dune, on the ground: screen points it passes through (x, row), far to near.
CREST_SCREEN = [(-160, 905), (20, 945), (230, 1040), (460, 1175), (650, 1340), (830, 1470), (1010, 1580), (1240, 1700)]

# The part of the picture that is baked, rows.
TOP, BOTTOM = 430, 1750

# Where the four figures and the colon stand across, in pixels at FIGURE_AWAY.
SLOTS = [150, 350, 612, 815]
COLON = 481
SPRITE_W, SPRITE_H = 270, 420
SPRITE_FOOT = 370       # row of the sprite where the sand is at the figure's foot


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


# The figures' long shadows (the shader's), a low sun almost behind them so they reach down the slope.
SHADOW_SUNS = {'evening': direction(-8, 8), 'morning': direction(8, 8)}
DUNE_SUNS = {'evening': direction(-52, 11), 'morning': direction(52, 11), 'moon': direction(38, 26)}
STONE_SUNS = {'evening': direction(-108, 26), 'morning': direction(108, 26)}
# and the same low sun further behind, for the lit edge
STONE_RIMS = {'evening': direction(-62, 18), 'morning': direction(62, 18)}
