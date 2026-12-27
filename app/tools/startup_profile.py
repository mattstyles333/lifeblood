#!/usr/bin/env python3
"""Writes src/main/baselineProfiles/startup-prof.txt: the classes of the Blood home's start, which R8 lays together at
the front of the dex. R8 takes no wildcards there, so they are named, out of a release build's mapping.

    python3 app/tools/startup_profile.py app/build/outputs/mapping/release/mapping.txt

Run it again when the start gains a package. A class that has since gone only draws a warning.
"""
import pathlib
import re
import sys

# What FolioApp.onCreate and MainActivity reach on the way to the first frame. Compose (classic home, Settings) is not
# among them. "$" keeps a package's own classes without its subpackages.
START = [
    r"com\.folio\.launcher\.[^.]+$",
    r"com\.folio\.launcher\.(next|safemode|face|handover|data|hub|telemetry|places|push|routine|limit|notify|update)\.[^.]+$",
    r"org\.bloodlang\.ui\.",
    r"kotlinx\.coroutines\.",
    r"kotlinx\.serialization\.json\.",
    r"androidx\.(activity|startup|datastore)\.",
    r"androidx\.lifecycle\.(?!compose\.)",
]

found = set()
with open(sys.argv[1], encoding="utf-8") as mapping:
    for line in mapping:
        if line[:1] not in (" ", "#") and " -> " in line:
            name = line.split(" -> ")[0]
            if any(re.match(p, name) for p in START) and "$$ExternalSynthetic" not in name:
                found.add("L" + name.replace(".", "/") + ";")

out = pathlib.Path(__file__).resolve().parent.parent / "src/main/baselineProfiles/startup-prof.txt"
out.write_text("\n".join(sorted(found)) + "\n", encoding="utf-8")
print(len(found), "classes")
