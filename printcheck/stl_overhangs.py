#!/usr/bin/env python3
"""Mesh-based overhang analysis of print-oriented STLs (z = 0 on the bed). Complements the B-rep printcheck.

  uv run --with numpy --with trimesh --with scipy python3 printcheck/stl_overhangs.py bands DIR [stem ...]
      downward faces above the bed by surface angle from horizontal (0 = flat ceiling, 90 = wall), in bands:
      flat <5, 5-40, 40-47, 47-50, with area and bounding box of each band
  ... stl_overhangs.py clusters DIR stem [max_angle=47]
      connected clusters of downward faces below max_angle degrees (env MINA = minimum cluster area, default 3 mm2),
      largest first: where exactly a support would grow

Bambu Studio's auto supports flag faces at EXACTLY 45.0 degrees; faces need about 46+ to clear it (so band 40-47 matters).
"""
import os
import sys

import numpy as np
import trimesh

BANDS = [(0, 5, "flat"), (5, 40, "5-40"), (40, 47, "40-47"), (47, 50, "47-50")]


def angles(m):
    nz = m.face_normals[:, 2]
    return nz, np.degrees(np.arccos(np.clip(-nz, -1, 1)))


def bands(d, names):
    for n in names:
        m = trimesh.load(os.path.join(d, n + ".stl"))
        nz, alpha = angles(m)
        c, a = m.triangles_center, m.area_faces
        down = (nz < -1e-6) & (c[:, 2] > 0.25)
        print("== %s" % n)
        for lo, hi, lab in BANDS:
            k = down & (alpha >= lo) & (alpha < hi)
            if k.any():
                t = c[k]
                print("  %-6s %8.1f mm2  x %.1f..%.1f y %.1f..%.1f z %.1f..%.1f" % (
                    lab, a[k].sum(), t[:, 0].min(), t[:, 0].max(), t[:, 1].min(), t[:, 1].max(), t[:, 2].min(), t[:, 2].max()))


def clusters(d, n, amax=47.0):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    m = trimesh.load(os.path.join(d, n + ".stl"))
    nz, alpha = angles(m)
    c, a = m.triangles_center, m.area_faces
    sel = np.where((nz < -1e-6) & (alpha < amax) & (c[:, 2] > 0.25))[0]
    idx = {f: i for i, f in enumerate(sel)}
    r, cc = [], []
    for f1, f2 in m.face_adjacency:
        if f1 in idx and f2 in idx:
            r.append(idx[f1])
            cc.append(idx[f2])
    g = coo_matrix((np.ones(len(r)), (r, cc)), shape=(len(sel), len(sel)))
    k, lab = connected_components(g, directed=False)
    out = []
    for j in range(k):
        f = sel[lab == j]
        ar = a[f].sum()
        if ar < float(os.environ.get("MINA", 3)):
            continue
        t, al = c[f], alpha[f]
        out.append((ar, "area %7.1f  alpha %5.1f..%5.1f  x %7.1f..%7.1f  y %7.1f..%7.1f  z %6.1f..%6.1f" % (
            ar, al.min(), al.max(), t[:, 0].min(), t[:, 0].max(), t[:, 1].min(), t[:, 1].max(), t[:, 2].min(), t[:, 2].max())))
    for _, s in sorted(out, reverse=True):
        print(s)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("bands", "clusters"):
        print(__doc__)
        sys.exit(2)
    if sys.argv[1] == "bands":
        d = sys.argv[2]
        names = sys.argv[3:] or sorted(f[:-4] for f in os.listdir(d) if f.endswith(".stl"))
        bands(d, names)
    else:
        clusters(sys.argv[2], sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 47.0)
