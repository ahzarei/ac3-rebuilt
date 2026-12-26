"""
FastAPI backend for the MMI AC3 v1.2 interactive Web GUI.

Zero external build step or CDN dependencies — serves static HTML/CSS/JS
directly from `ac3_engine/gui/static/` and exposes JSON/file endpoints over
the verified `ac3_engine` Python simulation engine.
"""
from __future__ import annotations

import io
import socket
import tempfile
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg", force=False)
import matplotlib.pyplot as plt
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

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
    export_pdf,
    export_prn,
    export_tmp,
    export_xlsx,
    simulation_to_dict,
    simulation_to_json,
)
from ..plotting import (
    plot_cct_diagram,
    plot_cooling_curves,
    plot_dashboard_4panel,
    plot_hardness_profile,
    plot_microstructure_profile,
    plot_quenchant_ht,
)
from ..simulator import SimulationResult, run_case
from ..sweep import sweep_1d, sweep_2d
from ..units import ddepth, dtemp, rcreg
from ..validation import VALIDATION_BOUNDS, validate_case

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="MMI AC3 v1.2 GUI", version="1.0.0")
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# Lazy-loaded libraries (read-only after load)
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


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------
class CompositionIn(BaseModel):
    name: str = "CUSTOM"
    C: float = 0.40
    Mn: float = 0.85
    Ni: float = 0.0
    Cr: float = 0.95
    Mo: float = 0.20
    Si: float = 0.22
    V: float = 0.0
    Cu: float = 0.0
    Al_W: float = 0.0
    P: float = 0.0


class CasePayload(BaseModel):
    title: str = "4140 Oil Quench"
    composition: CompositionIn = Field(default_factory=CompositionIn)
    grain_size: float = 7.0
    geometry: str = "round"  # "round" | "flat"
    diameter_mm: float = 25.0
    quenchant_name: str = "OIL"
    h_values: list[float] = Field(
        default_factory=lambda: [0.0002, 0.0002, 0.0020, 0.0050, 0.0080, 0.0080, 0.0060, 0.0040, 0.0030, 0.0020]
    )
    agitation_cm_s: float = 0.0
    start_quench_temp_c: float = 25.0
    end_quench_temp_c: float = 25.0
    final_ambient_temp_c: float = 25.0
    aus_temp_c: float = 860.0
    aus_time_min: float = 60.0
    temper_temp_c: float = 400.0
    temper_time_min: float = 60.0
    temper_factor: float = 1.0
    accuracy_mode: int = 2
    # Carburizing
    carburizing_enabled: bool = False
    c_surface: float = 0.90
    case_depth_mm: float = 0.0
    custom_carbon_flag: int = 0
    depths_mm: list[float] = Field(default_factory=list)
    carbon_profile: list[float] = Field(default_factory=list)
    # Display units
    is_metric_length: bool = True
    is_celsius: bool = True
    hardness_scale: str = "RC"
    # Optional history recording for 54-step phase animation
    record_history: bool = True


class CarbPreviewIn(BaseModel):
    c_core: float
    c_surface: float
    case_depth_mm: float
    diameter_mm: float


class Sweep1DIn(BaseModel):
    case: CasePayload
    param_name: str
    start: float
    end: float
    steps: int = 9
    metric: str = "core_asqu_rc"


