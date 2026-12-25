#!/usr/bin/env python3
"""Draws the sheets and the clip of Bloody into build/pet/. Run by tools/pet.sh show, after it has built."""
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = "build/pet"
os.makedirs(OUT, exist_ok=True)

IDLE, ASLEEP, WORKING, NEEDS, DONE, OFFLINE = range(6)
RAIN, SUN, COLD, SNOW = 1, 2, 3, 4
KINDS = {"Land": 0, "Signal": 1, "Glass": 2}


def line(state=IDLE, weather=0, hat=0, calm=0, touches=0, busy=0.0, lx=0.0, ly=0.0, x=0.5, y=0.8, tall=0.25,
         kind=1, day=0.5, dt=1 / 60, draw=1):
    return (f"{state} {weather} {hat} {calm} {touches} {busy} {lx} {ly} {x} {y} {tall} {kind} {day} "
            f"0 0 0 0 0 {dt} {draw}\n")


# Where he stands in each scene, in parts of the window: x, his feet's y, his body's height. Home's lines end near 0.31,
# the page marks are at 0.86 and the dock is below them; the quote moves up under the lines when he is on.
PLACE = {0: (0.50, 0.775, 0.14), 1: (0.54, 0.775, 0.14), 2: (0.50, 0.775, 0.14)}
SECONDS = 1.5  # how long each background has run


def run(lines, w, h, samples=4, detail=0, step=False):
    env = {**os.environ, "PET_SECONDS": str(SECONDS)}
    if step:
        env["PET_STEP"] = "1"
    done = subprocess.run(["build/pet_render", str(w), str(h), str(samples), str(detail)],
                          input="".join(lines).encode(), capture_output=True, env=env)
    if done.returncode:
        sys.exit(done.stderr.decode()[-2000:])
    size = w * h * 4
    frames = [Image.frombytes("RGBa", (w, h), done.stdout[i:i + size]) for i in range(0, len(done.stdout), size)]
    return frames, done.stderr.decode().strip().splitlines()


def still(w, h, **wish):
    """One settled picture of him: a second and a half of steps, then draw. A touch lands `after` steps before the end."""
    steps = wish.pop("steps", 130)  # not mid-blink
    after = wish.pop("after", 0)
    x, y, tall = PLACE[wish.get("kind", 1)]
    wish = {"x": x, "y": y, "tall": tall, **wish}
    quiet = {**wish, "draw": 0}
    early = {**quiet, "touches": 0} if after else quiet
    frames, log = run([line(**early)] * steps + [line(**quiet)] * after + [line(**wish)], w, h)
    return frames[-1], log[-1]


def scene(kind, day, w, h):
    path = f"{OUT}/bg_{kind}_{int(day * 100)}_{w}x{h}.png"
    if not os.path.exists(path):
        env = {**os.environ, "KIND": str(KINDS[kind])}
        subprocess.run(["build/render", path, str(day), "0.55", "0", "0", f"{w}x{h}", "1.5"], env=env, check=True,
                       stdout=subprocess.DEVNULL)
    return Image.open(path).convert("RGBA")


def over(back, him):
    out = back.convert("RGBa")
    # Premultiplied "over".
    from PIL import ImageChops
    alpha = him.getchannel("a")
    keep = ImageChops.invert(alpha)
    bands = [ImageChops.add(f, ImageChops.multiply(b, keep)) for f, b in zip(him.split()[:3], out.split()[:3])]
    return Image.merge("RGB", bands)


FONT = ImageFont.load_default(size=22)


def label(picture, text):
    d = ImageDraw.Draw(picture)
    d.text((10, 8), text, fill=(255, 255, 255), font=FONT, stroke_width=2, stroke_fill=(0, 0, 0))
    return picture


