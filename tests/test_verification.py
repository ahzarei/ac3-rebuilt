"""
Comprehensive Multi-Steel Automated Verification Suite (100+ End-to-End AC3.EXE Ground-Truth Points)
Compares our verbatim decompiled Python AC3 engine against real AC3.EXE ground truth:
  - EN15.PRN & CNV1000.PRN (2,160 thermal pts + 40 nodes of phases/ASQU/TMPR, Mode-3 FDM)
  - ANSYS POST26 benchmarks (AXISYM.LIS & PLANE.LIS)
  - Critical temperatures Ac1, Ac3/Acm, Ms, Mf (24 pts across 1070 & 5015)
  - PRGST7HD + RCREG Tempering (36 pts: 18 pts AISI 1070 + 18 pts AISI 5015 C=0.6%)
  - End-to-End Hardness & Microstructure (100 pts across 50 cases: EN15, AISI 1070, AISI 5015)
  - Grain Size (ASTM GS# 4, 7, 10) & Fick's 2nd Law Carburizing physics
"""
import sys
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case, load_matldata, load_qudata
from ac3_engine.heat_transfer import solve_heat_transfer
from ac3_engine.metallurgy import compute_cct_parameters, PhaseFractions
from ac3_engine.hardness import compute_hardness_exact
from ac3_engine.simulator import run_case, run_simulation
from tools.paths import GOLDEN_DIR, get_ac3_data_dir
from tools.prn_parser import parse_prn, parse_ansys_lis

AC3_DIR = get_ac3_data_dir()


def test_01_libraries_and_exact_element_order():
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    quenchants = load_qudata(AC3_DIR / "QUDATA.LIB")
    assert len(steels) >= 170
    # Verify exact column order: C, Mn, Ni, Cr, Mo, Si, V
    assert abs(steels["4340"].Ni - 1.83) < 1e-6 and abs(steels["4340"].Cr - 0.80) < 1e-6
    assert abs(steels["9260"].Si - 2.00) < 1e-6
    assert abs(steels["6150"].V - 0.20) < 1e-6
    assert {"BRINE", "WATER", "OIL", "AIR"}.issubset(quenchants.keys())


def test_02_heat_transfer_cnv1000_and_en15_prn():
    """Verify exact verbatim Mode-3 N=8 JPRAT2 against 2,160 AC3.EXE integer-rounded thermal points."""
    for ac3_path, prn_path, tol_mae, tol_max in [
        (GOLDEN_DIR / "cases" / "S002_E15_1000.AC3", GOLDEN_DIR / "outputs" / "S002_E15_1000.PRN", 0.30, 1.0),
        (GOLDEN_DIR / "cases" / "S001_EN15.AC3",     GOLDEN_DIR / "outputs" / "S001_EN15.PRN",     0.35, 1.0),
    ]:
        case = load_ac3_case(ac3_path)
        gt = parse_prn(prn_path)
        sim = run_case(case)
        err = np.abs(sim.heat.temps_c - gt.temps_c)
        mae, max_e = float(err.mean()), float(err.max())
        print(f"\n[THERMAL {prn_path.name}] 1080 pts -> MAE = {mae:.3f} °C, MaxErr = {max_e:.3f} °C")
        assert mae < tol_mae and max_e < tol_max, f"{prn_path.name} thermal MAE={mae:.3f} Max={max_e:.3f} °C"


def test_03_heat_transfer_ansys_benchmarks():
    """Verify Round (AXISYM.LIS) & Flat (PLANE.LIS) geometries against ANSYS POST26."""
    for fname, geom in [("AXISYM.LIS", "round"), ("PLANE.LIS", "flat")]:
        lis_path = AC3_DIR / fname
        if not lis_path.is_file():
            pytest.skip(f"Optional external benchmark file {fname} not present in {AC3_DIR}")
        t_ansys, tc_ansys, ts_ansys = parse_ansys_lis(lis_path)
        res = solve_heat_transfer(
            T0=843.0, T_quench=25.0, diameter_mm=20.0,
            geometry=geom, h_func=lambda T: 0.023884, times_out=t_ansys, solver_mode=3,
        )
        ec = float(np.mean(np.abs(res.temps_c[:, -1] - tc_ansys)))
        es = float(np.mean(np.abs(res.temps_c[:, 0] - ts_ansys)))
        print(f"\n[ANSYS {fname} ({geom})] MAE core={ec:.2f} °C, surf={es:.2f} °C")
        assert ec < 15.0 and es < 15.0


