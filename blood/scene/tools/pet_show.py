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


def run(lines, w, h, samples=4, detail=0):
    done = subprocess.run(["build/pet_render", str(w), str(h), str(samples), str(detail)],
                          input="".join(lines).encode(), capture_output=True)
    if done.returncode:
        sys.exit(done.stderr.decode()[-2000:])
    size = w * h * 4
    frames = [Image.frombytes("RGBa", (w, h), done.stdout[i:i + size]) for i in range(0, len(done.stdout), size)]
    return frames, done.stderr.decode().strip().splitlines()


def still(w, h, **wish):
    """One settled picture of him: a second and a half of steps, then draw."""
    steps = wish.pop("steps", 90)
    lead = [line(**{**wish, "draw": 0})] * steps
    frames, log = run(lead + [line(**wish)], w, h)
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


# The states and the weather, close: each cropped round him from a phone-sized picture.
def close(name, kind="Signal", day=0.5, **wish):
    w, h = 720, 1560
    wish = {"x": 0.5, "y": 0.6, "tall": 0.19, "kind": KINDS[kind], "day": day, **wish}
    him, _ = still(w, h, **wish)
    cut = (100, int(h * 0.6) - 500, 620, int(h * 0.6) + 60)
    return label(over(scene(kind, day, w, h), him).crop(cut), name)


states = [
    close("idle"), close("asleep", state=ASLEEP, day=0.0), close("working, calm", state=WORKING, busy=0.1),
    close("working, busy", state=WORKING, busy=1.0, steps=97), close("needs you", state=NEEDS, steps=78),
    close("done", state=DONE, steps=30), close("offline", state=OFFLINE), close("touched", touches=1, steps=20),
    close("rain", weather=RAIN), close("sun", weather=SUN), close("cold", weather=COLD),
    close("snow", weather=SNOW), close("December hat", hat=1), close("waving in rain", state=NEEDS, weather=RAIN, steps=78),
    close("asleep, cold", state=ASLEEP, weather=COLD), close("three-quarter", lx=0.9, ly=0.0, steps=60),
]
grid(states, 4, f"{OUT}/states.png")

# Still mode: what calm or reduced motion shows, one pose a state.
grid([close(f"still: {n}", state=s, calm=1, steps=1) for s, n in
      enumerate(["idle", "asleep", "working", "needs you", "done", "offline"])], 6, f"{OUT}/still.png")

# Each theme at noon, dawn, dusk and night, as on the home screen.
themes = []
for kind in KINDS:
    for name, day in (("noon", 0.5), ("dawn", 0.27), ("dusk", 0.75), ("night", 0.0)):
        him, log = still(540, 1170, x=0.5, y=0.76, tall=0.2, kind=KINDS[kind], day=day)
        themes.append(label(over(scene(kind, day, 540, 1170), him), f"{kind} {name}"))
grid(themes, 4, f"{OUT}/themes.png")

# Cost: how much of the window he and his shadow cover, and what is drawn.
for name, tall, y in (("wallpaper", 0.2, 0.76), ("page", 0.36, 0.68)):
    for detail in (0, 1):
        for what, wish in (("idle", {}), ("most", {"state": WORKING, "busy": 1.0, "weather": SNOW, "hat": 1})):
            frames, log = run([line(tall=tall, y=y, **wish)], 1080, 2340, 1, detail)
            alpha = frames[0].getchannel("a")
            hist = alpha.histogram()
            solid = sum(hist[250:])
            print(f"cost {name} detail {detail} {what}: {solid} solid px, {sum(hist[1:250])} see-through px, {log[-1]}")

# The clip: one rig all the way through, so every change of state is seen midway.
film = [
    (2.0, {}), (0.4, {"lx": 0.9}), (1.2, {"lx": -0.9, "ly": 0.3}), (0.6, {}), (0.2, {"touches": 1}), (1.6, {"touches": 1}),
    (3.0, {"state": WORKING, "busy": 0.15}), (2.6, {"state": WORKING, "busy": 1.0}), (3.6, {"state": NEEDS}),
    (3.0, {"state": DONE}), (1.4, {}), (1.6, {"weather": RAIN}), (1.4, {"weather": SUN}), (1.6, {"weather": SNOW}),
    (1.2, {"hat": 1}), (3.4, {"state": ASLEEP}), (2.6, {"state": OFFLINE}), (1.0, {"state": NEEDS}),
    (0.25, {"state": ASLEEP}), (1.6, {}),
]
names = ["idle", "asleep", "working", "needs you", "done", "offline"]
weathers = ["", "rain", "sun", "cold", "snow"]
lines, said, touches, step = [], [], 0, 0
for seconds, wish in film:
    touches = max(touches, wish.get("touches", 0))
    for _ in range(round(seconds * 60)):
        draw = step % 2 == 0
        lines.append(line(**{**wish, "touches": touches, "x": 0.5, "y": 0.6, "tall": 0.19, "draw": int(draw)}))
        if draw:
            state = wish.get("state", IDLE)
            said.append(" ".join(filter(None, [names[state], "busy" if wish.get("busy", 0) > 0.5 else "",
                                               weathers[wish.get("weather", 0)]])))
        step += 1
frames, _ = run(lines, 720, 1560)
back = scene("Signal", 0.5, 720, 1560)
movie = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "520x560", "-r",
                          "30", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
                          "-movflags", "+faststart", f"{OUT}/bloody.mp4"], stdin=subprocess.PIPE)
for i, him in enumerate(frames):
    y = int(1560 * 0.6)
    movie.stdin.write(label(over(back, him).crop((100, y - 500, 620, y + 60)), said[i]).tobytes())
movie.stdin.close()
movie.wait()
print(f"wrote {OUT}/states.png themes.png bloody.mp4: {len(frames)} frames")
