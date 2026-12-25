"""
Unit tests for Phase 1 reverse-engineering tooling (`tools/` & `tests/fixtures/`).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import paths
from tools.ac3_oracle import OracleCaseResult, _build_dosbox_conf
from tools.check_coverage import compute_coverage
from tools.diagnose_case import diagnose_case
from tools.disasm_qb import decompile_range_text
from tools.parse_nb00 import load_nb00_symbols
from tools.unpack_ac3 import EXPECTED_RELOC_COUNT, verify_relocations


def test_paths_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("AC3_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DOSBOX_EXE", str(tmp_path / "dosbox.exe"))
    assert paths.get_ac3_data_dir() == tmp_path
    assert paths.get_ac3_exe() == tmp_path / "AC3.EXE"
    assert paths.get_dosbox_exe() == tmp_path / "dosbox.exe"
    assert paths.get_ac3_data_dir(tmp_path / "override") == tmp_path / "override"


def test_nb00_symbols_json():
    db = load_nb00_symbols()
    assert len(db["modules"]) == 133
    assert len(db["publics"]) >= 1381
    assert set(db["user_modules"].keys()) == {"3A.OBJ", "32A.OBJ", "33A.OBJ"}
    assert len(db["user_modules"]["3A.OBJ"]["subroutines"]) == 19
    assert len(db["user_modules"]["32A.OBJ"]["subroutines"]) == 13
    assert len(db["user_modules"]["33A.OBJ"]["subroutines"]) == 2


@pytest.mark.skipif(
    not (paths.get_ac3_exe().is_file() and paths.UNPACKED_BIN.is_file()),
    reason="Requires local proprietary AC3.EXE and unpacked binary",
)
def test_exepack_relocations_verified():
    exe_data = paths.get_ac3_exe().read_bytes()
    unpacked = paths.get_unpacked_bin().read_bytes()
    res = verify_relocations(exe_data, unpacked)
    assert res["ok"] is True
    assert res["reloc_count"] == EXPECTED_RELOC_COUNT
    assert res["reloc_end_offset"] == res["nb00_offset"]
    assert res["oob_relocs"] == 0
    assert res["nb00_module_segments_match"] is True
    assert len(res["unresolved_lcalls"]) == 0


def test_dgroup_extractions():
    strings = json.loads(paths.DGROUP_STRINGS_JSON.read_text(encoding="utf-8"))
    assert strings["descriptor_count"] >= 300
    all_texts = [v["text"] for v in strings["descriptors"].values()]
    assert any("METALLURGICAL RESULTS" in t for t in all_texts)
    assert any("#.##" in t for t in all_texts)

    consts = json.loads(paths.DGROUP_CONSTANTS_JSON.read_text(encoding="utf-8"))
    assert consts["counts"]["f32"] >= 500
    assert consts["const_pool_counts"]["f32"] >= 500

    arrays = json.loads(paths.DGROUP_ARRAYS_JSON.read_text(encoding="utf-8"))
    array_bases = {a["base_hex"] for a in arrays["arrays"]}
    assert "0x2820" in array_bases  # CCT
    assert "0x361A" in array_bases  # PH

    tables = json.loads(paths.DGROUP_DATA_TABLES_JSON.read_text(encoding="utf-8"))
    by_name = {t["name"]: t for t in tables["tables"]}
    assert len(by_name["carburizing_weights"]["values"]) == 20
    assert by_name["carburizing_weights"]["values"][0] == 0.66
    assert len(by_name["default_oil_ht"]["values"]) == 10
    assert by_name["default_oil_ht"]["values"][0] == 0.002


@pytest.mark.skipif(
    not (paths.UNPACKED_BIN.is_file() and paths.DECOMPILED_DIR.is_dir()),
    reason="Requires local unpacked AC3 binary and generated disassembly dumps",
)
def test_disasm_qb_and_generated_files():
    txt_agit = decompile_range_text(0x08E5, 0x0052, 0x0088, title="CALC.AGIT")
    assert "CALC.AGIT" in txt_agit
    assert "PARAMS" in txt_agit

    txt_rcreg = decompile_range_text(0x0000, 0x899C, 0x8A46, title="RCREG")
    assert "RCREG" in txt_rcreg
    assert "IF (" in txt_rcreg or "GOTO L_" in txt_rcreg

    txt_ja3 = decompile_range_text(0x13BB, 0x0052, 0x0200, title="JAREA3_HEAD")
    assert "JAREA3_HEAD" in txt_ja3
    assert "LOCALS:" in txt_ja3

    expected_files = [
        ("3A_subs.txt", 300),
        ("3A_main.txt", 1000),
        ("32A_all.txt", 1000),
        ("33A_jarea3.txt", 500),
        ("33A_prgst7hd.txt", 300),
    ]
    for fname, min_lines in expected_files:
        p = paths.DECOMPILED_DIR / fname
        assert p.is_file(), f"Missing {p}"
        nlines = len(p.read_text(encoding="utf-8").splitlines())
        assert nlines >= min_lines, f"{fname} too short ({nlines} < {min_lines})"


def test_xrefs_dgroup_map_and_coverage():
    xrefs = json.loads(paths.XREFS_JSON.read_text(encoding="utf-8"))
    assert xrefs["subroutine_count"] == 35
    assert "CCTCTRL" in xrefs["callers_of"]
    assert "JAREA3" in xrefs["callers_of"]
    assert "PRGST7HD" in xrefs["callers_of"]["JAREA3"]

    dmap = json.loads(paths.DGROUP_MAP_JSON.read_text(encoding="utf-8"))
    assert dmap["missing_scalars"] == []
    assert dmap["missing_arrays"] == []
    assert dmap["verified_scalar_count"] >= 60

    if paths.UNPACKED_BIN.is_file():
        cov = compute_coverage()
        assert cov["total_byte_coverage_pct"] >= 99.9
        assert cov["total_lcall_pct"] == 100.0
        assert cov["active_scalars_pct"] == 100.0
        assert cov["active_arrays_pct"] == 100.0


def test_oracle_helpers_without_dosbox(tmp_path):
    conf = _build_dosbox_conf(tmp_path, ["B0001", "B0002"])
    assert "AC3.EXE B0001" in conf
    assert "AC3.EXE B0002" in conf
    assert "exit" in conf

    res = OracleCaseResult(
        case_name="EN15",
        source_ac3=tmp_path / "EN15.AC3",
        dos_stem="B0001",
        succeeded=True,
        prn_bytes=b"EN15\r\n",
    )
    assert res.prn_text == "EN15\r\n"


def test_diagnose_case_smoke():
    info = diagnose_case("S001_EN15")
    assert info["case_id"] == "S001_EN15"
    assert info["best_tier"] in ("C", "A", "B", "FAIL")
    assert "cct_surface" in info and "worst_thermal" in info and "worst_phases" in info
    assert info["thermal_summary"]["int_max"] <= 2.0


def test_cmp_1dht_fixture():
    data = json.loads(paths.CMP_1DHT_JSON.read_text(encoding="utf-8"))
    sheets = data["sheets"]
    assert len(sheets) == 5
    expected_rows = {
        "Sheet1_ANSYS_Axisymmetry": 22,
        "Sheet2_ANSYS_Plane": 18,
        "Sheet3_AC3_Cooling": 26,
        "Sheet4_Classical_e15_phys": 10,
        "Sheet5_Abaqus": 11,
    }
    for name, nrows in expected_rows.items():
        assert name in sheets
        assert len(sheets[name]["rows"]) == nrows
