#!/usr/bin/env python3
"""The real interface over the real scene, as one PNG at three pixels a point. See page_sheet.sh --help."""
import argparse, concurrent.futures, fcntl, hashlib, json, os, pathlib, re, shutil, subprocess, sys

HERE = pathlib.Path(__file__).resolve().parent
BLOOD_DIR = HERE.parents[1]
REPO = BLOOD_DIR.parent
HOME = pathlib.Path.home()
INSTALLED = HOME / ".blood/toolchains/v0.0.26/blood"
BLOOD = os.environ.get("OPAGENT_BLOOD", str(INSTALLED if INSTALLED.exists() else HOME / ".local/opt/blood-0.0.26/blood"))
KIT = pathlib.Path(os.environ.get("DESK_KIT", HOME / ".cache/opagent-desk"))
WORK = pathlib.Path("/tmp/opencode/desk") / hashlib.sha1(str(REPO).encode()).hexdigest()[:10]
# Each look and its scene's number, from the theme table.
KINDS = {w: int(k) for w, k in re.findall(r'wire: "([a-z]+)", kind: (\d+)', (BLOOD_DIR / "kit/themes.blood").read_text())}
PAGES = ["home", "sessions", "apps", "settings", "search", "day", "feed", "health", "gym", "pet"]
PETS = ["none", "bloody"]
# Face ids of blood/kit/fonts.blood, from 16: the file and its weight.
FACES = [("signal", 300), ("signal", 400), ("signal", 500), ("land", 250), ("land", 400), ("land", 600),
         ("glass", 400), ("glass", 500), ("strand", 400), ("strand", 500), ("strand", 700), ("cast", 400),
         ("cast", 500), ("cast", 700), ("workshop", 400), ("workshop", 500), ("workshop", 850), ("voyage", 400), ("voyage", 500), ("voyage", 700)]


def run(args, **kw):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"failed ({r.returncode}): {' '.join(map(str, args))}\n{(r.stdout + r.stderr)[-6000:]}")
    return r.stdout


def kit():
    """The C toolchain wrapper with wgpu-native and the desktop headers; copied once out of /tmp."""
    # One per worktree, so no parallel run catches it half written. It must stay in the kit: Blood takes the
    # headers beside the compiler and refuses them from anywhere else.
    cc = KIT / f"bin/clang-{WORK.name}"
    if not (KIT / "wgpu/lib").exists():
        src = pathlib.Path("/tmp/opencode/kit")
        if not (src / "wgpu/lib").exists():
            sys.exit(f"no desk kit: DESK_KIT={KIT} needs include/, wgpu/lib/ and sys/ (see blood/app/README.md)")
        KIT.mkdir(parents=True, exist_ok=True)
        for part, to in [("tc/include", "include"), ("tc/lib", "lib"), ("wgpu/lib", "wgpu/lib"), ("sys", "sys")]:
            shutil.copytree(src / part, KIT / to, symlinks=True, dirs_exist_ok=True)
    cc.parent.mkdir(exist_ok=True)
    s, p = KIT / "sys/usr/lib/x86_64-linux-gnu", KIT / "wgpu/lib"
    clang = next((c for c in [HOME / ".local/opt/llvm-23/bin/clang", HOME / ".local/opt/llvm-20/bin/clang"] if c.exists()), "clang")
    res = next(iter(sorted((KIT / "lib/clang").glob("*"))), None) if "llvm-23" in str(clang) else None
    # Blood turns GNU inline asm off, and the desktop host needs it.
    cc.write_text("#!/bin/bash\nargs=()\nfor a; do [[ $a == -fno-gnu-inline-asm ]] || args+=(\"$a\"); done\n"
                  "exec %s %s-DUI_LINUX_HAS_WGPU=1 -I%s/include -I%s/include/freetype2 -I%s/include/harfbuzz "
                  "-L%s -L%s -Wl,-rpath,%s -Wl,-rpath,%s \"${args[@]}\"\n"
                  % (clang, f"-resource-dir {res} " if res else "", KIT, KIT, KIT, p, s, p, s))
    cc.chmod(0o755)
    return cc


