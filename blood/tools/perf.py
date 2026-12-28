#!/usr/bin/env python3
"""Lifeblood's performance table. See perf.sh --help.

Counts that don't move with the host's load: user-space instructions (perf stat), allocations and their bytes (malloc
wrapped), syscalls (strace), GPU bytes, draw calls, uploaded bytes. `run wall ms` is the whole process (startup, warm-up,
other measurements beside it): rough. `idle` is a full redraw of an unchanged page. Not seen: the Android renderer, the
phone's GPU and compiler, Kotlin and Java, the GPU's own memory beyond what the scene allocates.

Scene frames are measured after the idle step a phone runs while nothing moves (not in `first`). A row is the mean of
--frames frames: work spread over many (Cast's kept picture, work done in slices) needs more than the default to show
its share. With more frames the moving swipe is slower.
"""
import argparse, concurrent.futures, fcntl, hashlib, itertools, json, os, pathlib, re, shutil, statistics, subprocess, sys, time, types, zipfile

TREE = pathlib.Path(__file__).resolve().parents[2]
HOME = pathlib.Path.home()
CLANG = os.environ.get("BLOOD_CC", str(HOME / ".local/opt/llvm-20/bin/clang"))
LVP = "/usr/share/vulkan/icd.d/lvp_icd.json"
FRAMES = 4          # scene frames measured, without --frames
RUN = itertools.count()
UI_FRAMES = 24      # interface frames measured
SETTLE = 150        # interface draws before the measured ones
SCENE_MODES = ["first", "moving", "rest", "dark"]
# case: the page the interface stands on, and the Blood run before each measured frame `k` (0 upwards).
UI_CASES = {
    "start": ("home", ""),
    "idle": ("home", ""),
    "page swipe": ("home", "let x = 1.0 - (k + 1).to_f32() / {n}.0\n f.slide(mut scene, x, 0.0, x)"),
    "sessions scroll": ("sessions", "perf_scroll(mut scene)"),
    "drawer open": ("home", "if k == 0 {{ f.sheet_to(mut scene, f.most(), 0.0) }}"),
    "drawer turn": ("apps", "f.screens.apps.turn = (k + 1).to_f32() * 0.08\n f.screens.apps.flick = .None"),
    "settings scroll": ("settings", "perf_scroll(mut scene)"),
    "search typing": ("search", 'f.c.fields.write("search", perf_word(k))\n'
                      ' next.search.touch(mut f.screens.search, f.c, next.Touch {{ phase: .Edit, id: ui.Id.none() }}, mut f.out)'),
}


def short(path):
    return hashlib.sha1(str(path).encode()).hexdigest()[:10]


def sh(args, **kw):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"failed ({r.returncode}): {' '.join(map(str, args))}\n{(r.stdout + r.stderr)[-4000:]}")
    return r.stdout


def themes(tree):
    text = (tree / "blood/kit/themes.blood").read_text()
    out = {}
    for row in re.findall(r'ThemeRow \{ theme: \.\w+, (.*)', text):
        wire, kind = re.search(r'wire: "(\w+)", kind: (\d+)', row).groups()
        top = re.search(r'clock_top: ([\d.]+)', row)
        foot = re.search(r'clock_foot: ([\d.]+)', row)
        out[wire] = (int(kind), float(top[1]) if top else 0.09, float(foot[1]) if foot else 0.18)
    return out


def scene_env():
    return dict(os.environ, LP_NUM_THREADS="0", MESA_SHADER_CACHE_DISABLE="true", VK_ICD_FILENAMES=LVP)


def build_scene(tree, work):
    env = dict(os.environ, BLOOD_CC=CLANG, ANDROID_HOME=os.environ.get("ANDROID_HOME", str(HOME / ".android-sdk")))
    lib = work / "scene/libopagent_scene.so"
    lib.parent.mkdir(parents=True, exist_ok=True)
    sh(["nice", "-n", "12", tree / "blood/scene/tools/build.sh", "desk"], env=env)
    shutil.copy(tree / "blood/scene/build/desk/libopagent_scene.so", lib)
    sh([CLANG, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-D_GNU_SOURCE", f"-I{tree}/blood/scene/host",
        f"-I{TREE}/blood/tools", TREE / "blood/tools/perf_scene.c", f"-L{lib.parent}", "-lopagent_scene",
        f"-Wl,-rpath,{lib.parent}", "-o", work / "perf_scene"])
    return work / "perf_scene"


