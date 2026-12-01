# printcheck edge classification and accept-list matching: PURE Python (math only), no Fusion calls, so tests can exec it.
# Concatenated into the Fusion script after the project config and before engine.py (see run.py). Do not import local files here.

SEVERE_WEDGE_DEG = 30.0      # a wedge narrower than this is SEVERE and can never be accepted by a region filter


def edge_wedge(phi_deg, convex):
    """phi_deg = angle between the two faces' OUTWARD normals (0 = tangent, 90 = square corner, 180 = zero-thickness fin).
    Returns (kind, wedge_deg): kind 'knife' (convex edge; wedge = included MATERIAL angle = 180 - phi) or 'crevice'
    (concave edge; wedge = included VOID angle = 180 - phi, i.e. 360 - material angle). Both are 90 for a square corner and 180 for a tangent join."""
    return ('knife' if convex else 'crevice'), 180.0 - phi_deg


def edge_is_convex(nA, nB, uA, uB):
    """nA, nB outward unit normals of the two faces at an edge point; uA / uB unit vectors in each face pointing away from the edge.
    Convex (material wedge < 180) when face B's surface falls away from A's step: nB . uA < 0; concave when > 0. Both faces are asked and must agree;
    None when they do not (ambiguous or degenerate geometry; the edge is skipped)."""
    a = sum(x * y for x, y in zip(nB, uA))
    b = sum(x * y for x, y in zip(nA, uB))
    if abs(a) < 1e-3 and abs(b) < 1e-3:
        return None
    if (a < -1e-3 and b > 1e-3) or (a > 1e-3 and b < -1e-3):
        return None
    return (a + b) < 0


def classify_edge(phi_deg, convex, knife_deg=60.0, crevice_deg=60.0, tangent_deg=5.0):
    """-> None (fine) or dict(kind, angle, severe). Tangent / near-tangent edges (fillet boundaries, phi < tangent_deg) are never flagged.
    A square inside corner has a 90 degree void wedge and is not flagged with the default 60 degree threshold."""
    if phi_deg < tangent_deg:
        return None
    kind, wedge = edge_wedge(phi_deg, convex)
    if wedge < (knife_deg if kind == 'knife' else crevice_deg) - 0.1:
        return dict(kind=kind, angle=wedge, severe=wedge < SEVERE_WEDGE_DEG)
    return None


def edge_sample_ts(length_mm, spacing_mm=4.0, n_min=3, n_max=25):
    """Parameters (0..1) at which to judge an edge: evenly spread over its WHOLE length, at most spacing_mm apart (n_min..n_max points),
    never at the ends (vertices are shared with other edges). An edge's angle can change along it (a rim cut by a curved surface):
    judging it from one point misses the sharp stretch."""
    n = max(n_min, min(n_max, int(math.ceil(max(length_mm, 0.0) / spacing_mm))))
    return [(i + 0.5) / n for i in range(n)]


def sharpest(findings):
    """findings = [dict(kind, angle, severe, ...) or None per sample] -> the narrowest wedge, with n_flagged / n_samples added; None if none."""
    hits = [f for f in findings if f]
    if not hits:
        return None
    w = dict(min(hits, key=lambda f: f['angle']))
    w['n_flagged'], w['n_samples'] = len(hits), len(findings)
    w['flagged_at'] = [f['at'] for f in sorted(hits, key=lambda f: f['angle']) if 'at' in f]   # sharpest first
    w['flagged_path'] = [f['at'] for f in findings if f and 'at' in f]                         # along the edge, in sample order
    return w


def _dist_point_segment(p, a, b):
    ab = [b[i] - a[i] for i in range(3)]
    ap = [p[i] - a[i] for i in range(3)]
    L2 = sum(x * x for x in ab)
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, sum(ap[i] * ab[i] for i in range(3)) / L2))
    return math.sqrt(sum((ap[i] - t * ab[i]) ** 2 for i in range(3)))


def path_distance(p, path):
    """distance (mm) from point p to the polyline through `path` (sample points along an edge, in order); a single point counts as a point."""
    if not path:
        return float('inf')
    if len(path) == 1:
        return _dist_point_segment(p, path[0], path[0])
    return min(_dist_point_segment(p, path[i], path[i + 1]) for i in range(len(path) - 1))


def accept_edge(part, f, items, accept_knife=None):
    """accept_edge_finding for a whole edge. A per-item waiver matches if its `at` is within `tol` of the flagged stretch of the edge
    (the polyline through its flagged sample points, in order), not just of the reported sharpest point: that point moves along an edge of
    constant angle, and samples can be further apart than tol. The legacy region filter is asked at the sharpest point. -> (how, item)."""
    path = f.get('flagged_path') or [f['at']]
    for it in items or []:
        if it['part'] != part or it['kind'] not in (f['kind'], 'any'):
            continue
        if path_distance(it['at'], path) <= it['tol']:
            return 'item', it
    return accept_edge_finding(part, f['kind'], f['angle'], f['severe'], f['at'], [], accept_knife)


ACCEPT_KINDS = ('knife', 'crevice', 'any')


def validate_accept_items(items):
    """ACCEPT_ITEMS = [dict(part='Shell', kind='knife'|'crevice'|'any', at=(x, y, z) mm in print orientation, tol=2.0 mm,
    reason='why it is harmless, checked against the load path', evidence='render path or note showing you looked'), ...]
    reason and evidence are mandatory. Raises ValueError listing every bad entry."""
    bad = []
    for i, it in enumerate(items or []):
        miss = [k for k in ('part', 'kind', 'at', 'tol', 'reason', 'evidence') if k not in it]
        if miss:
            bad.append('ACCEPT_ITEMS[%d] lacks %s' % (i, ', '.join(miss)))
            continue
        if it['kind'] not in ACCEPT_KINDS:
            bad.append('ACCEPT_ITEMS[%d] kind %r not in %s' % (i, it['kind'], ACCEPT_KINDS))
        if len(it['at']) != 3 or not it['tol'] or it['tol'] <= 0:
            bad.append('ACCEPT_ITEMS[%d] needs at=(x, y, z) and tol > 0' % i)
        for k in ('reason', 'evidence'):
            if not str(it[k]).strip():
                bad.append('ACCEPT_ITEMS[%d] has an empty %s' % (i, k))
    if bad:
        raise ValueError('; '.join(bad))
    return items


def match_accept_item(items, part, kind, at):
    """first ACCEPT_ITEMS entry for this part and kind whose point is within tol (mm, 3D distance) of `at`, else None.
    Severe findings are accepted the same way: only an explicit per-item entry, never a region filter."""
    for it in items or []:
        if it['part'] != part or it['kind'] not in (kind, 'any'):
            continue
        d = math.sqrt(sum((float(at[i]) - float(it['at'][i])) ** 2 for i in range(3)))
        if d <= it['tol']:
            return it
    return None


def accept_edge_finding(part, kind, angle, severe, at, items, accept_knife=None):
    """-> (how, item): how = 'item' (explicit entry), 'region' (legacy ACCEPT_KNIFE, non-severe knife edges only) or None (not accepted)."""
    it = match_accept_item(items, part, kind, at)
    if it is not None:
        return 'item', it
    if kind == 'knife' and not severe and accept_knife is not None and accept_knife(part, at):
        return 'region', None
    return None, None
