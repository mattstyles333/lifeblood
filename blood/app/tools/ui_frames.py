#!/usr/bin/env python3
"""Instructions and allocations of each interface frame, on a desk: ui_frames.py [--only NAME] [--text 2.0] [--big].

Drives the real `App.dispatch` with made-up slices (frames/frames.blood.in). The host's text and GPU are not the
phone's, so compare runs on one machine only."""
import argparse, hashlib, json, os, pathlib, shutil, subprocess, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import page_sheet as ps

HERE = ps.HERE
WORK = ps.WORK.parent / f"{ps.WORK.name}-frames"


def build(symbols=False):
    cc = ps.kit()
    work = WORK.parent / f"{WORK.name}-symbols" if symbols else WORK
    src = work / "src"
    files = {}
    for part in ["app", "kit", "core"]:
        for f in (ps.BLOOD_DIR / part).rglob("*.blood"):
            rel = f.relative_to(ps.BLOOD_DIR)
            if "tools" not in rel.parts and f.name != "package.blood":
                files[str(rel)] = f.read_text()
        if part != "app":
            files[f"{part}/package.blood"] = (ps.BLOOD_DIR / part / "package.blood").read_text()
    look = files["kit/look.blood"].replace("letter_spacing: size * t.tracking", "letter_spacing: 0.0")
    files["kit/look.blood"] = look.replace("tabular_digits: role is .Display | .Number", "tabular_digits: false")
    files["app/frames.blood"] = (HERE / "frames/frames.blood.in").read_text()
    files["app/stubs.c"] = (HERE / "desk/stubs.c").read_text()
    files["app/perf.c"] = (HERE / "frames/perf.c").read_text()
    files["workspace.blood"] = (ps.BLOOD_DIR / "workspace.blood").read_text()
    files["app/package.blood"] = (ps.HERE / "frames/package.blood.in").read_text()
    stamp = hashlib.sha1(json.dumps(sorted(files.items()) + [str(symbols)]).encode()).hexdigest()
    out = work / "frames"
    if not out.exists() or not (work / "stamp").exists() or (work / "stamp").read_text() != stamp:
        for old in src.rglob("*.blood"):
            if str(old.relative_to(src)) not in files:
                old.unlink()
        for rel, text in files.items():
            (src / rel).parent.mkdir(parents=True, exist_ok=True)
            (src / rel).write_text(text)
        shutil.copy(ps.BLOOD_DIR / "package.lock", src / "package.lock")
        out.unlink(missing_ok=True)
        ps.run([ps.BLOOD, "build", "next.main", "-o", out] + (["--symbols"] if symbols else []), cwd=src / "app", env=dict(os.environ, BLOOD_CC=str(cc)))
        (work / "stamp").write_text(stamp)
    return out


def big(env):
    """200 apps, 40 sessions and a long notebook."""
    words = ["alm", "bea", "car", "dri", "emb", "fox", "gaz", "har", "ink", "jun"]
    apps = [{"key": f"{words[i % 10]}{i}", "label": f"{words[i % 10].title()} {['Notes','Maps','Mail','Camera','Clock'][i % 5]} {i}", "icon": 0}
            for i in range(200)]
    env["DESK_S_APPS"] = json.dumps({"apps": apps})
    row = lambda n: {"n": n, "open": f"s{n}", "root": f"s{n}", "title": f"Tidy the release notes {n}", "project": "garden",
                     "line": "Reading the notes and a longer tail to wrap", "since": f"{n} min"}
    env["DESK_S_SESSIONS"] = json.dumps({"link": "live", "app": True, "waiting": [], "running": [row(i) for i in range(1, 21)],
                                         "finished": [row(i) for i in range(21, 41)]})


def slices(o):
    class A:
        pass
    case = argparse.Namespace(look=o.look, page="home", hour=17.7, agents=3, lines=3, calm_lines=False, long=False,
                              music=False, quote=True, no_clock=False, ringer="sound", charging=False, pet="bloody",
                              sky="sun", suit=False, group="", ready=None, slice=None)
    env = ps.slices(case)
    env["DESK_S_PAGES"] = json.dumps({"order": ["notebook", "sessions", "home", "settings"], "home": 2})
    rows = [{"id": f"n{i}", "group": "Today" if i < 4 else "Earlier", "time": "12:00", "title": f"Note {i} about the garden",
             "preview": "Sort the seeds and water the plants before the frost, then check the shed."} for i in range(60)]
    env["DESK_S_NOTES"] = json.dumps({"state": "ready", "rows": rows})
    if o.big:
        big(env)
    return env


