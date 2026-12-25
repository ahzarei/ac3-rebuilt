"""
Dedicated unit tests for Phase 4 Metallurgy & Phase Transformation (`T086`–`T115`).

Covers verbatim decompiled subroutines:
  - `CCTCTRL` (`08E5:0388..5AE9`): solubility cap, Grossmann ASTM GS shift, Ac1/Ac3/Ms/Mf,
    proeutectoid/pearlite/bainite noses, rows 14..35, incomplete austenitizing, `BelowAc1Error`
  - `JHISI` (`08E5:86D1..90B5`): Si > 0.45 and 0.25 <= C <= 0.55 split (C_actual vs Cc), AUS_TIME clamp
  - `SBJPEAR` (`08E5:A9BC..AD14`): Ferrite/Carbide + Pearlite C-curve noses
  - `JBAIN` (`08E5:78BB..7F20`) & `JBAIN1` (`08E5:7F26..86CB`): Bainite C-curve & overlap boundary
  - `JAREA3` (`13BB:0052..494D`): Region transitions, `088B` uninitialized `[bp-0xa6]`,
    `26E4`/`2B7D` decade solvers, `324D`/`3020`/`3CAB`/`42E7` overlaps, `443F` Ms/B overlap,
    Koistinen-Marburger & cryo completion, cumulative bookkeeping
"""
from __future__ import annotations

from dataclasses import replace
import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import SteelComposition, load_ac3_case, load_matldata
from ac3_engine.exceptions import BelowAc1Error
from ac3_engine.metallurgy import (
    PhaseFractions,
    _eval_bain_curve,
    _eval_pearl_curve,
    _sb_jbain,
    _sb_jbain1,
    _sb_pear,
    apply_undissolved_normalization,
    calc_grain_size_effective_carbon,
    cap_solubility_carbon,
    compute_cct_parameters,
    compute_node_phases,
    compute_undissolved_phases_and_cct,
    find_eutectoid_carbon_ac3,
)
from ac3_engine.simulator import run_case
from tools.paths import GOLDEN_DIR, get_ac3_data_dir
from tools.prn_parser import parse_prn

AC3_DIR = get_ac3_data_dir()


def test_grain_size_effective_carbon_bounds():
    # GS=7.0 and C > 0.80 return unchanged (08E5:0B05..0CED)
    assert calc_grain_size_effective_carbon(0.40, 7.0) == 0.40
    assert calc_grain_size_effective_carbon(0.95, 4.0) == 0.95
    assert calc_grain_size_effective_carbon(0.95, 10.0) == 0.95
    # Coarser grain (GS=4) increases hardenability (higher effective C); finer (GS=10) lowers it
    c_coarse = calc_grain_size_effective_carbon(0.40, 4.0)
    c_fine = calc_grain_size_effective_carbon(0.40, 10.0)
    assert c_coarse > 0.40 and (c_coarse - 0.40) <= 0.10 + 1e-9
    assert c_fine < 0.40 and (0.40 - c_fine) <= 0.10 + 1e-9


def test_solubility_cap_and_incomplete_austenitizing():
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    s52100 = steels["52100"]
    # High-C hypereutectoid steel capped below solubility at 860 C
    c_cap = cap_solubility_carbon(s52100, s52100.C, 860.0)
    assert 0.80 < c_cap <= s52100.C

    # Hypereutectoid incomplete austenitizing produces undissolved Fe3C
    cct_eff, comp_eff, fe3c_u, ferr_u = compute_undissolved_phases_and_cct(
        s52100, aus_temp_c=840.0, aus_time_min=60.0, grain_size=7.0
    )
    assert fe3c_u > 0.0 and ferr_u == 0.0
    assert comp_eff.Cr < s52100.Cr and comp_eff.Ni > s52100.Ni

    # Hypoeutectoid incomplete austenitizing (4130 at 770 C) produces undissolved Ferrite
    s4130 = steels["4130"]
    _, _, fe3c_u2, ferr_u2 = compute_undissolved_phases_and_cct(
        s4130, aus_temp_c=770.0, aus_time_min=60.0, grain_size=7.0
    )
    assert fe3c_u2 == 0.0 and ferr_u2 > 20.0

    # Normalization conserves 100%
    raw = PhaseFractions(fe3c=0.0, martensite=70.0, bainite=25.0, pearlite=0.0, ferrite=0.0, austenite=5.0)
    norm = apply_undissolved_normalization(raw, fe3c_undissolved_pct=fe3c_u, ferr_undissolved_pct=0.0)
    total = norm.fe3c + norm.martensite + norm.bainite + norm.pearlite + norm.ferrite + norm.austenite
    assert abs(total - 100.0) <= 0.3


