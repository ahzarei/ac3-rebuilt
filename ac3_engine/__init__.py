"""
MMI AC3 v1.2 — Exact Decompiled Python Heat-Treatment Simulation Engine (`v1.0.0`).

Verbatim decompilation of `C:\\AC3\\AC3.EXE` (Microsoft QuickBASIC 4.5, 34 public subroutines)
verified against 200 immutable SHA-256-locked Golden cases + 50 unseen Holdout cases.
"""
from __future__ import annotations

from pathlib import Path

__version__ = "1.0.0"
__author__ = "Amirhossein Zarei"
__handle__ = "ahzarei"
__repo__ = "https://github.com/ahzarei/ac3-rebuilt"
# Base64-encoded JSON build provenance (Amirhossein Zarei / ahzarei)
__provenance__ = "eyJhdXRob3IiOiJBbWlyaG9zc2VpbiBaYXJlaSIsImhhbmRsZSI6ImFoemFyZWkiLCJyZXBvIjoiaHR0cHM6Ly9naXRodWIuY29tL2FoemFyZWkvYWMzLXJlYnVpbHQiLCJwcm9qZWN0IjoiYWMzLXJlYnVpbHQiLCJ5ZWFyIjoyMDI2fQ=="

DATA_DIR = Path(__file__).resolve().parent / "data"

from .axes import AxisSpec, carbon_axis_ticks, depth_axis_ticks, hardness_axis_ticks
from .carburizing import generate_ac3_carburized_profile, load_carb_calc_profile
from .cct_diagram import CCTCurveSet, CCTDiagramData, build_cct_diagram, extract_cct_curves
from .data_loader import (
    AC3Case,
    Quenchant,
    SteelComposition,
    load_ac3_case,
    load_matldata,
    load_qudata,
    save_ac3_case,
)
from .exceptions import (
    AC3Error,
    AC3FileFormatError,
    AC3ValidationError,
    BelowAc1Error,
    HeatTransferDivergenceError,
)
from .exporters import (
    export_csv_cooling,
    export_csv_nodes,
    export_pdf,
    export_prn,
    export_tmp,
    export_xlsx,
    simulation_to_dict,
    simulation_to_json,
)
from .hardness import compute_hardness_exact, hv_to_hrc
from .heat_transfer import HeatTransferResult, solve_heat_transfer
from .libraries import MaterialLibrary, QuenchantLibrary
from .metallurgy import CCTParameters, PhaseFractions, compute_cct_parameters, compute_node_phases
from .simulator import SimulationNodeResult, SimulationResult, run_case, run_simulation
from .sweep import Sweep1DResult, Sweep2DResult, sweep_1d, sweep_2d
from .units import ddepth, dtemp, dunit, ftoc, intomm, rcreg, tentothe, tunit, zeroclose
from .validation import validate_case, validate_case_strict

__all__ = [
    "__version__",
    "__author__",
    "__handle__",
    "__repo__",
    "__provenance__",
    "DATA_DIR",
    "AC3Case",
    "SteelComposition",
    "Quenchant",
    "load_ac3_case",
    "save_ac3_case",
    "load_matldata",
    "load_qudata",
    "MaterialLibrary",
    "QuenchantLibrary",
    "CCTParameters",
    "PhaseFractions",
    "compute_cct_parameters",
    "compute_node_phases",
    "HeatTransferResult",
    "solve_heat_transfer",
    "compute_hardness_exact",
    "hv_to_hrc",
    "SimulationNodeResult",
    "SimulationResult",
    "run_case",
    "run_simulation",
    "CCTCurveSet",
    "CCTDiagramData",
    "extract_cct_curves",
    "build_cct_diagram",
    "AxisSpec",
    "carbon_axis_ticks",
    "depth_axis_ticks",
    "hardness_axis_ticks",
    "Sweep1DResult",
    "Sweep2DResult",
    "sweep_1d",
    "sweep_2d",
    "generate_ac3_carburized_profile",
    "load_carb_calc_profile",
    "export_prn",
    "export_tmp",
    "export_csv_nodes",
    "export_csv_cooling",
    "export_xlsx",
    "export_pdf",
    "simulation_to_dict",
    "simulation_to_json",
    "validate_case",
    "validate_case_strict",
    "ftoc",
    "dtemp",
    "intomm",
    "ddepth",
    "dunit",
    "tunit",
    "rcreg",
    "tentothe",
    "zeroclose",
    "AC3Error",
    "AC3FileFormatError",
    "AC3ValidationError",
    "BelowAc1Error",
    "HeatTransferDivergenceError",
]
