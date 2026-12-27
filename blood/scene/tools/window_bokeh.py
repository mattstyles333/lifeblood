"""Window's street as a lens focused on the pane sees it: nothing but light out of focus, so no edge and no bar can be
read in it. Three depths; every place is fixed here, in art pixels (1080 across, y down), so that the lamps stand clear of
the figures (which take rows 420..800) and no bright light crosses one. NumPy only. Linear light."""
import numpy as np

WARM, AMBER, PALE = (1.0, 0.78, 0.50), (1.0, 0.50, 0.14), (0.90, 0.93, 1.0)
# the three lamps that light the mist (shaders/window.glsl has the same places), and their size
LAMPS = [(128, 226, 34, WARM, 3.2), (968, 318, 24, AMBER, 2.2), (318, 934, 27, WARM, 2.0)]
# far up the street, dim: what shows through the strokes. x, y, radius, colour, light
FAR = [(118, 474, 17, AMBER, .22), (176, 668, 25, WARM, .11), (142, 748, 11, WARM, .16),
       (338, 520, 13, WARM, .20), (406, 604, 29, AMBER, .06), (372, 716, 16, PALE, .07),
       (530, 556, 21, WARM, .10), (560, 704, 14, AMBER, .14),
       (662, 486, 24, AMBER, .14), (742, 640, 12, WARM, .26), (668, 740, 19, WARM, .09),
       (884, 530, 15, PALE, .12), (946, 610, 27, AMBER, .09), (902, 722, 13, WARM, .20),
       (64, 590, 14, PALE, .07), (1022, 494, 18, WARM, .10), (262, 420, 12, WARM, .12),
       (800, 420, 16, AMBER, .10), (470, 470, 10, PALE, .10), (500, 820, 22, AMBER, .09),
       (860, 880, 30, AMBER, .07), (150, 868, 18, AMBER, .08), (706, 868, 12, WARM, .10)]


def disc(out, xs, ys, x, y, r, colour, light, soft):
    """A lens's disc: flat, a touch brighter towards its rim, soft over `soft` pixels."""
    d = np.hypot(xs - x, ys - y)
    a = np.clip((r - d) / soft + 0.5, 0, 1)
    a = a * a * (3 - 2 * a)
    a *= 0.85 + 0.3 * np.clip(d / r, 0, 1) ** 4
    out += (a * light)[..., None] * np.array(colour, np.float32)


def street(sky, left, top, wide, high, out_w, out_h):
    """(far, near): far HxWx3, near HxWx4 premultiplied by its cover, over the art rectangle left, top, wide, high."""
    xs = left + (np.arange(out_w, dtype=np.float32) + 0.5) * wide / out_w
    ys = top + (np.arange(out_h, dtype=np.float32) + 0.5) * high / out_h
    xs, ys = np.meshgrid(xs, ys)
    far = np.zeros((out_h, out_w, 3), np.float32)
    near = np.zeros((out_h, out_w, 4), np.float32)
    rng = np.random.default_rng(11)
    if sky == 'night':
        far += 0.0012 * np.array((0.85, 0.95, 1.15), np.float32)
        for x, y, r, colour, light in FAR:
            disc(far, xs, ys, x, y, r, colour, light * 0.9, 3.0 + r * 0.45)
            disc(far, xs, ys, x + rng.uniform(-44, 44), y + rng.uniform(-60, 60), r * 0.45, colour, light * 0.6, 5.0)
        for _ in range(90):   # pinpricks far off
            x, y = rng.uniform(-60, 1140), rng.uniform(150, 1000)
            disc(far, xs, ys, x, y, rng.uniform(4, 8), (WARM, AMBER, PALE)[rng.integers(3)], rng.uniform(.015, .06), 4.0)
        for x, y, r, colour, light in LAMPS:
            disc(far, xs, ys, x, y, r, colour, light, 7.0)
            # its light lying down the wet road
            road = np.exp(-((xs - x) / (r * 0.8)) ** 2) * np.clip((ys - y - r) / 60, 0, 1) * np.exp(-np.maximum(ys - y, 0) / 150)
            far += (road * light * 0.025)[..., None] * np.array(colour, np.float32)
    else:
        # a deep cool morning: a grey-blue sky over soft dark masses, every boundary tens of pixels wide
        def blob(x, y, rx, ry):
            return np.exp(-(((xs - x) / rx) ** 4 + ((ys - y) / ry) ** 4))
        sky_light = np.clip((ys - 120) / 420, 0, 1)[..., None]
        far[:] = (1 - sky_light) * np.array((0.20, 0.27, 0.36), np.float32) + sky_light * np.array((0.040, 0.058, 0.082), np.float32)
        for _ in range(26):
            x, y = rng.uniform(-60, 1140), rng.uniform(470, 1050)
            m = blob(x, y, rng.uniform(70, 170), rng.uniform(90, 260))[..., None]
            tone = rng.uniform(0.2, 2.6)
            far = far * (1 - m * 0.75) + m * 0.75 * np.array((0.032, 0.046, 0.066), np.float32) * tone
        for _ in range(34):   # gaps of pale sky and wet roofs between the masses, far out of focus
            x, y = rng.uniform(0, 1080), rng.uniform(420, 820)
            m = blob(x, y, rng.uniform(16, 38), rng.uniform(30, 80))[..., None]
            far = far * (1 - m * 0.8) + m * 0.8 * np.array((0.085, 0.115, 0.155), np.float32) * rng.uniform(0.5, 1.2)
        for x, y, r, colour, light in FAR:
            disc(far, xs, ys, x, y, r * 1.2, PALE, light * 0.6, 12.0)
    return far, near