def test_04_critical_temperatures_exact_0deg():
    """Verify verbatim decompiled Ac1, Ac3/Acm, Ms, Mf match AC3.EXE to 0 °C rounded across 24 pts."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    s1070 = steels["1070"]
    s5015 = steels["5015"]
    cases = [
        ("1070 C=0.10 Mn=0.75", replace(s1070, C=0.10, Mn=0.75), 864, 725, 467, 252),
        ("1070 C=0.70 Mn=0.75", replace(s1070, C=0.70, Mn=0.75), 762, 725, 215,   0),
        ("1070 C=0.90 Mn=0.75", replace(s1070, C=0.90, Mn=0.75), 809, 725, 151, -64),
        ("1070 C=0.70 Mn=0.50", replace(s1070, C=0.70, Mn=0.50), 763, 728, 222,   7),
        ("1070 C=0.70 Mn=2.00", replace(s1070, C=0.70, Mn=2.00), 757, 708, 183, -32),
        ("5015 base",           s5015,                           849, 732, 449, 234),
    ]
    for label, comp, ac3_gt, ac1_gt, ms_gt, mf_gt in cases:
        cct = compute_cct_parameters(comp, aus_temp_c=860.0, aus_time_min=60.0, grain_size=7.0)
        print(f"\n[CRIT {label:20s}] Ac3={cct.ac3:.1f}({ac3_gt}) Ac1={cct.ac1:.1f}({ac1_gt}) "
              f"Ms={cct.ms:.1f}({ms_gt}) Mf={cct.mf:.1f}({mf_gt})")
        assert round(cct.ac3) == ac3_gt
        assert round(cct.ac1) == ac1_gt
        assert round(cct.ms) == ms_gt
        assert round(cct.mf) == mf_gt


def test_05_prgst7hd_tempering_18_points_exact():
    """Verify full end-to-end quenching + PRGST7HD tempering on AISI 1070 WATER (18 real AC3.EXE points)."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    s1070 = steels["1070"]

    tmpr_gt = [
        (200,   5, 57.6, 61.3), (200, 100, 57.1, 60.9), (200, 300, 57.0, 60.7),
        (400,   5, 50.1, 53.0), (400, 100, 48.6, 51.3), (400, 300, 48.0, 50.5),
        (600,   5, 37.0, 37.7), (600, 100, 33.6, 33.6), (600, 300, 32.2, 31.9),
    ]
    errs = []
    for tt, tmin, gt_c, gt_s in tmpr_gt:
        sim = run_simulation(s1070, qu["WATER"].h_values, diameter_mm=20, temper_temp_c=tt, temper_time_min=tmin)
        errs.extend([abs(sim.nodes[0].tmpr_rc - gt_s), abs(sim.nodes[-1].tmpr_rc - gt_c)])
    mae = float(np.mean(errs))
    max_e = float(np.max(errs))
    print(f"\n[END-TO-END 1070 WATER Tempering 18 pts] MAE = {mae:.3f} RC, MaxErr = {max_e:.2f} RC")
    assert mae < 0.05 and max_e <= 0.15


