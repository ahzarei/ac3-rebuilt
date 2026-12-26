"""
Pure-Python / NumPy-only API bridge for running MMI AC3 v1.2 inside Pyodide (WebAssembly)
on static hosts like GitHub Pages — mirrors `server.py` JSON contracts with zero FastAPI/SciPy/Matplotlib deps.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from .. import DATA_DIR
from ..carburizing import generate_ac3_carburized_profile
from ..cct_diagram import CCTCurveSet, build_cct_diagram
from ..data_loader import (
    AC3Case,
    SteelComposition,
    load_ac3_case,
    load_matldata,
    load_qudata,
    save_ac3_case,
)
from ..exceptions import AC3Error, BelowAc1Error
from ..exporters import (
    export_csv_cooling,
    export_csv_nodes,
    export_prn,
    export_tmp,
    simulation_to_dict,
    simulation_to_json,
)
from ..simulator import SimulationResult, run_case
from ..sweep import sweep_1d, sweep_2d
from ..units import ddepth, rcreg
from ..validation import VALIDATION_BOUNDS, validate_case

_STEELS: dict[str, SteelComposition] | None = None
_QUENCHANTS = None


def _get_steels() -> dict[str, SteelComposition]:
    global _STEELS
    if _STEELS is None:
        _STEELS = load_matldata(DATA_DIR / "MATLDATA.LIB")
    return _STEELS


def _get_quenchants():
    global _QUENCHANTS
    if _QUENCHANTS is None:
        _QUENCHANTS = load_qudata(DATA_DIR / "QUDATA.LIB")
    return _QUENCHANTS


def _ac3case_to_payload(case: AC3Case) -> dict[str, Any]:
    c = case.composition
    return {
        "title": case.title,
        "composition": {
            "name": c.name,
            "C": c.C, "Mn": c.Mn, "Ni": c.Ni, "Cr": c.Cr, "Mo": c.Mo,
            "Si": c.Si, "V": c.V, "Cu": c.Cu, "Al_W": c.Al_W, "P": c.P,
        },
        "grain_size": case.grain_size,
        "geometry": "flat" if case.geom_flag == -1 else "round",
        "diameter_mm": case.diameter,
        "quenchant_name": case.quenchant_name,
        "h_values": [case.h_min] + list(case.h_table[:9]),
        "agitation_cm_s": case.agitation,
        "start_quench_temp_c": case.start_quench_temp,
        "end_quench_temp_c": case.end_quench_temp,
        "final_ambient_temp_c": case.final_ambient_temp,
        "aus_temp_c": case.aus_temp,
        "aus_time_min": case.aus_time,
        "temper_temp_c": case.temper_temp,
        "temper_time_min": case.temper_time,
        "temper_factor": case.temper_factor,
        "accuracy_mode": case.accuracy_mode,
        "carburizing_enabled": case.case_depth_mm > 0.0 or case.custom_carbon_flag != 0,
        "c_surface": case.c_surface,
        "case_depth_mm": case.case_depth_mm,
        "custom_carbon_flag": case.custom_carbon_flag,
        "depths_mm": list(case.depths_mm),
        "carbon_profile": list(case.carbon_profile),
        "is_metric_length": case.is_metric_length,
        "is_celsius": case.is_celsius,
        "hardness_scale": case.hardness_scale,
    }


def _payload_to_ac3case(p: dict[str, Any]) -> AC3Case:
    cd = p.get("composition", {})
    c = SteelComposition(
        name=str(cd.get("name", "CUSTOM")).strip() or "CUSTOM",
        C=float(cd.get("C", 0.4)),
        Mn=float(cd.get("Mn", 0.85)),
        Ni=float(cd.get("Ni", 0.0)),
        Cr=float(cd.get("Cr", 0.95)),
        Mo=float(cd.get("Mo", 0.2)),
        Si=float(cd.get("Si", 0.22)),
        V=float(cd.get("V", 0.0)),
        Cu=float(cd.get("Cu", 0.0)),
        Al_W=float(cd.get("Al_W", 0.0)),
        P=float(cd.get("P", 0.0)),
    )
    h10 = [float(x) for x in list(p.get("h_values", []))[:10]]
    while len(h10) < 10:
        h10.append(h10[-1] if h10 else 0.0)

    diam = float(p.get("diameter_mm", 25.0))
    case_depth = float(p.get("case_depth_mm", 0.0))
    c_surf = float(p.get("c_surface", 0.90))
    custom_flag_in = int(p.get("custom_carbon_flag", 0))
    depths_in = list(p.get("depths_mm", []))
    carbons_in = list(p.get("carbon_profile", []))
    is_carb = bool(p.get("carburizing_enabled", False) and case_depth > 0.0)

    if custom_flag_in != 0 and len(depths_in) == 20 and len(carbons_in) == 20:
        depths = [float(x) for x in depths_in]
        carbons = [float(x) for x in carbons_in]
        eff_csurf = float(carbons[0])
        eff_depth = case_depth
        carb_mode = "NON-UNIFORM"
        custom_flag = custom_flag_in
    elif is_carb:
        d_arr, c_arr = generate_ac3_carburized_profile(c.C, c_surf, case_depth, diam)
        depths = [float(x) for x in d_arr]
        carbons = [float(x) for x in c_arr]
        eff_csurf = c_surf
        eff_depth = case_depth
        carb_mode = "NON-UNIFORM"
        custom_flag = 0
    else:
        depths = [float(x) for x in np.linspace(0.0, diam / 2.0, 20)]
        carbons = [float(c.C)] * 20
        eff_csurf = float(c.C)
        eff_depth = 0.0
        carb_mode = "UNIFORM"
        custom_flag = 0

    q_name = str(p.get("quenchant_name", "OIL")).strip() or "CUSTOM"
    return AC3Case(
        version="1.2",
        temper_factor=float(p.get("temper_factor", 1.0)),
        geom_flag=-1 if str(p.get("geometry", "round")).lower() == "flat" else 0,
        end_quench_temp=float(p.get("end_quench_temp_c", 25.0)),
        accuracy_mode=int(p.get("accuracy_mode", 2)),
        quench_source="LIBRARY" if q_name in _get_quenchants() else "MANUAL",
        h_table=h10[1:10],
        is_metric_length=bool(p.get("is_metric_length", True)),
        is_celsius=bool(p.get("is_celsius", True)),
        hardness_scale=str(p.get("hardness_scale", "RC")).strip().upper(),
        c_surface=eff_csurf,
        case_depth_mm=eff_depth,
        aus_time_line3=float(p.get("aus_time_min", 60.0)),
        diameter=diam,
        matl_source="LIBRARY" if c.name in _get_steels() else "MANUAL",
        matl_name=c.name,
        composition=c,
        grain_size=float(p.get("grain_size", 7.0)),
        carbon_mode=carb_mode,
        start_quench_temp=float(p.get("start_quench_temp_c", 25.0)),
        final_ambient_temp=float(p.get("final_ambient_temp_c", 25.0)),
        aus_temp=float(p.get("aus_temp_c", 860.0)),
        aus_time=float(p.get("aus_time_min", 60.0)),
        hrd_scale_max_1=983.0,
        hrd_scale_max_2=983.0,
        carb_scale_max=1.5,
        title=str(p.get("title", "AC3 SIM")).strip() or "AC3 SIM",
        quenchant_name=q_name,
        h_min=h10[0],
        agitation=float(p.get("agitation_cm_s", 0.0)),
        temper_temp=float(p.get("temper_temp_c", 400.0)),
        temper_time=float(p.get("temper_time_min", 60.0)),
        custom_carbon_flag=custom_flag,
        depths_mm=depths,
        carbon_profile=carbons,
    )


def _curve_to_list(curve: tuple[np.ndarray, np.ndarray] | None) -> list[list[float]] | None:
    if curve is None:
        return None
    ts, Ts = curve
    if len(ts) == 0:
        return None
    return [[round(float(t), 5), round(float(T), 3)] for t, T in zip(ts, Ts)]


def _cct_set_to_dict(cs: CCTCurveSet) -> dict[str, Any]:
    return {
        "label": cs.label,
        "time_min_s": cs.time_min_s,
        "time_max_s": cs.time_max_s,
        "ac3_c": round(float(cs.ac3_c), 2),
        "ac1_c": round(float(cs.ac1_c), 2),
        "bs_c": round(float(cs.bs_c), 2),
        "ms_c": round(float(cs.ms_c), 2),
        "mf_c": round(float(cs.mf_c), 2),
        "ms_end_time_s": round(float(cs.ms_end_time_s), 4),
        "carbide": _curve_to_list(cs.carbide_curve),
        "ferrite": _curve_to_list(cs.ferrite_curve),
        "pearlite": _curve_to_list(cs.pearlite_curve),
        "pearlite_bs_shelf": _curve_to_list(cs.pearlite_bs_shelf),
        "bainite": _curve_to_list(cs.bainite_curve),
        "bainite_50": _curve_to_list(cs.bainite_50_curve),
        "bainite_finish": _curve_to_list(cs.bainite_finish_curve),
        "pearlite_finish": _curve_to_list(cs.pearlite_finish_curve),
    }


def _build_sim_response(sim: SimulationResult, case: AC3Case, warnings: list[str]) -> dict[str, Any]:
    d = simulation_to_dict(sim)
    hs = (sim.hardness_scale or "RC").strip().upper()
    for node_d, node_obj in zip(d["nodes"], sim.nodes):
        node_d["asqu_display"] = round(float(rcreg(node_obj.asqu_hv, hs)), 2)
        node_d["tmpr_display"] = round(float(rcreg(node_obj.tmpr_hv, hs)), 2)
        node_d["depth_display"] = round(float(ddepth(node_obj.depth_mm, sim.is_metric_length)), 4)

    cct_data = build_cct_diagram(sim)
    d["cct_diagram"] = {
        "time_min_s": cct_data.time_min_s,
        "time_max_s": cct_data.time_max_s,
        "temp_min_c": cct_data.temp_min_c,
        "temp_max_c": cct_data.temp_max_c,
        "surface": _cct_set_to_dict(cct_data.surface),
        "core": _cct_set_to_dict(cct_data.core) if cct_data.core is not None else None,
        "cooling_curves": {k: _curve_to_list(v) for k, v in cct_data.cooling_curves.items()},
    }
    d["phase_history"] = np.round(sim.phase_history, 2).tolist() if sim.phase_history is not None else None

    ecd_50 = None
    for i in range(len(sim.nodes) - 1):
        h0, h1 = sim.nodes[i].asqu_rc, sim.nodes[i + 1].asqu_rc
        if h0 >= 50.0 and h1 < 50.0:
            frac = (50.0 - h0) / (h1 - h0)
            ecd_50 = round(float(sim.nodes[i].depth_mm + frac * (sim.nodes[i + 1].depth_mm - sim.nodes[i].depth_mm)), 3)
            break

    d["summary"] = {
        "ecd_50hrc_mm": ecd_50,
        "h_values": [case.h_min] + list(case.h_table[:9]),
        "cooling_rate_700": [round(float(x), 2) for x in sim.heat.cooling_rate_700],
        "diameter_mm": case.diameter,
        "geometry": "flat" if case.geom_flag == -1 else "round",
        "is_carburized": bool(case.case_depth_mm > 0.0 or case.custom_carbon_flag != 0),
        "warnings": warnings,
    }
    d["prn_preview"] = export_prn(sim)
    return d


def _base_kwargs_from_payload(p: dict[str, Any]) -> tuple[SteelComposition, list[float], dict[str, Any]]:
    case = _payload_to_ac3case(p)
    h10 = [case.h_min] + list(case.h_table[:9])
    kw: dict[str, Any] = {
        "diameter_mm": case.diameter,
        "geometry": "flat" if case.geom_flag == -1 else "round",
        "aus_temp_c": case.aus_temp,
        "aus_time_min": case.aus_time,
        "quench_temp_c": case.start_quench_temp,
        "end_quench_temp_c": case.end_quench_temp,
        "final_ambient_temp_c": case.final_ambient_temp,
        "agitation_cm_s": case.agitation,
        "grain_size": case.grain_size,
        "temper_temp_c": case.temper_temp,
        "temper_time_min": case.temper_time,
        "temper_factor": case.temper_factor,
        "solver_mode": case.accuracy_mode,
        "hardness_scale": case.hardness_scale,
        "title": case.title,
    }
    if case.case_depth_mm > 0.0:
        kw["c_surface"] = case.c_surface
        kw["case_depth_mm"] = case.case_depth_mm
    return case.composition, h10, kw


# ---------------------------------------------------------------------------
# JSON RPC Entry Points for Pyodide Worker
# ---------------------------------------------------------------------------
def handle_rpc(method: str, payload_json: str = "{}") -> str:
    try:
        body = json.loads(payload_json) if payload_json else {}
        if method == "meta":
            steels = _get_steels()
            quenchants = _get_quenchants()
            default_case = None
            dp = DATA_DIR / "Default.ac3"
            if dp.exists():
                try:
                    default_case = _ac3case_to_payload(load_ac3_case(dp))
                except Exception:
                    default_case = None
            out = {
                "version": "1.0.0",
                "runtime": "pyodide",
                "steels": [
                    {
                        "name": s.name, "C": s.C, "Mn": s.Mn, "Ni": s.Ni, "Cr": s.Cr,
                        "Mo": s.Mo, "Si": s.Si, "V": s.V, "Cu": s.Cu, "Al_W": s.Al_W, "P": s.P,
                    }
                    for s in sorted(steels.values(), key=lambda x: x.name)
                ],
                "quenchants": [
                    {"name": q.name, "h_values": list(q.h_values)}
                    for q in sorted(quenchants.values(), key=lambda x: x.name)
                ],
                "bounds": VALIDATION_BOUNDS,
                "sweep_params": [
                    {"id": "diameter_mm", "label": "Diameter / Thickness (mm)", "group": "Process"},
                    {"id": "agitation_cm_s", "label": "Agitation (cm/s)", "group": "Process"},
                    {"id": "aus_temp_c", "label": "Austenitizing Temp (°C)", "group": "Process"},
                    {"id": "aus_time_min", "label": "Austenitizing Time (min)", "group": "Process"},
                    {"id": "grain_size", "label": "ASTM Grain Size", "group": "Process"},
                    {"id": "quench_temp_c", "label": "Quench Bath Temp (°C)", "group": "Process"},
                    {"id": "temper_temp_c", "label": "Tempering Temp (°C)", "group": "Process"},
                    {"id": "temper_time_min", "label": "Tempering Time (min)", "group": "Process"},
                    {"id": "temper_factor", "label": "Tempering Factor", "group": "Process"},
                    {"id": "c_surface", "label": "Surface Carbon (%)", "group": "Carburizing"},
                    {"id": "case_depth_mm", "label": "Case Depth (mm)", "group": "Carburizing"},
                    {"id": "C", "label": "Carbon C (%)", "group": "Composition"},
                    {"id": "Mn", "label": "Manganese Mn (%)", "group": "Composition"},
                    {"id": "Ni", "label": "Nickel Ni (%)", "group": "Composition"},
                    {"id": "Cr", "label": "Chromium Cr (%)", "group": "Composition"},
                    {"id": "Mo", "label": "Molybdenum Mo (%)", "group": "Composition"},
                    {"id": "Si", "label": "Silicon Si (%)", "group": "Composition"},
                    {"id": "V", "label": "Vanadium V (%)", "group": "Composition"},
                    {"id": "Cu", "label": "Copper Cu (%)", "group": "Composition"},
                ],
                "sweep_metrics": [
                    {"id": "surf_asqu_rc", "label": "Surface As-Quenched (HRC)"},
                    {"id": "core_asqu_rc", "label": "Core As-Quenched (HRC)"},
                    {"id": "surf_tmpr_rc", "label": "Surface Tempered (HRC)"},
                    {"id": "core_tmpr_rc", "label": "Core Tempered (HRC)"},
                    {"id": "surf_asqu_hv", "label": "Surface As-Quenched (HV)"},
                    {"id": "core_asqu_hv", "label": "Core As-Quenched (HV)"},
                    {"id": "surf_martensite", "label": "Surface Martensite (%)"},
                    {"id": "core_martensite", "label": "Core Martensite (%)"},
                    {"id": "surf_bainite", "label": "Surface Bainite (%)"},
                    {"id": "core_bainite", "label": "Core Bainite (%)"},
                    {"id": "surf_pearlite", "label": "Surface Pearlite (%)"},
                    {"id": "core_pearlite", "label": "Core Pearlite (%)"},
                    {"id": "surf_ferrite", "label": "Surface Ferrite (%)"},
                    {"id": "core_ferrite", "label": "Core Ferrite (%)"},
                    {"id": "surf_austenite", "label": "Surface Retained Austenite (%)"},
                    {"id": "core_austenite", "label": "Core Retained Austenite (%)"},
                ],
                "default_case": default_case,
            }
            return json.dumps({"ok": True, "data": out})

        if method == "simulate":
            case = _payload_to_ac3case(body)
            warnings = validate_case(case)
            sim = run_case(case, record_history=bool(body.get("record_history", True)))
            return json.dumps({"ok": True, "data": _build_sim_response(sim, case, warnings)})

        if method == "carburize_preview":
            depths, carbons = generate_ac3_carburized_profile(
                c_core=float(body["c_core"]),
                c_surface=float(body["c_surface"]),
                case_depth_mm=float(body["case_depth_mm"]),
                diameter_mm=float(body["diameter_mm"]),
            )
            return json.dumps({
                "ok": True,
                "data": {
                    "depths_mm": [round(float(x), 4) for x in depths],
                    "carbon_profile": [round(float(x), 4) for x in carbons],
                },
            })

        if method == "sweep_1d":
            steps = max(2, min(40, int(body["steps"])))
            values = np.linspace(float(body["start"]), float(body["end"]), steps).tolist()
            comp, h10, kw = _base_kwargs_from_payload(body["case"])
            pname = str(body["param_name"])
            metric = str(body["metric"])
            kw.pop(pname, None)
            res = sweep_1d(comp, h10, pname, values, max_workers=1, **kw)
            series = {
                key: [round(float(v), 3) for v in res.extract_metric(key)]
                for key in (
                    metric,
                    "surf_asqu_rc", "core_asqu_rc", "surf_tmpr_rc", "core_tmpr_rc",
                    "surf_martensite", "core_martensite", "core_bainite", "core_pearlite", "core_ferrite",
                )
            }
            return json.dumps({
                "ok": True,
                "data": {
                    "param_name": pname,
                    "values": [round(float(v), 4) for v in res.param_values],
                    "primary_metric": metric,
                    "series": series,
                },
            })

        if method == "sweep_2d":
            xs = max(2, min(14, int(body["x_steps"])))
            ys = max(2, min(14, int(body["y_steps"])))
            vx = np.linspace(float(body["x_start"]), float(body["x_end"]), xs).tolist()
            vy = np.linspace(float(body["y_start"]), float(body["y_end"]), ys).tolist()
            comp, h10, kw = _base_kwargs_from_payload(body["case"])
            px, py, metric = str(body["param_x"]), str(body["param_y"]), str(body["metric"])
            kw.pop(px, None)
            kw.pop(py, None)
            res = sweep_2d(comp, h10, px, vx, py, vy, max_workers=1, **kw)
            grid = res.extract_grid(metric)
            return json.dumps({
                "ok": True,
                "data": {
                    "param_x": px,
                    "values_x": [round(float(v), 4) for v in res.values_x],
                    "param_y": py,
                    "values_y": [round(float(v), 4) for v in res.values_y],
                    "metric": metric,
                    "grid": np.round(grid, 3).tolist(),
                },
            })

        if method == "parse_case":
            with tempfile.NamedTemporaryFile(suffix=".AC3", delete=False) as tf:
                tf.write(str(body.get("text", "")).encode("ascii", errors="ignore"))
                tmp = Path(tf.name)
            try:
                case = load_ac3_case(tmp)
                return json.dumps({"ok": True, "data": _ac3case_to_payload(case)})
            finally:
                tmp.unlink(missing_ok=True)

        if method == "save_case":
            case = _payload_to_ac3case(body)
            with tempfile.NamedTemporaryFile(suffix=".AC3", delete=False) as tf:
                tmp = Path(tf.name)
            try:
                save_ac3_case(case, tmp)
                text = tmp.read_text(encoding="ascii", errors="replace")
            finally:
                tmp.unlink(missing_ok=True)
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (case.title or "case"))[:40]
            return json.dumps({"ok": True, "data": {"filename": f"{safe}.AC3", "content": text, "mime": "text/plain"}})

        if method == "export":
            fmt = str(body.get("fmt", "prn")).lower()
            case = _payload_to_ac3case(body["case"])
            sim = run_case(case, record_history=False)
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (case.title or "ac3_result"))[:40]
            if fmt == "prn":
                return json.dumps({"ok": True, "data": {"filename": f"{safe}.PRN", "content": export_prn(sim), "mime": "text/plain"}})
            if fmt == "tmp":
                return json.dumps({"ok": True, "data": {"filename": f"{safe}.TMP", "content": export_tmp(sim), "mime": "text/plain"}})
            if fmt == "csv_nodes":
                return json.dumps({"ok": True, "data": {"filename": f"{safe}_nodes.csv", "content": export_csv_nodes(sim), "mime": "text/csv"}})
            if fmt == "csv_cooling":
                return json.dumps({"ok": True, "data": {"filename": f"{safe}_cooling.csv", "content": export_csv_cooling(sim), "mime": "text/csv"}})
            if fmt == "json":
                return json.dumps({"ok": True, "data": {"filename": f"{safe}.json", "content": simulation_to_json(sim), "mime": "application/json"}})
            return json.dumps({"ok": False, "error": f"Format '{fmt}' requires local Python/FastAPI server."})

        return json.dumps({"ok": False, "error": f"Unknown RPC method: {method}"})
    except BelowAc1Error as exc:
        return json.dumps({"ok": False, "error": str(exc)})
    except AC3Error as exc:
        return json.dumps({"ok": False, "error": str(exc)})
    except Exception as exc:
        return json.dumps({"ok": False, "error": f"Simulation error: {exc}"})
