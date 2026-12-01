# printcheck/sweep.py -- ASSEMBLY SWEEP ("can it be assembled?"), READ-ONLY.
# Slides a part along its insertion path in small steps and measures how much it overlaps every other solid at each step.
# Nothing in the design changes: the moving part is a TemporaryBRepManager copy of its world-positioned body.
# run.py concatenates this file between the project config and engine.py (core.py first), so `math`, `adsk`, `root()` exist.
# The first half is pure Python (config parsing, stepping, summarising) and is unit-tested without Fusion (tests/test_sweep.py).
#
# Project config (printcheck_config.py) defines
#   MOVES = [dict(part='Ballast Cup', direction='z', distance_mm=65, step_mm=1), ...]
#     part         component name (prefix match; the part may be hidden, e.g. a reference body), or a LIST of names that
#                  move together as one rigid group (e.g. the disc, both cradle halves and the clips)
#     direction    the way the part TRAVELS while it is being assembled: '+z' / '-x' / 'y' (world axes), a vector (x, y, z),
#                  a callable returning a vector (use pv(...) there; e.g. the arm axis from arm_angle), or
#                  ('local', 'Arm', (0, 0, 1)) = a vector in that component's own frame, turned to world by its occurrence
#     distance_mm  length of the path (a number, or a callable returning one: lambda: pv('tenon_len') + 2). At distance 0 the part is in its FINAL (modelled) position; the sweep starts
#                  distance_mm BEFORE it (part - direction * d) and walks home
#     step_mm      step along the path (default 1)
#     relative_to  'all' (default: every other visible solid) or a list of component-name prefixes: the parts that are already
#                  assembled when this move happens (assembly order matters: the arm goes in before the disc is fitted)
#     tol_mm3      overlap above this counts as a collision (default 0.01: numeric noise)
#     expect_mm3   optional: a snap-fit or press-fit that is MEANT to overlap; reported, fails only above this
#     name / note  optional label and a reason, shown in the report
import json as _json


def _vec_norm(v):
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if l < 1e-12:
        raise ValueError('sweep direction has zero length: %r' % (v,))
    return (v[0] / l, v[1] / l, v[2] / l)


_AXES = {'x': (1, 0, 0), 'y': (0, 1, 0), 'z': (0, 0, 1)}


def parse_direction(spec, local_frame=None):
    """spec -> unit tuple in WORLD coordinates. local_frame(component_prefix) -> 3x3 rows (component to world) is needed for ('local', ...)."""
    if callable(spec):
        spec = spec()
    if isinstance(spec, str):
        s = spec.strip().lower()
        sign = -1.0 if s.startswith('-') else 1.0
        s = s.lstrip('+-')
        if s not in _AXES:
            raise ValueError('unknown direction %r (use x, y, z, +x, -z, ... or a vector)' % spec)
        a = _AXES[s]
        return (sign * a[0], sign * a[1], sign * a[2])
    if isinstance(spec, (tuple, list)) and len(spec) == 3 and isinstance(spec[0], str) and spec[0] == 'local':
        if local_frame is None:
            raise ValueError("a ('local', component, vector) direction needs the design")
        R = local_frame(spec[1])
        v = spec[2]
        return _vec_norm(tuple(sum(R[i][k] * v[k] for k in range(3)) for i in range(3)))
    if isinstance(spec, (tuple, list)) and len(spec) == 3:
        return _vec_norm(tuple(float(c) for c in spec))
    raise ValueError('cannot read direction %r' % (spec,))