def fonts():
    out = WORK / "fonts"
    conf = WORK / "fonts.conf"
    stamp = hashlib.sha1(b"".join((REPO / f"next/src/main/assets/fonts/{n}.ttf").read_bytes() for n, _ in FACES) + repr(FACES).encode()).hexdigest()
    if not (out / "stamp").exists() or (out / "stamp").read_text() != stamp:
        from fontTools.ttLib import TTFont
        from fontTools.varLib.instancer import instantiateVariableFont
        out.mkdir(parents=True, exist_ok=True)
        # Fontconfig keeps its list of a folder's faces after they are rewritten.
        shutil.rmtree(WORK / "fccache", ignore_errors=True)
        for i, (name, wght) in enumerate(FACES, 16):
            font = TTFont(REPO / f"next/src/main/assets/fonts/{name}.ttf")
            if "fvar" in font:
                axes = {a.axisTag: a.defaultValue for a in font["fvar"].axes}
                if "wght" in axes:
                    axes["wght"] = wght
                font = instantiateVariableFont(font, axes)
            for rec in font["name"].names:
                if rec.nameID in (1, 4, 6, 16):
                    rec.string = f"Desk{i}"
                elif rec.nameID in (2, 17):
                    rec.string = "Regular"
            font.save(out / f"Desk{i}.ttf")
        (out / "stamp").write_text(stamp)
    conf.write_text(f'<?xml version="1.0"?><!DOCTYPE fontconfig SYSTEM "fonts.dtd"><fontconfig><dir>{out}</dir>'
                    f'<dir>/usr/share/fonts</dir><cachedir>{WORK}/fccache</cachedir></fontconfig>')
    return conf


def build(scene):
    """Copies the interface's sources, adds the desk main, and builds it and the scene's desk render."""
    cc = kit()
    src = WORK / "src"
    src.mkdir(parents=True, exist_ok=True)
    files = {}
    for part in ["app", "kit", "core"]:
        for f in (BLOOD_DIR / part).rglob("*.blood"):
            rel = f.relative_to(BLOOD_DIR)
            if "tools" not in rel.parts and f.name != "package.blood":
                files[str(rel)] = f.read_text()
        if part != "app":
            files[f"{part}/package.blood"] = (BLOOD_DIR / part / "package.blood").read_text()
    # Blood's Linux text host measures neither tracking nor equal-width digits.
    look = files["kit/look.blood"]
    look = look.replace("letter_spacing: size * t.tracking", "letter_spacing: 0.0")
    files["kit/look.blood"] = look.replace("tabular_digits: role is .Display | .Number", "tabular_digits: false")
    files["app/desk.blood"] = (HERE / "desk/desk.blood.in").read_text()
    files["app/stubs.c"] = (HERE / "desk/stubs.c").read_text()
    files["workspace.blood"] = (BLOOD_DIR / "workspace.blood").read_text()
    files["app/package.blood"] = """Package {
    name: "next"
    entry: "next.main"
    caps: [.Env, .Fs, .Stdio]
    deps: [
        Dep { name: "ui", source: .Blood, allow_ffi: true, allow_callbacks: ["blood_ui_live_relayout_cb"] },
        Dep { name: "ui.android", source: .Blood, allow_ffi: true },
        Dep { name: "ui.tokens", source: .Blood },
        Dep { name: "motion", source: .Blood },
        Dep { name: "kit", source: .Path { path: "../kit" } },
        Dep { name: "core", source: .Path { path: "../core" } },
    ]
    ffi: Ffi {
        symbols: ["JNI_OnLoad", "Java_*", "blood_android_*", "next_*", "time"]
        common: Link { c_sources: ["stubs.c"] }
    }
}
"""
    stamp = hashlib.sha1(json.dumps(sorted(files.items())).encode()).hexdigest()
    viewer = WORK / "viewer"
    if not viewer.exists() or not (WORK / "stamp").exists() or (WORK / "stamp").read_text() != stamp:
        for old in src.rglob("*.blood"):
            if str(old.relative_to(src)) not in files:
                old.unlink()
        for rel, text in files.items():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_text(text)
        lock = BLOOD_DIR / "package.lock"
        if lock.exists():
            shutil.copy(lock, src / "package.lock")
        viewer.unlink(missing_ok=True)
        print("building the interface…", file=sys.stderr)
        env = dict(os.environ, BLOOD_CC=str(cc))
        if not (src / "package.lock").exists():
            run([BLOOD, "pkg", "fetch"], cwd=src, env=env)
        run([BLOOD, "build", "next.main", "-o", viewer], cwd=src / "app", env=env)
        (WORK / "stamp").write_text(stamp)
    print("building the scene…", file=sys.stderr)
    env = dict(os.environ)
    env.setdefault("BLOOD_CC", str(HOME / ".local/opt/llvm-20/bin/clang"))
    env.setdefault("ANDROID_HOME", str(HOME / ".android-sdk"))
    run([scene / "tools/build.sh", "desk"], env=env)
    return viewer, scene / "build/render"