def once(text, old, new):
    if text.count(old) != 1:
        sys.exit(f"the desk host has changed: `{old[:60]}` is there {text.count(old)} times")
    return text.replace(old, new)


def desk_source(text, frames):
    """The tree's own desk host, with a measured region put into its loop."""
    cases = "".join(f'if which == "{name}" {{\n {body.format(n=frames)}\n }}\n' for name, (_, body) in UI_CASES.items() if body)
    text = once(text, "namespace next\n", '''namespace next

extern service Perf {
    fn begin() = "next_perf_begin"
    fn end() = "next_perf_end"
}

priv fn perf_scroll(mut scene: ui.Scene<Msg>) {
    for range in scene.routing.displayed.scrolls {
        if scene.eph.scroll_by(ui.Id { bits: range.key }, 9.0, range.most, scene.now_ns) { scene.scroll_moved = true }
    }
}

priv fn perf_word(k: u64) -> str {
    let all = ["a", "al", "alm", "alma", "alman", "almana", "almanac", "b", "be", "bea", "beac", "beaco", "beacon", "q",
        "qu", "qui", "quil", "quill", "n", "no", "not", "note", "notes", "x"]
    all[k % all.len()].clone()
}
''')
    text = once(text, "provide { ui.WindowHost } { desk_run() }", "provide { ui.WindowHost, next.Perf } { desk_run() }")
    text = once(text, "priv fn desk_run() -> u8 needs { ", "priv fn desk_run() -> u8 needs { Perf, ")
    text = once(text, "    let wide: f32", '    let which = said("DESK_PERF")\n    if which == "start" { Perf.begin() }\n    let wide: f32')
    text = once(text, "            .Draw => {\n", f'''            .Draw => {{
                if which == "start" && draws == 2 {{ Perf.end() }}
                if which != "start" && draws == {SETTLE} {{ Perf.begin() }}
                if which != "start" && draws == {SETTLE + frames} {{ Perf.end() }}
                if draws >= {SETTLE} {{
                    let k = draws - {SETTLE}
                    scene.invalidate()
                    {cases}
                }}
''')
    # The app's surface has room for 2048 nodes; without it the desk's scene grows inside the measured region.
    made = "let scene = ui.Scene.new<Msg>(wide, high)\n"
    text = once(text, made, made + "    scene.ensure_capacity(2048)\n")
    return once(text, "if draws < 60 || ", "if true || draws < 60 || ")


def page_sheet(tree, work):
    """The tree's own desk tool, pointed at our work folder and our patched desk host."""
    # Its last line may run it (older trees): that one is left off.
    path = tree / "blood/app/tools/page_sheet.py"
    mod = types.ModuleType(f"sheet_{work.name}")
    mod.__file__ = str(path)
    exec(compile(path.read_text().replace("\nmain()\n", "\n"), str(path), "exec"), mod.__dict__)
    here = work / "here"
    (here / "desk").mkdir(parents=True, exist_ok=True)
    (here / "desk/desk.blood.in").write_text(desk_source((tree / "blood/app/tools/desk/desk.blood.in").read_text(), UI_FRAMES))
    count = (TREE / "blood/tools/perf_count.h").read_text()
    (here / "desk/stubs.c").write_text("#define _GNU_SOURCE\n#include <stdint.h>\n" + count
                                       + (tree / "blood/app/tools/desk/stubs.c").read_text()
                                       + (TREE / "blood/app/tools/perf_stubs.c").read_text())
    # Its compiler wrapper in the shared desk kit is named after this folder: one name per work folder.
    mod.HERE, mod.WORK = here, work / f"ui-{short(work)}"
    mod.WORK.mkdir(parents=True, exist_ok=True)
    return mod


