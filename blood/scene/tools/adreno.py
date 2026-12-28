#!/usr/bin/env python3
"""Behind tools/adreno.sh. Runs build/render twice per theme, with tools/adreno_layer.c in between:
over Turnip + noop drm-shim for the Adreno 740 compiler's statistics and assembly, and over lavapipe for the
fragments each draw really shaded. Then it prices a frame.

Mesa (once, no root; meson, ninja, mako, pyyaml from pip, bison/flex/m4 and libdrm-dev from the distribution's
packages, unpacked if there is no root): from the release tarball of https://archive.mesa3d.org (26.3.3 used),
  meson setup BUILD -Dbuildtype=release -Dvulkan-drivers=freedreno -Dgallium-drivers= -Dfreedreno-kmds=msm \\
    -Dtools=drm-shim -Dplatforms= -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dopengl=false -Dllvm=disabled
  ninja -C BUILD src/freedreno/vulkan/libvulkan_freedreno.so src/freedreno/drm-shim/libfreedreno_noop_drm_shim.so \\
    src/freedreno/vulkan/freedreno_devenv_icd.x86_64.json
"""
import argparse, json, os, re, struct, subprocess, sys
from pathlib import Path

THEMES = ("land signal glass strand cast workshop voyage clockwork inside window deep shore desert jungle volcano ice "
          "nixie web filings candles city hive").split()
WINDOW = (1080, 2340)
SCALE = {"land": 0.5}  # SceneLoop.kt starts at 0.75 and steps down; the phone's Land had stepped down twice
# ms per million fiber cycles, one for all themes: the median of phone / static estimate over PHONE below.
PER_MCYCLE = 0.0012
# A theme's own factor, phone ms / Mcycles of v3.5.0, fixed so that a change to its shaders moves its figure.
OWN = {"land": 0.0018, "signal": 0.00123, "glass": 0.00116, "strand": 0.000749, "cast": 0.000248, "workshop": 0.00129}
# GPU ms while moving on the SM-S911B with 3.1.3 (the plan's Start values; Land's 5-7 taken as 6).
PHONE = {"land": 6.0, "signal": 1.2, "glass": 9.5, "strand": 3.2, "cast": 7.3, "workshop": 8.0}

# Cycles per fiber of one instruction, full precision. Half precision ALU costs half (two per cycle on a7xx).
COST = {"cat0": 1.0, "cat1": 1.0, "cat2": 1.0, "cat3": 1.0, "cat4": 2.0, "cat5": 8.0, "cat6": 4.0, "cat7": 1.0}
# Mean iterations of each loop of a shader's final assembly, in the order the loops start; read from the GLSL and
# assuming a typical early exit. A loop not named here counts DEFAULT_LOOP times.
DEFAULT_LOOP = 3.0
LOOPS = {
    # ENTER's march (9, most rays stop early), BOUNCES 3, and a short loop over the carried lamps
    "glass.frag": [5.0, 2.5, 1.0],
    # the figures' loop (a pixel is in one digit's box at most, and most are in none), then bubbles of agents and the
    # interface's marks, both none on the desk
    "cast_0.frag": [0.3, 0.0, 0.0],
    "sky.frag": [5.0],
    # the figures' loop (5 turns, entered only inside the figures' boxes: 15 % of the pixels), the thin lace's noises
    # (only while a minute turns) and the boats' lamps (no agents on the desk)
    "shore_0.frag": [0.76, 0.0, 0.0],
}


def fnv(data, h=0xcbf29ce484222325):
    for b in data:
        h = ((h ^ b) * 0x100000001b3) & 0xffffffffffffffff
    return h


def shaders(host):
    """hash of each committed SPIR-V module -> (name, words)."""
    found = {}
    for header in sorted(host.glob("*_spv.h")):
        for name, body in re.findall(r"SPV_(\w+)\[\]\s*=\s*\{([^}]*)\}", header.read_text()):
            words = [int(w, 16) for w in re.findall(r"0x[0-9a-fA-F]+", body)]
            data = struct.pack(f"<{len(words)}I", *words)
            stem, stage = name.lower().rsplit("_", 1)
            found[f"{fnv(data):016x}"] = (f"{stem}.{stage}", words)
    return found


def spirv_facts(words):
    """(discards, RelaxedPrecision decorations)"""
    at, kills, relaxed = 5, 0, 0
    while at < len(words):
        op, n = words[at] & 0xffff, words[at] >> 16
        if op in (252, 4416, 5380):
            kills += 1
        if op == 71 and n > 2 and words[at + 2] == 0:
            relaxed += 1
        at += max(n, 1)
    return kills, relaxed


