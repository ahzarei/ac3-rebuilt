"""
Dedicated unit tests for Phase 4C Hardness & Tempering (`T116`–`T134`).

Covers verbatim decompiled subroutines:
  - `PRGST7HD` (`13BB:4953..7040`): HV_RA, HV_M/HV_MA (C <= 0.45, 0.45..0.9, > 0.9),
    HV_B (C <= 0.4, 0.4..0.8, > 0.8), HV_FP (C < 0.5, 0.5..0.9, > 0.9), hv_b >= hv_fp floor,
    unrounded PH rule of mixtures, `Mo > 0.04` `k_tmpr` branch, `TEMPER_FACTOR`,
    `TMPR_TEMP <= 30.0` `6FC4` ASQU overwrite, `C=0.90` knee, `dRA` decomposition,
    and tempered FP softening above `Tp_nose`.
  - `RCREG` (`0000:899C..8A46`, `DGROUP+0x6C96..0x6CAE`): exact IEEE-754 double cubic HV -> RC & HV passthrough.
"""
from __future__ import annotations

from dataclasses import replace
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import SteelComposition, load_ac3_case, load_matldata
from ac3_engine.hardness import compute_hardness_exact, hv_to_hrc
from ac3_engine.metallurgy import PhaseFractions, compute_cct_parameters
from ac3_engine.simulator import run_case
from ac3_engine.units import rcreg
from tools.paths import GOLDEN_DIR, get_ac3_data_dir
from tools.prn_parser import parse_prn

AC3_DIR = get_ac3_data_dir()


def test_rcreg_exact_double_constants_and_hv_passthrough():
    # RCREG (0000:899C, DGROUP+0x6C96..0x6CAE)
    assert math.isclose(rcreg(0.0, "RC"), -28.079556126, rel_tol=1e-9)
    assert math.isclose(rcreg(700.0, "HV"), 700.0, rel_tol=1e-12)
    assert math.isclose(hv_to_hrc(800.0), rcreg(800.0, "RC"), rel_tol=1e-12)
    # Strictly monotonic in engineering HV range 200..950
    vals = [hv_to_hrc(h) for h in range(200, 960, 50)]
    assert all(b > a for a, b in zip(vals, vals[1:]))


def test_temper_threshold_30c_and_6fc4_asqu_overwrite():
    """Verify PRGST7HD:59C8..6FDE executes tempering always and overwrites ASQU when T <= 30 C."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    s4140 = steels["4140"]
    cct = compute_cct_parameters(s4140, aus_temp_c=860.0, aus_time_min=60.0)
    ph = PhaseFractions(fe3c=0.0, martensite=95.0, bainite=4.0, pearlite=0.0, ferrite=0.0, austenite=1.0)

    # T_tmpr <= 30.0 -> tmpr_hv == 0.0, tmpr_rc == -28.1, asqu_hv reflects self-tempering overwrite
    ah_30, ar_30, th_30, tr_30 = compute_hardness_exact(
        s4140, cct, ph, vr_700_c_per_hr=50000.0, aus_temp_c=860.0, quench_temp_c=25.0,
        temper_temp_c=30.0, temper_time_min=60.0,
    )
    assert th_30 == 0.0 and tr_30 == -28.1
    assert ah_30 > 0.0 and ar_30 > 50.0

    # T_tmpr = 31.0 -> active tempering output
    ah_31, ar_31, th_31, tr_31 = compute_hardness_exact(
        s4140, cct, ph, vr_700_c_per_hr=50000.0, aus_temp_c=860.0, quench_temp_c=25.0,
        temper_temp_c=31.0, temper_time_min=60.0,
    )
    assert th_31 > 0.0 and tr_31 > 50.0


def test_mo_004_threshold_and_temper_factor():
    base = SteelComposition("MO_TEST", C=0.40, Mn=0.80, Ni=0.10, Cr=0.50, Mo=0.04, Si=0.25)
    hi_mo = replace(base, Mo=0.05)
    cct_lo = compute_cct_parameters(base, 860.0, 60.0)
    cct_hi = compute_cct_parameters(hi_mo, 860.0, 60.0)
    ph = PhaseFractions(0.0, 99.0, 0.0, 0.0, 0.0, 1.0)

    # Mo > 0.04 switches k_tmpr from 8.0e-5 to 4.6e-5 (13BB:59E9) -> higher retained hardness
    _, _, th_lo, _ = compute_hardness_exact(base, cct_lo, ph, 50000.0, 860.0, 25.0, 500.0, 60.0)
    _, _, th_hi, _ = compute_hardness_exact(hi_mo, cct_hi, ph, 50000.0, 860.0, 25.0, 500.0, 60.0)
    assert th_hi > th_lo

    # Higher temper_factor increases Hollomon-Jaffe P -> softens steel further
    _, _, th_f08, _ = compute_hardness_exact(base, cct_lo, ph, 50000.0, 860.0, 25.0, 450.0, 60.0, temper_factor=0.8)
    _, _, th_f12, _ = compute_hardness_exact(base, cct_lo, ph, 50000.0, 860.0, 25.0, 450.0, 60.0, temper_factor=1.2)
    assert th_f08 > th_f12


@pytest.mark.parametrize(
    "case_id",
    [
        "S037_52100_O",
        "S070_MARTEMP",
        "S071_HOT_END",
        "S087_MO_03",
        "S088_MO_04",
        "S089_MO_05",
        "S090_TTHR_29",
        "S091_TTHR_30",
        "S092_TTHR_31",
        "S093_TFAC70",
        "S094_TFAC125",
        "S095_DRA_HIGH",
        "R008_RAND",
        "R041_RAND",
        "R084_RAND",
    ],
)
def test_key_hardness_golden_cases_tier_a(case_id: str):
    """Regression guard across every PRGST7HD & RCREG boundary case."""
    case = load_ac3_case(GOLDEN_DIR / "cases" / f"{case_id}.AC3")
    gt = parse_prn(GOLDEN_DIR / "outputs" / f"{case_id}.PRN")
    sim = run_case(case)
    max_a = max(abs(sn.asqu_rc - gn.asqu_rc) for sn, gn in zip(sim.nodes, gt.nodes))
    max_t = max(abs(sn.tmpr_rc - gn.tmpr_rc) for sn, gn in zip(sim.nodes, gt.nodes))
    assert max_a <= 0.2 + 1e-9, f"{case_id}: max ASQU diff={max_a:.2f} RC"
    assert max_t <= 0.2 + 1e-9, f"{case_id}: max TMPR diff={max_t:.2f} RC"