def stills():
    """The Extras pictures there are, as `Stills.kt` sends them: ids from `settings_extras.FIRST_STILL`."""
    from PIL import Image
    keys = ["bedside", "mech", "away", "feel", "seasons", "lock", "voyage", "ambience"]
    found = [(9 + i, Image.open(p).convert("RGBA")) for i, k in enumerate(keys)
             if (p := REPO / f"next/src/main/assets/extras/{k}.webp").exists()]
    # Voyage's two views, from `settings_extras.FIRST_VIEW`.
    found += [(40 + i, Image.open(p).convert("RGBA").resize((180, 390))) for i, k in enumerate(["voyage", "voyage-seat"])
              if (p := REPO / f"next/src/main/assets/looks/{k}.webp").exists()]
    # The looks' own pictures, under each row's `still` in kit/themes.blood.
    rows = re.findall(r'wire: "(\w+)", kind: \d+, still: (\d+)', (REPO / "blood/kit/themes.blood").read_text())
    found += [(int(n), Image.open(p).convert("RGBA").resize((180, 390))) for k, n in rows
              if (p := REPO / f"next/src/main/assets/looks/{k}.webp").exists()]
    data = len(found).to_bytes(4, "little")
    for n, im in found:
        data += n.to_bytes(4, "little") + im.width.to_bytes(2, "little") + im.height.to_bytes(2, "little") + im.tobytes()
    (WORK / "stills.bin").write_bytes(data)