def build_ui(tree, work):
    mod = page_sheet(tree, work)
    # build() ends by building the scene, which build_scene has done.
    real = mod.run
    mod.run = lambda args, **kw: "" if str(args[0]).endswith("tools/build.sh") else real(args, **kw)
    real_write = pathlib.Path.write_text

    def write_text(path, data, *a, **kw):
        if path.name == "package.blood" and "c_sources" in data:
            data = data.replace('common: Link { c_sources: ["stubs.c"] }', 'common: Link { c_sources: ["stubs.c"], libs: ["dl"] }')
        return real_write(path, data, *a, **kw)

    pathlib.Path.write_text = write_text
    try:
        viewer, _ = mod.build(tree / "blood/scene")
    finally:
        pathlib.Path.write_text = real_write
    conf = mod.fonts()
    # The font cache made now, or the first run of `start` would count the making of it.
    sh(["fc-cache"], env=dict(os.environ, FONTCONFIG_FILE=str(conf)))
    return mod, viewer, conf


def counted(args, env, work, tag, syscalls):
    """Runs one measurement: instructions under perf, then syscalls under strace. Returns the program's own numbers."""
    ctl_r, ctl_w = os.pipe()
    ack_r, ack_w = os.pipe()
    log = work / "log"
    log.mkdir(exist_ok=True)
    tag = f"{tag}-{next(RUN)}"  # repeats run at once
    stat = log / f"{tag}.perf"
    began = time.monotonic()
    r = subprocess.run(["perf", "stat", "-x,", "-o", str(stat), "-e", "instructions:u", "--delay=-1",
                        f"--control=fd:{ctl_r},{ack_w}", "--", *map(str, args)],
                       env=dict(env, PERF_CTL=str(ctl_w), PERF_ACK=str(ack_r)), pass_fds=(ctl_r, ctl_w, ack_r, ack_w),
                       capture_output=True, text=True, timeout=1800)
    wall = time.monotonic() - began
    for fd in (ctl_r, ctl_w, ack_r, ack_w):
        os.close(fd)
    got = dict(re.findall(r"(\w+)=(\d+)", " ".join(l for l in (r.stdout + r.stderr).splitlines() if l.startswith("PERF "))))
    count = re.search(r"^(\d+),,instructions", stat.read_text(), re.M)
    if r.returncode or not got or not count:
        sys.exit(f"{tag}: failed ({r.returncode})\n{(r.stdout + r.stderr)[-3000:]}")
    got = {k: int(v) for k, v in got.items()}
    got["instructions"] = int(count[1])
    got["wall"] = wall
    if syscalls:
        trace = log / f"{tag}.strace"
        traced = subprocess.run(["strace", "-f", "-qq", "-o", str(trace), *map(str, args)], env=dict(env, PERF_MARK="1"),
                                capture_output=True, timeout=1800)
        if traced.returncode:
            sys.exit(f"{tag}: strace run failed ({traced.returncode})")
        n, on = 0, False
        with open(trace, errors="replace") as f:
            for line in f:
                if 'write(-7, "PB"' in line:
                    on = True
                elif 'write(-7, "PE"' in line:
                    got["syscalls"] = n
                    break
                elif on and " resumed>" not in line and "futex(" not in line and " --- " not in line and " +++ " not in line:
                    n += 1
        trace.unlink()
    stat.unlink()
    return got


