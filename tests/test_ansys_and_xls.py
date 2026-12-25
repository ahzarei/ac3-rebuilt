"""
Cross-check tests against author 1D heat-transfer benchmarks (`T083`):
  - `tests/fixtures/cmp_1dht.json` (extracted from `C:\\AC3\\CMP_1DHT.XLS`)
  - Optional `AXISYM.LIS` and `PLANE.LIS` from `AC3_DATA_DIR`
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.heat_transfer import ac3_time_grid, build_h_function, solve_heat_transfer
from tools.paths import CMP_1DHT_JSON, get_ac3_data_dir
from tools.prn_parser import parse_ansys_lis


def _load_cmp_1dht() -> dict:
    return json.loads(CMP_1DHT_JSON.read_text(encoding="utf-8"))


def test_cmp_1dht_ansys_axisymmetry_and_plane():
    data = _load_cmp_1dht()
    sheets = data["sheets"]
    h_const = build_h_function([0.023884] + [0.0] * 9)

    for sheet_key, geom in [
        ("Sheet1_ANSYS_Axisymmetry", "round"),
        ("Sheet2_ANSYS_Plane", "flat"),
    ]:
        rows = sheets[sheet_key]["rows"]
        t_ref = np.array([r[0] for r in rows], dtype=float)
        tc_ref = np.array([r[1] for r in rows], dtype=float)
        ts_ref = np.array([r[2] for r in rows], dtype=float)

        res = solve_heat_transfer(
            T0=843.0,
            T_quench=25.0,
            diameter_mm=20.0,
            geometry=geom,
            h_func=h_const,
            times_out=t_ref,
            solver_mode=3,
        )
        # Monotonic cooling and surface <= core everywhere
        assert np.all(np.diff(res.temps_c[:, 0]) <= 1e-6)
        assert np.all(np.diff(res.temps_c[:, -1]) <= 1e-6)
        assert np.all(res.temps_c[:, 0] <= res.temps_c[:, -1] + 1e-6)

        mae_core = float(np.mean(np.abs(res.temps_c[:, -1] - tc_ref)))
        mae_surf = float(np.mean(np.abs(res.temps_c[:, 0] - ts_ref)))
        assert mae_core < 15.0, f"{sheet_key} core MAE={mae_core:.2f} C"
        assert mae_surf < 15.0, f"{sheet_key} surf MAE={mae_surf:.2f} C"


def test_cmp_1dht_ac3_cooling_reference():
    from ac3_engine.data_loader import load_ac3_case

    data = _load_cmp_1dht()
    rows = data["sheets"]["Sheet3_AC3_Cooling"]["rows"]
    t_ref = np.array([r[0] for r in rows], dtype=float)
    ts_ref = np.array([r[1] for r in rows], dtype=float)
    tc_ref = np.array([r[2] for r in rows], dtype=float)

    # Sheet3_AC3_Cooling is AC3.EXE Mode-3 EN15 reference (E15_1000/CONV1000) on 54-step grid
    en15_path = get_ac3_data_dir() / "E15_1000.AC3"
    comp = load_ac3_case(en15_path).composition if en15_path.is_file() else None
    h_const = build_h_function([0.023884] + [0.0] * 9)
    res = solve_heat_transfer(
        T0=843.0,
        T_quench=25.0,
        diameter_mm=20.0,
        geometry="round",
        h_func=h_const,
        comp=comp,
        times_out=ac3_time_grid(54),
        solver_mode=3,
    )
    ts_interp = np.interp(t_ref, res.times_s, res.temps_c[:, 0])
    tc_interp = np.interp(t_ref, res.times_s, res.temps_c[:, -1])

    # Tight match (< 1.5 C MAE) against author's XLS table
    assert float(np.mean(np.abs(ts_interp - ts_ref))) < 1.5
    assert float(np.mean(np.abs(tc_interp - tc_ref))) < 1.5


@pytest.mark.parametrize("fname,geom", [("AXISYM.LIS", "round"), ("PLANE.LIS", "flat")])
def test_optional_ansys_lis_files(fname: str, geom: str):
    lis_path = get_ac3_data_dir() / fname
    if not lis_path.is_file():
        pytest.skip(f"{lis_path} not present")
    t_ansys, tc_ansys, ts_ansys = parse_ansys_lis(lis_path)
    res = solve_heat_transfer(
        T0=843.0,
        T_quench=25.0,
        diameter_mm=20.0,
        geometry=geom,
        h_func=build_h_function([0.023884] + [0.0] * 9),
        times_out=t_ansys,
        solver_mode=3,
    )
    assert float(np.mean(np.abs(res.temps_c[:, -1] - tc_ansys))) < 15.0
    assert float(np.mean(np.abs(res.temps_c[:, 0] - ts_ansys))) < 15.0
