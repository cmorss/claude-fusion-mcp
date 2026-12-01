# printcheck engine -- READ-ONLY print-readiness triage of every printable body in its PRINT orientation.
# (math transform only; nothing in the document is moved or changed.)
#   1 overhangs   2 knife edges + crevices   3 thin walls   4 must-be-in/out-of-solid probes   5 interference over a joint sweep
# The project config (printcheck/config.py-style file, see examples/) is prepended before this file and defines:
#   PARTS, CFG(optional), ALLOW(optional), SKIP_SMALL(optional), HEAVY_GROUPS(optional), ACCEPT_ITEMS(optional, per-item waivers with reason+evidence), ACCEPT_KNIFE(optional, legacy, discouraged),
#   BRIDGE_NOTE(optional), probes() (optional), SWEEP (optional: joint poses), MOVES (optional: assembly sweep, see sweep.py)
# fusion/lib/core.py is prepended before both. Run through printcheck/run.py.
import json, time

_CFG = dict(max_bridge=10.0, min_wall=1.2, grid=5, wall_rays=2, max_wall_rays_per_part=400, interference=True,
            min_angle=45.0, pattern_prefixes=('Pattern',), sweep=True,
            knife_angle=60.0, crevice_angle=60.0)     # knife: material wedge below this (deg); crevice: void wedge below this; both SEVERE below 30
try:
    _CFG.update(CFG)
except NameError:
    pass
CFG = _CFG
for _n, _v in (('ALLOW', []), ('SKIP_SMALL', {}), ('HEAVY_GROUPS', []), ('SWEEP', None)):
    if _n not in globals():
        globals()[_n] = _v
_HAS_ACCEPT_KNIFE = 'ACCEPT_KNIFE' in globals()      # legacy region filter: still honoured for non-severe knife edges, but WARNs
if not _HAS_ACCEPT_KNIFE:
    ACCEPT_KNIFE = lambda part, p: False
if 'ACCEPT_ITEMS' not in globals():
    ACCEPT_ITEMS = []
validate_accept_items(ACCEPT_ITEMS)
if 'BRIDGE_NOTE' not in globals():
    BRIDGE_NOTE = lambda part, b: ''
if 'probes' not in globals():
    probes = lambda: []
# overhang if the surface angle from horizontal is below min_angle: nz < -cos(min_angle). 45 deg faces have nz = -0.7071 numerically,
# so allow a small tolerance (a face at exactly min_angle is not flagged).
OVERHANG_NZ = -math.cos(math.radians(CFG['min_angle'])) - 0.008