class Tree:
    def __init__(self, tree, work, parts, frames):
        self.frames = frames
        self.tree, self.work = tree, work
        work.mkdir(parents=True, exist_ok=True)
        # One run at a time in a work folder, from the build to the last row: they share every file in it.
        self.lock = open(work / "lock", "w")
        print(f"waiting for {work}…", file=sys.stderr, flush=True)
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        print(f"building {tree}…", file=sys.stderr, flush=True)
        self.themes = themes(tree)
        self.scene = build_scene(tree, work) if "scene" in parts else None
        self.ui = build_ui(tree, work) if "ui" in parts else None

    def scene_row(self, wire, mode, size, syscalls):
        kind, top, foot = self.themes[wire]
        args = [self.scene, kind, mode, self.frames, size, top, foot]
        try:
            got = counted(args, scene_env(), self.work, f"{wire}-{mode}-{size}", syscalls)
        except SystemExit as why: # a theme this tree can't draw: its cells stay empty
            print(why, file=sys.stderr)
            return {}
        per = 1 if mode == "first" else self.frames
        out = {"instructions": got["instructions"] / per, "allocs": got["allocs"] / per, "alloc bytes": got["bytes"] / per,
               "gpu bytes": got["gpu"], "run wall ms": got["wall"] * 1000}
        if mode == "first":
            out["peak rss"] = got["peak_kb"] * 1024
        if "syscalls" in got:
            out["syscalls"] = got["syscalls"] / per
        return out

    def ui_row(self, case, look, syscalls):
        mod, viewer, conf = self.ui
        page = UI_CASES[case][0]
        o = argparse.Namespace(look=look, page=page, hour=17.7, agents=4, lines=3, calm_lines=False, long=False, music=False,
                               quote=True, no_clock=False, ringer="sound", charging=False, pet="bloody", sky="sun", suit=False,
                               group="", ready=None, slice=None, size="360x780")
        env = dict(os.environ, **mod.slices(o), DESK_W="360", DESK_H="780", DESK_LOOK=look, DESK_PAGE=page, DESK_HOUR="17.7",
                   DESK_LIGHT="0", DESK_PERF=case, DESK_PULL="", DESK_ROOM="", FONTCONFIG_FILE=str(conf),
                   VK_ICD_FILENAMES=LVP, LP_NUM_THREADS="0", MESA_SHADER_CACHE_DISABLE="true")
        shot = self.work / f"log/{case.replace(' ', '-')}.png"
        shot.parent.mkdir(exist_ok=True)
        args = [viewer, "--headless-render", shot, "--frames", SETTLE + UI_FRAMES + 5]
        got = counted(args, env, self.work, case.replace(" ", "-"), syscalls)
        per = 1 if case == "start" else UI_FRAMES
        out = {"instructions": got["instructions"] / per, "allocs": got["allocs"] / per, "alloc bytes": got["bytes"] / per,
               "draws": got["draws"] / per, "instances": got["instances"] / per, "upload bytes": got["upload"] / per,
               "run wall ms": got["wall"] * 1000}
        if "syscalls" in got:
            out["syscalls"] = got["syscalls"] / per
        return out


def sizes(tree, work, apk):
    env = dict(os.environ, ANDROID_HOME=os.environ.get("ANDROID_HOME", str(HOME / ".android-sdk")))
    ndk = sorted(pathlib.Path(env["ANDROID_HOME"]).glob("ndk/*"))[-1]
    # The Blood the measured tree pins, found as its scene's build finds it (OPAGENT_BLOOD overrides).
    blood = sh(["sh", "-c", 'set -e; . tools/env.sh; printf %s "$BLOOD"'], cwd=tree / "blood/scene", env=env)
    env.pop("BLOOD_CC", None)
    env["ANDROID_NDK_HOME"] = str(ndk)
    (work / "android").mkdir(parents=True, exist_ok=True)
    sh(["nice", "-n", "12", tree / "blood/scene/tools/build.sh", "android"], env=env)
    shutil.copy(tree / "blood/scene/build/libopagent_scene.so", work / "android")
    if not (tree / "blood/package.lock").exists():
        sh([blood, "pkg", "fetch"], cwd=tree / "blood", env=env)
    sh(["nice", "-n", "12", blood, "build", "next.load", "--emit", "cdylib", "--target", "android-arm64", "-o",
        work / "android/libnext.so"], cwd=tree / "blood/app", env=env)
    rows = {}
    readelf = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf"
    for lib in ["libopagent_scene.so", "libnext.so"]:
        path = work / "android" / lib
        rows[f"{lib} file"] = path.stat().st_size
        for name, size in re.findall(r"\] (\.\S+)\s+\S+\s+\S+ \S+ (\S+)", sh([readelf, "-S", "-W", path])):
            if name in (".text", ".rodata", ".data", ".data.rel.ro", ".rela.dyn", ".eh_frame", ".bss"):
                rows[f"{lib} {name}"] = int(size, 16)
    if apk:
        rows["apk"] = pathlib.Path(apk).stat().st_size
        with zipfile.ZipFile(apk) as z:
            for i in z.infolist():
                group = i.filename if i.filename.endswith(".so") else "dex" if i.filename.endswith(".dex") else i.filename.split("/")[0]
                rows[f"apk {group}"] = rows.get(f"apk {group}", 0) + i.compress_size
        rows = {k: v for k, v in rows.items() if not k.startswith("apk ") or v > 100_000}
    return rows


