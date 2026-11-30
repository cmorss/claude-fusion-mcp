#!/usr/bin/env python3
"""Slice print-oriented STLs with the Bambu Studio CLI on the slicer host (local or over ssh): once with no supports,
once with the slicer's AUTO supports, and report time, grams, support grams and WHERE, warnings and layer count.

  python3 slicecheck/slicecheck.py STL_DIR                      slice every *.stl in STL_DIR
  python3 slicecheck/slicecheck.py STL_DIR --only shell,arm
  python3 slicecheck/slicecheck.py STL_DIR --spec slicecheck.json   per-part material / per-object settings
  python3 slicecheck/slicecheck.py STL_DIR --report-dir out/    where report.md/report.json go (default ./slicecheck-out)

The slicer host comes from the host config (`slicer_host`, local or an ssh target; see docs/machines.md); override
with --host NAME. STLs are copied to a temp folder on that host and removed afterwards.

SUPPORT POLICY (docs/printing.md): auto supports only. Per-object settings (on/off, type, threshold, build-plate-only,
interface) are fine; painted/enforced/blocked/modelled supports are never used. The slice runs are isolated: each has
its own empty --datadir, presets come read-only from the app bundle, the user's Bambu Studio data is never touched.

Spec file (JSON, optional):
  {"machine": "Bambu Lab X1 Carbon 0.4 nozzle", "process": "0.20mm Standard @BBL X1C", "bed": "Textured PEI Plate",
   "threshold": 45, "filaments": {"PLA": "Bambu PLA Basic @BBL X1C", "PETG": "Bambu PETG HF @BBL X1C"},
   "default_material": "PLA",
   "parts": {"arm": {"material": "PETG"}, "shell": {"material": "PLA", "auto_process": {"enable_support": "0"}}}}
`auto_process` overrides process keys for that part's "auto" run only (a per-object setting, e.g. supports off when the only
support needed is inside small bridgeable holes).
"""
import argparse
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from core import config as cfgmod, hostrun  # noqa: E402

SPEC = {"machine": "Bambu Lab X1 Carbon 0.4 nozzle", "process": "0.20mm Standard @BBL X1C",
        "bed": "Textured PEI Plate", "threshold": 45, "default_material": "PLA",
        "filaments": {"PLA": "Bambu PLA Basic @BBL X1C", "PETG": "Bambu PETG HF @BBL X1C"}}
SUPPORT_FEATURES = ("Support", "Support interface", "Support transition")


def parse_gcode(text):
    """Feature-resolved extrusion: grams by feature and where the support is."""
    header = {}
    for m in re.finditer(r"^; (total layer number|filament_density|filament_diameter|total filament weight \[g\]|"
                         r"model printing time|total estimated time)\s*:\s*(.*)$", text[:20000], re.M):
        header[m[1]] = m[2].strip()
    m = re.search(r"total estimated time: ([^;\n]+)", text[:20000])
    if m:
        header["total estimated time"] = m[1].strip()
    density = float(header.get("filament_density", "1.24").split(",")[0])
    diameter = float(header.get("filament_diameter", "1.75").split(",")[0])
    area = math.pi * (diameter / 2) ** 2
    per_mm_g = area * density / 1000.0
    feature, z, x, y = None, 0.0, 0.0, 0.0
    relative_e = True
    grams, points = {}, []
    for line in text.splitlines():
        if line.startswith("; FEATURE: "):
            feature = line[11:].strip()
            continue
        if line.startswith("M82"):
            relative_e = False
        elif line.startswith("M83"):
            relative_e = True
        if not line.startswith("G1 ") and not line.startswith("G0 "):
            continue
        w = dict(re.findall(r"([XYZE])(-?\d*\.?\d+)", line))
        if "Z" in w:
            z = float(w["Z"])
        if "X" in w:
            x = float(w["X"])
        if "Y" in w:
            y = float(w["Y"])
        if "E" in w and relative_e and float(w["E"]) > 0 and feature:
            grams[feature] = grams.get(feature, 0.0) + float(w["E"]) * per_mm_g
            if feature in SUPPORT_FEATURES:
                points.append((x, y, z))
    return header, grams, points


