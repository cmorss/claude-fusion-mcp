"""assembly sweep (printcheck/sweep.py): config parsing, stepping and the pass/fail logic. No Fusion needed: the file is plain Python
that is concatenated into the Fusion script, so it is exec'd here with `math` only (the Fusion-side functions are defined, never called)."""
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def sw():
    ns = {"math": math}
    exec(compile((ROOT / "printcheck" / "sweep.py").read_text(), "sweep.py", "exec"), ns)
    return type("Sweep", (), ns)


def test_parse_direction_axes_vectors_callables(sw):
    assert sw.parse_direction("z") == (0.0, 0.0, 1.0)
    assert sw.parse_direction("-X") == (-1.0, 0.0, 0.0)
    assert sw.parse_direction("+y") == (0.0, 1.0, 0.0)
    u = sw.parse_direction((0, 3, 4))
    assert u == pytest.approx((0.0, 0.6, 0.8))
    assert sw.parse_direction(lambda: (0, -math.cos(0.5), -math.sin(0.5))) == pytest.approx((0.0, -math.cos(0.5), -math.sin(0.5)))
    with pytest.raises(ValueError):
        sw.parse_direction("w")
    with pytest.raises(ValueError):
        sw.parse_direction((0, 0, 0))


def test_parse_direction_local_frame(sw):
    rot_z_90 = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]          # component x axis points along world +y
    assert sw.parse_direction(("local", "Arm", (1, 0, 0)), lambda name: rot_z_90) == pytest.approx((0.0, 1.0, 0.0))
    with pytest.raises(ValueError):
        sw.parse_direction(("local", "Arm", (1, 0, 0)))


def test_normalize_move_defaults_and_validation(sw):
    m = sw.normalize_move(dict(part="Cup", direction="z", distance_mm=65))
    assert m["step_mm"] == 1.0 and m["relative_to"] == "all" and m["tol_mm3"] == 0.01 and m["expect_mm3"] is None
    assert m["parts"] == ["Cup"] and m["name"].startswith("Cup")
    g = sw.normalize_move(dict(part=["Disc", "Cradle"], direction="y", distance_mm=lambda: 12 + 2, step_mm=0.5, relative_to="Arm", expect_mm3=lambda: 5))
    assert g["parts"] == ["Disc", "Cradle"] and g["part"] == "Disc + Cradle" and g["distance_mm"] == 14.0 and g["relative_to"] == ["Arm"] and g["expect_mm3"] == 5.0
    for bad in (dict(direction="z", distance_mm=1), dict(part="A", distance_mm=1), dict(part="A", direction="z", distance_mm=0),
                dict(part="A", direction="z", distance_mm=5, step_mm=0)):
        with pytest.raises(ValueError):
            sw.normalize_move(bad)


def test_sweep_steps_start_at_home_and_end_at_distance(sw):
    assert sw.sweep_steps(5, 1) == [0, 1, 2, 3, 4, 5]
    assert sw.sweep_steps(65, 1)[0] == 0 and sw.sweep_steps(65, 1)[-1] == 65 and len(sw.sweep_steps(65, 1)) == 66
    assert sw.sweep_steps(2.5, 1) == [0, 1, 2, 2.5]
    assert sw.sweep_steps(14, 0.5)[-2:] == [13.5, 14]
    assert sw.sweep_steps(0.3, 1) == [0, 0.3]


def _move(sw, **kw):
    m = dict(part="Cup", direction="z", distance_mm=10, step_mm=1)
    m.update(kw)
    n = sw.normalize_move(m)
    n["direction_resolved"] = (0.0, 0.0, 1.0)
    return n


def test_evaluate_move_passes_when_clear_or_noise(sw):
    r = sw.evaluate_move(_move(sw), lambda d: {"Shell": 0.004})       # below the 0.01 mm3 tolerance
    assert r["ok"] and r["first"] is None and r["peak"] is None and r["steps"] == 11
    assert sw.evaluate_move(_move(sw), lambda d: {})["ok"]


def test_evaluate_move_reports_first_peak_and_who(sw):
    # the calibration case: the old cup: boss overlap from 1 mm before home, worst at 8 mm
    table = {1: {"Shell": 15.4}, 2: {"Shell": 20.0}, 8: {"Shell": 268.0, "Arm": 3.0}, 9: {"Shell": 100.0}}
    r = sw.evaluate_move(_move(sw), lambda d: table.get(d, {}))
    assert not r["ok"] and r["failing_steps"] == 4
    assert r["first"] == (1, "Shell", 15.4)
    assert r["peak"] == (8, "Shell", 268.0)
    assert r["overlaps"][0] == (1, 15.4) and (8, 271.0) in r["overlaps"]
    lines = sw.sweep_lines([r])
    assert "1 FAIL" in lines[0] and "SWEEP FAIL" in lines[1] and "FIRST overlap 15.400 mm3 with Shell at 1 mm" in lines[1] and "PEAK 268.000" in lines[1]


def test_expected_overlap_budget_for_snap_fits(sw):
    m = _move(sw, expect_mm3=800.0, note="snap")
    assert sw.evaluate_move(m, lambda d: {"Cradle": 718.0} if d in (2, 3) else {})["ok"]
    r = sw.evaluate_move(m, lambda d: {"Cradle": 900.0} if d == 3 else {})
    assert not r["ok"] and r["first"] == (3, "Cradle", 900.0)
    ok_lines = sw.sweep_lines([sw.evaluate_move(m, lambda d: {"Cradle": 718.0} if d == 2 else {})])
    assert "overlap allowed" in ok_lines[1] and "[snap]" in ok_lines[1] and "ALL CLEAR" in ok_lines[0]


def test_every_step_is_evaluated_once_in_order(sw):
    seen = []
    sw.evaluate_move(_move(sw, distance_mm=3), lambda d: seen.append(d) or {})
    assert seen == [0, 1, 2, 3]


def test_example_and_engine_still_wire_the_sweep():
    eng = (ROOT / "printcheck" / "engine.py").read_text()
    assert "assembly_sweep(rep)" in eng and "'MOVES' in globals()" in eng
    sys.path.insert(0, str(ROOT))
    from printcheck import run
    src = run.build_source(ROOT / "examples" / "tablet-stand" / "printcheck_config.py")
    assert src.index("PARTS = {") < src.index("def assembly_sweep") < src.index("OVERHANG_NZ")
    assert "sweep=False" in run.build_source(ROOT / "examples" / "tablet-stand" / "printcheck_config.py", sweep=False)