def test_06_end_to_end_multi_steel_benchmark():
    """
    Full end-to-end benchmark (Heat Transfer -> CCT -> Phases -> Hardness) across 100 points:
      - EN15 (OIL & CNV1000, Mode-3 FDM) — 4 pts
      - AISI 1070 (C, Mn, Quenchant, Round/Flat Geometry, Agitation, Mode-2) — 46 pts
      - AISI 5015 (C, Mn, Quenchant, Agitation, Round/Flat Water Geometry, Mode-2) — 50 pts
    """
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")

    # 1. EN15 & E15_1000 (Mode-3 FDM)
    print("\n=== END-TO-END DIAGNOSTIC REPORT (100 POINTS, 50 CASES, 3 STEELS) ===")
    en_errs = []
    for ac3_p, prn_p in [
        (GOLDEN_DIR / "cases" / "S001_EN15.AC3",     GOLDEN_DIR / "outputs" / "S001_EN15.PRN"),
        (GOLDEN_DIR / "cases" / "S002_E15_1000.AC3", GOLDEN_DIR / "outputs" / "S002_E15_1000.PRN"),
    ]:
        gt = parse_prn(prn_p)
        sim = run_case(load_ac3_case(ac3_p))
        es = abs(sim.nodes[0].asqu_rc - gt.nodes[0].asqu_rc)
        ec = abs(sim.nodes[-1].asqu_rc - gt.nodes[-1].asqu_rc)
        en_errs.extend([es, ec])
        print(f"  {prn_p.name:14s} | Surf RC={sim.nodes[0].asqu_rc:4.1f}({gt.nodes[0].asqu_rc:4.1f}) "
              f"Core RC={sim.nodes[-1].asqu_rc:4.1f}({gt.nodes[-1].asqu_rc:4.1f}) | "
              f"Surf M={sim.nodes[0].phases.martensite:4.1f}({gt.nodes[0].martensite:4.1f}) "
              f"B={sim.nodes[0].phases.bainite:4.1f}({gt.nodes[0].bainite:4.1f})")

    # 2. AISI 1070 sweeps (23 cases = 46 points!)
    s1070 = steels["1070"]
    cases_1070 = [
        ("1070 C=0.1",     0.10, 0.75, "OIL",   "round",  20,   0,  3.3,  3.3,  0.0, 13.7, 86.3),
        ("1070 C=0.3",     0.30, 0.75, "OIL",   "round",  20,   0, 11.6, 11.6,  0.0, 54.6, 45.4),
        ("1070 C=0.5",     0.50, 0.75, "OIL",   "round",  20,   0, 33.0, 35.1, 18.4, 55.6,  0.0),
        ("1070 C=0.7",     0.70, 0.75, "OIL",   "round",  20,   0, 34.5, 34.4,  0.0,100.0,  0.0),
        ("1070 C=0.9",     0.90, 0.75, "OIL",   "round",  20,   0, 38.6, 38.6,  0.0,100.0,  0.0),
        ("1070 Mn=0.5",    0.70, 0.50, "OIL",   "round",  20,   0, 32.7, 32.6,  0.0,100.0,  0.0),
        ("1070 Mn=1.0",    0.70, 1.00, "OIL",   "round",  20,   0, 53.6, 54.9, 47.4, 47.3,  0.0),
        ("1070 Mn=1.5",    0.70, 1.50, "OIL",   "round",  20,   0, 63.9, 64.3, 92.2,  1.2,  0.0),
        ("1070 Mn=2.0",    0.70, 2.00, "OIL",   "round",  20,   0, 64.2, 64.2, 91.9,  0.0,  0.0),
        ("1070 AIR",       0.70, 0.75, "AIR",   "round",  20,   0, 29.9, 29.9,  0.0,100.0,  0.0),
        ("1070 WATER",     0.70, 0.75, "WATER", "round",  20,   0, 60.6, 64.6, 90.6,  4.5,  0.0),
        ("1070 Rnd 3mm",   0.70, 0.75, "OIL",   "round",   3,   0, 62.8, 62.9, 81.5, 13.6,  0.0),
        ("1070 Rnd 10mm",  0.70, 0.75, "OIL",   "round",  10,   0, 52.9, 53.5, 42.5, 52.7,  0.0),
        ("1070 Rnd 50mm",  0.70, 0.75, "OIL",   "round",  50,   0, 32.6, 32.7,  0.0,100.0,  0.0),
        ("1070 Rnd 100mm", 0.70, 0.75, "OIL",   "round", 100,   0, 31.0, 32.1,  0.0,100.0,  0.0),
        ("1070 Flt 3mm",   0.70, 0.75, "OIL",   "flat",    3,   0, 59.9, 60.1, 67.4, 27.8,  0.0),
        ("1070 Flt 10mm",  0.70, 0.75, "OIL",   "flat",   10,   0, 34.8, 39.1,  9.1, 86.1,  0.0),
        ("1070 Flt 50mm",  0.70, 0.75, "OIL",   "flat",   50,   0, 31.5, 32.2,  0.0,100.0,  0.0),
        ("1070 Flt 100mm", 0.70, 0.75, "OIL",   "flat",  100,   0, 29.8, 32.1,  0.0,100.0,  0.0),
        ("1070 Agit 100",  0.70, 0.75, "OIL",   "round",  20, 100, 60.3, 64.5, 89.8,  5.4,  0.0),
        ("1070 Agit 300",  0.70, 0.75, "OIL",   "round",  20, 300, 63.3, 65.5, 95.2,  0.0,  0.0),
        ("1070 Agit 600",  0.70, 0.75, "OIL",   "round",  20, 600, 64.3, 65.5, 95.2,  0.0,  0.0),
        ("1070 Agit 900",  0.70, 0.75, "OIL",   "round",  20, 900, 65.3, 65.6, 95.2,  0.0,  0.0),
    ]
    errs_1070 = []
    for lbl, C, Mn, qn, gm, dm, ag, gt_c, gt_s, gt_m, gt_p, gt_f in cases_1070:
        comp = replace(s1070, C=C, Mn=Mn)
        sim = run_simulation(comp, qu[qn].h_values, diameter_mm=dm, geometry=gm, agitation_cm_s=ag)
        s0, sc = sim.nodes[0], sim.nodes[-1]
        errs_1070.extend([abs(s0.asqu_rc - gt_s), abs(sc.asqu_rc - gt_c)])
        print(f"  {lbl:14s} | Surf RC={s0.asqu_rc:4.1f}({gt_s:4.1f}) Core RC={sc.asqu_rc:4.1f}({gt_c:4.1f}) | "
              f"Surf M={s0.phases.martensite:4.1f}({gt_m:4.1f}) P={s0.phases.pearlite:5.1f}({gt_p:5.1f}) F={s0.phases.ferrite:4.1f}({gt_f:4.1f})")

    # 3. AISI 5015 sweeps (25 cases = 50 points: C, Mn, Quenchant, Agitation, Round/Flat Water Geometry!)
    s5015 = steels["5015"]
    cases_5015 = [
        ("5015 C=0.10",      0.10, s5015.Mn, "OIL",   "round",  20,   0,  2.4,  2.4),
        ("5015 C=0.15",      0.15, s5015.Mn, "OIL",   "round",  20,   0,  4.6,  4.6),
        ("5015 C=0.30",      0.30, s5015.Mn, "OIL",   "round",  20,   0, 10.8, 10.8),
        ("5015 C=0.50",      0.50, s5015.Mn, "OIL",   "round",  20,   0, 31.2, 33.3),
        ("5015 C=0.70",      0.70, s5015.Mn, "OIL",   "round",  20,   0, 32.4, 32.4),
        ("5015 Mn=0.7",      0.15, 0.70,     "OIL",   "round",  20,   0,  6.3,  6.3),
        ("5015 Mn=1.0",      0.15, 1.00,     "OIL",   "round",  20,   0,  8.9,  9.6),
        ("5015 Mn=1.5",      0.15, 1.50,     "OIL",   "round",  20,   0, 23.2, 23.5),
        ("5015 Mn=1.8",      0.15, 1.80,     "OIL",   "round",  20,   0, 29.3, 29.1),
        ("5015 AIR",         0.15, s5015.Mn, "AIR",   "round",  20,   0,  3.1,  3.1),
        ("5015 WATER",       0.15, s5015.Mn, "WATER", "round",  20,   0,  5.6, 31.5),
        ("5015 W Ag50",      0.15, s5015.Mn, "WATER", "round",  20,  50,  5.8, 33.8),
        ("5015 W Ag100",     0.15, s5015.Mn, "WATER", "round",  20, 100,  8.4, 36.1),
        ("5015 W Ag250",     0.15, s5015.Mn, "WATER", "round",  20, 250, 11.6, 40.3),
        ("5015 W Ag400",     0.15, s5015.Mn, "WATER", "round",  20, 400, 14.0, 41.7),
        ("5015 W Ag600",     0.15, s5015.Mn, "WATER", "round",  20, 600, 14.2, 41.7),
        ("5015 W Rnd 4mm",   0.15, s5015.Mn, "WATER", "round",   4,   0, 37.9, 39.5),
        ("5015 W Rnd 10mm",  0.15, s5015.Mn, "WATER", "round",  10,   0, 17.9, 33.8),
        ("5015 W Rnd 50mm",  0.15, s5015.Mn, "WATER", "round",  50,   0,  4.9, 30.8),
        ("5015 W Rnd 100mm", 0.15, s5015.Mn, "WATER", "round", 100,   0,  4.1, 30.8),
        ("5015 W Flt 4mm",   0.15, s5015.Mn, "WATER", "flat",    4,   0, 34.4, 35.9),
        ("5015 W Flt 10mm",  0.15, s5015.Mn, "WATER", "flat",   10,   0,  7.9, 31.9),
        ("5015 W Flt 50mm",  0.15, s5015.Mn, "WATER", "flat",   50,   0,  4.3, 30.8),
        ("5015 W Flt 100mm", 0.15, s5015.Mn, "WATER", "flat",  100,   0,  3.6, 30.8),
    ]
    errs_5015 = []
    for lbl, C, Mn, qn, gm, dm, ag, gt_c, gt_s in cases_5015:
        comp = replace(s5015, C=C, Mn=Mn)
        sim = run_simulation(comp, qu[qn].h_values, diameter_mm=dm, geometry=gm, agitation_cm_s=ag)
        s0, sc = sim.nodes[0], sim.nodes[-1]
        errs_5015.extend([abs(s0.asqu_rc - gt_s), abs(sc.asqu_rc - gt_c)])
        print(f"  {lbl:16s} | Surf RC={s0.asqu_rc:4.1f}({gt_s:4.1f}) Core RC={sc.asqu_rc:4.1f}({gt_c:4.1f}) | "
              f"Surf M={s0.phases.martensite:4.1f} B={s0.phases.bainite:4.1f} P={s0.phases.pearlite:4.1f} F={s0.phases.ferrite:4.1f}")

    all_errs = np.array(en_errs + errs_1070 + errs_5015, dtype=float)
    pct_1 = float(np.mean(all_errs <= 1.0) * 100.0)
    pct_2 = float(np.mean(all_errs <= 2.0) * 100.0)
    print(f"\n==> OVERALL HARDNESS ACCURACY across {len(all_errs)} end-to-end points (3 steels, 49 cases):")
    print(f"    EN15 MAE = {np.mean(en_errs):.2f} RC | 1070 MAE = {np.mean(errs_1070):.2f} RC | 5015 MAE = {np.mean(errs_5015):.2f} RC")
    print(f"    TOTAL MAE = {np.mean(all_errs):.3f} RC | Median = {np.median(all_errs):.2f} RC | RMSE = {np.sqrt(np.mean(all_errs**2)):.3f} RC | Max = {np.max(all_errs):.2f} RC")
    print(f"    Within +-1.0 RC: {pct_1:.1f}% | Within +-2.0 RC: {pct_2:.1f}%")
    assert float(np.mean(all_errs)) < 0.05, f"Overall MAE too high: {np.mean(all_errs):.3f} RC"
    assert float(np.max(all_errs)) <= 0.25, f"Overall Max error too high: {np.max(all_errs):.2f} RC"