class Sweep2DIn(BaseModel):
    case: CasePayload
    param_x: str
    x_start: float
    x_end: float
    x_steps: int = 6
    param_y: str
    y_start: float
    y_end: float
    y_steps: int = 6
    metric: str = "core_asqu_rc"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _payload_to_ac3case(p: CasePayload) -> AC3Case:
    c = SteelComposition(
        name=p.composition.name.strip() or "CUSTOM",
        C=float(p.composition.C),
        Mn=float(p.composition.Mn),
        Ni=float(p.composition.Ni),
        Cr=float(p.composition.Cr),
        Mo=float(p.composition.Mo),
        Si=float(p.composition.Si),
        V=float(p.composition.V),
        Cu=float(p.composition.Cu),
        Al_W=float(p.composition.Al_W),
        P=float(p.composition.P),
    )
    h10 = [float(x) for x in p.h_values[:10]]
    while len(h10) < 10:
        h10.append(h10[-1] if h10 else 0.0)

    is_carb = bool(p.carburizing_enabled and p.case_depth_mm > 0.0)
    if p.custom_carbon_flag != 0 and len(p.depths_mm) == 20 and len(p.carbon_profile) == 20:
        depths = [float(x) for x in p.depths_mm]
        carbons = [float(x) for x in p.carbon_profile]
        eff_csurf = float(carbons[0])
        eff_depth = float(p.case_depth_mm)
        carb_mode = "NON-UNIFORM"
        custom_flag = p.custom_carbon_flag
    elif is_carb:
        d_arr, c_arr = generate_ac3_carburized_profile(c.C, float(p.c_surface), float(p.case_depth_mm), float(p.diameter_mm))
        depths = [float(x) for x in d_arr]
        carbons = [float(x) for x in c_arr]
        eff_csurf = float(p.c_surface)
        eff_depth = float(p.case_depth_mm)
        carb_mode = "NON-UNIFORM"
        custom_flag = 0
    else:
        depths = [float(x) for x in np.linspace(0.0, float(p.diameter_mm) / 2.0, 20)]
        carbons = [float(c.C)] * 20
        eff_csurf = float(c.C)
        eff_depth = 0.0
        carb_mode = "UNIFORM"
        custom_flag = 0

    return AC3Case(
        version="1.2",
        temper_factor=float(p.temper_factor),
        geom_flag=-1 if p.geometry.lower() == "flat" else 0,
        end_quench_temp=float(p.end_quench_temp_c),
        accuracy_mode=int(p.accuracy_mode),
        quench_source="LIBRARY" if p.quenchant_name in _get_quenchants() else "MANUAL",
        h_table=h10[1:10],
        is_metric_length=bool(p.is_metric_length),
        is_celsius=bool(p.is_celsius),
        hardness_scale=(p.hardness_scale or "RC").strip().upper(),
        c_surface=eff_csurf,
        case_depth_mm=eff_depth,
        aus_time_line3=float(p.aus_time_min),
        diameter=float(p.diameter_mm),
        matl_source="LIBRARY" if c.name in _get_steels() else "MANUAL",
        matl_name=c.name,
        composition=c,
        grain_size=float(p.grain_size),
        carbon_mode=carb_mode,
        start_quench_temp=float(p.start_quench_temp_c),
        final_ambient_temp=float(p.final_ambient_temp_c),
        aus_temp=float(p.aus_temp_c),
        aus_time=float(p.aus_time_min),
        hrd_scale_max_1=983.0,
        hrd_scale_max_2=983.0,
        carb_scale_max=1.5,
        title=p.title.strip() or "AC3 SIM",
        quenchant_name=p.quenchant_name.strip() or "CUSTOM",
        h_min=h10[0],
        agitation=float(p.agitation_cm_s),
        temper_temp=float(p.temper_temp_c),
        temper_time=float(p.temper_time_min),
        custom_carbon_flag=custom_flag,
        depths_mm=depths,
        carbon_profile=carbons,
    )


