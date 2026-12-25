"""
T180: Integration tests for every subcommand in `ac3_engine/cli.py`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.cli import main as cli_main
from tools.paths import GOLDEN_DIR


def test_cli_run_and_all_exports(tmp_path: Path, capsys):
    case_p = GOLDEN_DIR / "cases" / "S004_DEFAULT.AC3"
    rc = cli_main([
        "run", str(case_p),
        "--prn", str(tmp_path / "out.prn"),
        "--tmp", str(tmp_path / "out.tmp"),
        "--csv", str(tmp_path / "nodes.csv"),
        "--json", str(tmp_path / "out.json"),
        "--xlsx", str(tmp_path / "out.xlsx"),
        "--pdf", str(tmp_path / "out.pdf"),
        "--plots-dir", str(tmp_path / "plots"),
    ])
    assert rc == 0
    assert (tmp_path / "out.prn").is_file()
    assert (tmp_path / "out.tmp").is_file()
    assert (tmp_path / "nodes.csv").is_file()
    assert (tmp_path / "nodes_cooling.csv").is_file()
    assert (tmp_path / "out.json").is_file()
    assert (tmp_path / "out.xlsx").is_file()
    assert (tmp_path / "out.pdf").is_file()
    assert (tmp_path / "plots" / "dashboard.png").is_file()
    out = capsys.readouterr().out
    assert "ASQU=" in out


def test_cli_sim_cct_sweep_compare_diff_lib_convert_validate_plot(tmp_path: Path, capsys):
    # sim
    assert cli_main(["sim", "--steel", "4140", "--quenchant", "OIL", "--diameter", "25", "--set", "C=0.42", "--json", str(tmp_path / "sim.json")]) == 0
    assert json.loads((tmp_path / "sim.json").read_text())["cct_surface"]["ac1"] > 700.0

    # cct
    assert cli_main(["cct", "--steel", "4140", "--out", str(tmp_path / "cct.png")]) == 0
    assert (tmp_path / "cct.png").is_file()

    # sweep
    assert cli_main(["sweep", "--steel", "1070", "--param", "diameter_mm", "--values", "10,20,40", "--out", str(tmp_path / "sw.png")]) == 0
    assert (tmp_path / "sw.png").is_file()

    # compare
    assert cli_main(["compare", str(GOLDEN_DIR / "cases" / "S004_DEFAULT.AC3"), str(GOLDEN_DIR / "cases" / "S006_A508.AC3")]) == 0

    # diff-prn
    assert cli_main(["diff-prn", str(GOLDEN_DIR / "cases" / "S006_A508.AC3"), str(GOLDEN_DIR / "outputs" / "S006_A508.PRN")]) == 0
    assert "Best=B" in capsys.readouterr().out

    # lib
    assert cli_main(["lib", "steels", "list"]) == 0
    assert cli_main(["lib", "steels", "search", "414"]) == 0
    assert cli_main(["lib", "steels", "show", "4140"]) == 0
    assert cli_main(["lib", "quenchants", "list"]) == 0
    assert cli_main(["lib", "quenchants", "show", "OIL"]) == 0

    # convert
    assert cli_main(["convert", "hv2rc", "500"]) == 0
    assert cli_main(["convert", "f2c", "212"]) == 0
    assert cli_main(["convert", "in2mm", "1"]) == 0

    # validate
    assert cli_main(["validate", str(GOLDEN_DIR / "cases" / "S004_DEFAULT.AC3")]) == 0

    # plot
    assert cli_main(["plot", str(GOLDEN_DIR / "cases" / "S004_DEFAULT.AC3"), "--out", str(tmp_path / "p"), "--theme", "classic_dos"]) == 0
    assert (tmp_path / "p" / "cct.png").is_file()

    # error exit code on below-Ac1 abort and unknown steel
    assert cli_main(["run", str(GOLDEN_DIR / "cases" / "S100_BELOW_AC1.AC3")]) == 1
    assert cli_main(["sim", "--steel", "NO_SUCH_STEEL"]) == 2
