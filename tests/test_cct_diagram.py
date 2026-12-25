"""
T158, T159, T160, T161, T163, T164, T165, T166:
Tests for axes.py, cct_diagram.py, 54-step PhaseHistory, sweep.py, and JSON/CSV/XLSX/PDF exporters.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.axes import carbon_axis_ticks, depth_axis_ticks, hardness_axis_ticks
from ac3_engine.cct_diagram import build_cct_diagram, extract_cct_curves
from ac3_engine.data_loader import load_ac3_case, load_matldata, load_qudata
from ac3_engine.exporters import (
    export_csv_cooling,
    export_csv_nodes,
    export_pdf,
    export_xlsx,
    simulation_to_dict,
    simulation_to_json,
)
from ac3_engine.simulator import run_case, run_simulation
from ac3_engine.sweep import sweep_1d, sweep_2d
from tools.paths import GOLDEN_DIR, get_ac3_data_dir

AC3_DIR = get_ac3_data_dir()


def test_axes_carbon_depth_hardness():
    c_ax = carbon_axis_ticks(1.5)
    assert c_ax.vmin == 0.0 and c_ax.vmax == 1.5
    assert 0.5 in c_ax.major_ticks and 1.5 in c_ax.major_ticks
    assert len(c_ax.minor_ticks) == 16

    d_mm = depth_axis_ticks(20.0, is_metric_length=True)
    assert "(mm)" in d_mm.label and d_mm.vmax == 20.0
    assert len(d_mm.major_ticks) >= 3

    d_in = depth_axis_ticks(25.4, is_metric_length=False)
    assert "(in)" in d_in.label and abs(d_in.vmax - 1.0) < 1e-6

    h_rc = hardness_axis_ticks(983.0, "RC")
    assert "RC" in h_rc.label and h_rc.vmax >= 60.0
    h_hv = hardness_axis_ticks(983.0, "HV")
    assert "HV" in h_hv.label and h_hv.vmax == 1000.0


def test_cct_diagram_10_diverse_steels_and_carburized_dual():
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    sample_steels = ["1015", "1045", "1070", "1095", "4130", "4140", "4340", "5015", "52100", "9260"]
    for name in sample_steels:
        s = steels[name]
        t_aus = 950.0 if s.C <= 0.25 else (900.0 if s.C >= 0.90 else 860.0)
        sim = run_simulation(s, qu["OIL"].h_values, diameter_mm=20.0, aus_temp_c=t_aus)
        diag = build_cct_diagram(sim)
        assert diag.core is None
        assert diag.time_min_s in (0.1, 1.0)
        assert diag.surface.ac3_c > diag.surface.ac1_c > diag.surface.ms_c
        assert diag.surface.bainite_curve is not None or diag.surface.pearlite_curve is not None
        assert len(diag.cooling_curves) == 3

    # Dual Surface/Core carburized CCT diagram
    c_carb = load_ac3_case(GOLDEN_DIR / "cases" / "S077_CARB_100.AC3")
    sim_carb = run_case(c_carb)
    diag_carb = build_cct_diagram(sim_carb)
    assert diag_carb.core is not None
    assert diag_carb.surface.ms_c < diag_carb.core.ms_c


def test_phase_history_54_steps_conservation_and_final_match():
    for cid in ("S004_DEFAULT", "S037_52100_O", "S043_INC_HYPO", "S077_CARB_100"):
        case = load_ac3_case(GOLDEN_DIR / "cases" / f"{cid}.AC3")
        sim = run_case(case, record_history=True)
        hist = sim.phase_history
        assert hist is not None and hist.shape == (54, 20, 6)
        assert np.all(np.isfinite(hist))
        # Mass conservation ~100% at every cooling step 0..53 across all 20 nodes
        sums = hist.sum(axis=2)
        assert float(sums.min()) >= 99.5 and float(sums.max()) <= 100.5
        # Final step matches SimulationNodeResult display phases within 0.1% rounding
        for i, n in enumerate(sim.nodes):
            p = n.phases
            final_vec = np.array([p.fe3c, p.martensite, p.bainite, p.pearlite, p.ferrite, p.austenite])
            assert float(np.max(np.abs(hist[-1, i] - final_vec))) <= 0.15


def test_sweep_1d_and_2d():
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    r1 = sweep_1d(steels["1070"], qu["OIL"].h_values, "diameter_mm", [5.0, 20.0, 50.0], max_workers=2)
    vals = r1.extract_metric("core_asqu_rc")
    assert vals.shape == (3,) and vals[0] >= vals[1] >= vals[2]

    r2 = sweep_2d(
        steels["4140"], qu["OIL"].h_values,
        "diameter_mm", [10.0, 30.0],
        "temper_temp_c", [200.0, 500.0],
        max_workers=2, temper_time_min=60.0,
    )
    grid = r2.extract_grid("core_tmpr_rc")
    assert grid.shape == (2, 2)
    assert grid[0, 0] > grid[1, 0]  # 200 C temper harder than 500 C temper


def test_exporters_json_csv_xlsx_pdf(tmp_path: Path):
    case = load_ac3_case(GOLDEN_DIR / "cases" / "S077_CARB_100.AC3")
    sim = run_case(case)

    d = simulation_to_dict(sim)
    assert len(d["nodes"]) == 20 and len(d["cooling"]["times_s"]) == 54
    parsed = json.loads(simulation_to_json(sim))
    assert parsed["title"] == sim.title

    csv_n = export_csv_nodes(sim)
    assert len(csv_n.strip().splitlines()) == 21
    csv_c = export_csv_cooling(sim)
    assert len(csv_c.strip().splitlines()) == 55

    xlsx_p = tmp_path / "report.xlsx"
    export_xlsx(sim, xlsx_p)
    assert xlsx_p.is_file() and xlsx_p.stat().st_size > 2000

    pdf_p = tmp_path / "report.pdf"
    export_pdf(sim, pdf_p)
    assert pdf_p.is_file() and pdf_p.stat().st_size > 5000
