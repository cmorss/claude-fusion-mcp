#!/usr/bin/env python3
"""Run the read-only print-readiness check on the ACTIVE Fusion document.

  python3 printcheck/run.py CONFIG.py [--tag TAG] [--out DIR] [--guard GROUP:NAME] [--min-angle DEG] [--no-sweep]

CONFIG.py is the per-project config (see examples/tablet-stand/printcheck_config.py): PARTS with print orientations,
probes, allow-list, joint sweep. It is plain Python, prepended to the engine and run inside Fusion (so `pv`, `math`,
`adsk` are available). Output: DIR/printcheck_TAG.txt and .json (default DIR = ./printcheck-out) and the report on stdout.
The config may also define MOVES, the ASSEMBLY SWEEP (printcheck/sweep.py): each part is slid along its insertion path in steps and
its overlap with every other solid is measured. Any collision prints a "SWEEP FAIL" line and makes this script exit 3.
Read-only: nothing in the document changes. Suppress heavy timeline groups first (they make it slow; config HEAVY_GROUPS).
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from fusion import client  # noqa: E402


CONFIG_NAMES = ('PARTS', 'CFG', 'ALLOW', 'SKIP_SMALL', 'HEAVY_GROUPS', 'ACCEPT_ITEMS', 'ACCEPT_KNIFE', 'BRIDGE_NOTE', 'probes', 'SWEEP', 'MOVES')


def build_source(config_path, guard=None, min_angle=None, sweep=True):
    cfg = Path(config_path).read_text()
    if not sweep:
        cfg += "\ntry:\n    CFG = dict(CFG, sweep=False)\nexcept NameError:\n    CFG = dict(sweep=False)\n"
    if min_angle is not None:      # override CFG['min_angle'] for this run (e.g. 45 to compare with an older report)
        cfg += "\ntry:\n    CFG = dict(CFG, min_angle=%r)\nexcept NameError:\n    CFG = dict(min_angle=%r)\n" % (float(min_angle), float(min_angle))
    # the Fusion script namespace can persist between runs: forget the config names of an earlier run (a removed ACCEPT_KNIFE must really be gone)
    reset = "for _n in %r:\n    globals().pop(_n, None)\n" % (CONFIG_NAMES,)
    return client.prelude(["core"], guard) + "\n" + reset + cfg + "\n" + (HERE / "edges.py").read_text() + "\n" + (HERE / "sweep.py").read_text() + "\n" + (HERE / "engine.py").read_text()


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 2
    cfg = argv[0]
    opt = {}
    sweep = "--no-sweep" not in argv
    i = 1
    while i < len(argv):
        if argv[i] in ("--tag", "--out", "--guard", "--min-angle"):
            opt[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            i += 1
    f = client.Fusion()
    ok, text = client.script_output(f, build_source(cfg, opt.get("guard"), opt.get("min-angle"), sweep), read_only=True, timeout=900)
    if not ok:
        print(text)
        return 1
    report = "\n".join(l for l in text.splitlines() if not l.startswith("JSON:"))
    js = [l[5:] for l in text.splitlines() if l.startswith("JSON:")]
    out = Path(opt.get("out", "printcheck-out"))
    out.mkdir(parents=True, exist_ok=True)
    tag = opt.get("tag", "now")
    (out / ("printcheck_%s.txt" % tag)).write_text(report + "\n")
    if js:
        (out / ("printcheck_%s.json" % tag)).write_text(js[-1])
    print(report)
    try:
        if any(not r.get("ok") for r in json.loads(js[-1]).get("sweep", [])):
            return 3
    except (ValueError, IndexError):
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