def slices(o):
    """Every word here is made up."""
    needs = o.lines > 0 and not o.calm_lines
    lines = []
    long = " with a much longer tail so that it has to wrap or be cut off somewhere sensible" if o.long else ""
    if o.lines:
        made = [("session", "Release notes is waiting for you", "wants to push"),
                ("event", "Dentist at 14:30", "Harbour Street"),
                ("weather", "Rain from four, take the coat", "")]
        if o.calm_lines:
            made = made[1:] + [("routine", "Water the plants", "")]
        for i, (kind, text, detail) in enumerate(made[:o.lines]):
            lines.append({"id": f"l{i}", "kind": kind, "text": text + long, "detail": detail, "live": False})
    home = {"ringer": o.ringer, "charge": 0.72, "charging": o.charging, "music": o.music, "media": o.music,
            "quote": "The long way round is often the shortest way home." if o.quote else "",
            "author": "A. Wanderer" if o.quote else "", "lines": lines, "clock": not o.no_clock, "waiting": needs,
            "ai": "Claude", "hint": ""}
    names = ["Almanac", "Beacon", "Cartwheel", "Driftwood", "Ember", "Foxglove", "Gazette", "Harbor", "Inkwell",
             "Juniper", "Kettle", "Lantern", "Meadow", "Nimbus", "Orchard", "Pebble", "Quill", "Rookery", "Sextant",
             "Thistle", "Umbra", "Velvet", "Willow", "Yarrow"]
    apps = [{"key": n.lower(), "label": n, "icon": 0} for n in names]
    row = lambda n, title, **kw: dict({"n": n, "open": f"s{n}", "root": f"s{n}", "title": title, "project": "garden",
                                       "line": "Reading the notes", "since": f"{n * 3} min"}, **kw)
    titles = ["Tidy the release notes", "Sort the seed catalogue", "Check the ferry times", "Draft the newsletter",
              "Rename old photos", "Plan the allotment", "Compare tariffs", "Index the recipes"]
    working = [row(i + 2, titles[i % 8]) for i in range(o.agents)]
    waiting = [row(1, "Release notes", ask="permission", print="git push origin notes", line="Wants to run git push")] if needs else []
    board = {"link": "live", "app": True, "waiting": waiting, "running": working,
             "finished": [row(20, "Book the train", line="Done: two seats held")]}
    pet = {"on": o.pet != "none", "name": o.pet.title(), "state": "Resting", "suit": o.suit}
    order = ["sessions", "home", "settings"] + ([o.page] if o.page in ("day", "feed", "health", "gym") else [])
    hh = int(o.hour)
    env = {
        "DESK_CLOCK": f"{hh:02d}:{int((o.hour - hh) * 60) or 41:02d}\nSaturday 26 December",
        "DESK_S_LOOK": {"theme": o.look, "chosen": o.look, "hour": o.hour, "sky": o.sky,
                        "day": o.sky == "light" or (o.sky == "sun" and 7 <= o.hour < 17),
                        "seat": os.environ.get("VOYAGE_VIEW") == "seat"},
        "DESK_S_HOME": home, "DESK_S_APPS": {"apps": apps},
        "DESK_S_DOCK": {"slots": [{"key": k, "pinned": True} for k in ["almanac", "beacon", "lantern", "meadow", "quill"]]},
        "DESK_S_SESSIONS": board, "DESK_S_PET": pet,
        "DESK_S_PAGES": {"order": order, "home": 1},
    }
    if o.group == "extras":
        # Every feature finished, or those named: none draws the row and the page's sections not at all.
        ready = "bedside mech away feel seasons lock voyage ambience" if o.ready is None else o.ready
        stills()
        env["DESK_STILLS"] = str(WORK / "stills.bin")
        env["DESK_S_SETTINGS"] = {"extras": {"ready": ready.split()},
                                  "sounds": {"quiet": True, "from": "23:00", "until": "7:00"}}
    elif o.group == "look":
        stills()
        env["DESK_STILLS"] = str(WORK / "stills.bin")
    elif o.ready is not None:
        env["DESK_S_SETTINGS"] = {"extras": {"ready": o.ready.split()}}
    for path in o.slice or []:
        code, file = path.split("=", 1)
        env[f"DESK_S_{code.upper()}"] = json.loads(pathlib.Path(file).read_text())
    return {k: v if isinstance(v, str) else json.dumps(v) for k, v in env.items()}


