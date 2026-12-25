"""
Immutable 3-Tier Golden Test Suite against real AC3.EXE outputs (`tests/golden/`).

Usage:
  - Default (Tier A — Strict Standard Gate):
      python -m pytest ac3_rebuilt/tests/test_golden_suite.py
  - Check Tier B (Near Bit-Exact) or Tier C (Engineering):
      AC3_TEST_TIER=B python -m pytest ac3_rebuilt/tests/test_golden_suite.py
      AC3_TEST_TIER=C python -m pytest ac3_rebuilt/tests/test_golden_suite.py
  - Always prints the live 3-tier summary (C / A / B) via `tools/scorecard.py`.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_matldata, load_qudata
from ac3_engine.simulator import run_simulation
from tools.paths import get_ac3_data_dir
from tools.scorecard import (
    MANIFEST_PATH,
    TIERS,
    evaluate_case,
    verify_manifest_hashes,
)

AC3_DIR = get_ac3_data_dir()
ACTIVE_TIER = os.environ.get("AC3_TEST_TIER", "A").strip().upper()
if ACTIVE_TIER not in TIERS:
    raise ValueError(f"Invalid AC3_TEST_TIER={ACTIVE_TIER!r}; expected one of {list(TIERS)}")


def _load_golden_entries():
    if not MANIFEST_PATH.is_file():
        return []
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["cases"]


def test_golden_manifest_sha256_integrity():
    """Anti-cheat check: every frozen Golden input (.AC3) & output (.PRN) matches SHA-256."""
    assert MANIFEST_PATH.is_file(), f"Missing {MANIFEST_PATH}; run tools/build_golden_suite.py first."
    ok, errs = verify_manifest_hashes(MANIFEST_PATH)
    assert ok, "Golden integrity violation:\n" + "\n".join(errs)


@pytest.mark.parametrize("entry", _load_golden_entries(), ids=lambda e: e["id"])
def test_golden_case_strict(entry):
    """Cell-by-cell comparison against frozen native AC3.EXE .PRN output at ACTIVE_TIER."""
    m = evaluate_case(entry)
    assert m.error is None, f"[{m.case_id}] Error: {m.error}"
    if m.expected_abort:
        assert m.passes_tier(ACTIVE_TIER), f"[{m.case_id}] Expected abort was not triggered"
        return

    t = TIERS[ACTIVE_TIER]
    h_max = float(t["hv_max"] if m.hardness_unit == "HV" else t["rc_max"])
    h_mae = float(t["hv_mae"] if m.hardness_unit == "HV" else t["rc_mae"])

    assert m.depth_max <= float(t["depth_max"]) + 1e-9, f"[{m.case_id} Tier-{ACTIVE_TIER}] depth max={m.depth_max:.4f}"
    assert m.carbon_max <= float(t["carbon_max"]) + 1e-9, f"[{m.case_id} Tier-{ACTIVE_TIER}] %C max={m.carbon_max:.4f}"
    assert m.quen_max <= float(t["quen_max"]) + 1e-9, f"[{m.case_id} Tier-{ACTIVE_TIER}] QUEN max={m.quen_max:.1f}"
    assert m.ht_max <= float(t["ht_max"]) + 1e-9, f"[{m.case_id} Tier-{ACTIVE_TIER}] HT max={m.ht_max:.5f}"
    assert m.temp_int_max <= float(t["temp_int_max"]) + 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] T_int max={m.temp_int_max:.0f} (exact={m.temp_exact_pct:.1f}%, MAE={m.temp_int_mae:.3f})"
    )
    assert m.temp_exact_pct >= float(t["temp_exact_pct"]) - 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] T_int exact={m.temp_exact_pct:.1f}% < {t['temp_exact_pct']}%"
    )
    assert m.temp_int_mae <= float(t["temp_int_mae"]) + 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] T_int MAE={m.temp_int_mae:.4f} > {t['temp_int_mae']}"
    )
    if bool(t["phase_zero_guard"]):
        assert m.phase_zero_violations == 0, (
            f"[{m.case_id} Tier-{ACTIVE_TIER}] {m.phase_zero_violations} false-zero/false-nonzero phase cells"
        )
    assert m.phase_max <= float(t["phase_max"]) + 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] Phase max={m.phase_max:.2f}% (MAE={m.phase_mae:.3f}%)"
    )
    assert m.phase_mae <= float(t["phase_mae"]) + 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] Phase MAE={m.phase_mae:.4f}% > {t['phase_mae']}%"
    )
    assert m.asqu_max <= h_max + 1e-9 and m.asqu_mae <= h_mae + 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] ASQU ({m.hardness_unit}) max={m.asqu_max:.2f}, MAE={m.asqu_mae:.3f}"
    )
    assert m.tmpr_max <= h_max + 1e-9 and m.tmpr_mae <= h_mae + 1e-9, (
        f"[{m.case_id} Tier-{ACTIVE_TIER}] TMPR ({m.hardness_unit}) max={m.tmpr_max:.2f}, MAE={m.tmpr_mae:.3f}"
    )


def test_physical_invariants_all_173_steels():
    """Invariant check: all 173 steels in MATLDATA.LIB produce finite, mass-conserving results."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    h_oil = qu["OIL"].h_values
    for name, comp in steels.items():
        sim = run_simulation(comp, h_oil, diameter_mm=20.0, aus_temp_c=900.0)
        assert np.all(np.isfinite(sim.heat.temps_c)), f"Non-finite temps for {name}"
        assert float(sim.heat.temps_c.min()) >= 24.9, f"Temp below quench for {name}"
        assert float(sim.heat.temps_c.max()) <= 900.1, f"Temp above aus_temp for {name}"
        for n in sim.nodes:
            p = n.phases
            vals = [p.fe3c, p.martensite, p.bainite, p.pearlite, p.ferrite, p.austenite]
            assert all(np.isfinite(v) and v >= 0.0 for v in vals), f"Invalid phases for {name} node {n.node}: {vals}"
            total = sum(vals)
            assert 99.5 <= total <= 100.5, f"Phase conservation violated for {name} node {n.node}: sum={total}"
            assert np.isfinite(n.asqu_hv) and np.isfinite(n.asqu_rc), f"Non-finite hardness for {name}"