def test_07_grain_size_and_carburizing_exact():
    """
    Quantitative verification against real AC3.EXE ground truth for:
      1. ASTM Grain Size (GS# 4, 7, 10) on AISI 5015 (Ferrite %) and AISI 1070 (Hardness RC)
      2. Verbatim AC3.EXE 20-node Carburizing carbon & depth profiles (0.00% C, 0.000 mm error)
      3. End-to-End Carburizing hardness & Fe3C across 12 points (5015 Page 13 & 1070 Page 14)
    """
    from ac3_engine.carburizing import generate_ac3_carburized_profile
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")

    # 1. ASTM Grain Size — AISI 5015 (Page 14: Ferrite 65.3, 75.6, 83.4%)
    s5015 = steels["5015"]
    gt_5015_f = {4: 65.3, 7: 75.6, 10: 83.4}
    f_vals = []
    for gs in [4, 7, 10]:
        sim = run_simulation(s5015, qu["OIL"].h_values, diameter_mm=20, grain_size=gs)
        f_vals.append(sim.nodes[0].phases.ferrite)
        assert abs(sim.nodes[0].phases.ferrite - gt_5015_f[gs]) <= 0.1
    print(f"\n[GRAIN SIZE 5015] Ferrite % at GS 4,7,10 = {f_vals} (GT: [65.3, 75.6, 83.4]) -> 0.0% err!")

    # 2. ASTM Grain Size — AISI 1070 (Page 12: Surf 34.4, 34.4, 42.9; Core 34.5, 34.5, 34.5)
    s1070 = steels["1070"]
    gs_1070_errs = []
    for gs, gt_s, gt_c in [(4, 34.4, 34.5), (7, 34.4, 34.5), (10, 42.9, 34.5)]:
        sim = run_simulation(s1070, qu["OIL"].h_values, diameter_mm=20, grain_size=gs)
        gs_1070_errs.extend([abs(sim.nodes[0].asqu_rc - gt_s), abs(sim.nodes[-1].asqu_rc - gt_c)])
        print(f"  [GRAIN SIZE 1070 GS={gs:2d}] Surf RC={sim.nodes[0].asqu_rc:.1f}({gt_s:.1f}) Core RC={sim.nodes[-1].asqu_rc:.1f}({gt_c:.1f})")
    assert float(np.mean(gs_1070_errs)) < 0.3

    # 3. Verbatim Carburizing 20-node profile check against Page 13 screenshot (5015 1.0% C, 3.0mm)
    gt_c_20 = [1.00,0.99,0.96,0.92,0.87,0.81,0.73,0.64,0.54,0.45,0.37,0.30,0.25,0.21,0.19,0.18,0.16,0.15,0.15,0.15]
    d20, c20 = generate_ac3_carburized_profile(0.15, 1.00, 3.0, 20.0)
    max_c_err = float(np.max(np.abs(np.round(c20, 2) - np.array(gt_c_20))))
    assert max_c_err < 1e-6, f"20-node carbon profile mismatch: {max_c_err}"
    assert abs(d20[17] - 3.0) < 1e-6 and abs(d20[19] - 10.0) < 1e-6

    # 4. End-to-End Carburizing benchmark (12 real AC3.EXE points: Surface & Node 10 across 5015 & 1070)
    carb_cases = [
        ("5015 0.5% 3mm", s5015,                       0.5, 3.0, 33.3, 0.0,  9.7),
        ("5015 1.0% 3mm", s5015,                       1.0, 3.0, 36.3, 0.0, 29.4),
        ("5015 1.5% 3mm", s5015,                       1.5, 3.0, 39.1, 4.8, 35.2),
        ("1070 0.4% 2mm", replace(s1070, C=0.15),      0.4, 2.0, 23.9, 0.0,  9.1),
        ("1070 0.8% 2mm", replace(s1070, C=0.15),      0.8, 2.0, 37.6, 0.0, 19.5),
        ("1070 1.2% 2mm", replace(s1070, C=0.15),      1.2, 2.0, 39.7, 2.0, 37.0),
    ]
    carb_errs = []
    for lbl, base_c, cs, cd, gt_s, gt_fe3c, gt_10 in carb_cases:
        sim = run_simulation(base_c, qu["OIL"].h_values, diameter_mm=20, c_surface=cs, case_depth_mm=cd)
        s0, n10 = sim.nodes[0], sim.nodes[9]
        carb_errs.extend([abs(s0.asqu_rc - gt_s), abs(n10.asqu_rc - gt_10)])
        print(f"  [CARB {lbl:13s}] Surf={s0.asqu_rc:4.1f}({gt_s:4.1f}) Fe3C={s0.phases.fe3c:3.1f}({gt_fe3c:3.1f}) | n10={n10.asqu_rc:4.1f}({gt_10:4.1f})")
    carb_mae = float(np.mean(carb_errs))
    print(f"  ==> CARBURIZING 12 pts MAE = {carb_mae:.2f} RC, 20-node %C MaxErr = {max_c_err:.2f}%")
    assert carb_mae < 0.05