def show(v):
    if v is None:
        return "-"
    for limit, unit in [(1e9, "G"), (1e6, "M"), (1e4, "k")]:
        if abs(v) >= limit:
            return f"{v / (1e3 if unit == 'k' else limit):.{1 if unit == 'k' else 2}f}{unit}"
    return f"{v:.0f}" if v == int(v) else f"{v:.1f}"


def cell(runs, base_runs, key):
    """Median of the repeats; with a base, `before → after (change)`."""
    def med(rs):
        values = [r[key] for r in rs if key in r]
        return statistics.median(values) if values else None
    now = med(runs)
    if base_runs is None:
        return show(now)
    was = med(base_runs)
    change = f" ({(now - was) / was * 100:+.1f} %)" if was and now is not None else ""
    return f"{show(was)} → {show(now)}{change}"


def noise(runs, key="instructions"):
    values = [r[key] for r in runs if key in r]
    if len(values) < 2:
        return "-"
    return f"{(max(values) - min(values)) / statistics.median(values) * 100:.2f} %"


def table(title, rows, columns):
    print(f"\n## {title}\n")
    print("| row | " + " | ".join(columns) + " | noise (instr) |")
    print("|---" * (len(columns) + 2) + "|")
    for name, (runs, base) in rows.items():
        cells = [cell(runs, base, c) + (" rough" if c == "run wall ms" else "") for c in columns]
        print(f"| {name} | " + " | ".join(cells) + f" | {noise(runs)} |")


