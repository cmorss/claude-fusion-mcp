"""printcheck edge classification and accept-list matching (printcheck/edges.py): pure Python, no Fusion needed."""
import math
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def ed():
    ns = {"math": math}
    exec(compile((ROOT / "printcheck" / "edges.py").read_text(), "edges.py", "exec"), ns)
    return type("Edges", (), ns)


def test_square_inside_corner_and_tangent_joins_are_not_flagged(ed):
    assert ed.classify_edge(90, convex=False) is None      # ordinary 90 deg inside corner: void wedge 90
    assert ed.classify_edge(0, convex=False) is None       # tangent (fillet boundary)
    assert ed.classify_edge(3, convex=False) is None
    assert ed.classify_edge(90, convex=True) is None       # square outside corner: material wedge 90


def test_narrow_void_wedge_is_a_crevice(ed):
    f = ed.classify_edge(153, convex=False)                # the stand's boss meets the wall at ~27 deg
    assert f["kind"] == "crevice" and f["angle"] == pytest.approx(27) and f["severe"]
    f = ed.classify_edge(130, convex=False)
    assert f["kind"] == "crevice" and f["angle"] == pytest.approx(50) and not f["severe"]
    assert ed.classify_edge(120, convex=False) is None     # exactly 60: not below the threshold


def test_knife_edge_unchanged(ed):
    f = ed.classify_edge(150, convex=True)
    assert f["kind"] == "knife" and f["angle"] == pytest.approx(30) and not f["severe"]
    assert ed.classify_edge(150, convex=True, knife_deg=25) is None
    assert ed.classify_edge(160, convex=True)["severe"]


def test_validate_requires_reason_and_evidence(ed):
    good = dict(part="Shell", kind="crevice", at=(1, 2, 3), tol=2.0, reason="why", evidence="renders/x.png")
    assert ed.validate_accept_items([good]) == [good]
    for k in ("reason", "evidence", "at", "tol", "kind", "part"):
        bad = {a: b for a, b in good.items() if a != k}
        with pytest.raises(ValueError):
            ed.validate_accept_items([bad])
    with pytest.raises(ValueError):
        ed.validate_accept_items([dict(good, reason="  ")])
    with pytest.raises(ValueError):
        ed.validate_accept_items([dict(good, kind="wedge")])


def test_match_by_part_kind_and_distance(ed):
    it = dict(part="Shell", kind="knife", at=(10, 0, 5), tol=2.0, reason="r", evidence="e")
    assert ed.match_accept_item([it], "Shell", "knife", (11, 1, 5)) is it
    assert ed.match_accept_item([it], "Shell", "knife", (13, 0, 5)) is None
    assert ed.match_accept_item([it], "Arm", "knife", (10, 0, 5)) is None
    assert ed.match_accept_item([it], "Shell", "crevice", (10, 0, 5)) is None
    assert ed.match_accept_item([dict(it, kind="any")], "Shell", "crevice", (10, 0, 5))


def test_region_filter_never_accepts_severe_or_crevices(ed):
    region = lambda part, p: True
    assert ed.accept_edge_finding("Shell", "knife", 40, False, (0, 0, 0), [], region)[0] == "region"
    assert ed.accept_edge_finding("Shell", "knife", 20, True, (0, 0, 0), [], region)[0] is None
    assert ed.accept_edge_finding("Shell", "crevice", 40, False, (0, 0, 0), [], region)[0] is None
    it = dict(part="Shell", kind="knife", at=(0, 0, 0), tol=1, reason="r", evidence="e")
    how, got = ed.accept_edge_finding("Shell", "knife", 20, True, (0, 0, 0.5), [it], region)
    assert how == "item" and got is it