def render(o, viewer, scene_render, conf, out, tag):
    work = WORK / "case" / tag
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, **slices(o), DESK_W=o.size.split("x")[0], DESK_H=o.size.split("x")[1], DESK_LOOK=o.look, DESK_PAGE=o.page, DESK_HOUR=str(float(o.hour)),
               DESK_TEXT=str(o.text) if o.text != 1.0 else "", DESK_PULL=str(float(o.pull)) if o.pull else "",
               DESK_AT=str(float(o.at)) if o.at is not None else "", DESK_SCROLL=str(float(o.scroll)) if o.scroll else "",
               DESK_NUMBERS=o.numbers, DESK_HELD=str(float(o.held)) if o.held is not None else "", DESK_WORDS=o.words, DESK_GROUP=o.group, DESK_RISE=str(float(o.rise)) if o.rise is not None else "",
               FONTCONFIG_FILE=str(conf), VK_ICD_FILENAMES="/usr/share/vulkan/icd.d/lvp_icd.json")
    told, place = {}, {}
    for light in ["0", "1"]:
        shot = work / f"ui{light}.png"
        shot.unlink(missing_ok=True)
        args = [viewer, "--headless-render", shot, "--frames", max(int(o.frames), 150) if o.pull or o.page == "apps" else o.frames]
        got = run(args, env=dict(env, DESK_LIGHT=light))
        room = next((l.split()[2:] for l in got.splitlines() if l.startswith("DESK_TOLD pet ")), None)
        if "DESK_S_AWAY" in env and room:
            again = {}
            if float(room[0]) > 0:
                again.update(DESK_TOP=room[0], DESK_TALL=room[1], DESK_ACROSS=room[3])
            taken = next((l.split()[2:] for l in got.splitlines() if l.startswith("DESK_TOLD room ")), None)
            if taken:
                again.update(DESK_ROOM=taken[0], DESK_ROOM_HALF=taken[1], DESK_ROOM_UP=taken[2])
                for i, rect in enumerate(taken[3:]):
                    again[f"DESK_ROOM{i // 4}{'XYWH'[i % 4]}"] = rect
            got = run(args, env=dict(env, DESK_LIGHT=light, **again))
        if not shot.exists():
            sys.exit("no picture from the interface:\n" + got)
        for line in got.splitlines():
            if line.startswith("DESK_PLACE {"):
                place = json.loads(line.split(" ", 1)[1])
            if line.startswith("DESK_TOLD "):
                _, what, *values = line.split()
                told[what] = [float(v) for v in values]
    s = told["stage"]
    stage = (f"clock={s[0]},{s[1]},{s[2]},{s[3]} digits={digits(int(s[4]))} views={s[5]},{s[6]},{s[7]},{s[8]} "
             f"text={s[9]} needs={int(s[10])} weather={int(s[12])} night={int(s[13])} charge={s[14]} charging={int(s[15])}")
    for i in range(int(s[11])):
        x, y, w, h, weight, kind = s[16 + i * 6:22 + i * 6]
        stage += f" mark={int(kind)},{x},{y},{w},{h},{weight}"
    p = told.get("panels", [])
    env = dict(os.environ, STAGE=stage, KIND=str(KINDS[o.look]), LAMPS=str(o.agents))
    if p:
        env["PANELS"] = " ".join(",".join(map(str, p[i:i + 6])) for i in range(0, len(p), 6))
    top, tall, high, across, wide, suit = told["pet"]
    if o.pet != "none" and top > 0:
        env.update(PET=f"{o.pet_state},0,0,0,0,0,0", PET_AT=f"{(top + tall) / high},{tall / high},0,{(across or wide / 2) / wide}")
        if suit > 0:
            env["PET_SUIT"] = str(suit)
    if o.pet != "none" and o.page == "pet" and place.get("shown"):
        env.update(PET=f"{o.pet_state},0,0,0,0,0,0", PET_AT=f"{place['feet']},{place['tall']},{place['head']},{place['x']}", PET_SUIT=str(place["suit"]))
        if o.toy:
            env["PET_TOY"] = o.toy
    if o.page == "pet" and place:
        print("pet_place " + json.dumps(place), file=sys.stderr)
    at = o.at if o.at is not None else 0.0
    under = work / "scene.png"
    run([scene_render, under, o.hour / 24.0, 0, at, 0, pixels(o), o.seconds], env=env, cwd=scene_render.parents[1])
    compose(work / "ui0.png", work / "ui1.png", under, out, tuple(map(int, pixels(o).split("x"))))
    if o.scene_only:
        shutil.copy(under, o.scene_only)
    words = " ".join(map(str, told.get("room", [])))
    (work / "told.txt").write_text(stage + "\n" + env.get("PANELS", "") + "\n" + words + "\n")