def grid(cells, across, path):
    w, h = cells[0].size
    sheet = Image.new("RGB", (w * across, h * ((len(cells) + across - 1) // across)), (0, 0, 0))
    for i, cell in enumerate(cells):
        sheet.paste(cell, ((i % across) * w, (i // across) * h))
    sheet.save(path)


def close(name, kind="Signal", day=0.5, w=1080, h=2340, **wish):
    k = KINDS[kind]
    him, _ = still(w, h, kind=k, day=day, **wish)
    x, y = int(PLACE[k][0] * w), int(PLACE[k][1] * h)
    s = w / 1080
    cut = (x - int(300 * s), y - int(590 * s), x + int(300 * s), y + int(170 * s))
    return label(over(scene(kind, day, w, h), him).crop(cut), name)


states = [
    close("idle"), close("asleep", state=ASLEEP, day=0.0), close("working, calm", state=WORKING, busy=0.1),
    close("working, busy", state=WORKING, busy=1.0, steps=97), close("needs you", state=NEEDS, steps=78),
    close("done", state=DONE, steps=30), close("offline", state=OFFLINE),
    close("touched: 0.15 s", touches=1, after=8, lx=0.8, ly=0.3),
    close("touched: 0.45 s", touches=1, after=26, lx=0.8, ly=0.3), close("rain, Land", kind="Land", weather=RAIN),
    close("sun", kind="Land", weather=SUN), close("cold, Glass", kind="Glass", weather=COLD),
    close("snow", kind="Land", weather=SNOW), close("December hat", kind="Glass", hat=1),
    close("waving in rain", kind="Glass", state=NEEDS, weather=RAIN, steps=78),
    close("working, Land", kind="Land", state=WORKING, busy=0.1),
    close("busy, Land", kind="Land", state=WORKING, busy=1.0, steps=97),
    close("sun, Glass", kind="Glass", weather=SUN), close("three-quarter", kind="Glass", lx=0.9, steps=60),
    close("working in snow", state=WORKING, busy=0.5, weather=SNOW),
]
grid(states, 5, f"{OUT}/states.png")
# Still mode: what calm or reduced motion shows, one pose a state.
grid([close(f"still: {n}", state=s, calm=1, steps=1) for s, n in
      enumerate(["idle", "asleep", "working", "needs you", "done", "offline"])], 6, f"{OUT}/still.png")

# The whole phone, each theme at noon, dawn, dusk and night, under what Home draws over it: the clock and the lines
# where they are today, the quote moved up under them, the page marks and the dock's outline.
TEXT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def home(picture):
    w, h = picture.size
    d = ImageDraw.Draw(picture, "RGBA")

    def say(y, text, size, x=0.077):
        font = ImageFont.truetype(TEXT, max(int(size * h), 8))
        d.text((x * w, y * h), text, fill=(255, 255, 255, 235), font=font, anchor="lm", stroke_width=1, stroke_fill=(0, 0, 0, 90))

    say(0.14, "7:42", 0.085)
    say(0.225, "Friday 25 December", 0.018)
    say(0.277, "Rain from 17:00", 0.018)
    say(0.345, "\u201cThe land does not hurry, and yet everything", 0.0165)
    say(0.368, "is accomplished.\u201d", 0.0165)
    say(0.392, "Lao Tzu", 0.014)
    for i in range(5):
        x, y, r = (0.386 + 0.057 * i) * w, 0.858 * h, (0.008 if i == 1 else 0.005) * w
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 230))
    d.rounded_rectangle((0.06 * w, 0.895 * h, 0.94 * w, 0.975 * h), radius=0.03 * h, outline=(255, 255, 255, 120), width=2)
    say(0.935, "dock", 0.014, 0.46)
    return picture


themes = []
closer = []
for kind in KINDS:
    for name, day in (("noon", 0.5), ("dawn", 0.27), ("dusk", 0.75), ("night", 0.0)):
        him, log = still(540, 1170, kind=KINDS[kind], day=day)
        themes.append(label(home(over(scene(kind, day, 540, 1170), him)), f"{kind} {name}"))
    him, _ = still(1080, 2340, kind=KINDS[kind], weather=RAIN if kind == "Land" else 0)
    closer.append(label(over(scene(kind, 0.5, 1080, 2340), him).crop((60, 1150, 1020, 2150)), kind))
grid(themes, 4, f"{OUT}/themes.png")
grid(closer, 3, f"{OUT}/close.png")

# The cheaper level for heat and battery: three quarters of the size, stretched back, beside full size.
cheap = []
for kind in KINDS:
    for w, h, what in ((1080, 2340, "full"), (810, 1755, "0.75 scale")):
        k = KINDS[kind]
        him, _ = still(w, h, kind=k, weather=RAIN)
        him = him.resize((1080, 2340), Image.BILINEAR)
        x, y = int(PLACE[k][0] * 1080), int(PLACE[k][1] * 2340)
        cheap.append(label(over(scene(kind, 0.5, 1080, 2340), him).crop((x - 300, y - 590, x + 300, y + 170)), f"{kind}, {what}"))
grid(cheap, 2, f"{OUT}/cheap.png")

# Calm mode on the desk: what `step` answers for each line after the first. 1 asks for one frame, 0 for none.
asked = [("idle", {}), ("idle again", {}), ("working", {"state": WORKING}), ("working again", {"state": WORKING}),
         ("a touch", {"state": WORKING, "touches": 1}), ("rain", {"state": WORKING, "weather": RAIN, "touches": 1}),
         ("rain again", {"state": WORKING, "weather": RAIN, "touches": 1}), ("asleep", {"state": ASLEEP}),
         ("asleep a day later", {"state": ASLEEP, "dt": 86400}), ("idle", {})]
_, log = run([line(calm=1, draw=0, **w) for _, w in [("first", {})] + asked], 64, 64, step=True)
print("calm step: " + ", ".join(f"{n}={l.split()[1]}" for (n, _), l in zip(asked, log)))

# Cost: how much of the window each part covers, and what is drawn.
for kind in KINDS:
    for scale, w, h in (("full", 1080, 2340), ("0.75", 810, 1755)):
        for what, wish in (("idle", {}), ("most", {"state": WORKING, "busy": 1.0, "weather": SNOW, "hat": 1})):
            x, y, tall = PLACE[KINDS[kind]]
            frames, log = run([line(x=x, y=y, tall=tall, kind=KINDS[kind], **wish)], w, h, 1)
            hist = frames[0].getchannel("a").histogram()
            from PIL import ImageChops
            bands = frames[0].split()
            any_of = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), ImageChops.lighter(bands[2], bands[3]))
            added = sum(any_of.histogram()[1:]) - sum(hist[1:])
            print(f"cost {kind} {scale} {what}: {sum(hist[250:])} solid px, {sum(hist[1:250])} see-through px, "
                  f"{added} added-light px, {log[-1]}")

# The clip: one rig all the way through on Signal's moving field, so every change of state is seen midway.
film = [
    (1.0, {}), (0.9, {"touches": 1, "lx": 0.8}), (0.35, {"touches": 2, "lx": -0.8}), (0.3, {"touches": 3, "lx": 0.6}),
    (1.2, {"touches": 4}), (2.0, {"state": WORKING, "busy": 0.1}), (2.6, {"state": WORKING, "busy": 1.0}),
    (2.2, {"state": NEEDS}), (1.6, {"state": DONE}), (1.6, {"weather": RAIN}), (1.2, {"weather": SUN}),
    (1.4, {"weather": SNOW}), (1.0, {"hat": 1}), (1.7, {"state": ASLEEP}), (1.0, {}),
]
names = ["idle", "asleep", "working", "needs you", "done", "offline"]
weathers = ["", "rain", "sun", "cold", "snow"]
lines, said, touches, step = [], [], 0, 0
x, y, tall = PLACE[1]
for seconds, wish in film:
    touches = max(touches, wish.get("touches", 0))
    for _ in range(round(seconds * 60)):
        draw = step % 2 == 0
        lines.append(line(**{**wish, "touches": touches, "x": x, "y": y, "tall": tall, "draw": int(draw)}))
        if draw:
            state = wish.get("state", IDLE)
            said.append(" ".join(filter(None, [names[state], "busy" if wish.get("busy", 0) > 0.5 else "",
                                               weathers[wish.get("weather", 0)]])))
        step += 1
W, H = 540, 1170
SECONDS = 0.0
frames, _ = run(lines, W, H)
# The field behind him, every frame of it, read through a pipe.
pipe = f"{OUT}/field.raw"
if os.path.exists(pipe):
    os.remove(pipe)
os.mkfifo(pipe)
field = subprocess.Popen(["build/render", pipe, "0.5", "0.55", "0", "0", f"{W}x{H}", str(len(said) * 2 / 60 + 1)],
                         env={**os.environ, "KIND": "1", "FRAMES": "1"}, stdout=subprocess.DEVNULL)
movie = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r",
                          "30", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23",
                          "-movflags", "+faststart", f"{OUT}/bloody.mp4"], stdin=subprocess.PIPE)
with open(pipe, "rb") as source:
    for i, him in enumerate(frames):
        source.read(W * H * 4)
        back = Image.frombytes("RGBA", (W, H), source.read(W * H * 4))
        movie.stdin.write(label(over(back, him), said[i]).tobytes())
    while source.read(1 << 20):
        pass
field.wait()
os.remove(pipe)
movie.stdin.close()
movie.wait()
print(f"wrote {OUT}/states.png still.png themes.png close.png cheap.png bloody.mp4: {len(frames)} frames")