def main():
    p = argparse.ArgumentParser(prog="perf.sh", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("only", nargs="*", help="themes and pages (idle, 'page swipe', …), or scene, ui, size; all without")
    p.add_argument("--tree", default=str(TREE), help="measure this tree with this tool (default: its own)")
    p.add_argument("--base", help="another tree to measure as `before`")
    p.add_argument("--work", help="where this tree's desk builds go (default /tmp/opencode/perf/<hash of the tree>)")
    p.add_argument("--base-work", help="the same for --base")
    p.add_argument("--frames", type=int, default=FRAMES, help=f"scene frames measured in each row (default {FRAMES})")
    p.add_argument("--repeat", type=int, default=1, help="runs of each row; medians, and their spread as noise")
    p.add_argument("--jobs", type=int, default=8, help="measurements at once: instructions don't care")
    p.add_argument("--look", default="strand", help="the theme the interface rows wear")
    p.add_argument("--small", default="108x234", help="also the moving frame at this size, near the CPU's share; empty for none")
    p.add_argument("--no-syscalls", action="store_true")
    p.add_argument("--apk", help="sizes of this APK too")
    p.add_argument("--base-apk")
    o = p.parse_args()
    if o.frames < 1:
        p.error("--frames must be at least 1")
    where = lambda tree: pathlib.Path("/tmp/opencode/perf") / short(tree)
    tree = pathlib.Path(o.tree).resolve()
    trees = [(tree, pathlib.Path(o.work or where(tree)).resolve(), o.apk)]
    if o.base:
        base = pathlib.Path(o.base).resolve()
        trees.insert(0, (base, pathlib.Path(o.base_work or where(base)).resolve(), o.base_apk))

    names = themes(tree)
    unknown = [a for a in o.only if a not in names and a not in UI_CASES and a not in ("scene", "ui", "size")]
    if unknown:
        p.error(f"unknown: {', '.join(unknown)}")
    # A theme that isn't ready has no scene to draw: measured only when named.
    ready = re.findall(r'wire: "(\w+)".*?ready: true', (tree / "blood/kit/themes.blood").read_text())
    looks = [a for a in o.only if a in names] or (ready if not o.only or "scene" in o.only else [])
    cases = [a for a in o.only if a in UI_CASES] or (list(UI_CASES) if not o.only or "ui" in o.only else [])
    size_too = not o.only or "size" in o.only
    parts = (["scene"] if looks else []) + (["ui"] if cases else [])
    if len({work for _, work, _ in trees}) != len(trees):
        p.error("--work and --base-work must differ")
    built = [Tree(tree, work, parts, o.frames) for tree, work, _ in trees]
    calls = not o.no_syscalls

    jobs = []
    for r in range(o.repeat):
        for wire in looks:
            for mode in SCENE_MODES + (["small"] if o.small else []):
                for i, t in enumerate(built):
                    if wire not in t.themes:
                        continue
                    args = (wire, "moving" if mode == "small" else mode, o.small if mode == "small" else "1080x2340")
                    jobs.append(((i, "scene", wire, mode), t.scene_row, (*args, calls and r == 0 and mode != "small")))
        for case in cases:
            for i, t in enumerate(built):
                jobs.append(((i, "ui", case, ""), t.ui_row, (case, o.look, calls and r == 0)))
    got = {}
    with concurrent.futures.ThreadPoolExecutor(o.jobs) as pool:
        futures = [(key, pool.submit(f, *args)) for key, f, args in jobs]
        for done, (key, future) in enumerate(futures, 1):
            got.setdefault(key, []).append(future.result())
            if done % 20 == 0:
                print(f"{done}/{len(futures)}", file=sys.stderr, flush=True)

    last = len(built) - 1
    pair = lambda *key: (got.get((last, *key), []), got.get((0, *key), []) if o.base else None)
    print(f"tree {sh(['git', '-C', tree, 'describe', '--always', '--dirty', '--tags']).strip()}"
          + (f", before {o.base}" if o.base else "") + f"; repeats {o.repeat}" + (f"; scene frames {o.frames}" if looks else ""))
    if looks:
        heads = {"first": ("First frame", ["instructions", "peak rss", "gpu bytes", "allocs", "alloc bytes", "syscalls", "run wall ms"]),
                 "moving": ("Moving frame (per frame)", ["instructions", "allocs", "alloc bytes", "syscalls", "run wall ms"]),
                 "rest": ("Frame at rest (per frame)", ["instructions", "allocs", "alloc bytes", "syscalls"]),
                 "dark": ("Dark, at rest (per frame)", ["instructions", "allocs", "alloc bytes", "syscalls"]),
                 "small": (f"Moving frame at {o.small}, near the CPU's share (per frame)", ["instructions"])}
        for mode, (title, columns) in heads.items():
            if mode == "small" and not o.small:
                continue
            table("Scene: " + title, {w: pair("scene", w, mode) for w in looks}, columns)
    if cases:
        table(f"Interface ({o.look}; start is the whole open, the rest per frame)", {c: pair("ui", c, "") for c in cases},
              ["instructions", "allocs", "alloc bytes", "draws", "instances", "upload bytes", "syscalls"])
    if size_too:
        all_sizes = [sizes(tree, work, apk) for tree, work, apk in trees]
        print("\n## Sizes (bytes, arm64)\n\n| what | bytes |\n|---|---|")
        for key in all_sizes[-1]:
            print(f"| {key} | {cell([all_sizes[-1]], [all_sizes[0]] if o.base else None, key)} |")


if __name__ == "__main__":
    main()
