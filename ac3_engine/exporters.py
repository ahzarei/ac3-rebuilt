"""
Exact verbatim `.PRN` and `.TMP` report exporters from `3A.OBJ` `MAIN` (`0000:5D5E..624F`).

Verified byte layouts against `C:\\AC3\\EN15.PRN` (8,682 B, 88 CRLF lines) and
`C:\\AC3\\CNV1000.TMP` (6,816 B, 61 CRLF lines):
  - `.PRN`: title, METALLURGICAL RESULTS (20 nodes, 6 phases with AUST = 100 - sum of 5
    per 0000:6289, ASQU/TMPR via RCREG), 2 blank lines, COOLING DATA (54 rows).
  - `.TMP`: 2 blank lines + exact COOLING DATA block verbatim from `.PRN`.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import numpy as np

from .qb_math import qb_round1
from .units import ddepth, dtemp, dunit, rcreg, tunit

if TYPE_CHECKING:
    from .simulator import SimulationResult


def _fmt_depth_prn(depth_val: float, is_metric: bool) -> str:
    # Matches AC3.EXE EN15.PRN / S096_IMP_RC.PRN column: 3 decimals, right-aligned width 6 after 3 spaces
    return f"{depth_val:6.3f}"


def _qb_round_int(x: float) -> int:
    """QuickBASIC 4.5 PRINT USING ' ####' (B$PSR4) half-away-from-zero rounding."""
    v = float(x)
    return int(math.floor(v + 0.5)) if v >= 0.0 else int(math.ceil(v - 0.5))


def _format_cooling_section(sim: SimulationResult) -> list[str]:
    t_lbl = tunit(sim.is_celsius)  # " C" or " F" (0000:8DAB..8DE6)
    temps = np.asarray(dtemp(sim.heat.temps_c, sim.is_celsius), dtype=float)
    quens = sim.display_quen_temps
    times = sim.heat.times_s
    hts = sim.heat.htcoefs

    lines = [
        "COOLING DATA",
        f"                        TEMPERATURE, DEG{t_lbl}",
        "             NODE ->" + "".join(f"{i:5d}" for i in range(1, 21)),
        "    TIME QUEN HTCOEF",
        r"      \/   \/     \/",
    ]
    for s_idx in range(len(times)):
        t_str = f"{qb_round1(float(times[s_idx])):8.1f}"
        q_str = f"{_qb_round_int(quens[s_idx]):5d}"
        h_str = f"{hts[s_idx]:7.4f}"
        row_temps = "".join(f"{_qb_round_int(temps[s_idx, ni]):5d}" for ni in range(20))
        lines.append(f"{t_str}{q_str}{h_str}{row_temps}")
    return lines


def export_prn(sim: SimulationResult) -> str:
    """
    Export exact CRLF-terminated `.PRN` report matching `AC3.EXE` (`0000:5D5E..624F`).
    """
    du = dunit(sim.is_metric_length)  # " (mm)" or " (in)"
    hs = (sim.hardness_scale or "RC").strip().upper()

    lines = [
        sim.title,
        "",
        "METALLURGICAL RESULTS",
        "",
        "NODE    DEPTH   %C    FE3C   MART   BAIN  PEARL   FERR   AUST    ASQU    TMPR",
        f"        {du}                                                    ({hs})    ({hs})",
        "----   ------  ----   ----   ----   ----   ----   ----   ----   -----   -----",
    ]
    for n in sim.nodes:
        p = n.phases
        d_disp = float(ddepth(n.depth_mm, sim.is_metric_length))
        aust = p.austenite
        if abs(aust) < 0.05:
            aust = 0.0
        asqu_disp = qb_round1(rcreg(n.asqu_hv, hs))
        tmpr_disp = qb_round1(rcreg(n.tmpr_hv, hs))
        lines.append(
            f"{n.node:3d}    {_fmt_depth_prn(d_disp, sim.is_metric_length)}  {n.carbon:4.2f}"
            f"{p.fe3c:7.1f}{p.martensite:7.1f}{p.bainite:7.1f}{p.pearlite:7.1f}{p.ferrite:7.1f}{aust:7.1f}"
            f"{asqu_disp:8.1f}{tmpr_disp:8.1f}"
        )

    lines.append("")
    lines.append("")
    lines.extend(_format_cooling_section(sim))
    return "\r\n".join(lines) + "\r\n"


def export_tmp(sim: SimulationResult) -> str:
    """
    Export exact CRLF-terminated `.TMP` cooling-data file matching `CNV1000.TMP`.
    """
    lines = ["", ""]
    lines.extend(_format_cooling_section(sim))
    return "\r\n".join(lines) + "\r\n"


def simulation_to_dict(sim: SimulationResult) -> dict:
    """Serialize `SimulationResult` to a JSON-compatible dictionary (`T164`)."""
    hs = (sim.hardness_scale or "RC").strip().upper()

    def _cct_dict(cct) -> dict:
        return {
            "ac1": round(cct.ac1, 3),
            "ac3": round(cct.ac3, 3),
            "ms": round(cct.ms, 3),
            "mf": round(cct.mf, 3),
            "bs": round(cct.bs, 3),
            "b_nose_c": round(cct.b_nose_c, 3),
            "t_ferr_nose_c": round(cct.t_ferr_nose_c, 3),
            "t_pearl_nose_c": round(cct.t_pearl_nose_c, 3),
            "t_carb_nose_c": round(cct.t_carb_nose_c, 3),
            "t_ferr_nose_s": round(cct.t_ferr_nose_s, 5),
            "t_pearl_nose_s": round(cct.t_pearl_nose_s, 5),
            "t_carb_nose_s": round(cct.t_carb_nose_s, 5),
            "t_bain_nose_s": round(cct.t_bain_nose_s, 5),
        }

    from . import __author__, __handle__, __provenance__, __repo__, __version__

    return {
        "title": sim.title,
        "generator": {
            "engine": f"ac3-rebuilt v{__version__}",
            "author": __author__,
            "handle": __handle__,
            "repo": __repo__,
            "provenance": __provenance__,
        },
        "units": {
            "length": "mm" if sim.is_metric_length else "in",
            "temperature": "C" if sim.is_celsius else "F",
            "hardness": hs,
        },
        "cct_surface": _cct_dict(sim.cct_surface),
        "cct_core": _cct_dict(sim.cct_core),
        "nodes": [
            {
                "node": n.node,
                "depth_mm": round(n.depth_mm, 4),
                "depth_display": round(float(ddepth(n.depth_mm, sim.is_metric_length)), 4),
                "carbon": round(n.carbon, 4),
                "phases": {
                    "fe3c": n.phases.fe3c,
                    "martensite": n.phases.martensite,
                    "bainite": n.phases.bainite,
                    "pearlite": n.phases.pearlite,
                    "ferrite": n.phases.ferrite,
                    "austenite": n.phases.austenite,
                },
                "asqu_hv": round(n.asqu_hv, 3),
                "asqu_rc": n.asqu_rc,
                "tmpr_hv": round(n.tmpr_hv, 3),
                "tmpr_rc": n.tmpr_rc,
            }
            for n in sim.nodes
        ],
        "cooling": {
            "times_s": [round(float(x), 4) for x in sim.heat.times_s],
            "quen_temps_c": [round(float(x), 3) for x in sim.heat.quen_temps_c],
            "htcoefs": [round(float(x), 6) for x in sim.heat.htcoefs],
            "temps_c": [[round(float(v), 3) for v in row] for row in sim.heat.temps_c],
        },
    }


def simulation_to_json(sim: SimulationResult, indent: int = 2) -> str:
    """Serialize `SimulationResult` to formatted JSON (`T164`)."""
    import json
    return json.dumps(simulation_to_dict(sim), indent=indent)


def export_csv_nodes(sim: SimulationResult) -> str:
    """Export tidy 20-node metallurgical & hardness CSV (`T165`)."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["node", "depth_mm", "carbon_pct", "fe3c", "martensite", "bainite", "pearlite", "ferrite", "austenite", "asqu_hv", "asqu_rc", "tmpr_hv", "tmpr_rc"])
    for n in sim.nodes:
        p = n.phases
        w.writerow([
            n.node, f"{n.depth_mm:.4f}", f"{n.carbon:.4f}",
            f"{p.fe3c:.1f}", f"{p.martensite:.1f}", f"{p.bainite:.1f}",
            f"{p.pearlite:.1f}", f"{p.ferrite:.1f}", f"{p.austenite:.1f}",
            f"{n.asqu_hv:.2f}", f"{n.asqu_rc:.1f}", f"{n.tmpr_hv:.2f}", f"{n.tmpr_rc:.1f}",
        ])
    return buf.getvalue()