LINE = re.compile(r"^((?:\([^)]*\))*)\s*([a-z][a-z0-9_.!]*)")


def category(op):
    base = op.split(".")[0]
    if base in ("nop", "br", "jump", "end", "kill", "demote", "bany", "ball", "brac", "brax", "braa", "getone",
                "getlast", "shps", "shpe", "predt", "predf", "prede", "chmask", "chsh", "ret", "call"):
        return "cat0"
    if base in ("mov", "cov", "mova", "mova1", "movmsk", "swz", "gat", "sct"):
        return "cat1"
    if base in ("mad", "madsh", "sel", "sad", "shrm", "shlm", "shlg", "andg", "dp2acc", "dp4acc", "wmm"):
        return "cat3"
    if base in ("rcp", "rsq", "log2", "exp2", "sin", "cos", "sqrt", "hrsq", "hlog2", "hexp2"):
        return "cat4"
    if base.startswith(("sam", "isam", "gather", "getsize", "getinfo", "getlod", "ds", "rgetpos", "getpos")):
        return "cat5"
    if base.startswith(("ld", "st", "atomic", "resinfo", "resfmt", "prefetch")):
        return "cat6"
    if base in ("bar", "fence", "sleep", "cflsh", "dccln", "dcinv", "lock", "unlock", "alias"):
        return "cat7"
    return "cat2"


def assembly(text):
    """The main body (after the preamble) as (cycles, category, half) per line, and its loops as (start, end)."""
    code, labels, jumps = [], {}, []
    for raw in text.split("\n"):
        line = raw.strip()
        label = re.match(r"^(l\d+):$", line)
        if label:
            labels[label.group(1)] = len(code)
            continue
        if line.startswith("; ") or not line or line.startswith("@"):
            continue
        m = LINE.match(line)
        if not m or m.group(2).endswith(":"):
            continue
        flags, op = m.groups()
        cat = category(op)
        rest = line[m.end():]
        dest = rest.split(",")[0].strip()
        half = dest.startswith("hr") or dest.startswith("hc")
        rpt = re.search(r"\(rpt(\d)\)", flags)
        extra = re.search(r"\(nop(\d)\)", flags)
        times = 1 + (int(rpt.group(1)) if rpt else 0)
        cycles = times * COST[cat] * (0.5 if half and cat in ("cat2", "cat3") else 1.0)
        cycles += int(extra.group(1)) if extra else 0
        target = re.search(r"#(l\d+)", rest)
        if target:
            jumps.append((len(code), target.group(1)))
        code.append((cycles, cat, half, op.split(".")[0], times))
        if op == "shpe":  # everything up to here runs once a draw, not once a pixel
            code, labels, jumps = [], {}, []
    loops = {}
    for at, label in jumps:
        if label in labels and labels[label] <= at:
            start = labels[label]
            loops[start] = max(at, loops.get(start, 0))
    return code, sorted(loops.items())


def price(exe, name):
    text = exe["ir"].get("IR3 Assembly", "")
    code, loops = assembly(text)
    counts = LOOPS.get(name, [])
    weight = [1.0] * len(code)
    for i, (start, end) in enumerate(loops):
        n = counts[i] if i < len(counts) else DEFAULT_LOOP
        for at in range(start, end + 1):
            weight[at] *= n
    flat = sum(c[0] for c in code)
    cycles = sum(c[0] * w for c, w in zip(code, weight))
    s = exe["stats"]
    stall = (s.get("Estimated cycles stalled on SS", 0) + s.get("Estimated cycles stalled on SY", 0))
    cycles += stall * (cycles / flat if flat else 1.0)
    sam = sum(c[4] * w for c, w in zip(code, weight) if c[1] == "cat5")
    return cycles, sam, loops, code


class Failed(Exception):
    pass


def run(args, scene, theme, mode):
    out = args.out / f"{theme}.{mode}.jsonl"
    if args.reuse and out.exists():
        return [json.loads(line) for line in out.read_text().splitlines()]
    out.unlink(missing_ok=True)
    scale = SCALE.get(theme, args.scale)
    size = f"{round(WINDOW[0] * scale)}x{round(WINDOW[1] * scale)}"
    env = dict(os.environ, VK_LAYER_PATH=str(args.out), VK_INSTANCE_LAYERS="VK_LAYER_adreno_count",
               MESA_SHADER_CACHE_DISABLE="1", ADRENO_MODE=mode, ADRENO_OUT=str(out),
               KIND=str(THEMES.index(theme)), PET="0,0,0,0,0,0,0", PREPARE="1")
    if mode == "stats":
        env.update(VK_DRIVER_FILES=str(args.turnip), VK_ICD_FILENAMES=str(args.turnip), LD_PRELOAD=str(args.shim),
                   FD_GPU_ID="740")
    else:
        env.update(VK_DRIVER_FILES=str(args.lavapipe), VK_ICD_FILENAMES=str(args.lavapipe), LP_NUM_THREADS="16")
    done = subprocess.run(["nice", "-n", "12", str(scene / "build/render"), str(args.out / f"{theme}.png"), "0.76", "0",
                           "0", "0", size, "0.5"], env=env, capture_output=True, text=True, timeout=600)
    if done.returncode or not out.exists():
        out.unlink(missing_ok=True)
        raise Failed(f"{theme} ({mode}) drew nothing: {done.stdout.strip()} {done.stderr[-500:]}")
    return [json.loads(line) for line in out.read_text().splitlines()]