def normalize_move(m, index=0):
    """fill defaults and validate one MOVES entry; returns a new dict (direction left unresolved)"""
    out = dict(m)
    if not out.get('part'):
        raise ValueError('move %d has no part' % index)
    out['parts'] = [out['part']] if isinstance(out['part'], str) else [str(p) for p in out['part']]
    out['part'] = ' + '.join(out['parts'])
    if 'direction' not in out:
        raise ValueError('move %d (%s) has no direction' % (index, out['part']))
    for k in ('distance_mm', 'step_mm', 'tol_mm3', 'expect_mm3'):
        if callable(out.get(k)):
            out[k] = out[k]()           # e.g. lambda: pv('tenon_len') + 2
    d = float(out.get('distance_mm', 0))
    if d <= 0:
        raise ValueError('move %d (%s): distance_mm must be > 0' % (index, out['part']))
    st = float(out.get('step_mm', 1.0))
    if st <= 0:
        raise ValueError('move %d (%s): step_mm must be > 0' % (index, out['part']))
    out['distance_mm'], out['step_mm'] = d, st
    rel = out.get('relative_to', 'all')
    out['relative_to'] = 'all' if rel in (None, 'all') else ([rel] if isinstance(rel, str) else list(rel))
    out['tol_mm3'] = float(out.get('tol_mm3', 0.01))
    out['expect_mm3'] = float(out['expect_mm3']) if out.get('expect_mm3') is not None else None
    out.setdefault('name', '%s %.0f mm' % (out['part'], d))
    out.setdefault('note', '')
    return out


def sweep_steps(distance, step):
    """distances before the final position, 0 first: 0, step, 2*step, ... and always `distance` itself last"""
    n = int(math.floor(distance / step + 1e-9))
    s = [round(i * step, 6) for i in range(n + 1)]
    if distance - s[-1] > 1e-6:
        s.append(round(distance, 6))
    return s


def evaluate_move(move, overlap_at):
    """overlap_at(d_mm) -> {other_name: overlap_mm3}. Returns the result dict of one move (pure logic, no Fusion).
    Fails when any step overlaps more than the allowed amount (tol_mm3, or expect_mm3 when given)."""
    limit = move['expect_mm3'] if move['expect_mm3'] is not None else move['tol_mm3']
    steps = sweep_steps(move['distance_mm'], move['step_mm'])
    first, peak, nbad, rows = None, None, 0, []
    for d in steps:
        ov = overlap_at(d) or {}
        bad = {k: v for k, v in ov.items() if v > limit}
        tot = sum(v for v in ov.values() if v > move['tol_mm3'])
        if tot > 0:
            rows.append((d, round(tot, 3)))
        if bad:
            nbad += 1
            if first is None:
                first = (d, max(bad, key=bad.get), round(max(bad.values()), 3))
        for k, v in ov.items():
            if v > move['tol_mm3'] and (peak is None or v > peak[2]):
                peak = (d, k, round(v, 3))
    return dict(name=move['name'], part=move['part'], distance_mm=move['distance_mm'], step_mm=move['step_mm'], steps=len(steps),
                direction=move.get('direction_resolved'), ok=(nbad == 0), failing_steps=nbad, first=first, peak=peak,
                overlaps=rows[:40], tol_mm3=move['tol_mm3'], expect_mm3=move['expect_mm3'], note=move['note'])


def sweep_lines(results):
    """the report lines (a clear FAIL line per failing move)"""
    L = []
    nfail = sum(1 for r in results if not r['ok'])
    L.append('assembly sweep: %d moves, %s' % (len(results), 'ALL CLEAR' if not nfail else '%d FAIL' % nfail))
    for r in results:
        dv = r.get('direction')
        head = '%s: %s moves %.0f mm along (%s) in %g mm steps (%d positions)' % (
            'ok  ' if r['ok'] else 'FAIL', r['name'], r['distance_mm'], ', '.join('%.3f' % c for c in dv) if dv else '?', r['step_mm'], r['steps'])
        if r['ok']:
            extra = ''
            if r['peak']:
                extra = ' | overlap allowed: peak %.3f mm3 vs %s at %g mm before home (limit %s)' % (r['peak'][2], r['peak'][1], r['peak'][0], r['expect_mm3'])
            L.append('    %s%s%s' % (head, extra, ' [%s]' % r['note'] if r['note'] else ''))
        else:
            f, p = r['first'], r['peak']
            L.append('    SWEEP FAIL %s | FIRST overlap %.3f mm3 with %s at %g mm before home; PEAK %.3f mm3 with %s at %g mm; %d of %d positions collide%s' % (
                r['name'], f[2], f[1], f[0], p[2], p[1], p[0], r['failing_steps'], r['steps'], ' [%s]' % r['note'] if r['note'] else ''))
    return L


# ----------------------------------------------------------------------------------------------- Fusion side
def _visible_solids():
    out = []
    for o in root().allOccurrences:
        if not o.isLightBulbOn:
            continue
        for b in o.bRepBodies:
            if b.isSolid and b.isVisible:
                out.append((o, b))
    return out