def export_csv_cooling(sim: SimulationResult) -> str:
    """Export tidy 54-step cooling temperature CSV (`T165`)."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["step", "time_s", "quen_c", "htcoef"] + [f"node_{i}" for i in range(1, 21)])
    for s in range(len(sim.heat.times_s)):
        w.writerow(
            [s, f"{sim.heat.times_s[s]:.3f}", f"{sim.heat.quen_temps_c[s]:.2f}", f"{sim.heat.htcoefs[s]:.5f}"]
            + [f"{sim.heat.temps_c[s, j]:.2f}" for j in range(20)]
        )
    return buf.getvalue()


def export_xlsx(sim: SimulationResult, out_path) -> None:
    """Export formatted multi-sheet Excel workbook (Summary, Nodes, Cooling) (`T165`)."""
    from pathlib import Path
    import openpyxl
    from . import __author__, __handle__, __provenance__, __repo__

    wb = openpyxl.Workbook()
    wb.properties.creator = f"{__author__} ({__handle__})"
    wb.properties.lastModifiedBy = __handle__
    wb.properties.title = sim.title or "MMI AC3 v1.2 Simulation"
    wb.properties.subject = "Steel Heat-Treatment Simulation Results"
    wb.properties.description = f"Generated by ac3-rebuilt ({__repo__}) | provenance:{__provenance__}"
    wb.properties.keywords = f"AC3, heat treatment, metallurgy, {__handle__}"
    ws_sum = wb.active
    ws_sum.title = "Summary"
    ws_sum.append(["Title", sim.title])
    ws_sum.append(["Surface Ac1 (C)", round(sim.cct_surface.ac1, 2)])
    ws_sum.append(["Surface Ac3 (C)", round(sim.cct_surface.ac3, 2)])
    ws_sum.append(["Surface Ms (C)", round(sim.cct_surface.ms, 2)])
    ws_sum.append(["Surface Mf (C)", round(sim.cct_surface.mf, 2)])
    ws_sum.append(["Surface As-Quenched RC", sim.nodes[0].asqu_rc])
    ws_sum.append(["Core As-Quenched RC", sim.nodes[-1].asqu_rc])

    ws_n = wb.create_sheet("Nodes")
    ws_n.append(["Node", "Depth_mm", "C_pct", "Fe3C", "Martensite", "Bainite", "Pearlite", "Ferrite", "Austenite", "ASQU_HV", "ASQU_RC", "TMPR_HV", "TMPR_RC"])
    for n in sim.nodes:
        p = n.phases
        ws_n.append([n.node, round(n.depth_mm, 4), round(n.carbon, 4), p.fe3c, p.martensite, p.bainite, p.pearlite, p.ferrite, p.austenite, round(n.asqu_hv, 2), n.asqu_rc, round(n.tmpr_hv, 2), n.tmpr_rc])

    ws_c = wb.create_sheet("Cooling")
    ws_c.append(["Step", "Time_s", "Quen_C", "HTCOEF"] + [f"N{i}" for i in range(1, 21)])
    for s in range(len(sim.heat.times_s)):
        ws_c.append(
            [s, round(float(sim.heat.times_s[s]), 3), round(float(sim.heat.quen_temps_c[s]), 2), round(float(sim.heat.htcoefs[s]), 5)]
            + [round(float(sim.heat.temps_c[s, j]), 2) for j in range(20)]
        )
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


def export_pdf(sim: SimulationResult, out_path, theme: str = "publication") -> None:
    """Export single-case multi-page engineering PDF report (`T166`)."""
    from pathlib import Path
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from .plotting import (
        plot_cct_diagram,
        plot_cooling_curves,
        plot_dashboard_4panel,
        plot_hardness_profile,
        plot_microstructure_profile,
    )

    from . import __author__, __handle__, __provenance__, __repo__

    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with PdfPages(str(p)) as pdf:
        info = pdf.infodict()
        info["Title"] = sim.title or "MMI AC3 v1.2 Heat-Treatment Report"
        info["Author"] = f"{__author__} ({__handle__})"
        info["Subject"] = f"Steel Heat-Treatment Simulation | provenance:{__provenance__}"
        info["Creator"] = f"ac3-rebuilt ({__repo__})"
        info["Keywords"] = f"MMI AC3, CCT, metallurgy, {__handle__}"
        for fig_fn in (
            lambda: plot_dashboard_4panel(sim, theme=theme),
            lambda: plot_cct_diagram(sim, theme=theme, is_celsius=sim.is_celsius),
            lambda: plot_hardness_profile(sim, theme=theme),
            lambda: plot_microstructure_profile(sim, theme=theme),
            lambda: plot_cooling_curves(sim, theme=theme),
        ):
            fig = fig_fn()
            pdf.savefig(fig)
            plt.close(fig)