# What changes in the home slice for each wake-up.
WAKES = {
    "weather": {"lines": [{"id": "w", "kind": "weather", "text": "Snow by six", "detail": "", "live": False}]},
    "music": {"music": True, "media": True},
    "ask": {"waiting": True, "lines": [{"id": "a", "kind": "session", "text": "Seed order is waiting for you", "detail": "wants to push", "live": False}]},
    "alarm": {"lines": [{"id": "e", "kind": "event", "text": "Alarm at 07:00", "detail": "tomorrow", "live": False}]},
    "timer": {"lines": [{"id": "t", "kind": "routine", "text": "Tea timer", "detail": "4 min left", "live": True}]},
}


def main():
    p = argparse.ArgumentParser(prog="ui_frames.py", description=__doc__)
    p.add_argument("--look", default="signal")
    p.add_argument("--only", default="", help="idle, clock, swipe, drawer, settings, sessions, notebook, search, pull, tap, state, shot-NAME")
    p.add_argument("--text", type=float, default=1.0)
    p.add_argument("--big", action="store_true", help="200 apps, 40 sessions")
    p.add_argument("--perf", help="run under perf record into this file")
    p.add_argument("--symbols", action="store_true", help="build with symbols, for a profile")
    o = p.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    ps.WORK.mkdir(parents=True, exist_ok=True)
    if o.only.startswith("shot-") and o.only[5:] in WAKES:
        home = json.loads(slices(o)["DESK_S_HOME"])
        home.update(WAKES[o.only[5:]])
        os.environ["DESK_WAKE"] = json.dumps(home)
    if o.only == "state":
        os.environ["DESK_S_PAGES"] = json.dumps({"order": ["notebook", "sessions", "home", "settings", "pet"], "home": 2})
        os.environ["DESK_S_PET"] = json.dumps({"on": True, "name": "Bloody", "state": "Resting", "suit": False})
        # Without a slice Settings' top page fits the screen, and its fling has nothing to move.
        fix = [{"id": f"f{i}", "label": f"Permission {i}", "action": "Allow"} for i in range(12)]
        os.environ["DESK_S_SETTINGS"] = json.dumps({"fix": fix})
    viewer = build(o.symbols or bool(o.perf))
    conf = ps.fonts()
    env = dict(os.environ, **slices(o), DESK_LOOK=o.look, DESK_HOUR="17.7", DESK_ONLY=o.only,
               DESK_TEXT=str(o.text) if o.text != 1.0 else "", FONTCONFIG_FILE=str(conf),
               VK_ICD_FILENAMES="/usr/share/vulkan/icd.d/lvp_icd.json", LP_NUM_THREADS="8")
    if o.only == "state":
        env["DESK_S_PAGES"] = os.environ["DESK_S_PAGES"]
    args = [str(viewer), "--headless-render", str(WORK / "x.png")]
    if o.perf:
        ctl = WORK / "perf.ctl"
        for pipe in [ctl, WORK / "perf.ctl.ack"]:
            pipe.unlink(missing_ok=True)
            os.mkfifo(pipe)
        env["DESK_PERF_CTL"] = str(ctl)
        args = ["perf", "record", "-g", "--no-inherit", "-c", "50000", "-D", "-1", f"--control=fifo:{ctl},{ctl}.ack", "-e", "instructions:u", "-o", o.perf, "--"] + args
    # Each line as it comes: a case the software GPU is slow at can be stopped with its figures so far.
    out = WORK / "out.log"
    with out.open("w") as log:
        r = subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=log, text=True)
        for line in r.stdout:
            if line.startswith("DBG"):
                print(line.strip(), flush=True)
            if line.startswith("METER\t"):
                _, name, frames, instr, allocs, size, total, moving, per, peak, peak_allocs = line.strip().split("\t")
                print(f"{name:34} frames {frames:>5}  instr/frame {int(instr):>11,}  allocs/frame {int(allocs):>6,}  bytes/frame {int(size):>10,}  "
                      f"total {int(total):>14,}  moving {moving:>4} @ {int(per):>11,}  dearest {int(peak):>11,} ({peak_allocs} allocs)", flush=True)
        r.wait()
    if r.returncode:
        sys.exit(f"exit {r.returncode}\n{out.read_text()[-3000:]}")

if __name__ == "__main__":
    main()
