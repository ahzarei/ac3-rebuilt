"""
Unified AC3 Simulator Pipeline (Verbatim Decompiled Engine).
Connects:
  1. Pre-flight setup: SINGLINIT (0000:8A46), GOSUB 1A8E (carbon/depth grid),
     GOSUB 515F (quench temp clamps & H_TBL zero-fill)
  2. CCT Parameters: CCTCTRL / JHISI (with BelowAc1Error abort 08E5:1891..18A7)
  3. Heat Transfer: CALC.AGIT + CALC.HT + CALC.K + CALC.HCP + JPRAT2 (Modes 1/2/3)
  4. Phase Integration: JAREA3 + SBJPEAR + JBAIN + JBAIN1
  5. As-Quenched & Tempered Hardness: PRGST7HD + RCREG
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np

from .data_loader import AC3Case, SteelComposition
from .carburizing import generate_ac3_carburized_profile
from .exceptions import BelowAc1Error
from .heat_transfer import HeatTransferResult, build_h_function, solve_heat_transfer
from .metallurgy import (
    CCTParameters,
    PhaseFractions,
    apply_undissolved_normalization,
    compute_cct_parameters,
    compute_node_phases,
    compute_undissolved_phases_and_cct,
    find_eutectoid_carbon_ac3,
)
from .hardness import compute_hardness_exact
from .qb_math import qb_round1
from .units import ddepth, dtemp, rcreg


@dataclass
class SimulationNodeResult:
    node: int
    depth_mm: float
    carbon: float
    phases: PhaseFractions
    asqu_hv: float
    asqu_rc: float
    tmpr_hv: float
    tmpr_rc: float


@dataclass
class SimulationResult:
    title: str
    cct_surface: CCTParameters
    cct_core: CCTParameters
    heat: HeatTransferResult
    nodes: list[SimulationNodeResult]
    is_metric_length: bool = True
    is_celsius: bool = True
    hardness_scale: str = "RC"
    quen_temps_c: np.ndarray | None = None
    phase_history: np.ndarray | None = None  # optional shape (54, 20, 6): [Fe3C, M, B, P, F, RA]

    @property
    def display_depths(self) -> np.ndarray:
        """Depths in active display unit (`DDEPTH`, 0000:8038..8083)."""
        return np.asarray([ddepth(n.depth_mm, self.is_metric_length) for n in self.nodes], dtype=float)

    @property
    def display_temps(self) -> np.ndarray:
        """Cooling temperatures in active display unit (`DTEMP`, 0000:84E0..8533)."""
        return np.asarray(dtemp(self.heat.temps_c, self.is_celsius), dtype=float)

    @property
    def display_quen_temps(self) -> np.ndarray:
        """Quenchant bath temperatures in active display unit (`DTEMP`, 0000:84E0..8533)."""
        base = self.quen_temps_c if self.quen_temps_c is not None else np.zeros(len(self.heat.times_s), dtype=float)
        return np.asarray(dtemp(base, self.is_celsius), dtype=float)

    @property
    def display_asqu(self) -> np.ndarray:
        """As-quenched hardness in active display scale (`RCREG`, 0000:899C..8A46)."""
        return np.asarray([rcreg(n.asqu_hv, self.hardness_scale) for n in self.nodes], dtype=float)

    @property
    def display_tmpr(self) -> np.ndarray:
        """Tempered hardness in active display scale (`RCREG`, 0000:899C..8A46)."""
        return np.asarray([rcreg(n.tmpr_hv, self.hardness_scale) for n in self.nodes], dtype=float)

    def to_prn_text(self) -> str:
        from .exporters import export_prn
        return export_prn(self)


def _apply_h_tbl_rules_515f(h_min: float, h_table_9: list[float]) -> list[float]:
    """
    Exact verbatim `GOSUB 0x515F` (`0000:51B3..5267`) H_TBL zero-fill rule:
      - If h[1] == 0: constant h = h[0] (fill h[1..9] = 0.0 -> calc_ht returns h[0])
      - Else: for i = 1..9, if h[i] == 0: h[i] = h[i - 1]
    """
    h_vals = [float(h_min)] + [float(x) for x in h_table_9[:9]]
    if len(h_vals) < 10:
        h_vals.extend([0.0] * (10 - len(h_vals)))
    if h_vals[1] == 0.0:
        return [h_vals[0]] + [0.0] * 9
    for i in range(1, 10):
        if h_vals[i] == 0.0:
            h_vals[i] = h_vals[i - 1]
    return h_vals


def _prepare_carbon_and_depth_grid(case: AC3Case) -> tuple[np.ndarray, np.ndarray]:
    """
    Exact verbatim `SINGLINIT` (`0000:8A46..8AA2`) + `GOSUB 0x1A8E` (`0000:1A8E..1C81`):
      1. SINGLINIT: if case_depth_mm <= 0.0, initialize all 20 nodes to comp.C.
      2. GOSUB 1A8E:
         - If custom_carbon_flag != 0 ([0x4ECC] != 0, e.g. CARB-CALC import): keep stored 20 (depth, %C).
         - Else if case_depth_mm == 0.0: uniform depths i * (DIAM / 38.0) and uniform comp.C.
         - Else (case_depth_mm > 0.0): regenerate exact 20-node profile via 1B4F..1C78.
    """
    if case.custom_carbon_flag != 0 and len(case.depths_mm) == 20 and len(case.carbon_profile) == 20:
        return np.asarray(case.depths_mm, dtype=float), np.asarray(case.carbon_profile, dtype=float)

    if case.case_depth_mm <= 0.0:
        depths = np.linspace(0.0, case.diameter / 2.0, 20)
        carbons = np.full(20, float(case.composition.C), dtype=float)
        return depths, carbons

    return generate_ac3_carburized_profile(
        c_core=float(case.composition.C),
        c_surface=float(case.c_surface),
        case_depth_mm=float(case.case_depth_mm),
        diameter_mm=float(case.diameter),
    )


def run_case(case: AC3Case, strict_f32: bool = False, record_history: bool = False) -> SimulationResult:
    # 1. GOSUB 515F (0000:515F..51AE): quench/ambient temp clamps & H_TBL zero-fill
    start_qt = float(case.start_quench_temp)
    end_qt = max(float(case.end_quench_temp), start_qt)  # 0000:515F..5184
    final_amb = min(float(case.final_ambient_temp), end_qt)  # 0000:5189..51AE

    h_vals = _apply_h_tbl_rules_515f(case.h_min, case.h_table)
    h_func = build_h_function(h_vals, agitation_cm_s=case.agitation)

    # 2. SINGLINIT (0000:8A46) + GOSUB 1A8E (0000:1A8E..1C81)
    depths_grid, c_profile = _prepare_carbon_and_depth_grid(case)

    # 3. CCTCTRL (08E5:1891..18A7): verify T_aus > Ac1 before heat transfer (raises BelowAc1Error)
    cct_surf = compute_cct_parameters(
        case.composition, case.aus_temp, case.aus_time, case.grain_size, carbon_override=float(c_profile[0])
    )
    if case.aus_temp <= cct_surf.ac1:
        raise BelowAc1Error(
            f"Austenitizing temp {case.aus_temp:.2f} C <= Ac1 {cct_surf.ac1:.2f} C (CCTCTRL 08E5:1891..18A7)"
        )
    cct_core = compute_cct_parameters(
        case.composition, case.aus_temp, case.aus_time, case.grain_size, carbon_override=float(c_profile[-1])
    )

    # 4. JPRAT2 Heat Transfer
    geometry = "flat" if case.geom_flag == -1 else "round"
    custom_depths = depths_grid if (case.case_depth_mm > 0.0 or case.custom_carbon_flag != 0) else None
    heat = solve_heat_transfer(
        T0=case.aus_temp,
        T_quench=start_qt,
        diameter_mm=case.diameter,
        geometry=geometry,
        h_func=h_func,
        comp=case.composition,
        solver_mode=case.accuracy_mode,
        depths_mm=custom_depths,
        end_quench_temp=end_qt,
        final_ambient_temp=final_amb,
        carbon_profile=c_profile,
        strict_f32=strict_f32,
    )

    # 5. Precompute eutectoid carbon once if any node has aus_temp < Ac3/Acm
    c_eut_cached: float | None = None

    cct_cache: dict[float, tuple[CCTParameters, SteelComposition, float, float]] = {}
    node_phases_raw: list[tuple[int, float, CCTParameters, PhaseFractions]] = []
    hist_all = np.zeros((len(heat.times_s), 20, 6), dtype=float) if record_history else None
    for i in range(20):
        c_node = round(float(c_profile[i]), 4)
        if c_node not in cct_cache:
            cct_tmp = compute_cct_parameters(
                case.composition, case.aus_temp, case.aus_time, case.grain_size, carbon_override=c_node
            )
            if case.aus_temp <= cct_tmp.ac1:
                raise BelowAc1Error(
                    f"Node {i+1}: austenitizing temp {case.aus_temp:.2f} C <= Ac1 {cct_tmp.ac1:.2f} C (08E5:1891..18A7)"
                )
            if case.aus_temp < cct_tmp.ac3:
                if c_eut_cached is None:
                    c_eut_cached = find_eutectoid_carbon_ac3(case.composition, case.aus_temp, case.aus_time)
                cct_cache[c_node] = compute_undissolved_phases_and_cct(
                    case.composition, case.aus_temp, case.aus_time, case.grain_size,
                    carbon_override=c_node, c_eut_override=c_eut_cached,
                )
            else:
                cct_cache[c_node] = (cct_tmp, case.composition, 0.0, 0.0)

        cct_i, comp_eff_i, fe3c_und_i, ferr_und_i = cct_cache[c_node]
        node_hist = np.zeros((len(heat.times_s), 6), dtype=float) if record_history else None
        # PRGST7HD:4D35..4E20, 589B, 6F21 operate on unrounded PH floats; round only for display.
        phases = compute_node_phases(
            comp=comp_eff_i,
            cct=cct_i,
            times_s=heat.times_s,
            temps_c=heat.temps_c[:, i],
            grain_size=case.grain_size,
            T_quench_c=start_qt,
            final_ambient_c=final_amb,
            carbon_override=c_node,
            solver_mode=case.accuracy_mode,
            round_output=False,
            strict_f32=strict_f32,
            history_out=node_hist,
        )
        phases = apply_undissolved_normalization(phases, fe3c_und_i, ferr_und_i, round_output=False)
        if hist_all is not None and node_hist is not None:
            if fe3c_und_i > 0.0 or ferr_und_i > 0.0:
                denom = 1.0 + (fe3c_und_i + ferr_und_i) / 100.0
                node_hist[:, 0] = (node_hist[:, 0] + fe3c_und_i) / denom
                node_hist[:, 1] /= denom
                node_hist[:, 2] /= denom
                node_hist[:, 3] /= denom
                node_hist[:, 4] = (node_hist[:, 4] + ferr_und_i) / denom
                node_hist[:, 5] /= denom
            hist_all[:, i, :] = node_hist
        node_phases_raw.append((i, c_node, cct_i, phases))

    # CCTCTRL:08F7..09C4 leaves global scalar Ms (0x4d28), Bn_temp (0x4cba), Tp_nose (0x4d34)
    # holding node 20's (core) GS-shifted, 0.8-clamped 3FB4 values (used by PRGST7HD:6BA7..6D72).
    core_c_key = round(float(c_profile[-1]), 4)
    core_cct_eff, core_comp_eff, _, _ = cct_cache[core_c_key]
    from .metallurgy import calc_grain_size_effective_carbon, cap_solubility_carbon
    c_core_raw = cap_solubility_carbon(core_comp_eff, float(c_profile[-1]), case.aus_temp)
    if case.aus_temp < core_cct_eff.ac3:
        c_eut_tmp = find_eutectoid_carbon_ac3(case.composition, case.aus_temp, case.aus_time) if c_eut_cached is None else c_eut_cached
        if c_core_raw > c_eut_tmp:
            frac_c = max(0.0, (case.aus_temp - core_cct_eff.ac1) / max(1e-6, core_cct_eff.ac3 - core_cct_eff.ac1))
            c_core_raw = c_eut_tmp + (c_core_raw - c_eut_tmp) * frac_c
    c_core_gs = min(0.8, calc_grain_size_effective_carbon(c_core_raw, case.grain_size))
    cct_core_global = compute_cct_parameters(
        core_comp_eff, case.aus_temp, case.aus_time, grain_size=7.0, carbon_override=c_core_gs
    )

    # PRGST7HD:4B16..4B33 leaves [0x4dbc] = 20 when case_depth != 0 else 1;
    # hardness loop (6134, 6182, 6D59) never updates [0x4dbc], so it reads CCT([0x4dbc], 1..2).
    cct_4dbc = core_cct_eff if case.case_depth_mm != 0.0 else cct_surf

    node_results: list[SimulationNodeResult] = []
    for i, c_node, cct_i, phases in node_phases_raw:
        asqu_hv, asqu_rc, tmpr_hv, tmpr_rc = compute_hardness_exact(
            comp=case.composition,
            cct=cct_i,
            phases=phases,
            vr_700_c_per_hr=float(heat.cooling_rate_700[i]),
            aus_temp_c=case.aus_temp,
            quench_temp_c=start_qt,
            temper_temp_c=case.temper_temp,
            temper_time_min=case.temper_time,
            temper_factor=case.temper_factor,
            carbon_override=c_node,
            global_ms_c=cct_core_global.ms,
            global_bn_c=cct_core_global.b_nose_c,
            global_tp_c=cct_core_global.t_pearl_nose_c,
            global_ac3_c=cct_4dbc.ac3,
            global_ac1_c=cct_4dbc.ac1,
            strict_f32=strict_f32,
        )
        phases_disp = PhaseFractions(
            fe3c=qb_round1(phases.fe3c),
            martensite=qb_round1(phases.martensite),
            bainite=qb_round1(phases.bainite),
            pearlite=qb_round1(phases.pearlite),
            ferrite=qb_round1(phases.ferrite),
            austenite=qb_round1(phases.austenite),
        )
        node_results.append(SimulationNodeResult(
            node=i + 1,
            depth_mm=float(heat.depths_mm[i]),
            carbon=c_node,
            phases=phases_disp,
            asqu_hv=asqu_hv,
            asqu_rc=asqu_rc,
            tmpr_hv=tmpr_hv,
            tmpr_rc=tmpr_rc,
        ))

    quen_temps_c = heat.quen_temps_c
    return SimulationResult(
        title=case.title,
        cct_surface=cct_surf,
        cct_core=cct_core,
        heat=heat,
        nodes=node_results,
        is_metric_length=case.is_metric_length,
        is_celsius=case.is_celsius,
        hardness_scale=case.hardness_scale,
        quen_temps_c=quen_temps_c,
        phase_history=hist_all,
    )


def run_simulation(
    comp: SteelComposition,
    quenchant_h10: list[float],
    diameter_mm: float = 20.0,
    geometry: str = "round",
    aus_temp_c: float = 860.0,
    aus_time_min: float = 60.0,
    quench_temp_c: float = 25.0,
    end_quench_temp_c: float | None = None,
    final_ambient_temp_c: float | None = None,
    agitation_cm_s: float = 0.0,
    grain_size: float = 7.0,
    temper_temp_c: float = 21.0,
    temper_time_min: float = 1.0,
    temper_factor: float = 1.0,
    carbon_profile: list[float] | None = None,
    depths_mm: list[float] | None = None,
    c_surface: float | None = None,
    case_depth_mm: float = 0.0,
    title: str = "SIM",
    solver_mode: int = 2,
    is_metric_length: bool = True,
    is_celsius: bool = True,
    hardness_scale: str = "RC",
    strict_f32: bool = False,
    record_history: bool = False,
) -> SimulationResult:
    """Convenience API to run a simulation directly from parameters (no .AC3 file needed)."""
    custom_flag = 0
    is_non_uniform = False
    eff_c_surf = float(comp.C)
    eff_case_depth = 0.0

    if c_surface is not None and case_depth_mm > 0.0:
        d_arr, c_arr = generate_ac3_carburized_profile(comp.C, c_surface, case_depth_mm, diameter_mm)
        depths_list = list(d_arr)
        carbon_list = list(c_arr)
        eff_c_surf = float(c_surface)
        eff_case_depth = float(case_depth_mm)
        is_non_uniform = True
    elif carbon_profile is not None:
        depths_list = list(depths_mm) if depths_mm is not None else list(np.linspace(0.0, diameter_mm / 2.0, 20))
        carbon_list = list(carbon_profile)
        eff_c_surf = float(carbon_list[0])
        is_non_uniform = True
        custom_flag = -1
    else:
        depths_list = list(depths_mm) if depths_mm is not None else list(np.linspace(0.0, diameter_mm / 2.0, 20))
        carbon_list = [comp.C] * 20

    end_qt = float(quench_temp_c) if end_quench_temp_c is None else float(end_quench_temp_c)
    final_amb = float(quench_temp_c) if final_ambient_temp_c is None else float(final_ambient_temp_c)

    case = AC3Case(
        version="1.2",
        temper_factor=float(temper_factor),
        geom_flag=-1 if geometry == "flat" else 0,
        end_quench_temp=end_qt,
        accuracy_mode=int(solver_mode),
        quench_source="LIBRARY",
        h_table=list(quenchant_h10[1:10]),
        is_metric_length=is_metric_length,
        is_celsius=is_celsius,
        hardness_scale=hardness_scale,
        c_surface=eff_c_surf,
        case_depth_mm=eff_case_depth,
        aus_time_line3=aus_time_min,
        diameter=diameter_mm,
        matl_source="LIBRARY",
        matl_name=comp.name,
        composition=comp,
        grain_size=grain_size,
        carbon_mode="NON-UNIFORM" if is_non_uniform else "UNIFORM",
        start_quench_temp=float(quench_temp_c),
        final_ambient_temp=final_amb,
        aus_temp=aus_temp_c,
        aus_time=aus_time_min,
        hrd_scale_max_1=983.0,
        hrd_scale_max_2=983.0,
        carb_scale_max=1.5,
        title=title,
        quenchant_name="CUSTOM",
        h_min=float(quenchant_h10[0]),
        agitation=agitation_cm_s,
        temper_temp=temper_temp_c,
        temper_time=temper_time_min,
        custom_carbon_flag=custom_flag,
        depths_mm=depths_list,
        carbon_profile=carbon_list,
    )
    return run_case(case, strict_f32=strict_f32, record_history=record_history)
