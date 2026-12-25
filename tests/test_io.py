"""
Unit tests for Phase 2 I/O: .AC3 v1.2 round-trip, .PRN/.TMP exporters,
MATLDATA.LIB/QUDATA.LIB CRUD managers, CARB-CALC importer, and malformed-file errors.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ac3_engine.carburizing import generate_ac3_carburized_profile, load_carb_calc_profile
from ac3_engine.data_loader import (
    Quenchant,
    SteelComposition,
    load_ac3_case,
    load_matldata,
    load_qudata,
    save_ac3_case,
)
from ac3_engine.exceptions import AC3FileFormatError
from ac3_engine.exporters import export_prn, export_tmp
from ac3_engine.libraries import MaterialLibrary, QuenchantLibrary
from ac3_engine.simulator import run_case
from tools.paths import GOLDEN_DIR, get_ac3_data_dir
from tools.prn_parser import parse_prn

AC3_DIR = get_ac3_data_dir()


def test_ac3_round_trip_all_shipped_files(tmp_path):
    ac3_files = sorted((GOLDEN_DIR / "cases").glob("S00[1-9]_*.AC3"))
    assert len(ac3_files) == 9
    for src in ac3_files:
        c1 = load_ac3_case(src)
        dst = tmp_path / src.name
        save_ac3_case(c1, dst)
        raw = dst.read_bytes()
        assert b"\r\n" in raw
        c2 = load_ac3_case(dst)
        assert c2.version == c1.version
        assert math.isclose(c2.temper_factor, c1.temper_factor, rel_tol=1e-6, abs_tol=1e-6)
        assert c2.geom_flag == c1.geom_flag
        assert c2.accuracy_mode == c1.accuracy_mode
        assert c2.is_metric_length == c1.is_metric_length
        assert c2.is_celsius == c1.is_celsius
        assert c2.hardness_scale == c1.hardness_scale
        assert math.isclose(c2.agitation, c1.agitation, abs_tol=1e-6)
        assert math.isclose(c2.composition.P, c1.composition.P, abs_tol=1e-6)
        assert math.isclose(c2.diameter, c1.diameter, abs_tol=1e-6)
        assert math.isclose(c2.aus_temp, c1.aus_temp, abs_tol=1e-6)
        assert math.isclose(c2.start_quench_temp, c1.start_quench_temp, abs_tol=1e-6)
        assert math.isclose(c2.end_quench_temp, c1.end_quench_temp, abs_tol=1e-6)
        assert math.isclose(c2.final_ambient_temp, c1.final_ambient_temp, abs_tol=1e-6)
        assert c2.custom_carbon_flag == c1.custom_carbon_flag
        assert len(c2.depths_mm) == 20 and len(c2.carbon_profile) == 20
        assert np.allclose(c2.h_table, c1.h_table, atol=1e-6)


def test_export_prn_matches_en15_prn_format():
    case = load_ac3_case(GOLDEN_DIR / "cases" / "S001_EN15.AC3")
    sim = run_case(case)
    text = export_prn(sim)
    assert "\r\n" in text
    gen_lines = text.split("\r\n")
    ref_lines = (GOLDEN_DIR / "outputs" / "S001_EN15.PRN").read_bytes().decode("ascii").split("\r\n")
    assert len(gen_lines) == len(ref_lines) == 89
    # Header lines must match byte-for-byte
    for idx in (0, 1, 2, 3, 4, 5, 6, 27, 28, 29, 30, 31, 32, 33):
        assert gen_lines[idx] == ref_lines[idx], f"Line {idx} mismatch:\n  GEN: {gen_lines[idx]!r}\n  REF: {ref_lines[idx]!r}"
    # Every line has exact AC3.EXE width
    for idx in range(7, 27):
        assert len(gen_lines[idx]) == len(ref_lines[idx]), f"MET line {idx} width mismatch"
    for idx in range(34, 88):
        assert len(gen_lines[idx]) == len(ref_lines[idx]), f"COOL line {idx} width mismatch"


def test_export_tmp_matches_cnv1000_tmp_byte_for_byte():
    # Inject exact Golden S002_E15_1000.PRN cooling arrays into SimulationResult to test formatting verbatim
    case = load_ac3_case(GOLDEN_DIR / "cases" / "S002_E15_1000.AC3")
    sim = run_case(case)
    ref_prn_path = GOLDEN_DIR / "outputs" / "S002_E15_1000.PRN"
    ref_prn = parse_prn(ref_prn_path)
    sim.heat.times_s = ref_prn.times_s
    sim.heat.temps_c = ref_prn.temps_c
    sim.heat.htcoefs = ref_prn.htcoefs
    sim.quen_temps_c = ref_prn.quen_temps
    gen_tmp = export_tmp(sim).encode("ascii")
    # Matches the exact COOLING DATA tail of AC3.EXE's .PRN byte-for-byte
    prn_raw = ref_prn_path.read_bytes()
    expected_tmp = b"\r\n\r\n" + prn_raw.split(b"\r\n\r\nCOOLING DATA", 1)[1]
    assert gen_tmp == b"\r\n\r\nCOOLING DATA" + expected_tmp[4:]
    if (AC3_DIR / "CNV1000.TMP").is_file():
        assert gen_tmp == (AC3_DIR / "CNV1000.TMP").read_bytes()


def test_material_and_quenchant_libraries_crud(tmp_path):
    mlib = MaterialLibrary.load(AC3_DIR / "MATLDATA.LIB")
    assert len(mlib) >= 170
    assert mlib.get("4140").Cr == 0.95
    assert len(mlib.search("41")) >= 3

    custom = SteelComposition("TEST1", 0.42, 0.80, 0.10, 0.90, 0.20, 0.25, 0.0, 0.0, 0.0, 0.02)
    mlib.add(custom)
    assert mlib.get("TEST1").P == 0.02
    mlib.update(SteelComposition("TEST1", 0.45, 0.80, 0.10, 0.90, 0.20, 0.25, 0.0, 0.0, 0.0, 0.01))
    assert mlib.get("TEST1").C == 0.45
    saved_m = tmp_path / "MATLDATA.LIB"
    mlib.save(saved_m)
    mlib2 = MaterialLibrary.load(saved_m)
    assert mlib2.get("TEST1").C == 0.45
    mlib2.delete("TEST1")
    with pytest.raises(KeyError):
        mlib2.get("TEST1")

    qlib = QuenchantLibrary.load(AC3_DIR / "QUDATA.LIB")
    assert len(qlib) == 9
    assert qlib.get("OIL").h_values[0] == 0.002
    qlib.add(Quenchant("MYQU", [0.01] * 10))
    saved_q = tmp_path / "QUDATA.LIB"
    qlib.save(saved_q)
    qlib2 = QuenchantLibrary.load(saved_q)
    assert qlib2.get("MYQU").h_values == [0.01] * 10
    qlib2.delete("MYQU")
    with pytest.raises(KeyError):
        qlib2.get("MYQU")


def test_carburizing_edge_cases_and_carb_calc_importer(tmp_path):
    # case_depth == 0 -> uniform
    d0, c0 = generate_ac3_carburized_profile(0.20, 0.90, 0.0, 20.0)
    assert np.allclose(c0, 0.20)
    assert math.isclose(d0[-1], 10.0)

    # case_depth > radius -> triggers 0000:1C3E..1C78 uniform depth fallback
    d_big, c_big = generate_ac3_carburized_profile(0.20, 0.90, 12.0, 20.0)
    assert np.allclose(d_big, np.linspace(0.0, 10.0, 20))
    assert math.isclose(c_big[0], 0.90, abs_tol=1e-9)

    # CARB-CALC importer (0000:1716..18EE)
    lines = ["HEADER LINE", "{{}}"]
    for i in range(501):
        val = 0.20 + 0.70 * max(0.0, 1.0 - i / 80.0)
        lines.append(f"{val:.4f} 0.0000")
    cc_path = tmp_path / "sample.cc"
    cc_path.write_text("\n".join(lines) + "\n", encoding="ascii")
    depths, prof, c_surf, c_core, case_d = load_carb_calc_profile(cc_path, diameter_mm=20.0)
    assert len(depths) == 20 and len(prof) == 20
    assert math.isclose(c_surf, 0.90, abs_tol=1e-3)
    assert math.isclose(c_core, 0.20, abs_tol=1e-3)
    assert case_d > 1.5


def test_malformed_file_errors(tmp_path):
    bad_ac3 = tmp_path / "bad.ac3"
    bad_ac3.write_text('"1.2"\nonly a few lines\n', encoding="ascii")
    with pytest.raises(AC3FileFormatError):
        load_ac3_case(bad_ac3)

    bad_matl = tmp_path / "bad.lib"
    bad_matl.write_text("", encoding="ascii")
    with pytest.raises(AC3FileFormatError):
        load_matldata(bad_matl)

    bad_qu = tmp_path / "badq.lib"
    bad_qu.write_text('1,""\n"OIL",0.1,0.2\n', encoding="ascii")
    with pytest.raises(AC3FileFormatError):
        load_qudata(bad_qu)

    bad_cc = tmp_path / "bad.cc"
    bad_cc.write_text("NO MARKER HERE\n", encoding="ascii")
    with pytest.raises(AC3FileFormatError):
        load_carb_calc_profile(bad_cc)
