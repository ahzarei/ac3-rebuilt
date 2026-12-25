"""
T173: Headless Matplotlib Agg smoke tests for every plot type and theme in plotting.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case, load_matldata, load_qudata
from ac3_engine.plotting import (
    export_structure_animation,
    plot_cct_diagram,
    plot_cooling_curves,
    plot_cooling_rate_profile,
    plot_dashboard_4panel,
    plot_hardness_profile,
    plot_microstructure_profile,
    plot_prn_validation_overlay,
    plot_quenchant_ht,
    plot_structure_snapshot,
    plot_sweep_1d,
    plot_sweep_2d,
    plot_tempering_curves,
)
from ac3_engine.simulator import run_case
from ac3_engine.sweep import sweep_1d, sweep_2d
from tools.paths import GOLDEN_DIR, get_ac3_data_dir
from tools.prn_parser import parse_prn

AC3_DIR = get_ac3_data_dir()


@pytest.mark.parametrize("theme", ["publication", "classic_dos"])
def test_all_core_plots_render_and_close(tmp_path: Path, theme: str):
    case = load_ac3_case(GOLDEN_DIR / "cases" / "S077_CARB_100.AC3")
    gt = parse_prn(GOLDEN_DIR / "outputs" / "S077_CARB_100.PRN")
    sim = run_case(case, record_history=True)
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")

    figs = [
        ("cct", plot_cct_diagram(sim, theme=theme)),
        ("hardness", plot_hardness_profile(sim, theme=theme)),
        ("micro_bar", plot_microstructure_profile(sim, theme=theme, style="bar")),
        ("micro_area", plot_microstructure_profile(sim, theme=theme, style="area")),
        ("snap", plot_structure_snapshot(sim.phase_history, sim.heat.times_s, step=20, theme=theme)),
        ("cooling", plot_cooling_curves(sim, theme=theme)),
        ("rate", plot_cooling_rate_profile(sim, theme=theme)),
        ("quench_ht", plot_quenchant_ht(qu["OIL"].h_values, name="OIL", theme=theme)),
        ("tmpr", plot_tempering_curves([200, 400, 600], {"60m": [60.0, 50.0, 35.0]}, theme=theme)),
        ("prn_val", plot_prn_validation_overlay(sim, gt, theme=theme)),
        ("dash", plot_dashboard_4panel(sim, theme=theme)),
    ]
    for name, fig in figs:
        out = tmp_path / f"{theme}_{name}.png"
        fig.savefig(out)
        plt.close(fig)
        assert out.is_file() and out.stat().st_size > 1000

    if theme == "publication":
        r1 = sweep_1d(steels["1070"], qu["OIL"].h_values, "diameter_mm", [10.0, 20.0], max_workers=1)
        f1 = plot_sweep_1d(r1)
        f1.savefig(tmp_path / "sweep1d.png")
        plt.close(f1)

        r2 = sweep_2d(steels["4140"], qu["OIL"].h_values, "diameter_mm", [10.0, 30.0], "temper_temp_c", [200.0, 500.0], max_workers=1)
        f2 = plot_sweep_2d(r2)
        f2.savefig(tmp_path / "sweep2d.png")
        plt.close(f2)

        gif_p = export_structure_animation(sim.phase_history, sim.heat.times_s, tmp_path / "struc.gif", stride=6)
        assert gif_p.is_file() and gif_p.stat().st_size > 5000

    assert len(plt.get_fignums()) == 0
