#!/usr/bin/env python3
"""Remakes the pictures Settings > Extras shows, next/src/main/assets/extras/<key>.webp: 660x240, cut from renders of
our own scenes with made-up words. Needs Pillow with WebP.

    extras_stills.py [key]...        all, or: bedside mech away seasons lock voyage ambience

One render at a time. `voyage` is the one to run again when the Voyage scene changes:

    nice -n 10 blood/app/tools/extras_stills.py voyage

"feel" has none on purpose: a touch under the finger is not something a still can show.
"""
import json, os, pathlib, subprocess, sys, tempfile

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
BLOOD_DIR = HERE.parents[1]
SCENE = BLOOD_DIR / "scene"
ASSETS = BLOOD_DIR.parent / "next/src/main/assets"
OUT = ASSETS / "extras"
SIZE = (660, 240)


def page(work, name, look, extra=(), env=None, scene_only=False):
    """Home as page_sheet.sh draws it; scene_only gives the scene without the interface."""
    whole, under = work / f"{name}.png", work / f"{name}-scene.png"
    args = [sys.executable, str(HERE / "page_sheet.py"), look, "home", "-o", str(whole), "--scene-only", str(under), *extra]
    subprocess.run(args, check=True, env=dict(os.environ, **(env or {})), stdout=subprocess.DEVNULL)
    return Image.open(under if scene_only else whole).convert("RGB")


def cut(picture, left, top, width):
    """The piece of a 1080x2340 render that starts there, `width` wide, in the shape of the pictures."""
    return picture.crop((left, top, left + width, top + round(width * SIZE[1] / SIZE[0]))).resize(SIZE, Image.LANCZOS)


def bedside(work):
    """The screen saver's own still in Cast: the places are `plan` in Bedside.kt, the mode is BEDSIDE."""
    page(work, "build", "cast")  # builds the desk render
    out = work / "bedside.png"
    env = dict(os.environ, KIND="4", PET="0,0,0,0,0,0,0", PET_AT="0.728,0.069,0,0.82",
               STAGE="night=2 digits=0705 clock=0.09,0.21,0.76,0.435 mark=0,0.82,0.728,0.069,0.069")
    subprocess.run([str(SCENE / "build/render"), str(out), "0.02", "0", "0", "1", "1080x2340", "2"], check=True,
                   env=env, cwd=SCENE, stdout=subprocess.DEVNULL)
    # The ground is black, so the piece can be wider than the render: time and pet both whole.
    wide = Image.new("RGB", (1600, 2340))
    wide.paste(Image.open(out).convert("RGB"), (260, 0))
    return cut(wide, 0, 1140, 1600)


def mech(work):
    """Five agents at work: the pet in its suit."""
    return cut(page(work, "mech", "cast", ["--suit", "--agents", "5"], scene_only=True), 200, 630, 880)


def away(work):
    """Back after a break: the pet holds up a red bead, and three finished."""
    said = work / "away.json"
    said.write_text(json.dumps({"id": 7, "finished": 3, "asks": 1, "on": True}))
    return cut(page(work, "away", "cast", ["--slice", f"away={said}", "--pet-state", "3", "--lines", "1", "--calm-lines", "--no-quote"]), 400, 1000, 680)


def seasons(work):
    """Land in spring, autumn and winter: one view from one place, in three equal parts with black between them."""
    gap = 8
    sheet = Image.new("RGB", SIZE)
    each = (SIZE[0] - 2 * gap) // 3
    for i, year in enumerate(["1,0,0", "0,1,0", "0,0,1"]):
        shot = page(work, f"season{i}", "land", ["--hour", "14.0", "--pet", "none", "--lines", "0", "--no-quote"], env={"YEAR": year}, scene_only=True)
        # The same near piece of the valley, where the seasons differ most, so only the season differs.
        near = shot.crop((540, 1740, 1080, 1740 + round(540 * SIZE[1] / each)))
        sheet.paste(near.resize((each, SIZE[1]), Image.LANCZOS), (i * (each + gap), 0))
    return sheet


def lock(work):
    """A piece of a still the lock screen is given: Strand's, the one with the most to see."""
    return cut(Image.open(ASSETS / "lock/strand-bloody.webp").convert("RGB"), 0, 1215, 1080)


def voyage(work):
    return cut(page(work, "voyage", "voyage", scene_only=True), 0, 170, 1080)


def ambience(work):
    """Cast while it rains."""
    return cut(page(work, "ambience", "cast", ["--pet", "none"], env={"AMBIENCE": "1,0,0.8,0,0,0.3"}, scene_only=True), 0, 430, 1080)


ALL = {f.__name__: f for f in [bedside, mech, away, seasons, lock, voyage, ambience]}


def main():
    keys = sys.argv[1:] or list(ALL)
    if any(k not in ALL for k in keys):
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for key in keys:
            ALL[key](pathlib.Path(tmp)).save(OUT / f"{key}.webp", "WEBP", quality=90, method=6)
            print(OUT / f"{key}.webp", flush=True)


main()