def _ac3case_to_payload(case: AC3Case) -> dict[str, Any]:
    c = case.composition
    return {
        "title": case.title,
        "composition": {
            "name": c.name,
            "C": c.C,
            "Mn": c.Mn,
            "Ni": c.Ni,
            "Cr": c.Cr,
            "Mo": c.Mo,
            "Si": c.Si,
            "V": c.V,
            "Cu": c.Cu,
            "Al_W": c.Al_W,
            "P": c.P,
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

    # Add display-unit arrays for convenience
    for node_d, node_obj in zip(d["nodes"], sim.nodes):
        node_d["asqu_display"] = round(float(rcreg(node_obj.asqu_hv, hs)), 2)
        node_d["tmpr_display"] = round(float(rcreg(node_obj.tmpr_hv, hs)), 2)
        node_d["depth_display"] = round(float(ddepth(node_obj.depth_mm, sim.is_metric_length)), 4)

    # CCT curve geometry (exact AC3.EXE CCTSCREE)
    cct_data = build_cct_diagram(sim)
    d["cct_diagram"] = {
        "time_min_s": cct_data.time_min_s,
        "time_max_s": cct_data.time_max_s,
        "temp_min_c": cct_data.temp_min_c,
        "temp_max_c": cct_data.temp_max_c,
        "surface": _cct_set_to_dict(cct_data.surface),
        "core": _cct_set_to_dict(cct_data.core) if cct_data.core is not None else None,
        "cooling_curves": {
            k: _curve_to_list(v) for k, v in cct_data.cooling_curves.items()
        },
    }

    # Include phase_history if recorded (shape: 54 x 20 x 6 -> [Fe3C, M, B, P, F, RA])
    if sim.phase_history is not None:
        d["phase_history"] = np.round(sim.phase_history, 2).tolist()
    else:
        d["phase_history"] = None

    # Compute effective case depths (at 50 HRC and 0.40% C)
    ecd_50 = None
    for i in range(len(sim.nodes) - 1):
        h0, h1 = sim.nodes[i].asqu_rc, sim.nodes[i + 1].asqu_rc
        if (h0 >= 50.0 and h1 < 50.0):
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


def _run_from_payload(p: CasePayload) -> tuple[SimulationResult, AC3Case, list[str]]:
    case = _payload_to_ac3case(p)
    warnings = validate_case(case)
    sim = run_case(case, record_history=p.record_history)
    return sim, case, warnings


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/")
def index():
    idx = STATIC_DIR / "index.html"
    if not idx.exists():
        raise HTTPException(status_code=404, detail="Static UI files not found")
    return FileResponse(str(idx))


@app.get("/api/meta")
def get_meta():
    steels = _get_steels()
    quenchants = _get_quenchants()
    default_case = None
    default_path = DATA_DIR / "Default.ac3"
    if default_path.exists():
        try:
            default_case = _ac3case_to_payload(load_ac3_case(default_path))
        except Exception:
            default_case = None

    return {
        "version": "1.0.0",
        "steels": [
            {
                "name": s.name,
                "C": s.C,
                "Mn": s.Mn,
                "Ni": s.Ni,
                "Cr": s.Cr,
                "Mo": s.Mo,
                "Si": s.Si,
                "V": s.V,
                "Cu": s.Cu,
                "Al_W": s.Al_W,
                "P": s.P,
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


@app.post("/api/simulate")
def simulate(payload: CasePayload):
    try:
        sim, case, warnings = _run_from_payload(payload)
        return _build_sim_response(sim, case, warnings)
    except BelowAc1Error as exc:
        return JSONResponse(status_code=400, content={"error": str(exc), "kind": "below_ac1"})
    except AC3Error as exc:
        return JSONResponse(status_code=400, content={"error": str(exc), "kind": "ac3_error"})
    except Exception as exc:
        return JSONResponse(status_code=500, content={"error": f"Simulation error: {exc}", "kind": "internal"})


@app.post("/api/carburize/preview")
def carburize_preview(body: CarbPreviewIn):
    try:
        depths, carbons = generate_ac3_carburized_profile(
            c_core=body.c_core,
            c_surface=body.c_surface,
            case_depth_mm=body.case_depth_mm,
            diameter_mm=body.diameter_mm,
        )
        return {
            "depths_mm": [round(float(x), 4) for x in depths],
            "carbon_profile": [round(float(x), 4) for x in carbons],
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


def _base_kwargs_from_payload(p: CasePayload) -> tuple[SteelComposition, list[float], dict[str, Any]]:
    c = SteelComposition(**p.composition.model_dump())
    h10 = [float(x) for x in p.h_values[:10]]
    while len(h10) < 10:
        h10.append(h10[-1] if h10 else 0.0)
    kw: dict[str, Any] = {
        "diameter_mm": float(p.diameter_mm),
        "geometry": "flat" if p.geometry.lower() == "flat" else "round",
        "aus_temp_c": float(p.aus_temp_c),
        "aus_time_min": float(p.aus_time_min),
        "quench_temp_c": float(p.start_quench_temp_c),
        "end_quench_temp_c": float(p.end_quench_temp_c),
        "final_ambient_temp_c": float(p.final_ambient_temp_c),
        "agitation_cm_s": float(p.agitation_cm_s),
        "grain_size": float(p.grain_size),
        "temper_temp_c": float(p.temper_temp_c),
        "temper_time_min": float(p.temper_time_min),
        "temper_factor": float(p.temper_factor),
        "solver_mode": int(p.accuracy_mode),
        "hardness_scale": p.hardness_scale,
        "title": p.title,
    }
    if p.carburizing_enabled and p.case_depth_mm > 0.0:
        kw["c_surface"] = float(p.c_surface)
        kw["case_depth_mm"] = float(p.case_depth_mm)
    return c, h10, kw


@app.post("/api/sweep/1d")
def run_sweep_1d(body: Sweep1DIn):
    try:
        steps = max(2, min(40, int(body.steps)))
        values = np.linspace(body.start, body.end, steps).tolist()
        comp, h10, kw = _base_kwargs_from_payload(body.case)
        kw.pop(body.param_name, None)
        res = sweep_1d(comp, h10, body.param_name, values, max_workers=4, **kw)
        metrics_data = {}
        for key in (
            body.metric,
            "surf_asqu_rc", "core_asqu_rc", "surf_tmpr_rc", "core_tmpr_rc",
            "surf_martensite", "core_martensite", "core_bainite", "core_pearlite", "core_ferrite",
        ):
            metrics_data[key] = [round(float(v), 3) for v in res.extract_metric(key)]
        return {
            "param_name": body.param_name,
            "values": [round(float(v), 4) for v in res.param_values],
            "primary_metric": body.metric,
            "series": metrics_data,
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.post("/api/sweep/2d")
def run_sweep_2d(body: Sweep2DIn):
    try:
        xs = max(2, min(14, int(body.x_steps)))
        ys = max(2, min(14, int(body.y_steps)))
        vals_x = np.linspace(body.x_start, body.x_end, xs).tolist()
        vals_y = np.linspace(body.y_start, body.y_end, ys).tolist()
        comp, h10, kw = _base_kwargs_from_payload(body.case)
        kw.pop(body.param_x, None)
        kw.pop(body.param_y, None)
        res = sweep_2d(comp, h10, body.param_x, vals_x, body.param_y, vals_y, max_workers=4, **kw)
        grid = res.extract_grid(body.metric)
        return {
            "param_x": body.param_x,
            "values_x": [round(float(v), 4) for v in res.values_x],
            "param_y": body.param_y,
            "values_y": [round(float(v), 4) for v in res.values_y],
            "metric": body.metric,
            "grid": np.round(grid, 3).tolist(),
        }
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})


@app.post("/api/case/parse")
async def parse_case_file(file: UploadFile = File(...)):
    raw = await file.read()
    with tempfile.NamedTemporaryFile(suffix=".AC3", delete=False) as tf:
        tf.write(raw)
        tmp_path = Path(tf.name)
    try:
        case = load_ac3_case(tmp_path)
        return _ac3case_to_payload(case)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    finally:
        tmp_path.unlink(missing_ok=True)


@app.post("/api/case/save")
def save_case_file(payload: CasePayload):
    case = _payload_to_ac3case(payload)
    with tempfile.NamedTemporaryFile(suffix=".AC3", delete=False) as tf:
        tmp_path = Path(tf.name)
    try:
        save_ac3_case(case, tmp_path)
        content = tmp_path.read_bytes()
    finally:
        tmp_path.unlink(missing_ok=True)
    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (case.title or "case"))[:40]
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}.AC3"'},
    )


@app.post("/api/export/{fmt}")
def export_result(fmt: str, payload: CasePayload):
    fmt = fmt.lower().strip()
    try:
        sim, case, _ = _run_from_payload(payload)
    except Exception as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})

    safe_name = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in (case.title or "ac3_result"))[:40]

    if fmt == "prn":
        return Response(
            content=export_prn(sim).encode("ascii", errors="replace"),
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.PRN"'},
        )
    if fmt == "tmp":
        return Response(
            content=export_tmp(sim).encode("ascii", errors="replace"),
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.TMP"'},
        )
    if fmt == "json":
        return Response(
            content=simulation_to_json(sim).encode("utf-8"),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.json"'},
        )
    if fmt == "csv_nodes":
        return Response(
            content=export_csv_nodes(sim).encode("utf-8"),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_nodes.csv"'},
        )
    if fmt == "csv_cooling":
        return Response(
            content=export_csv_cooling(sim).encode("utf-8"),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_cooling.csv"'},
        )
    if fmt == "xlsx":
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tf:
            tmp_path = Path(tf.name)
        try:
            export_xlsx(sim, tmp_path)
            data = tmp_path.read_bytes()
        finally:
            tmp_path.unlink(missing_ok=True)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}.xlsx"'},
        )
    if fmt == "pdf":
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tmp_path = Path(tf.name)
        try:
            export_pdf(sim, tmp_path, theme="publication")
            data = tmp_path.read_bytes()
        finally:
            tmp_path.unlink(missing_ok=True)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_report.pdf"'},
        )
    if fmt in ("png_dashboard", "png_cct", "png_hardness", "png_microstructure", "png_cooling"):
        fn_map = {
            "png_dashboard": lambda: plot_dashboard_4panel(sim, theme="publication"),
            "png_cct": lambda: plot_cct_diagram(sim, theme="publication", is_celsius=sim.is_celsius),
            "png_hardness": lambda: plot_hardness_profile(sim, theme="publication"),
            "png_microstructure": lambda: plot_microstructure_profile(sim, theme="publication"),
            "png_cooling": lambda: plot_cooling_curves(sim, theme="publication"),
        }
        fig = fn_map[fmt]()
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=180, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        return StreamingResponse(
            buf,
            media_type="image/png",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_{fmt}.png"'},
        )

    raise HTTPException(status_code=400, detail=f"Unsupported export format: {fmt}")


# ---------------------------------------------------------------------------
# Launcher
# ---------------------------------------------------------------------------
def _pick_free_port(preferred: int = 8033) -> int:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", preferred))
            return preferred
    except OSError:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return int(s.getsockname()[1])


def launch(host: str = "127.0.0.1", port: int = 8033, open_browser: bool = True) -> None:
    import uvicorn

    chosen_port = _pick_free_port(port) if port != 0 else _pick_free_port(0)
    url = f"http://{host}:{chosen_port}"
    print(f"MMI AC3 v1.2 Web GUI running at {url}")
    print("Press Ctrl+C to stop.")

    if open_browser:
        def _open():
            time.sleep(0.8)
            webbrowser.open(url)
        threading.Thread(target=_open, daemon=True).start()

    uvicorn.run(app, host=host, port=chosen_port, log_level="warning")