def _find_occ(prefix):
    for o in root().allOccurrences:
        if o.component.name.startswith(prefix) or o.name.startswith(prefix):
            return o


def _find_occs(prefixes):
    seen, out = set(), []
    for p in prefixes:
        for o in root().allOccurrences:
            if (o.component.name.startswith(p) or o.name.startswith(p)) and o.entityToken not in seen:
                seen.add(o.entityToken)
                out.append(o)
    return out


def _local_frame(prefix):
    o = _find_occ(prefix)
    if o is None:
        raise ValueError('no component %r for a local sweep direction' % prefix)
    m = o.transform2
    return [[m.getCell(i, j) for j in range(3)] for i in range(3)]


def _bb_overlap(a, b, margin=0.0):
    return (a.minPoint.x - margin <= b.maxPoint.x and a.maxPoint.x + margin >= b.minPoint.x and
            a.minPoint.y - margin <= b.maxPoint.y and a.maxPoint.y + margin >= b.minPoint.y and
            a.minPoint.z - margin <= b.maxPoint.z and a.maxPoint.z + margin >= b.minPoint.z)


def sweep_move(move):
    """run one normalised move against the live design; returns the evaluate_move() dict"""
    tbm = adsk.fusion.TemporaryBRepManager.get()
    mv_occs = _find_occs(move['parts'])
    if not mv_occs:
        raise ValueError('sweep: no component %r' % move['part'])
    mv_tokens = set(o.entityToken for o in mv_occs)
    mv_bodies = [b for o in mv_occs for b in o.bRepBodies if b.isSolid]
    if not mv_bodies:
        raise ValueError('sweep: %r has no solid body' % move['part'])
    u = parse_direction(move['direction'], _local_frame)
    move['direction_resolved'] = u
    others = []
    for o, b in _visible_solids():
        if o.entityToken in mv_tokens:
            continue
        if move['relative_to'] != 'all' and not any(o.component.name.startswith(p) or o.name.startswith(p) for p in move['relative_to']):
            continue
        others.append((o.name + '/' + b.name if o.name != b.name else o.name, b))
    tools = {}                # copy each other body once (the boolean tool is not modified)

    def tool(i):
        if i not in tools:
            tools[i] = tbm.copy(others[i][1])
        return tools[i]

    def overlap_at(d):
        m = adsk.core.Matrix3D.create()
        k = -d / 10.0           # mm -> cm, backwards along the direction of travel
        m.translation = adsk.core.Vector3D.create(u[0] * k, u[1] * k, u[2] * k)
        res = {}
        for mb in mv_bodies:
            c = tbm.copy(mb)
            tbm.transform(c, m)
            cbb = c.boundingBox
            for i, (nm, ob) in enumerate(others):
                if not _bb_overlap(cbb, ob.boundingBox, 0.0005):
                    continue
                t = tbm.copy(c)
                try:
                    tbm.booleanOperation(t, tool(i), adsk.fusion.BooleanTypes.IntersectionBooleanType)
                    v = t.volume * 1000.0       # cm3 -> mm3
                except RuntimeError:
                    v = 0.0                     # empty intersection raises
                if v > 0:
                    res[nm] = res.get(nm, 0.0) + v
        return res

    return evaluate_move(move, overlap_at)


def assembly_sweep(rep):
    """runs every MOVES entry; stores the list in rep['sweep'] and returns the report lines"""
    results = []
    for i, m in enumerate(MOVES):
        nm = normalize_move(m, i)
        try:
            results.append(sweep_move(nm))
        except Exception as e:        # a broken move must not hide the rest of printcheck
            results.append(dict(name=nm['name'], part=nm['part'], distance_mm=nm['distance_mm'], step_mm=nm['step_mm'], steps=0, direction=None,
                                ok=False, failing_steps=0, first=(0, 'ERROR', 0.0), peak=(0, 'ERROR: ' + str(e)[:80], 0.0), overlaps=[], tol_mm3=nm['tol_mm3'],
                                expect_mm3=nm['expect_mm3'], note=nm['note'], error=str(e)[:200]))
    rep['sweep'] = results
    return sweep_lines(results)