def measure(args, scene, theme, modules):
    stats = run(args, scene, theme, "stats")
    pipes, exes = {}, {}
    for j in stats:
        if j["t"] == "pipe":
            pipes[j["key"]] = j
        else:
            exes.setdefault(j["key"], {})[j["name"]] = j
    frames, frame = [], None
    for j in run(args, scene, theme, "draws"):
        if j["t"] == "submit":
            frame = []
            frames.append(frame)
        elif j["t"] == "pass":
            current = j
        elif j["t"] == "draw":
            frame.append(dict(j, target=current))
        elif j["t"] == "counts":
            for d in frame:
                d["fragments"] = j["fragments"][d["q"]]
    if not frames:
        sys.exit(f"adreno: {theme}: no frame was drawn")
    draws = []
    for d in frames[-1]:
        key = d["key"]
        if key not in pipes:
            sys.exit(f"adreno: {theme}: a draw's pipeline was not built over Turnip")
        pipe = pipes[key]
        vs = modules.get(pipe["vs"], ("?", []))
        fs = modules.get(pipe["fs"], ("?", []))
        e = exes[key]
        count = d["vertices"] * d["instances"]
        shaded = count * (0.25 if d["indexed"] else 1.0)  # a grid shades each vertex about once per four indices
        vertex = shaded * price(e["VS"], vs[0])[0] + (shaded * price(e["Binning VS"], vs[0])[0] if "Binning VS" in e else 0)
        cycles, sam, loops, code = price(e["FS"], fs[0]) if "FS" in e else (0, 0, [], [])
        (args.out / "asm").mkdir(exist_ok=True)
        for stage, exe in e.items():
            if "IR3 Assembly" in exe["ir"]:
                which = fs[0] if stage == "FS" else vs[0] + (".binning" if stage != "VS" else "")
                (args.out / "asm" / f"{which}.{key[:6]}.s").write_text(exe["ir"]["IR3 Assembly"])
        draws.append(dict(vs=vs[0], fs=fs[0], pipe=pipe, target=d["target"], fragments=d["fragments"], count=count,
                          cycles=cycles, sam=sam, pixel=cycles * d["fragments"], vertex=vertex,
                          fsx=e.get("FS", {}).get("stats", {}), loops=[end - start + 1 for start, end in loops],
                          spirv=spirv_facts(fs[1]), half=sum(c[2] for c in code), alu=len(code)))
    return draws