def rotmat(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return {'x': [[1, 0, 0], [0, c, -s], [0, s, c]], 'y': [[c, 0, s], [0, 1, 0], [-s, 0, c]], 'z': [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]


def matmul(A, B):
    return [[sum(A[i][k] * B[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def print_rotation(rots):
    R = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    for ax, deg in rots:
        R = matmul(rotmat(ax, deg), R)
    return R


def mv(R, v):
    return (R[0][0] * v[0] + R[0][1] * v[1] + R[0][2] * v[2], R[1][0] * v[0] + R[1][1] * v[1] + R[1][2] * v[2], R[2][0] * v[0] + R[2][1] * v[1] + R[2][2] * v[2])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a):
    l = math.sqrt(dot(a, a)) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)
def P(p): return (p.x * 10, p.y * 10, p.z * 10)          # Point3D (cm) -> mm tuple
def V(v): return (v.x, v.y, v.z)
def pt3(x, y, z): return adsk.core.Point3D.create(x / 10.0, y / 10.0, z / 10.0)

def occ_of(name):
    for o in root().occurrences:
        if o.component.name.startswith(name):
            return o

def feature_map(comp):
    """face entityToken -> name of the first feature that created it (skips pattern features: thousands of hole faces)"""
    m = {}
    for f in comp.features:
        if any(f.name.startswith(k) for k in CFG['pattern_prefixes']):
            continue
        try:
            for fc in f.faces:
                m.setdefault(fc.entityToken, f.name)
        except Exception:
            pass
    return m

def skip_face(part, face):
    """small faces of parts listed in SKIP_SMALL = {part: (max_area_mm2, max_extent_mm)} (e.g. thousands of perforation holes)"""
    lim = SKIP_SMALL.get(part)
    if not lim:
        return False
    bb = face.boundingBox
    ext = max((bb.maxPoint.x - bb.minPoint.x), (bb.maxPoint.y - bb.minPoint.y), (bb.maxPoint.z - bb.minPoint.z)) * 10
    return face.area * 100 < lim[0] and ext < lim[1]


def _outward(body, face, p, tt, n_edge):
    """-> (outward unit normal at the edge point, unit step into `face` away from the edge) or None.
    Steps 0.3, 0.1 then 0.04 mm into the face (perpendicular to the edge, in its tangent plane); the outward sign is the one whose
    0.02 mm offset from that point on the face lies outside the body."""
    u0 = norm(cross(tt, n_edge))
    for d in (0.03, 0.01, 0.004):
        for s in (1.0, -1.0):
            q = adsk.core.Point3D.create(p.x + d * s * u0[0], p.y + d * s * u0[1], p.z + d * s * u0[2])
            try:
                ok, prm = face.evaluator.getParameterAtPoint(q)
                if not (ok and face.evaluator.isParameterOnFace(prm)):
                    continue
                ok, pt = face.evaluator.getPointAtParameter(prm)
                ok, nn = face.evaluator.getNormalAtParameter(prm)
            except RuntimeError:
                continue
            n = V(nn)
            if dot(n, n_edge) < 0:                                  # keep the sign convention of the edge-point normal
                n = (-n[0], -n[1], -n[2])
            probe = adsk.core.Point3D.create(pt.x + 0.002 * n[0], pt.y + 0.002 * n[1], pt.z + 0.002 * n[2])
            inside = body.pointContainment(probe) == adsk.fusion.PointContainment.PointInsidePointContainment
            sg = -1.0 if inside else 1.0
            step = norm((pt.x - p.x, pt.y - p.y, pt.z - p.z))
            return (norm((sg * n_edge[0], sg * n_edge[1], sg * n_edge[2])), step)
    return None


def analyse(part, R, rep, t0):
    o = occ_of(part); comp = o.component; body = comp.bRepBodies.item(0)
    fm = feature_map(comp)
    bb = body.boundingBox
    corners = [mv(R, (x, y, z)) for x in (bb.minPoint.x * 10, bb.maxPoint.x * 10) for y in (bb.minPoint.y * 10, bb.maxPoint.y * 10) for z in (bb.minPoint.z * 10, bb.maxPoint.z * 10)]
    zmin = min(c[2] for c in corners)
    out = {'overhang': [], 'bridges': [], 'knife': [], 'crevice': [], 'accepted': [], 'knife_accepted': 0, 'crevice_accepted': 0, 'thin': [], 'n_faces': body.faces.count, 'n_edges': body.edges.count, 'skipped_faces': 0}
    k = CFG['grid']
    flatsum = 0.0
    walls = []
    nrays = 0
    for fi, fc in enumerate(body.faces):
        if fc.area * 100 < 0.01:
            continue
        if skip_face(part, fc):
            out['skipped_faces'] += 1
            continue
        ev = fc.evaluator
        pr = ev.parametricRange()
        u0, u1, v0, v1 = pr.minPoint.x, pr.maxPoint.x, pr.minPoint.y, pr.maxPoint.y
        samples = []
        sign = None
        for iu in range(k):
            for iv in range(k):
                uv = adsk.core.Point2D.create(u0 + (u1 - u0) * (iu + 0.5) / k, v0 + (v1 - v0) * (iv + 0.5) / k)
                try:
                    if not ev.isParameterOnFace(uv):
                        continue
                    ok, p = ev.getPointAtParameter(uv)
                    ok2, n = ev.getNormalAtParameter(uv)
                except RuntimeError:
                    continue
                if not (ok and ok2):
                    continue
                if sign is None:      # make the normal point out of the material (tested once per face)
                    q = adsk.core.Point3D.create(p.x + 0.002 * n.x, p.y + 0.002 * n.y, p.z + 0.002 * n.z)
                    sign = -1.0 if body.pointContainment(q) == adsk.fusion.PointContainment.PointInsidePointContainment else 1.0
                samples.append((P(p), norm((n.x * sign, n.y * sign, n.z * sign))))
        if not samples:
            continue
        # overhang
        bad = []
        for p, n in samples:
            pp = mv(R, p); nn = mv(R, n)
            if pp[2] - zmin < 0.05:        # on the bed
                continue
            if nn[2] < OVERHANG_NZ:     # surface angle from horizontal below CFG['min_angle'] (see docs/printing.md: use 46 for Bambu Studio)
                bad.append((pp, nn))
        if bad:
            share = len(bad) / float(len(samples))
            fa = fc.area * 100 * share
            xs = [b[0][0] for b in bad]; ys = [b[0][1] for b in bad]; zs = [b[0][2] - zmin for b in bad]
            ext = (max(xs) - min(xs), max(ys) - min(ys))
            flat = all(b[1][2] < -0.98 for b in bad)
            rec = dict(face=fi, feature=fm.get(fc.entityToken, '?'), area=round(fa, 1), nz=round(sum(b[1][2] for b in bad) / len(bad), 2),
                       z='%.1f..%.1f' % (min(zs), max(zs)), x='%.1f..%.1f' % (min(xs), max(xs)), y='%.1f..%.1f' % (min(ys), max(ys)), across=round(min(ext), 1) if flat else None)
            # a flat ceiling is only a bridge if it is narrow in BOTH directions sampled (sampling gives a lower bound of its width)
            if flat and min(ext) <= CFG['max_bridge']:      # a flat ceiling narrower than max_bridge in one direction bridges
                out['bridges'].append(rec)
            else:
                out['overhang'].append(rec)
        # thin walls: a few rays inward from face samples
        if nrays < CFG['max_wall_rays_per_part'] and fc.area * 100 > 4.0:
            for p, n in samples[len(samples) // 2: len(samples) // 2 + CFG['wall_rays']]:
                hp = adsk.core.ObjectCollection.create()
                try:
                    hits = comp.findBRepUsingRay(pt3(*[p[i] - 0.001 * n[i] for i in range(3)]), adsk.core.Vector3D.create(-n[0], -n[1], -n[2]),
                                                 adsk.fusion.BRepEntityTypes.BRepFaceEntityType, 0.0001, False, hp)
                except RuntimeError:
                    continue
                nrays += 1
                for i in range(hits.count):
                    h = hits.item(i)
                    if h.entityToken == fc.entityToken:
                        continue
                    d = P(hp.item(i))
                    dist = math.sqrt(sum((d[j] - p[j]) ** 2 for j in range(3)))
                    if dist > 0.02:
                        walls.append((dist, fi, fm.get(fc.entityToken, '?'), tuple(round(c, 1) for c in mv(R, p))))
                        break
    if walls:
        walls.sort()
        out['thin'] = [dict(t=round(w[0], 2), face=w[1], feature=w[2], at=w[3]) for w in walls if w[0] < CFG['min_wall']][:8]
        out['min_wall'] = round(walls[0][0], 2)
    out['wall_rays'] = nrays
    # knife edges (convex, narrow MATERIAL wedge) and crevices (concave, narrow VOID wedge)
    for e in body.edges:
        if e.faces.count != 2 or e.length * 10 < 0.3:
            continue
        fa_, fb_ = e.faces.item(0), e.faces.item(1)
        if skip_face(part, fa_) or skip_face(part, fb_) or fa_.area * 100 < 0.01 or fb_.area * 100 < 0.01:
            continue
        evc = e.evaluator
        ok, a, b = evc.getParameterExtents()
        samples = []                                   # one classification per sample point; the edge is reported at its sharpest
        for t in edge_sample_ts(e.length * 10):
            prm = a + (b - a) * t
            try:
                ok, p = evc.getPointAtParameter(prm)
                ok, tv = evc.getTangent(prm)
                ok, na = fa_.evaluator.getNormalAtPoint(p)
                ok, nb = fb_.evaluator.getNormalAtPoint(p)
            except RuntimeError:
                continue
            nA, nB = V(na), V(nb)
            tt = norm(V(tv))
            raw = math.degrees(math.acos(max(-1.0, min(1.0, dot(nA, nB)))))
            if raw < 5 or raw > 175 or 60 < raw < 120:       # tangent either way, or too open whatever the normals' signs are (here)
                samples.append(None)
                continue
            # A point on each face a little way from the edge (in the face, perpendicular to the edge). The outward normal is decided THERE:
            # probing at the edge itself is wrong for a narrow wedge (the offset point lands inside the other face's material).
            nAo = _outward(body, fa_, p, tt, nA)
            nBo = _outward(body, fb_, p, tt, nB)
            if nAo is None or nBo is None:
                continue
            nA, uA = nAo
            nB, uB = nBo
            phi = math.degrees(math.acos(max(-1.0, min(1.0, dot(nA, nB)))))
            convex = edge_is_convex(nA, nB, uA, uB)
            if convex is None:
                continue
            f = classify_edge(phi, convex, CFG['knife_angle'], CFG['crevice_angle'])
            if f:
                f['at'] = tuple(round(c, 1) for c in mv(R, P(p)))
            samples.append(f)
        f = sharpest(samples)
        if f:
            at_ = f['at']
            how, it = accept_edge(part, f, ACCEPT_ITEMS, ACCEPT_KNIFE if _HAS_ACCEPT_KNIFE else None)
            rec = dict(kind=f['kind'], angle=round(f['angle'], 1), len=round(e.length * 10, 1), at=at_,
                       faces=[round(fa_.area * 100, 1), round(fb_.area * 100, 1)], severe=f['severe'],
                       flagged='%d/%d' % (f['n_flagged'], f['n_samples']))
            if how:
                rec['accepted'] = how
                rec['reason'] = it['reason'] if it else 'region filter ACCEPT_KNIFE (discouraged)'
                out['accepted'].append(rec)
                if f['kind'] == 'knife':
                    out['knife_accepted'] += 1
                else:
                    out['crevice_accepted'] += 1
            else:
                out['knife' if f['kind'] == 'knife' else 'crevice'].append(rec)
    rep[part] = out
    return out

def run_probes(rep):
    res = []
    for part, lab, p, want in probes():
        o = occ_of(part)
        if o is None:
            continue
        r = o.component.bRepBodies.item(0).pointContainment(pt3(*p))
        inside = (r == adsk.fusion.PointContainment.PointInsidePointContainment)
        ok = inside if want == 'in' else (r == adsk.fusion.PointContainment.PointOutsidePointContainment)
        res.append((ok, part, lab, tuple(round(c, 1) for c in p), want))
    rep['probes'] = res

def interference(rep):
    """movers vs fixed bodies at each pose of SWEEP using temporary transformed copies (nothing in the design changes).
    SWEEP = dict(base_deg=12, poses=[0, 12, 25], axis=(1, 0, 0), center=lambda: (x, y, z) mm, movers=['Disc', ...], fixed=['Shell', ...])
    movers/fixed are component-name prefixes; the design must be at base_deg when the check runs."""
    tbm = adsk.fusion.TemporaryBRepManager.get()
    cx, cy, cz = SWEEP['center']()
    ax = SWEEP.get('axis', (1, 0, 0))
    fixed = [(n, o) for n in SWEEP['fixed'] for o in root().occurrences if o.component.name.startswith(n)]
    movers = [(o.component.name, o) for n in SWEEP['movers'] for o in root().occurrences if o.component.name.startswith(n)]
    res = {}
    for pose in SWEEP['poses']:
        m = adsk.core.Matrix3D.create()
        m.setToRotation(math.radians(pose - SWEEP['base_deg']), adsk.core.Vector3D.create(*ax), pt3(cx, cy, cz))
        res.setdefault(pose, [])
        for mn, mo in movers:
            for fn, fo in fixed:
                a = tbm.copy(mo.component.bRepBodies.item(0).createForAssemblyContext(mo))
                tbm.transform(a, m)
                b = tbm.copy(fo.component.bRepBodies.item(0).createForAssemblyContext(fo))
                try:
                    tbm.booleanOperation(a, b, adsk.fusion.BooleanTypes.IntersectionBooleanType)
                    vol = a.volume * 1000.0
                except RuntimeError:
                    vol = 0.0          # empty intersection raises
                if vol > 0.0005:
                    res[pose].append('%s x %s %.4f mm3' % (mn, fn, vol))
    rep['interference'] = res


def run(context):
    t0 = time.time()
    rep = {}
    rep['heavy_groups'] = {g.name: bool(g.isSuppressed) for g in design().timeline.timelineGroups if g.name in HEAVY_GROUPS}
    parts = {p: print_rotation(spec.get('rot', [])) for p, spec in PARTS.items()}
    for part, R in parts.items():
        if occ_of(part) is None:
            continue
        analyse(part, R, rep, t0)
    run_probes(rep)
    if CFG['interference'] and SWEEP:
        interference(rep)
    sweep_lines_ = []
    if CFG['sweep'] and 'MOVES' in globals() and MOVES and 'assembly_sweep' in globals():
        sweep_lines_ = assembly_sweep(rep)
    rep['seconds'] = round(time.time() - t0, 1)
    L = ['PRINTCHECK  (heavy groups: %s; %.1fs; overhang below %.1f deg from horizontal; allow-list: %d rules)' % (
        ', '.join('%s %s' % (k, 'suppressed' if v else 'ACTIVE (slow)') for k, v in rep['heavy_groups'].items()) or 'none', rep['seconds'], CFG['min_angle'], len(ALLOW))]
    if _HAS_ACCEPT_KNIFE:
        L.append('WARN: ACCEPT_KNIFE is a region filter and is discouraged (it hid real knife edges on the first project). Use ACCEPT_ITEMS: one entry per finding, with reason and evidence. Severe (< 30 deg) edges ignore it.')
    for part in parts:
        if part not in rep:
            L.append('%-13s (no component of that name)' % part)
            continue
        r = rep[part]
        L.append('%-13s faces %d edges %d (skipped small faces %d) | overhang faces %d (%.0f mm2) | bridges %d | knife edges %d (+%d accepted) | crevices %d (+%d accepted) | thin<%.1f mm: %d (min wall %s over %d rays)' % (
            part, r['n_faces'], r['n_edges'], r['skipped_faces'], len(r['overhang']), sum(o['area'] for o in r['overhang']), len(r['bridges']), len(r['knife']), r['knife_accepted'], len(r['crevice']), r['crevice_accepted'],
            CFG['min_wall'], len(r.get('thin', [])), r.get('min_wall', '-'), r['wall_rays']))
        kareas = [a for k in r['knife'] for a in k['faces']]
        for b in sorted(r['bridges'], key=lambda b: -b['area'])[:4]:
            acc = BRIDGE_NOTE(part, b) or ''
            if any(abs(a - b['area']) < 0.6 for a in kareas):
                acc = 'WARN: knife edge on its rim (' + acc + ')'
            L.append('    BRIDGE   %-8.1f mm2 across %.1f at z %s [%s] %s' % (b['area'], b['across'], b['z'], b['feature'], acc))
        for o in sorted(r['overhang'], key=lambda o: -o['area'])[:6]:
            L.append('    OVERHANG %-8.1f mm2 nz %.2f at x %s y %s z %s  face %d [%s]%s' % (o['area'], o['nz'], o['x'], o['y'], o['z'], o['face'], o['feature'], ' flat, across %.1f mm' % o['across'] if o['across'] is not None else ''))
        for k in sorted(r['knife'], key=lambda k: k['angle'])[:5]:
            L.append('    KNIFE %.1f deg  length %.1f mm at %s  (sharpest point; %s samples flagged; faces %s mm2)%s' % (k['angle'], k['len'], k['at'], k.get('flagged', '?'), k['faces'], ' SEVERE' if k['severe'] else ''))
        for k in sorted(r['crevice'], key=lambda k: k['angle'])[:5]:
            L.append('    CREVICE %.1f deg void  length %.1f mm at %s  (sharpest point; %s samples flagged; faces %s mm2)%s' % (k['angle'], k['len'], k['at'], k.get('flagged', '?'), k['faces'], ' SEVERE' if k['severe'] else ''))
        for k in sorted(r['accepted'], key=lambda k: k['angle'])[:5]:
            L.append('    ACCEPTED %s %.1f deg  length %.1f mm at %s%s: %s' % (k['kind'].upper(), k['angle'], k['len'], k['at'], ' (SEVERE)' if k['severe'] else '', k['reason']))
        if len(r['accepted']) > 5:
            L.append('    ... %d more ACCEPTED' % (len(r['accepted']) - 5))
        for t in r.get('thin', [])[:4]:
            L.append('    THIN %.2f mm at %s [%s]' % (t['t'], t['at'], t['feature']))
    bad = [p for p in rep['probes'] if not p[0]]
    L.append('probes: %d, failed %d' % (len(rep['probes']), len(bad)))
    for p in bad:
        L.append('    PROBE FAIL %s: %s at %s must be %s' % (p[1], p[2], p[3], 'INSIDE material' if p[4] == 'in' else 'OUTSIDE material (empty)'))
    if 'interference' in rep:
        for pose in SWEEP['poses']:
            L.append('interference pose %s: %s' % (pose, rep['interference'][pose] or 'none'))
    L.extend(sweep_lines_)
    print('\n'.join(L))
    print('JSON:' + json.dumps(rep))
