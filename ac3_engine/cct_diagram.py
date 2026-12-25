"""
Exact Decompiled CCT Diagram Geometry Extractor (`32A.OBJ` `CCTSCREE`, `08E5:5AFE..78BB`).

Extracts pure `(time_s, temp_c)` curve geometry verbatim from `AC3.EXE`'s `CCTSCREE`:
  - Time-axis decade selection (`08E5:5B5C..5BBE`): `[0.1 .. 10,000 s]` vs `[1 .. 100,000 s]`
  - Critical-temperature horizontal reference lines (`Ac3`, `Ac1`, `Bs`, `Ms`, `Mf`)
  - Exact 4 C-curves (`Carbide`, `Ferrite`, `Pearlite`, `Bainite`) matching `08E5:6D22..780A`
  - Optional Bainite-start / Pearlite-end junction (`JBAIN1` at `PCT=0` and `PCT=r23`)
  - Dual Surface + Core CCT mode for carburized / non-uniform cases (`08E5:65EC..666F`)
  - Cooling-curve overlay (`JTCOOL` `08E5:A5F5..A9BC`)
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from .heat_transfer import compute_jtcool_curve
from .metallurgy import CCTParameters, _sb_jbain, _sb_jbain1, _sb_pear

if TYPE_CHECKING:
    from .simulator import SimulationResult

LN10 = 2.303


@dataclass
class CCTCurveSet:
    """Extracted `(time_s, temp_c)` geometry for one CCT diagram (Surface or Core)."""

    label: str
    cct: CCTParameters
    time_min_s: float
    time_max_s: float
    ac3_c: float
    ac1_c: float
    bs_c: float
    ms_c: float
    mf_c: float
    ms_end_time_s: float
    carbide_curve: tuple[np.ndarray, np.ndarray] | None = None
    ferrite_curve: tuple[np.ndarray, np.ndarray] | None = None
    pearlite_curve: tuple[np.ndarray, np.ndarray] | None = None
    pearlite_bs_shelf: tuple[np.ndarray, np.ndarray] | None = None
    bainite_curve: tuple[np.ndarray, np.ndarray] | None = None
    bainite_50_curve: tuple[np.ndarray, np.ndarray] | None = None
    bainite_finish_curve: tuple[np.ndarray, np.ndarray] | None = None
    pearlite_finish_curve: tuple[np.ndarray, np.ndarray] | None = None


@dataclass
class CCTDiagramData:
    """Complete CCT diagram data (uniform single-set or carburized dual Surface/Core + cooling curves)."""

    title: str
    time_min_s: float
    time_max_s: float
    temp_min_c: float
    temp_max_c: float
    surface: CCTCurveSet
    core: CCTCurveSet | None = None
    cooling_curves: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)


def _select_time_bounds(cct_list: list[CCTParameters]) -> tuple[float, float]:
    """
    Exact verbatim `CCTSCREE` `08E5:5B5C..5BBE`:
      If any proeutectoid/ferrite nose `<= 1.0 s` OR bainite nose `<= 1.0 s`,
      time axis spans `[0.1, 10000.0]` s (`log10` in `[-1, 4]`), else `[1.0, 100000.0]` s (`[0, 5]`).
    """
    for cct in cct_list:
        if cct.pro_nose_s <= 1.0 or cct.t_bain_nose_s <= 1.0:
            return 0.1, 10000.0
    return 1.0, 100000.0


def extract_cct_curves(
    cct: CCTParameters,
    label: str = "SURFACE",
    time_min_s: float | None = None,
    time_max_s: float | None = None,
) -> CCTCurveSet:
    """
    Extract exact verbatim `CCTSCREE` (`08E5:6D22..780A`) C-curves for a single `CCTParameters`.
    """
    if time_min_s is None or time_max_s is None:
        time_min_s, time_max_s = _select_time_bounds([cct])

    log_t_min = math.log10(time_min_s)
    log_t_max = math.log10(time_max_s)

    # 08E5:6DE3..6EE1: JBAIN1 boundaries for Pearlite/Bainite clip
    _, t_jb_0, T_jb_0 = _sb_jbain1(cct, 0.0, 0.0, solver_mode=2)
    _, t_jb_r23, T_jb_r23 = _sb_jbain1(cct, 0.0, cct.r23_pro_eq_pct, solver_mode=2)
    ms_end_t = min(time_max_s, max(time_min_s, cct.r22_bain_ms_t))

    def _build_parabolic_curve(
        t_nose: float, T_nose: float, u_start: float, u_step: float, T_clip_lo: float
    ) -> tuple[np.ndarray, np.ndarray] | None:
        if t_nose <= 0.0 or T_nose <= 0.0:
            return None
        log_tn = math.log(max(1e-6, t_nose)) / LN10
        ts, Ts = [], []
        u = u_start
        for _ in range(21):
            u -= u_step
            lt = (u * u) + log_tn
            T_val = T_nose + ((cct.ac3 - T_nose) * u) / 2.0
            if T_val > 950.0:
                continue
            if T_val < T_clip_lo:
                if ts:
                    # Clip endpoint at boundary T_clip_lo (08E5:75DD..7689)
                    ts.append(10.0 ** min(log_t_max, max(log_t_min, lt)))
                    Ts.append(T_clip_lo)
                break
            if log_t_min <= lt <= log_t_max:
                ts.append(10.0 ** lt)
                Ts.append(T_val)
        if len(ts) < 2:
            return None
        return np.asarray(ts, dtype=float), np.asarray(Ts, dtype=float)

    carbide_curve = None
    ferrite_curve = None
    if cct.r14_pro_flag > 0:
        # 08E5:709A..70BC: Carbide curve u_start=1.487, u_step=0.0707
        carbide_curve = _build_parabolic_curve(cct.t_carb_nose_s, cct.t_carb_nose_c, 1.487, 0.0707, T_jb_0)
    elif cct.r14_pro_flag < 0:
        # 08E5:70BF..70DC: Ferrite curve u_start=1.1, u_step=0.1
        ferrite_curve = _build_parabolic_curve(cct.t_ferr_nose_s, cct.t_ferr_nose_c, 1.1, 0.1, T_jb_0)

    # Pearlite start curve (loc_112 == 3, 08E5:710D..719F)
    pearlite_curve = _build_parabolic_curve(cct.t_pearl_nose_s, cct.t_pearl_nose_c, 1.1, 0.1, T_jb_r23)

    # Pearlite horizontal Bs shelf (08E5:752D..77D8)
    pearlite_bs_shelf = None
    log_tb = math.log(max(1e-6, cct.t_bain_nose_s)) / LN10
    shelf_t1 = min(time_max_s, 10.0 ** (log_tb + 1.0))
    if pearlite_curve is not None and shelf_t1 > pearlite_curve[0][-1]:
        pearlite_bs_shelf = (
            np.array([pearlite_curve[0][-1], shelf_t1], dtype=float),
            np.array([cct.bs, cct.bs], dtype=float),
        )

    # Bainite start curve (loc_112 == 4, 08E5:71A2..72CB)
    ts_b, Ts_b = [], []
    u = 1.1
    for idx in range(1, 22):
        u -= 0.1
        if idx <= 11:
            T_val = cct.b_nose_c + (cct.bs - cct.b_nose_c) * u
            lt = log_tb + (u ** 3)
        else:
            T_val = cct.b_nose_c + 2.0 * (cct.bs - cct.b_nose_c) * u
            lt = log_tb - (u ** 3)
        if T_val > 950.0:
            continue
        if T_val < cct.ms:
            ts_b.append(ms_end_t)
            Ts_b.append(cct.ms)
            break
        if log_t_min <= lt <= log_t_max:
            ts_b.append(10.0 ** lt)
            Ts_b.append(T_val)
    bainite_curve = (np.asarray(ts_b, dtype=float), np.asarray(Ts_b, dtype=float)) if len(ts_b) >= 2 else None

    # Additional engineering iso-transformation finish curves from SBJPEAR & JBAIN (100% finish)
    t_pf, T_pf = _sb_pear(cct, 100.0)
    pearlite_finish_curve = _build_parabolic_curve(t_pf, T_pf, 1.1, 0.1, cct.bs)

    pct_grid = np.linspace(0.0, 100.0, 41)
    jb_pts = [_sb_jbain(cct, float(p)) for p in pct_grid]
    bainite_finish_curve = (
        np.array([pt[0] for pt in jb_pts], dtype=float),
        np.array([pt[1] for pt in jb_pts], dtype=float),
    )

    return CCTCurveSet(
        label=label,
        cct=cct,
        time_min_s=time_min_s,
        time_max_s=time_max_s,
        ac3_c=cct.ac3,
        ac1_c=cct.ac1,
        bs_c=cct.bs,
        ms_c=cct.ms,
        mf_c=cct.mf,
        ms_end_time_s=ms_end_t,
        carbide_curve=carbide_curve,
        ferrite_curve=ferrite_curve,
        pearlite_curve=pearlite_curve,
        pearlite_bs_shelf=pearlite_bs_shelf,
        bainite_curve=bainite_curve,
        bainite_finish_curve=bainite_finish_curve,
        pearlite_finish_curve=pearlite_finish_curve,
    )


def build_cct_diagram(sim: SimulationResult, include_nodes: tuple[int, ...] = (1, 10, 20)) -> CCTDiagramData:
    """
    Build complete `CCTDiagramData` from a `SimulationResult`, automatically enabling dual
    Surface/Core mode when surface and core carbon differ (`08E5:65EC..666F`) and overlaying
    exact `JTCOOL`-shifted cooling curves (`08E5:A5F5..A9BC`).
    """
    is_dual = abs(sim.nodes[0].carbon - sim.nodes[-1].carbon) > 1e-4
    ccts = [sim.cct_surface, sim.cct_core] if is_dual else [sim.cct_surface]
    t_min, t_max = _select_time_bounds(ccts)

    surf_set = extract_cct_curves(sim.cct_surface, label="SURFACE", time_min_s=t_min, time_max_s=t_max)
    core_set = extract_cct_curves(sim.cct_core, label="CORE", time_min_s=t_min, time_max_s=t_max) if is_dual else None

    cooling_curves: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for node_1idx in include_nodes:
        idx = max(0, min(len(sim.nodes) - 1, node_1idx - 1))
        ac3_ref = sim.cct_core.ac3 if (is_dual and idx == len(sim.nodes) - 1) else sim.cct_surface.ac3
        # Exact JTCOOL Ac3-crossing time offset (08E5:A5F5..A9BC)
        _, log_ts, T_shift = compute_jtcool_curve(
            sim.heat.times_s, sim.heat.temps_c[:, idx], ac3_c=ac3_ref, log_t_min=math.log10(t_min)
        )
        t_shift = 10.0 ** log_ts
        mask = (t_shift >= t_min) & (t_shift <= t_max)
        lbl = "Surface (Node 1)" if idx == 0 else ("Core (Node 20)" if idx == 19 else f"Node {idx + 1}")
        cooling_curves[lbl] = (t_shift[mask], T_shift[mask])

    return CCTDiagramData(
        title=sim.title,
        time_min_s=t_min,
        time_max_s=t_max,
        temp_min_c=0.0,
        temp_max_c=1000.0,
        surface=surf_set,
        core=core_set,
        cooling_curves=cooling_curves,
    )