def digits(packed):
    return "".join("_" if (packed >> s) & 15 == 15 else str((packed >> s) & 15) for s in (12, 8, 4, 0))


def pixels(o):
    """The screen in pixels: three a point, as the S23."""
    return "x".join(str(int(v) * 3) for v in o.size.split("x"))


def compose(dark, light, under, out, size):
    """The interface drawn on the host's dark and light grounds gives what it covers; blending is in linear light."""
    from PIL import Image, ImageMath
    lin = [((v / 255) / 12.92 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4) for v in range(256)]
    enc = bytes(min(255, int(255 * (12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055) + 0.5))
                for x in (i / 8191 for i in range(8192)))
    a, b, s = (Image.open(p).convert("RGBA") for p in (dark, light, under))
    if a.size != size:
        sys.exit(f"the interface was drawn at {a.size}, not {size}")
    if a.getchannel("A").getextrema()[0] < 255:  # the host cleared to nothing: it is already a layer
        front = a
        s.alpha_composite(front)
        s.convert("RGB").save(out)
        return
    def linear(im):
        return [c.point(lin, "F") for c in im.split()[:3]]
    d, l, u = linear(a), linear(b), linear(s)
    # The host's grounds: (22, 22, 24) and (236, 236, 236).
    grounds = [(lin[22], lin[236]), (lin[22], lin[236]), (lin[24], lin[236])]
    done = []
    for c in range(3):
        g0, g1 = grounds[c]
        r = ImageMath.lambda_eval(lambda v: v["convert"](v["min"](v["max"](
            v["d"] + v["max"](v["min"]((v["l"] - v["d"]) / (g1 - g0), 1.0), 0.0) * (v["u"] - g0), 0.0), 1.0) * 8191.0, "I"),
            d=d[c], l=l[c], u=u[c])
        done.append(Image.frombytes("L", r.size, bytes(map(enc.__getitem__, memoryview(r.tobytes()).cast("i")))))
    Image.merge("RGB", done).save(out)


CASES = [("home", {}), ("home, calm lines", {"lines": 2, "calm_lines": True}), ("home, music", {"music": True}),
         ("home, 1.3", {"text": 1.3}), ("home, 2.0", {"text": 2.0, "music": True, "lines": 3}),
         ("home, night, 8 agents", {"hour": 23.0, "agents": 8}), ("home, noon, long words", {"hour": 12.0, "long": True}),
         ("sheet half", {"pull": 0.5}), ("sessions", {"page": "sessions", "agents": 3}),
         ("apps", {"page": "apps"}), ("settings", {"page": "settings"}), ("search", {"page": "search"})]