def clusters(points, cell=6.0):
    """Connected groups of support extrusion (grid cells, 8-neighbourhood across x/y/z layers)."""
    cells = {}
    for x, y, z in points:
        cells.setdefault((int(x // cell), int(y // cell)), []).append((x, y, z))
    seen, out = set(), []
    for start in cells:
        if start in seen:
            continue
        stack, group = [start], []
        seen.add(start)
        while stack:
            c = stack.pop()
            group += cells[c]
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    n = (c[0] + dx, c[1] + dy)
                    if n in cells and n not in seen:
                        seen.add(n)
                        stack.append(n)
        xs, ys, zs = zip(*group)
        out.append({"n": len(group), "x": [round(min(xs), 1), round(max(xs), 1)],
                    "y": [round(min(ys), 1), round(max(ys), 1)], "z": [round(min(zs), 1), round(max(zs), 1)]})
    return sorted(out, key=lambda c: -c["n"])


def read_run(directory):
    d = Path(directory)
    info = {"exit_ok": False, "warnings": []}
    log = (d / "studio.log").read_text(errors="replace") if (d / "studio.log").exists() else ""
    result = json.loads((d / "result.json").read_text()) if (d / "result.json").exists() else None
    info["result_code"] = result.get("return_code") if result else None
    if result:
        for plate in result.get("sliced_plates", []):
            if plate.get("warning_message"):
                info["warnings"].append(plate["warning_message"].strip())
        if result.get("return_code"):
            info["warnings"].append("ERROR: " + str(result.get("error_string")))
        plate = (result.get("sliced_plates") or [{}])[0]
        info["bbox"] = [{k: round(o.get("bbox", {}).get(k, 0), 1) for k in ("min_x", "min_y", "max_x", "max_y", "width", "depth", "height")}
                        for o in plate.get("objects", [])] if plate else None
    for m in re.finditer(r"(?:plate \d+: found (?:NON_CRITICAL )?slicing warnings|got (?:warnings|error when validate)): (.*)", log):
        text = re.sub(r", no_check=\S+\s*$", "", m[1]).strip()
        if text and text not in info["warnings"]:
            info["warnings"].append(text)
    threemf = d / "sliced.3mf"
    if threemf.exists():
        with zipfile.ZipFile(threemf) as z:
            gcode = z.read("Metadata/plate_1.gcode").decode(errors="replace")
            slice_info = z.read("Metadata/slice_info.config").decode(errors="replace")
        header, grams, points = parse_gcode(gcode)
        meta = dict(re.findall(r'<metadata key="(\w+)" value="([^"]*)"', slice_info))
        info.update(exit_ok=result is not None and result.get("return_code") == 0,
                    layers=int(header.get("total layer number", 0)),
                    time=header.get("total estimated time"), prediction_s=float(meta.get("prediction", 0) or 0),
                    grams=float(meta.get("weight", 0) or 0), support_used=meta.get("support_used") == "true",
                    outside=meta.get("outside") == "true",
                    support_g=round(sum(grams.get(f, 0) for f in SUPPORT_FEATURES), 2),
                    feature_g={k: round(v, 2) for k, v in grams.items()},
                    support_clusters=clusters(points)[:4])
    info["_log_tail"] = log[-600:] if not info["exit_ok"] else ""
    return info


def fmt_cluster(c):
    return "x %s..%s y %s..%s z %s..%s (%d moves)" % (c["x"][0], c["x"][1], c["y"][0], c["y"][1], c["z"][0], c["z"][1], c["n"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl_dir")
    ap.add_argument("--host", help="slicer host name from the config, or 'local' (default: config slicer_host)")
    ap.add_argument("--only", help="comma list of part names (STL stems)")
    ap.add_argument("--spec", help="JSON spec file (machine, process, filaments, per-part material and auto_process)")
    ap.add_argument("--timeout", type=int, default=600, help="seconds per slice")
    ap.add_argument("--keep", help="copy the sliced 3MFs and logs to this folder (for digging into supports)")
    ap.add_argument("--threshold", type=int, help="support threshold angle for the auto run (diagnosis only; default 45)")
    ap.add_argument("--report-dir", default="slicecheck-out")
    ap.add_argument("--no-write", action="store_true", help="print the report but do not write report.md/json")
    ap.add_argument("--arrange", action="store_true", help="let Studio move (not rotate) parts onto the bed")
    args = ap.parse_args()
    cfg = cfgmod.load()
    host = cfg.host(args.host) if args.host else cfg.slicer
    spec = dict(SPEC)
    user = json.load(open(args.spec)) if args.spec else {}
    spec.update({k: v for k, v in user.items() if k != "parts"})
    if args.threshold:
        spec["threshold"] = args.threshold
    parts_spec = user.get("parts", {})
    stl_dir = Path(args.stl_dir)
    names = sorted(p.stem for p in stl_dir.glob("*.stl"))
    if args.only:
        names = [n for n in names if n in args.only.split(",")]
    if not names:
        sys.exit("no STLs to slice in %s" % stl_dir)
    parts = [(n, parts_spec.get(n, {}).get("material", spec["default_material"])) for n in names]
    app = cfg.studio_app
    probe = hostrun.run(host, "test -x %s/Contents/MacOS/BambuStudio && echo ok" % shlex.quote(app))
    if "ok" not in probe.stdout:
        sys.exit("Bambu Studio not found at %s on host %s (%s)" % (app, host.name, probe.stderr.strip()[:200]))
    remote = hostrun.run(host, "mktemp -d /tmp/slicecheck.XXXXXX").stdout.strip()
    if not remote.startswith("/tmp/slicecheck."):
        sys.exit("could not make a temp folder: %r" % remote)
    local = Path(tempfile.mkdtemp(prefix="slicecheck-"))
    try:
        hostrun.run(host, "mkdir -p %s/in" % remote)
        for p, _ in parts:
            hostrun.rsync_to(host, stl_dir / (p + ".stl"), remote + "/in/")
        hostrun.rsync_to(host, HERE / "_remote.py", remote + "/")
        jobs = {"spec": spec, "timeout": args.timeout, "jobs": []}
        for p, m in parts:
            for v in ("nosup", "auto"):
                jobs["jobs"].append({"part": p, "file": p + ".stl", "variant": v, "filament": m, "arrange": args.arrange,
                                     "process_overrides": parts_spec.get(p, {}).get("auto_process", {}) if v == "auto" else {}})
        (local / "jobs.json").write_text(json.dumps(jobs))
        hostrun.rsync_to(host, local / "jobs.json", remote + "/")
        print("slicing %d runs on host %s (caffeinate -i for the duration) ..." % (len(jobs["jobs"]), host.name), flush=True)
        run = hostrun.run(host, "caffeinate -i python3 -I %s/_remote.py %s %s %s/jobs.json" % (remote, remote, shlex.quote(app), remote),
                          timeout=args.timeout * len(jobs["jobs"]) + 120)
        if run.returncode:
            print(run.stdout, run.stderr, file=sys.stderr)
            sys.exit("remote run failed")
        hostrun.rsync_from(host, remote + "/out/", local / "out")
        runs = json.loads(hostrun.run(host, "cat %s/done.json" % remote).stdout)
        studio = hostrun.run(host, "/usr/libexec/PlistBuddy -c 'Print CFBundleShortVersionString' %s/Contents/Info.plist" % shlex.quote(app)).stdout.strip()
    finally:
        if remote.startswith("/tmp/slicecheck."):
            hostrun.run(host, "rm -rf %s" % shlex.quote(remote))   # deletes the temp folder, incl. the scratch datadirs
    report = {"generated": datetime.now().isoformat(timespec="seconds"), "host": host.name, "studio": studio, "spec": spec, "parts": {}}
    for p, m in parts:
        entry = {"material": m}
        for v in ("nosup", "auto"):
            entry[v] = read_run(local / "out" / ("%s__%s" % (p, v)))
        report["parts"][p] = entry
    if args.keep:
        shutil.copytree(local / "out", args.keep, dirs_exist_ok=True)
    shutil.rmtree(local, ignore_errors=True)
    lines = ["# Slice check", "",
             "Generated %s on host `%s`, Bambu Studio %s, %s, %s, %s. Auto run: tree(auto), threshold %d deg, STLs from `%s` (as given, not re-oriented)." % (
                 report["generated"], host.name, studio, spec["machine"], spec["process"], spec["bed"], spec["threshold"], stl_dir), "",
             "| Part | Material | Layers | Time (no supports) | Grams (no sup.) | Support g (auto run) | Total g (auto run) | Warnings |",
             "|---|---|---|---|---|---|---|---|"]
    for p, e in report["parts"].items():
        n, a = e["nosup"], e["auto"]
        warn = len(set(n["warnings"]) | set(a["warnings"]))
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            p, e["material"], n.get("layers", "-"), n.get("time", "FAILED"), n.get("grams", "-"),
            a.get("support_g", "-"), a.get("grams", "-"), warn or "none"))
    lines += ["", "## Support locations (auto run, G-code Support / Support interface moves)", ""]
    for p, e in report["parts"].items():
        a = e["auto"]
        if a.get("support_g", 0) > 0 or a.get("support_clusters"):
            lines.append("- **%s**: %.2f g. " % (p, a["support_g"]) + "; ".join(fmt_cluster(c) for c in a["support_clusters"]))
    lines += ["", "## Warnings and problems", ""]
    any_w = False
    for p, e in report["parts"].items():
        for v in ("nosup", "auto"):
            r = e[v]
            for w in r["warnings"]:
                any_w = True
                lines.append("- %s (%s): %s" % (p, v, w.replace("\n", " ")))
            if not r["exit_ok"]:
                any_w = True
                lines.append("- %s (%s): slice did not finish: %s" % (p, v, r["_log_tail"].replace("\n", " ")))
            if r.get("outside"):
                any_w = True
                lines.append("- %s (%s): Studio says the object is outside the plate" % (p, v))
    if not any_w:
        lines.append("None reported.")
    lines += ["", "Run details (seconds per slice): " + ", ".join("%s %s" % (r["tag"], r["seconds"]) for r in runs), ""]
    if not args.no_write:
        out = Path(args.report_dir)
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text(json.dumps(report, indent=1))
        (out / "report.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
