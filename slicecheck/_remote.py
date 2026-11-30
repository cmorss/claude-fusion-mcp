"""Runs ON the machine that has Bambu Studio (python 3.9 compatible, stdlib only).

Usage: python3 -I _remote.py <workdir> <app path> <jobs.json>
Never touches the user's Bambu Studio folders: every slice gets its own empty --datadir
under <workdir>. Profiles are read (read-only) from the app bundle.
"""
import json
import os
import subprocess
import sys
import time

work, app, jobs_path = sys.argv[1:4]
root = os.path.join(app, "Contents/Resources/profiles/BBL")
binary = os.path.join(app, "Contents/MacOS/BambuStudio")
jobs = json.load(open(jobs_path))
spec = jobs["spec"]

index = {}
for kind in ("machine", "process", "filament"):
    d = os.path.join(root, kind)
    for f in os.listdir(d):
        if f.endswith(".json"):
            try:
                data = json.load(open(os.path.join(d, f)))
            except Exception:
                continue
            if isinstance(data, dict) and "name" in data:
                index[(kind, data["name"])] = data


def flat(kind, name):
    data = index[(kind, name)]
    base = flat(kind, data["inherits"]) if data.get("inherits") else {}
    base.update(data)
    base.pop("inherits", None)
    return base


cfg = os.path.join(work, "cfg")
os.makedirs(cfg)
machine = flat("machine", spec["machine"])
machine["curr_bed_type"] = spec["bed"]
process = flat("process", spec["process"])
process["curr_bed_type"] = spec["bed"]
variants = {
    "nosup": {"enable_support": "0"},
    "auto": {"enable_support": "1", "support_type": "tree(auto)",
             "support_threshold_angle": str(spec["threshold"]), "support_style": "default"},
}
json.dump(machine, open(os.path.join(cfg, "machine.json"), "w"))
for v, extra in variants.items():
    p = dict(process)
    p.update(extra)
    json.dump(p, open(os.path.join(cfg, "process_%s.json" % v), "w"))
# per-object process overrides (jobs[].process_overrides) get their own process file; AUTO supports only, never painted ones
for key, name in spec["filaments"].items():
    json.dump(flat("filament", name), open(os.path.join(cfg, "filament_%s.json" % key), "w"))

results = []
for job in jobs["jobs"]:
    tag = "%s__%s" % (job["part"], job["variant"])
    out = os.path.join(work, "out", tag)
    data = os.path.join(work, "data", tag)
    os.makedirs(out)
    os.makedirs(data)
    pfile = os.path.join(cfg, "process_%s.json" % job["variant"])
    if job.get("process_overrides"):
        pfile = os.path.join(cfg, "process_%s.json" % tag)
        p = json.load(open(os.path.join(cfg, "process_%s.json" % job["variant"])))
        p.update({k: str(v) for k, v in job["process_overrides"].items()})
        json.dump(p, open(pfile, "w"))
    cmd = [binary, "--datadir", data, "--outputdir", out,
           "--load-settings", "%s;%s" % (os.path.join(cfg, "machine.json"), pfile),
           "--load-filaments", os.path.join(cfg, "filament_%s.json" % job["filament"]),
           "--slice", "1", "--export-3mf", "sliced.3mf",
           "--export-settings", os.path.join(out, "effective-settings.json")]
    if job.get("arrange"):
        cmd += ["--arrange", "1"]
    cmd.append(os.path.join(work, "in", job["file"]))
    started = time.time()
    with open(os.path.join(out, "studio.log"), "w") as log:
        proc = subprocess.Popen(cmd, cwd=out, stdout=log, stderr=subprocess.STDOUT)
        try:
            code = proc.wait(timeout=jobs["timeout"])
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            code = "timeout"
    # keep only what the caller needs; drop the standalone gcode (it is inside the 3mf)
    for name in os.listdir(out):
        if name.endswith(".gcode"):
            os.remove(os.path.join(out, name))
    results.append({"tag": tag, "exit": code, "seconds": round(time.time() - started, 1)})
json.dump(results, open(os.path.join(work, "done.json"), "w"))