def spearman(a, b):
    def rank(v):
        order = sorted(range(len(v)), key=v.__getitem__)
        r = [0] * len(v)
        for i, at in enumerate(order):
            r[at] = i
        return r
    ra, rb, n = rank(a), rank(b), len(a)
    return 1 - 6 * sum((x - y) ** 2 for x, y in zip(ra, rb)) / (n * (n * n - 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="*", help="themes, theme numbers or shader names")
    for name in ("turnip", "shim", "lavapipe"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--reuse", action="store_true", help="price the last captures again without running")
    parser.add_argument("--scale", type=float, default=0.75)
    args = parser.parse_args()
    scene = Path(__file__).resolve().parent.parent
    args.out = Path(os.environ.get("ADRENO_OUT", scene / "build/adreno")).resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    modules = shaders(scene / "host")
    themes, only = [], []
    for w in args.what:
        if w in THEMES:
            themes.append(w)
        elif w.isdigit() and int(w) < len(THEMES):
            themes.append(THEMES[int(w)])
        elif w.split(".")[0].split("_")[0] in THEMES + ["ground", "sky", "pulse"]:
            stem = w.split(".")[0].split("_")[0]
            themes.append({"ground": "land", "sky": "land", "pulse": "signal"}.get(stem, stem))
            only.append(w)
        else:
            sys.exit(f"adreno: no theme or shader {w}")
    themes = themes or THEMES
    env = dict(os.environ)
    subprocess.run(["sh", "tools/build.sh", "desk"], cwd=scene, check=True, env=env, stdout=subprocess.DEVNULL)
    layer = args.out / "libadreno_layer.so"
    subprocess.run([os.environ.get("BLOOD_CC", "cc"), "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-D_GNU_SOURCE",
                    "-shared", "-fPIC", "-fvisibility=hidden", "-Ibuild/include", "tools/adreno_layer.c", "-o", str(layer)],
                   cwd=scene, check=True)
    (args.out / "layer.json").write_text(json.dumps({"file_format_version": "1.1.0", "layer": {
        "name": "VK_LAYER_adreno_count", "type": "GLOBAL", "library_path": str(layer), "api_version": "1.3.0",
        "implementation_version": "1", "description": "tools/adreno.sh"}}))

    results = {}
    failed = []
    for theme in themes:
        try:
            results[theme] = measure(args, scene, theme, modules)
            print(f"adreno: {theme} done", file=sys.stderr)
        except Failed as why:
            failed.append(f"Not measured: {why}")
            print(f"adreno: {why}", file=sys.stderr)
    total = {t: sum(d["pixel"] + d["vertex"] for d in ds) / 1e6 for t, ds in results.items()}
    known = [t for t in PHONE if t in total]
    lines = ["ms (own): the theme's cycles x its phone reading / cycles at v3.5.0 (themes without a reading use the common "
             f"factor, {PER_MCYCLE} ms per Mcycle). ms (common): that factor for all, to compare themes.", ""]
    if len(known) >= 3:
        rho = spearman([total[t] for t in known], [PHONE[t] for t in known])
        lines += [f"Spearman rank correlation, static cycles against {len(known)} phone readings: {rho:.2f}.", ""]
    factor = lambda t: OWN.get(t, PER_MCYCLE)
    lines += ["| theme | scale | Mcycles/frame | ms (own) | ms (common) | phone ms (3.1.3) | vertex share |",
              "|---|---|---|---|---|---|---|"]
    for t, ds in results.items():
        v = sum(d["vertex"] for d in ds) / 1e6
        lines.append(f"| {t} | {SCALE.get(t, args.scale)} | {total[t]:.0f} | {factor(t) * total[t]:.2f} "
                     f"| {PER_MCYCLE * total[t]:.2f} | {PHONE.get(t, '-')} | {v / total[t]:.0%} |")
    for t, ds in results.items():
        lines += ["", f"### {t}", "| draw (fragment) | Mpix | cyc/pix | est. ms | instr | cat0/1/2/3/4/5/6 | nops | full/half reg "
                  "| waves | (ss)/(sy) stall | tex/pix | loops (instr) | discard | relaxed |", "|" + "---|" * 14]
        for d in sorted(ds, key=lambda d: -(d["pixel"] + d["vertex"])):
            s = d["fsx"]
            g = lambda k: int(s.get(k, 0))
            cats = "/".join(str(g(f"cat{i} instructions")) for i in range(7))
            lines.append(
                f"| {d['fs']}{' (' + str(d['target']['w']) + 'px pass)' if d['target']['w'] < round(WINDOW[0] * SCALE.get(t, args.scale)) else ''} "
                f"| {d['fragments'] / 1e6:.3f} | {d['cycles']:.0f} | {factor(t) * (d['pixel'] + d['vertex']) / 1e6:.2f} "
                f"| {g('Instruction Count')} | {cats} | {g('NOPs Count')} | {g('Registers used')}/{g('Half-registers used')} "
                f"| {g('Max Waves Per Core')} | {g('Estimated cycles stalled on SS')}/{g('Estimated cycles stalled on SY')} "
                f"| {d['sam']:.0f} | {','.join(map(str, d['loops'])) or '-'} | {d['spirv'][0] or '-'} | {d['spirv'][1] or '-'} |")
        seen = []
        for d in ds:
            a = d["target"]["attachments"]
            text = f"{d['target']['w']}x{d['target']['h']} " + " ".join(
                f"[fmt {x['format']} x{x['samples']} {('LOAD', 'clear', 'dontcare')[x['load']]}/{('STORE', 'dontcare')[x['store']]}]"
                for x in a)
            if text not in seen:
                seen.append(text)
        lines.append("Passes: " + "; ".join(seen))
    report = "\n".join(lines + [""] + failed) + "\n"
    (args.out / "report.md").write_text(report)
    print(report)
    for w in only:
        for t, ds in results.items():
            for d in ds:
                if w in (d["fs"], d["vs"]):
                    print(f"{w}: assembly in {args.out}/asm, loop body sizes in instruction lines: {d['loops']}")


if __name__ == "__main__":
    main()
