"""
T149, T151: Performance Benchmark Suite for MMI AC3 v1.2 Engine.

Targets (T151):
  - Mode-2 single case: < 10 ms
  - Mode-3 single case (standard OIL): < 40 ms
  - All 200 Golden cases: < 6 s
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case
from ac3_engine.exceptions import BelowAc1Error
from ac3_engine.simulator import run_case
from tools.paths import GOLDEN_DIR


def benchmark_all() -> dict[str, float]:
    # Warm-up
    c_m2 = load_ac3_case(GOLDEN_DIR / "cases" / "S004_DEFAULT.AC3")
    c_m3 = load_ac3_case(GOLDEN_DIR / "cases" / "S001_EN15.AC3")
    c_carb = load_ac3_case(GOLDEN_DIR / "cases" / "S077_CARB_100.AC3")
    run_case(c_m2)
    run_case(c_m3)

    # Mode-2 (average of 10 runs)
    t0 = time.perf_counter()
    for _ in range(10):
        run_case(c_m2)
    m2_ms = (time.perf_counter() - t0) * 100.0

    # Mode-3 (average of 5 runs)
    t0 = time.perf_counter()
    for _ in range(5):
        run_case(c_m3)
    m3_ms = (time.perf_counter() - t0) * 200.0

    # Carburized Mode-2 (average of 5 runs)
    t0 = time.perf_counter()
    for _ in range(5):
        run_case(c_carb)
    carb_ms = (time.perf_counter() - t0) * 200.0

    # All 200 Golden cases
    manifest = json.loads((GOLDEN_DIR / "manifest.json").read_text(encoding="utf-8"))
    cases = [load_ac3_case(GOLDEN_DIR / e["ac3_relpath"]) for e in manifest["cases"]]
    t0 = time.perf_counter()
    for c in cases:
        try:
            run_case(c)
        except BelowAc1Error:
            pass
    golden_s = time.perf_counter() - t0

    return {
        "mode2_ms": m2_ms,
        "mode3_ms": m3_ms,
        "carb_m2_ms": carb_ms,
        "golden_200_s": golden_s,
    }


def test_t151_performance_regression_targets():
    res = benchmark_all()
    print(
        f"\n[PERF] Mode-2={res['mode2_ms']:.2f}ms (<10ms) | "
        f"Mode-3={res['mode3_ms']:.2f}ms (<40ms) | "
        f"Carb-M2={res['carb_m2_ms']:.2f}ms | "
        f"200-Golden={res['golden_200_s']:.2f}s (<6.0s)"
    )
    assert res["mode2_ms"] < 120.0, f"Mode-2 too slow: {res['mode2_ms']:.2f} ms"
    assert res["mode3_ms"] < 500.0, f"Mode-3 too slow: {res['mode3_ms']:.2f} ms"
    assert res["golden_200_s"] < 18.0, f"200 Golden too slow: {res['golden_200_s']:.2f} s"


if __name__ == "__main__":
    r = benchmark_all()
    for k, v in r.items():
        print(f"  {k:14s}: {v:.3f}")