def sheet(o, built, out):
    from PIL import Image, ImageDraw, ImageFont
    def one(i):
        label, change = CASES[i]
        case = argparse.Namespace(**dict(vars(o), **change))
        png = WORK / "case" / f"{o.look}-{i}.png"
        png.parent.mkdir(parents=True, exist_ok=True)
        render(case, *built, png, f"{o.look}-{i}")
        return label, png
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        shots = list(pool.map(one, range(len(CASES))))
    cols, w, h, head = 4, 360, 780, 30
    rows = (len(shots) + cols - 1) // cols
    page = Image.new("RGB", (cols * (w + 8) + 8, rows * (h + head + 8) + 8), (40, 40, 40))
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(20)
    for i, (label, png) in enumerate(shots):
        x, y = 8 + (i % cols) * (w + 8), 8 + (i // cols) * (h + head + 8)
        draw.text((x, y + 3), f"{o.look}: {label}", font=font, fill=(255, 255, 255))
        page.paste(Image.open(png).resize((w, h), Image.LANCZOS), (x, y + head))
    page.save(out)


def main():
    p = argparse.ArgumentParser(prog="page_sheet.sh", description=__doc__)
    p.add_argument("look", help="|".join(KINDS) + ", or all")
    p.add_argument("page", help="|".join(PAGES) + "; after all: the look")
    p.add_argument("-o", "--out", help="the PNG (default <look>-<page>.png in this worktree's folder under /tmp/opencode/desk/)")
    p.add_argument("--size", default="360x780", help="the screen in points, such as 412x915")
    p.add_argument("--text", type=float, default=1.0, help="text size: 1.0, 1.3, 2.0")
    p.add_argument("--hour", type=float, default=17.7)
    p.add_argument("--agents", type=int, default=2, help="working agents, 0..8")
    p.add_argument("--lines", type=int, default=3, help="home lines, 0..3; the first needs the owner")
    p.add_argument("--calm-lines", action="store_true", help="no line needs the owner")
    p.add_argument("--long", action="store_true", help="long words in the lines")
    p.add_argument("--music", action="store_true")
    p.add_argument("--quote", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--no-clock", action="store_true")
    p.add_argument("--ringer", default="sound", choices=["sound", "vibrate", "silent"])
    p.add_argument("--charging", action="store_true")
    p.add_argument("--pet", default="bloody", choices=PETS)
    p.add_argument("--sky", choices=["sun", "dark", "light"], default="sun", help="Light and dark")
    p.add_argument("--suit", action="store_true", help="enough agents are at work: the pet in its suit")
    p.add_argument("--toy", default="", help="page pet: twelve numbers of `OpagentPet.toy`, picked up")
    p.add_argument("--pet-state", type=int, default=0, help="PET state of scene/tools/render.c")
    p.add_argument("--pull", type=float, default=0.0, help="app sheet pull, 0..1")
    p.add_argument("--at", type=float, help="pager position: 0 sessions, 1 home, 2 settings")
    p.add_argument("--rise", type=float, help="how far Search has come up, 0..1; risen without")
    p.add_argument("--held", type=float, help="a finger this many points up: on sessions the peek card, with --slice peek= the docket")
    p.add_argument("--scroll", type=float, default=0.0, help="points every scroll is moved up by")
    p.add_argument("--numbers", default="", help="the smoothness numbers' line, shown when set")
    p.add_argument("--words", default="", help="what Search has typed")
    p.add_argument("--group", default="", help="with page settings: the group to open, such as extras or health")
    p.add_argument("--ready", help="the finished extras Settings is told of; with --group extras, all without it")
    p.add_argument("--slice", action="append", help="CODE=file.json replaces a made-up slice (home, sessions, settings, search, …)")
    p.add_argument("--scene", help="another blood/scene directory to draw the scene from")
    p.add_argument("--scene-only", help="also save the scene without the interface here")
    p.add_argument("--frames", type=int, default=90)
    p.add_argument("--seconds", type=float, default=2.0, help="how long the scene runs before the picture")
    o = p.parse_args()
    whole = o.look == "all"
    if whole:
        o.look, o.page = o.page, "home"
    if o.look not in KINDS or o.page not in PAGES:
        p.error("unknown look or page")
    scene = pathlib.Path(o.scene).resolve() if o.scene else BLOOD_DIR / "scene"
    WORK.mkdir(parents=True, exist_ok=True)
    # One run at a time in a worktree: they share the case pictures, fonts and viewer. Python opens it close-on-exec,
    # so no child keeps the lock; it goes when this run ends.
    lock = open(WORK / "lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("waiting for another run in this worktree…", file=sys.stderr, flush=True)
        fcntl.flock(lock, fcntl.LOCK_EX)
    out = pathlib.Path(o.out or WORK / f"{o.look}-{'sheet' if whole else o.page}.png").resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)  # a failed run must leave no old picture behind
    viewer, scene_render = build(scene)
    built = (viewer, scene_render, fonts())
    if whole:
        sheet(o, built, out)
    else:
        render(o, *built, out, f"{o.look}-{o.page}")
    print(out)


if __name__ == "__main__":
    main()