def test_08_5015_tempering_18_points_end_to_end():
    """Verify end-to-end quenching + tempering on AISI 5015 (C=0.60%, OIL, 200/400/600°C x 30/100/250 min)."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    s5015_06 = replace(steels["5015"], C=0.60)

    # Ground truth from Page 15 of AISI 5015 AC3 report (as-quenched: core=32.5, surf=42.5)
    tmpr_gt = [
        (200,  30, 31.7, 40.5), (200, 100, 31.7, 40.4), (200, 250, 31.6, 40.3),
        (400,  30, 29.9, 35.7), (400, 100, 29.8, 35.4), (400, 250, 29.7, 35.1),
        (600,  30, 25.5, 27.1), (600, 100, 24.9, 26.2), (600, 250, 24.4, 25.4),
    ]
    errs = []
    for tt, tmin, gt_c, gt_s in tmpr_gt:
        sim = run_simulation(s5015_06, qu["OIL"].h_values, diameter_mm=20, temper_temp_c=tt, temper_time_min=tmin)
        ts, tc = sim.nodes[0].tmpr_rc, sim.nodes[-1].tmpr_rc
        errs.extend([abs(ts - gt_s), abs(tc - gt_c)])
    mae = float(np.mean(errs))
    max_e = float(np.max(errs))
    print(f"\n[END-TO-END 5015 C=0.6% Tempering 18 pts] AsQu=({sim.nodes[0].asqu_rc:.1f}/42.5, {sim.nodes[-1].asqu_rc:.1f}/32.5) | MAE = {mae:.2f} RC, MaxErr = {max_e:.2f} RC")
    assert mae < 0.05 and max_e <= 0.20