def test_jhisi_entry_threshold_and_aus_time_clamp():
    base = SteelComposition("TEST", C=0.45, Mn=0.8, Ni=0.1, Cr=0.2, Mo=0.05, Si=0.44)
    hi_si = replace(base, Si=0.46)
    cct_std = compute_cct_parameters(base, aus_temp_c=860.0, aus_time_min=60.0)
    cct_hi = compute_cct_parameters(hi_si, aus_temp_c=860.0, aus_time_min=60.0)
    # JHISI activates strictly for Si > 0.45 (08E5:1515..1560)
    assert abs(cct_hi.ac1 - cct_std.ac1) > 1.0
    assert abs(cct_hi.ms - cct_std.ms) > 1.0

    # AUS_TIME clamp at 100.0 min in JHISI superheat multiplier (08E5:0388 + 2948)
    cct_100 = compute_cct_parameters(hi_si, aus_temp_c=1000.0, aus_time_min=100.0)
    cct_120 = compute_cct_parameters(hi_si, aus_temp_c=1000.0, aus_time_min=120.0)
    assert math.isclose(cct_100.t_bain_nose_s, cct_120.t_bain_nose_s, rel_tol=1e-9)
    # AUS_TIME = 10.0 min stays 10.0 (NOT replaced with 15.0, 08E5:2916..2940)
    cct_10 = compute_cct_parameters(base, aus_temp_c=900.0, aus_time_min=10.0)
    cct_15 = compute_cct_parameters(base, aus_temp_c=900.0, aus_time_min=15.0)
    assert cct_10.t_bain_nose_s < cct_15.t_bain_nose_s


def test_sbjpear_jbain_jbain1_monotonicity():
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    cct = compute_cct_parameters(steels["4140"], aus_temp_c=860.0, aus_time_min=60.0)
    jp_t0, jp_T0 = _sb_pear(cct, 0.0)
    jp_t50, jp_T50 = _sb_pear(cct, 50.0)
    jp_t100, jp_T100 = _sb_pear(cct, 100.0)
    assert jp_t0 < jp_t50 < jp_t100
    assert jp_T0 >= cct.bs and jp_T100 >= cct.bs

    jb_t0, jb_T0 = _sb_jbain(cct, 0.0)
    jb_t50, jb_T50 = _sb_jbain(cct, 50.0)
    jb_t100, jb_T100 = _sb_jbain(cct, 100.0)
    assert jb_t0 < jb_t50 < jb_t100
    assert jb_T0 >= jb_T50 >= jb_T100

    # Curve evaluators change sign across nose time
    assert _eval_pearl_curve(cct, jp_t50 * 0.5, jp_T50, jp_t50, jp_T50) < 0.0
    assert _eval_pearl_curve(cct, jp_t50 * 2.0, jp_T50, jp_t50, jp_T50) > 0.0
    assert _eval_bain_curve(cct, jb_t50 * 0.5, jb_T50, 50.0, jb_t50, jb_T50) < 0.0
    assert _eval_bain_curve(cct, jb_t50 * 2.0, jb_T50, 50.0, jb_t50, jb_T50) > 0.0

    # JBAIN1 returns valid flag in {-1, 0, +1}
    flg, t_jb1, T_jb1 = _sb_jbain1(cct, -0.002, 0.0, solver_mode=2)
    assert flg in (-1.0, 0.0, 1.0)
    assert t_jb1 > 0.0 and cct.b_nose_c <= T_jb1 <= cct.bs + 1e-3


def test_below_ac1_aborts():
    case = load_ac3_case(GOLDEN_DIR / "cases" / "S100_BELOW_AC1.AC3")
    with pytest.raises(BelowAc1Error):
        run_case(case)


@pytest.mark.parametrize(
    "case_id",
    [
        "S001_EN15",
        "S008_XC80H333",
        "S028_HISI_C25",
        "S037_52100_O",
        "S045_ATIME_10",
        "S072_CRYO_M40",
        "S080_CARB_M3",
        "R021_RAND",
        "R029_RAND",
        "R045_RAND",
    ],
)
def test_key_metallurgy_golden_cases_tier_a(case_id: str):
    """Regression guard for every major Phase 4 decompilation discovery."""
    case = load_ac3_case(GOLDEN_DIR / "cases" / f"{case_id}.AC3")
    gt = parse_prn(GOLDEN_DIR / "outputs" / f"{case_id}.PRN")
    sim = run_case(case)
    max_phase_diff = 0.0
    for sn, gn in zip(sim.nodes, gt.nodes):
        for attr in ("fe3c", "martensite", "bainite", "pearlite", "ferrite", "austenite"):
            max_phase_diff = max(max_phase_diff, abs(getattr(sn.phases, attr) - getattr(gn, attr)))
    assert max_phase_diff <= 0.3 + 1e-9, f"{case_id}: max_phase_diff={max_phase_diff:.2f}%"
