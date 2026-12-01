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
