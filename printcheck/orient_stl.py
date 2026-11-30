#!/usr/bin/env python3
"""Rotate raw Fusion STL exports into print orientation (centred on the bed, z = 0 on the bed), using the SAME
PARTS table as the printcheck config (PARTS[component] = {'stl': 'file_stem', 'rot': [('x', -90), ...]}).

  uv run --with numpy --with trimesh python3 printcheck/orient_stl.py CONFIG.py RAW_DIR OUT_DIR [stl_stem ...] [--bed 256]
"""
import math
import os
import sys

import numpy as np
import trimesh


def load_parts(config_path):
    ns = {"math": math}
    exec(open(config_path).read(), ns)
    return ns["PARTS"]


def matrix(rots):
    T = np.eye(4)
    for ax, deg in rots:
        T = trimesh.transformations.rotation_matrix(math.radians(deg), {"x": [1, 0, 0], "y": [0, 1, 0], "z": [0, 0, 1]}[ax]) @ T
    return T


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    bed = 256.0
    if "--bed" in argv:
        i = argv.index("--bed")
        bed = float(argv[i + 1])
        del argv[i:i + 2]
    cfg, raw, out = argv[:3]
    only = argv[3:]
    os.makedirs(out, exist_ok=True)
    for comp, spec in load_parts(cfg).items():
        stem = spec["stl"]
        if only and stem not in only:
            continue
        src = os.path.join(raw, stem + ".stl")
        if not os.path.isfile(src):
            print("skip %s (no %s)" % (comp, src))
            continue
        m = trimesh.load(src)
        m.apply_transform(matrix(spec.get("rot", [])))
        b = m.bounds
        c = (b[0] + b[1]) / 2
        m.apply_translation([-c[0], -c[1], -b[0][2]])
        m.export(os.path.join(out, stem + ".stl"))
        print("%-14s extents %s mm  watertight=%s  volume %.2f cm3  fits %g bed=%s" % (
            stem, m.extents.round(1), m.is_watertight, m.volume / 1000, bed, bool(max(m.extents[0], m.extents[1]) <= bed and m.extents[2] <= bed)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
