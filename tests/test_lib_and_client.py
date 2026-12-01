import py_compile
import sys
from pathlib import Path

from fusion import client

ROOT = Path(__file__).resolve().parent.parent


def test_every_fusion_side_file_compiles():
    files = list((ROOT / "fusion" / "lib").glob("*.py")) + list((ROOT / "fusion" / "scripts").glob("*.py")) + [
        ROOT / "printcheck" / "engine.py", ROOT / "printcheck" / "sweep.py", ROOT / "printcheck" / "edges.py", ROOT / "examples" / "tablet-stand" / "printcheck_config.py"]
    assert len(files) >= 8
    for f in files:
        py_compile.compile(str(f), doraise=True, cfile=str(ROOT / ".pytest_cache" / (f.name + "c")))


def test_prelude_orders_modules_and_adds_guard():
    src = client.prelude(["features", "core"], guard="grp:doc")
    assert src.index("fusion/lib/core.py") < src.index("fusion/lib/features.py")
    assert src.rstrip().endswith("set_guard('grp', 'doc')")


def test_build_source_wraps_run_with_autosave(tmp_path):
    p = tmp_path / "s.py"
    p.write_text("def run(context):\n    print(1)\n")
    src = client.build_source(p, lib=[], autosave="step 1")
    assert src.startswith("# fusion/lib/tee.py") and "autosave('step 1')" in src
    ro = client.build_source(p, lib=[], autosave="x", read_only=True)
    assert "autosave('x')" not in ro


def test_diff_states_reports_params_and_timeline():
    a = {"user_params": {"w": "10 mm"}, "model_params": {}, "bodies": {}, "timeline": [[0, "Sketch1", "Sketch", False, 0]]}
    b = {"user_params": {"w": "12 mm"}, "model_params": {}, "bodies": {}, "timeline": [[0, "Sketch1", "Sketch", False, 0], [1, "Fillet", "FilletFeature", False, 2]]}
    out = client.diff_states(a, b)
    assert "user_params w: 10 mm -> 12 mm" in out and any("new/renamed   Fillet" in l for l in out)
    assert client.diff_states(a, a) == []


def test_printcheck_source_is_core_plus_config_plus_engine():
    sys.path.insert(0, str(ROOT))
    from printcheck import run
    src = run.build_source(ROOT / "examples" / "tablet-stand" / "printcheck_config.py")
    assert src.index("def design()") < src.index("PARTS = {") < src.index("OVERHANG_NZ")
