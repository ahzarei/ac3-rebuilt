"""
Dedicated unit tests for Phase 3 Heat Transfer & Ambient decompilation (`T056`–`T082`).

Covers:
  - `CALC.AGIT` (`08E5:0052..0088`)
  - `CALC.HCP`  (`08E5:0088..01BC`)
  - `CALC.HT`   (`08E5:01BC..02DD`, including negative cryo temps & h[1]==0)
  - `CALC.K`    (`08E5:02DD..036F`)
  - `calc_h_eff_mode2` (`0000:51B3..53C4`, float32 10-iter vs 11-iter parity)
  - `current_ambient_exact` (`0000:7C88..8038`, constant, flat, round, sub-end-quench)
  - `compute_jtcool_curve` (`08E5:A5F5..A9BC`)
  - `JPROT2` (`08E5:A40C..A5F5`) extreme Biot numbers
  - `JPRAT2` Modes 1/2/3 parity against frozen Golden `.PRN`s
  - `HeatTransferDivergenceError` (`08E5:A097..A0E2`)
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case
from ac3_engine.exceptions import HeatTransferDivergenceError
from ac3_engine.heat_transfer import (
    ac3_time_grid,
    build_h_function,
    calc_agit_exact,
    calc_h_eff_mode2,
    calc_hcp_exact,
    calc_ht_exact,
    calc_k_exact,
    compute_jtcool_curve,
    current_ambient_exact,
    solve_jprat2_analytical,
    solve_jprat2_fdm,
)
from ac3_engine.simulator import run_case
from tools.paths import GOLDEN_DIR
from tools.prn_parser import parse_prn


def _qb_round_int(arr: np.ndarray) -> np.ndarray:
    return np.where(arr >= 0.0, np.floor(arr + 0.5), np.ceil(arr - 0.5))


def test_calc_helpers_exact():
    # CALC.AGIT (08E5:0052): h + 0.0008 * agit
    assert math.isclose(calc_agit_exact(0.01, 250.0), 0.21, rel_tol=1e-12)
    assert math.isclose(calc_agit_exact(0.002, 0.0), 0.002, rel_tol=1e-12)

    # CALC.HT (08E5:01BC): cryo < 0, 0..100, mid-range, >= 900, and constant h[1]==0
    h10 = np.array([0.002, 0.003, 0.007, 0.012, 0.02, 0.02, 0.02, 0.005, 0.002, 0.001], dtype=float)
    assert math.isclose(calc_ht_exact(-120.0, h10), 0.002, rel_tol=1e-12)
    assert math.isclose(calc_ht_exact(0.0, h10), 0.002, rel_tol=1e-12)
    assert math.isclose(calc_ht_exact(50.0, h10), 0.002, rel_tol=1e-12)
    assert math.isclose(calc_ht_exact(150.0, h10), 0.005, rel_tol=1e-12)
    assert math.isclose(calc_ht_exact(900.0, h10), 0.001, rel_tol=1e-12)
    assert math.isclose(calc_ht_exact(1100.0, h10), 0.001, rel_tol=1e-12)

    h_const = np.array([0.0239] + [0.0] * 9, dtype=float)
    assert math.isclose(calc_ht_exact(550.0, h_const), 0.0239, rel_tol=1e-12)

    # CALC.K (08E5:02DD)
    k_val = float(calc_k_exact(0.4, np.array([500.0]), Ni=1.0, Cr=0.5)[0])
    expected_k = (36.1 - 7.84 * 0.4 - 0.00789 * 500.0 - 0.815 * 1.0 - 1.93 * 0.5) / 242.0
    assert math.isclose(k_val, expected_k, rel_tol=1e-12)

    # CALC.HCP (08E5:0088)
    cp_val = float(calc_hcp_exact(0.4, np.array([500.0]))[0])
    assert 0.12 < cp_val < 0.18


def test_calc_h_eff_mode2_float32_iter_count():
    # Proven on S008_XC80H333 (10 iters -> 0.0080) vs R021_RAND (11 iters -> 0.0084)
    h_tbl = [0.008] * 10
    hb_10 = calc_h_eff_mode2(h_tbl, aus_temp=843.3, quench_temp=25.0)
    hb_11 = calc_h_eff_mode2(h_tbl, aus_temp=906.2, quench_temp=25.0)
    assert round(hb_10, 4) == 0.0080
    assert round(hb_11, 4) == 0.0084

    # Constant table encoded with h[1] == 0 returns h[0] directly (0000:51C3..520D)
    assert round(calc_h_eff_mode2([0.0239] + [0.0] * 9, aus_temp=906.2, quench_temp=25.0), 4) == 0.0239


def test_current_ambient_exact_branches():
    depths = np.linspace(0.0, 10.0, 20)

    # Constant bath: early exit returns start_quench_temp
    t_hot = np.full(20, 860.0)
    assert current_ambient_exact(t_hot, "round", 10.0, 860.0, 25.0, 25.0, depths_mm=depths) == 25.0

    # Rising bath flat plate: midpoint -> halfway between start & end
    t_half = np.full(20, 0.5 * (860.0 + 85.0))
    amb_flat = current_ambient_exact(t_half, "flat", 10.0, 860.0, 25.0, 85.0, depths_mm=depths)
    assert math.isclose(amb_flat, 55.0, abs_tol=1e-6)

    # Rising bath round bar: cooled to end_qt -> reaches end_qt (85 C)
    t_end = np.full(20, 85.0)
    amb_round_end = current_ambient_exact(t_end, "round", 10.0, 860.0, 25.0, 85.0, depths_mm=depths)
    assert math.isclose(amb_round_end, 85.0, abs_tol=1e-6)

    # Sub-end-quench round bar quirk (0000:7E08..7F86): sqrt((T[k]-end)*(T[k+1]-end)) > 0
    # lowers bath temperature below end_qt (verified on S068_VBATH_M2 step 53: QUEN = 80)
    t_amb = np.full(20, 25.0)
    amb_sub = current_ambient_exact(t_amb, "round", 10.0, 860.0, 25.0, 85.0, depths_mm=depths)
    assert 79.5 <= amb_sub <= 81.5


def test_jtcool_curve_projection():
    times = ac3_time_grid(54)
    temps = 900.0 * np.exp(-times / 10.0)
    t_zero, log_ts, valid_t = compute_jtcool_curve(times, temps, ac3_c=750.0, log_t_min=0.0)
    assert 1.5 < t_zero < 2.5
    assert len(log_ts) == len(valid_t) > 5
    assert np.all(np.diff(log_ts) > 0)
    assert valid_t[-1] >= 50.0


def test_jprot2_extreme_biot_convergence():
    # Very low Biot (AIR) and very high Biot (BRINE + 800 cm/s)
    res_air = solve_jprat2_analytical(
        T0=860.0, T_quench=25.0, diameter_mm=20.0, geometry="round",
        h_values_10=np.full(10, 0.0005), agitation_cm_s=0.0,
    )
    res_brine = solve_jprat2_analytical(
        T0=860.0, T_quench=25.0, diameter_mm=20.0, geometry="round",
        h_values_10=np.full(10, 0.15), agitation_cm_s=800.0,
    )
    assert np.all(np.isfinite(res_air.temps_c)) and np.all(np.isfinite(res_brine.temps_c))
    assert res_brine.temps_c[10, 19] < res_air.temps_c[10, 19]
    assert np.all(res_brine.temps_c >= 25.0)


@pytest.mark.parametrize("case_id", [
    "S001_EN15",
    "S002_E15_1000",
    "S003_CONV1000",
    "S007_E15_SEGR",
    "S008_XC80H333",
    "S009_UQH0_M2",
    "S036_4340_50",
    "S061_ACC3_107",
    "S062_ACC3_414",
    "S065_RND_120O",
    "S066_AGIT300M2",
    "S067_AGIT200M3",
    "S068_VBATH_M2",
    "S069_VBATH_M3",
    "S070_MARTEMP",
    "S071_HOT_END",
    "S072_CRYO_M40",
    "S075_CRYO_M3",
    "S080_CARB_M3",
])
def test_jprat2_golden_thermal_tier_a(case_id: str):
    case = load_ac3_case(GOLDEN_DIR / "cases" / f"{case_id}.AC3")
    gt = parse_prn(GOLDEN_DIR / "outputs" / f"{case_id}.PRN")
    sim = run_case(case)

    t_diff = np.abs(_qb_round_int(sim.display_temps) - _qb_round_int(gt.temps_c))
    q_diff = np.abs(_qb_round_int(sim.display_quen_temps) - _qb_round_int(gt.quen_temps))
    h_diff = np.abs(np.round(sim.heat.htcoefs, 4) - gt.htcoefs)

    assert float(t_diff.max()) <= 1.0, f"{case_id}: T max={t_diff.max()}"
    assert float(np.mean(t_diff == 0) * 100.0) >= 97.0, f"{case_id}: T exact={np.mean(t_diff == 0) * 100.0:.2f}%"
    assert float(t_diff.mean()) <= 0.045, f"{case_id}: T MAE={t_diff.mean():.4f}"
    assert float(q_diff.max()) <= 1.0, f"{case_id}: QUEN max={q_diff.max()}"
    assert float(h_diff.max()) <= 0.00015, f"{case_id}: HT max={h_diff.max():.5f}"


def test_fdm_divergence_guard_raises():
    # Extreme negative h forces explicit FDM instability -> safety > 3.0 abort
    h_bad = build_h_function([100.0] * 10, agitation_cm_s=0.0)
    # Monkeypatch dt cap behavior via a pathological h_func returning oscillating extreme values
    def h_osc(T: float) -> float:
        return 1e6 if int(T) % 2 == 0 else -1e6

    with pytest.raises(HeatTransferDivergenceError):
        solve_jprat2_fdm(
            T0=860.0,
            T_quench=25.0,
            diameter_mm=2.0,
            geometry="round",
            h_func=h_osc,
        )