def _wedge(ed, a_deg, b_deg, void):
    """2D wedge between face A (leaving the edge along angle a) and face B (along angle b); the material is the side NOT inside `void`.
    Returns edge_is_convex for it, built from outward normals pointing into the void side."""
    def unit(t):
        return (math.cos(math.radians(t)), math.sin(math.radians(t)), 0.0)
    uA, uB = unit(a_deg), unit(b_deg)
    mid = unit((a_deg + b_deg) / 2 if void == "narrow" else (a_deg + b_deg) / 2 + 180)   # which side is empty
    def normal(u):                                                                         # perpendicular to u pointing to the empty side
        n = (-u[1], u[0], 0.0)
        return n if sum(x * y for x, y in zip(n, mid)) > 0 else (-n[0], -n[1], 0.0)
    return ed.edge_is_convex(normal(uA), normal(uB), uA, uB)


def test_convexity_from_step_vectors(ed):
    assert _wedge(ed, 0, 25, "narrow") is False     # a 25 degree gap between two faces: concave (void wedge), the stand's boss root
    assert _wedge(ed, 0, 25, "wide") is True        # the same two faces with the 25 degree wedge filled with material: knife edge
    assert _wedge(ed, 0, 90, "narrow") is False     # square inside corner
    assert _wedge(ed, 0, 90, "wide") is True        # square outside corner
    assert ed.edge_is_convex((0, 1, 0), (0, 1, 0), (1, 0, 0), (1, 0, 0)) is None   # coplanar: undecided


def test_edges_are_sampled_along_their_whole_length(ed):
    ts = ed.edge_sample_ts(77.0)                           # the stand's arm rim: one 77 mm edge whose angle varies along it
    assert len(ts) == 20 and all(0 < t < 1 for t in ts)    # every 4 mm or closer, never at the shared end vertices
    assert max(b - a for a, b in zip(ts, ts[1:])) <= 4.0 / 77.0 + 1e-9
    assert len(ed.edge_sample_ts(1.0)) == 3                # short edges: at least 3 points
    assert len(ed.edge_sample_ts(1000.0)) == 25            # capped


def test_edge_reported_at_its_sharpest_point(ed):
    # blunt at the first samples, sharp in the middle: the old first-sample rule missed this edge completely
    samples = [None, None, dict(kind='knife', angle=52.0, severe=False, at=(1, 0, 0)),
               dict(kind='knife', angle=38.9, severe=False, at=(2, 0, 0)), None]
    w = ed.sharpest(samples)
    assert w['angle'] == 38.9 and w['at'] == (2, 0, 0)
    assert (w['n_flagged'], w['n_samples']) == (2, 5)
    assert ed.sharpest([None, None]) is None


def test_waiver_matches_any_flagged_point_of_the_edge(ed):
    it = dict(part='Cradle Right', kind='knife', at=(52.5, -201.0, 69.3), tol=1.0, reason='r', evidence='e')
    samples = [dict(kind='knife', angle=47.5, severe=False, at=(46.9 + 3.75 * i, -201.0, 69.3)) for i in range(8)]   # constant angle, 3.75 mm apart
    w = ed.sharpest(samples)
    assert w['at'] == (46.9, -201.0, 69.3)                 # reported point moved away from the waiver's point...
    how, got = ed.accept_edge('Cradle Right', w, [it])
    assert how == 'item' and got is it                     # ...but the edge still matches it
    assert ed.accept_edge('Cradle Left', w, [it]) == (None, None)


def test_waiver_between_two_samples_still_matches_but_not_off_the_edge(ed):
    path = [(0.0, 0, 0), (3.75, 0, 0), (7.5, 0, 0)]
    f = dict(kind='knife', angle=47.5, severe=False, at=path[0], flagged_path=path)
    on = dict(part='P', kind='knife', at=(5.6, 0.0, 0.0), tol=1.0, reason='r', evidence='e')    # 1.85 mm from the nearest sample, on the edge
    off = dict(on, at=(5.6, 2.0, 0.0))                                                         # 2 mm beside the edge
    assert ed.accept_edge('P', f, [on])[0] == 'item'
    assert ed.accept_edge('P', f, [off]) == (None, None)
    assert ed.accept_edge('P', dict(f, severe=True), [], accept_knife=lambda p, a: True) == (None, None)   # region never accepts severe
