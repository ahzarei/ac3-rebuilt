"""
Build and lock the 200-Case Immutable Golden Benchmark Suite directly from AC3.EXE.

  - 100 Structured / Boundary-Targeted Cases (`S001..S100`):
      Covers all shipped .AC3 files, every piecewise C/alloy/Si/Mo/GS/dT branch,
      all 9 quenchants, accuracy modes 1/2/3, round/flat, agitation, variable bath
      & cryo (CURRENT.AMB), carburized/decarburized profiles, tempering/factor/dRA,
      Imperial/HV units, and below-Ac1 abort.
  - 100 Seeded-Random Differential Fuzz Cases (`R001..R100`, seed=20261225):
      Draws diverse combinations across all 173 steels in MATLDATA.LIB and random
      valid chemistries/processes to catch hidden interactions and prevent overfitting.

All 200 cases are executed through real `AC3.EXE` via parallel headless DOSBox
workers, saved under `tests/golden/cases/` and `tests/golden/outputs/`, and locked
with SHA-256 hashes in `tests/golden/manifest.json`.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.carburizing import generate_ac3_carburized_profile
from ac3_engine.data_loader import SteelComposition, load_matldata, load_qudata
from tools.ac3_oracle import DEFAULT_AC3_DIR, run_ac3_batch


GOLDEN_DIR = ROOT / "tests" / "golden"
CASES_DIR = GOLDEN_DIR / "cases"
OUTPUTS_DIR = GOLDEN_DIR / "outputs"
MANIFEST_PATH = GOLDEN_DIR / "manifest.json"
RANDOM_SEED = 20261225


def _fmt_num(x: float) -> str:
    if abs(x - round(x)) < 1e-9:
        return str(int(round(x)))
    return f"{x:.6g}"


def write_ac3_file(
    path: Path,
    *,
    title: str,
    comp: SteelComposition,
    h10: list[float],
    quenchant_name: str = "CUSTOM",
    quench_source: str = "LIBRARY",
    matl_source: str = "LIBRARY",
    geometry: str = "round",
    diameter_mm: float = 20.0,
    aus_temp_c: float = 860.0,
    aus_time_min: float = 60.0,
    grain_size: float = 7.0,
    start_quench_temp_c: float = 25.0,
    end_quench_temp_c: float | None = None,
    final_ambient_c: float | None = None,
    agitation_cm_s: float = 0.0,
    temper_temp_c: float = 21.0,
    temper_time_min: float = 1.0,
    temper_factor: float = 1.0,
    accuracy_mode: int = 2,
    is_metric_length: bool = True,
    is_celsius: bool = True,
    hardness_scale: str = "RC",
    c_surface: float | None = None,
    case_depth_mm: float = 0.0,
    custom_depths_mm: list[float] | None = None,
    custom_carbon: list[float] | None = None,
    hrd_scale_max_hv: float = 983.0,
    carb_scale_max: float = 1.5,
) -> None:
    """Write a byte-authentic AC3 v1.2 `.AC3` input file matching 3A.OBJ loader 0000:2B3C."""
    if end_quench_temp_c is None:
        end_quench_temp_c = start_quench_temp_c
    if final_ambient_c is None:
        final_ambient_c = end_quench_temp_c

    geom_flag = -1 if geometry.lower() == "flat" else 0
    len_flag = -1 if is_metric_length else 0
    temp_flag = -1 if is_celsius else 0

    if custom_depths_mm is not None and custom_carbon is not None:
        carbon_mode = "NON-UNIFORM"
        surf_c = float(custom_carbon[0])
        depths = [float(d) for d in custom_depths_mm]
        carbons = [float(c) for c in custom_carbon]
    elif c_surface is not None and case_depth_mm > 0.0:
        carbon_mode = "NON-UNIFORM"
        surf_c = float(c_surface)
        d_arr, c_arr = generate_ac3_carburized_profile(comp.C, c_surface, case_depth_mm, diameter_mm)
        depths = [float(x) for x in d_arr]
        carbons = [float(x) for x in c_arr]
    else:
        carbon_mode = "UNIFORM"
        surf_c = comp.C
        step = (diameter_mm / 2.0) / 19.0
        depths = [i * step for i in range(20)]
        carbons = [comp.C for _ in range(20)]

    matl_padded = comp.name.strip()[:7].rjust(7)
    quench_padded = quenchant_name.strip()[:7].rjust(7)
    title_clean = title[:32]
    p_val = getattr(comp, "P", getattr(comp, "B", 0.0))

    lines = [
        '"1.2"',
        f'{_fmt_num(temper_factor)},{geom_flag},{_fmt_num(end_quench_temp_c)},{accuracy_mode},"{quench_source}"',
        ",".join(_fmt_num(v) for v in h10[1:10]),
        (
            f'{len_flag},{temp_flag},"{hardness_scale}",{_fmt_num(surf_c)},{_fmt_num(case_depth_mm)},'
            f'{_fmt_num(aus_time_min)},{_fmt_num(diameter_mm)},"{matl_source}","{matl_padded}"'
        ),
        ",".join(
            _fmt_num(v)
            for v in [
                comp.C, comp.Mn, comp.Ni, comp.Cr, comp.Mo,
                comp.Si, comp.V, comp.Cu, comp.Al_W, p_val, grain_size,
            ]
        ),
        (
            f'"{carbon_mode}",{_fmt_num(start_quench_temp_c)},{_fmt_num(final_ambient_c)},'
            f'{_fmt_num(aus_temp_c)},{_fmt_num(aus_time_min)},{_fmt_num(hrd_scale_max_hv)},'
            f'{_fmt_num(hrd_scale_max_hv)},{_fmt_num(carb_scale_max)}'
        ),
        (
            f'"{title_clean}","{quench_padded}",{_fmt_num(h10[0])},{_fmt_num(agitation_cm_s)},'
            f'{_fmt_num(temper_temp_c)},{_fmt_num(temper_time_min)}'
        ),
        "0,0,0",
    ]
    for d, c in zip(depths, carbons):
        lines.append(f"{_fmt_num(d)},{_fmt_num(c)}")

    path.write_bytes(("\r\n".join(lines) + "\r\n").encode("ascii"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_all_200_cases(ac3_dir: Path = DEFAULT_AC3_DIR) -> list[dict[str, Any]]:
    # Clean old .AC3/.PRN files cleanly (avoid rmdir PermissionError on Windows Desktop)
    CASES_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    for old_f in CASES_DIR.glob("*.AC3"):
        old_f.unlink()
    for old_f in OUTPUTS_DIR.glob("*.PRN"):
        old_f.unlink()

    steels = load_matldata(ac3_dir / "MATLDATA.LIB")
    qu = load_qudata(ac3_dir / "QUDATA.LIB")
    qu_names = list(qu.keys())
    steel_names = list(steels.keys())

    s4140 = steels["4140"]
    s4130 = steels["4130"]
    s4340 = steels["4340"]
    s1070 = steels["1070"]
    s5015 = steels["5015"]
    s8620 = steels["8620"]
    s9260 = steels["9260"]
    s52100 = steels.get("52100", SteelComposition("52100", 1.04, 0.35, 0.05, 1.45, 0.03, 0.25))
    s1095 = steels.get("1095", SteelComposition("1095", 0.95, 0.40, 0.05, 0.05, 0.02, 0.20))

    registry: list[dict[str, Any]] = []
    s_idx = 0

    def next_s_id(tag: str) -> str:
        nonlocal s_idx
        s_idx += 1
        return f"S{s_idx:03d}_{tag}"

    def add_shipped(tag: str, src_name: str, group: str, desc: str):
        cid = next_s_id(tag)
        shutil.copy2(ac3_dir / src_name, CASES_DIR / f"{cid}.AC3")
        registry.append({
            "id": cid, "split": "structured", "group": group,
            "description": desc, "expected_abort": False, "source": src_name,
        })

    def add_s(tag: str, group: str, desc: str, expected_abort: bool = False, **kwargs):
        cid = next_s_id(tag)
        write_ac3_file(CASES_DIR / f"{cid}.AC3", **kwargs)
        registry.append({
            "id": cid, "split": "structured", "group": group,
            "description": desc, "expected_abort": expected_abort, "source": "structured",
        })

    # =========================================================================
    # GROUP A: 9 Shipped Official Cases (S001..S009)
    # =========================================================================
    add_shipped("EN15",     "EN15.AC3",       "A_shipped", "Official EN15 Mode-3 OIL tempered 176.67C/60m")
    add_shipped("E15_1000", "E15_1000.AC3",   "A_shipped", "Official E15_1000 Mode-3 h=0.0239 untempered")
    add_shipped("CONV1000", "CONV1000.AC3",   "A_shipped", "Official CONV1000 Mode-3 h=0.023884 tempered")
    add_shipped("DEFAULT",  "Default.ac3",    "A_shipped", "Official Default Mode-2 4130 OIL 20mm")
    add_shipped("DEFBAK",   "Defaultbak.ac3", "A_shipped", "Official Defaultbak Mode-2 EN15 h=0.0239")
    add_shipped("A508",     "A508.AC3",       "A_shipped", "Official A508 Mode-2 FLAT 6mm Aus=905C/15m")
    add_shipped("E15_SEGR", "E15_SEGR.AC3",   "A_shipped", "Official EN15 Mode-2 Segerberg h(T) curve")
    add_shipped("XC80H333", "XC80H333.AC3",   "A_shipped", "Official XC80 Mode-2 hypereutectoid C=0.82")
    # Mode-2 version of E15_UQH0 (same Unique Ho h(T) curve, fast Mode-2)
    h_uqh0 = [0.0005, 0.0014, 0.0032, 0.0092, 0.0234, 0.0415, 0.0500, 0.0296, 0.0092, 0.0009]
    s_en15 = SteelComposition("EN15", 0.37, 1.44, 0.16, 0.16, 0.11, 0.20, 0, 0, 0, 0.02)
    add_s(
        "UQH0_M2", "A_shipped", "EN15 with Unique Ho non-monotonic h(T) curve (Mode-2)",
        title="EN15 UNIQUE HO MODE-2", comp=s_en15, h10=h_uqh0, quenchant_name="UNIQUEH",
        aus_temp_c=843.3, accuracy_mode=2,
    )

    # =========================================================================
    # GROUP B: Carbon Piecewise Boundaries (S010..S025 — 16 cases)
    # =========================================================================
    c_grid = [0.10, 0.20, 0.25, 0.28, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.90, 1.15]
    for c_val in c_grid:
        q_pick = "WATER" if c_val <= 0.35 else "OIL"
        t_aus = 920.0 if c_val <= 0.20 else (900.0 if c_val >= 1.0 else 860.0)
        comp_c = SteelComposition(f"C{int(round(c_val*100)):03d}", c_val, 0.80, 0.10, 0.25, 0.05, 0.22)
        add_s(
            f"C{int(round(c_val*100)):03d}", "B_carbon_bounds",
            f"Carbon boundary C={c_val:.2f}% ({q_pick}, Aus={t_aus:.0f}C)",
            title=f"CARBON BOUND C={c_val:.2f}", comp=comp_c, h10=qu[q_pick].h_values,
            quenchant_name=q_pick, matl_source="CUSTOM", aus_temp_c=t_aus,
            temper_temp_c=350.0 if c_val in (0.45, 0.70, 0.90, 1.15) else 21.0,
            temper_time_min=60.0 if c_val in (0.45, 0.70, 0.90, 1.15) else 1.0,
        )

    # =========================================================================
    # GROUP C: Alloy & JHISI Thresholds (S026..S039 — 14 cases)
    # =========================================================================
    add_s(
        "SI044", "C_alloy_bounds", "Just below JHISI trigger Si=0.44% at C=0.40%",
        title="SI=0.44 BELOW JHISI", comp=SteelComposition("SI044", 0.40, 0.85, 0.10, 0.15, 0.05, 0.44),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", aus_temp_c=870.0,
    )
    add_s(
        "SI046", "C_alloy_bounds", "Just above JHISI trigger Si=0.46% at C=0.40%",
        title="SI=0.46 INSIDE JHISI", comp=SteelComposition("SI046", 0.40, 0.85, 0.10, 0.15, 0.05, 0.46),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", aus_temp_c=870.0,
    )
    add_s(
        "HISI_C25", "C_alloy_bounds", "JHISI lower C boundary C=0.25%, Si=1.60%",
        title="JHISI C=0.25 SI=1.6", comp=SteelComposition("HISI25", 0.25, 0.90, 0.20, 0.30, 0.10, 1.60),
        h10=qu["WATER"].h_values, quenchant_name="WATER", matl_source="CUSTOM", aus_temp_c=880.0,
    )
    add_s(
        "HISI_C45", "C_alloy_bounds", "JHISI mid-range C=0.45%, Si=1.80% tempered 400C",
        title="JHISI C=0.45 SI=1.8", comp=SteelComposition("HISI45", 0.45, 0.85, 0.10, 0.15, 0.05, 1.80),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", aus_temp_c=880.0,
        temper_temp_c=400.0, temper_time_min=60.0,
    )
    add_s(
        "HISI_C55", "C_alloy_bounds", "JHISI upper C boundary C=0.55%, Si=1.90%",
        title="JHISI C=0.55 SI=1.9", comp=SteelComposition("HISI55", 0.55, 0.80, 0.15, 0.20, 0.10, 1.90),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", aus_temp_c=880.0,
    )
    add_s(
        "9260_OIL", "C_alloy_bounds", "AISI 9260 (C=0.60, Si=2.00) just above JHISI C=0.55",
        title="AISI 9260 OIL 20mm", comp=s9260, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=880.0, temper_temp_c=400.0, temper_time_min=60.0,
    )
    add_s(
        "CR_HI", "C_alloy_bounds", "Cr > 1.0 alloy threshold (Cr=1.40, C=0.42)",
        title="CR=1.40 THRESHOLD", comp=SteelComposition("CR140", 0.42, 0.70, 0.10, 1.40, 0.10, 0.25),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", diameter_mm=40.0, aus_temp_c=860.0,
    )
    add_s(
        "MO_HI", "C_alloy_bounds", "Mo > 1.0 alloy threshold (Mo=1.15, C=0.35)",
        title="MO=1.15 THRESHOLD", comp=SteelComposition("MO115", 0.35, 0.70, 0.10, 0.50, 1.15, 0.25),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", diameter_mm=40.0, aus_temp_c=880.0,
        temper_temp_c=550.0, temper_time_min=60.0,
    )
    add_s(
        "NI_HI", "C_alloy_bounds", "Ni > 1.0 & Ni^2 terms (Ni=3.20, C=0.30)",
        title="NI=3.20 THRESHOLD", comp=SteelComposition("NI320", 0.30, 0.60, 3.20, 0.80, 0.20, 0.25),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", diameter_mm=50.0, aus_temp_c=850.0,
    )
    add_s(
        "1340_MN", "C_alloy_bounds", "High-Mn AISI 1340 OIL 25mm",
        title="AISI 1340 OIL 25mm", comp=steels["1340"], h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=25.0, aus_temp_c=850.0,
    )
    add_s(
        "4340_50", "C_alloy_bounds", "Ni-Cr-Mo 4340 OIL 50mm tempered 450C/120m",
        title="4340 OIL 50mm TMPR 450C", comp=s4340, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=50.0, aus_temp_c=850.0, temper_temp_c=450.0, temper_time_min=120.0,
    )
    add_s(
        "52100_O", "C_alloy_bounds", "Hypereutectoid 52100 OIL 20mm tempered 200C/60m",
        title="52100 OIL 20mm TMPR 200C", comp=s52100, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=860.0, temper_temp_c=200.0, temper_time_min=60.0,
    )
    add_s(
        "6150_V", "C_alloy_bounds", "Cr-V AISI 6150 OIL 25mm",
        title="AISI 6150 OIL 25mm", comp=steels["6150"], h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=25.0, aus_temp_c=860.0,
    )
    add_s(
        "4140_PV", "C_alloy_bounds", "4140 with V=0.25, Cu=0.40, Al=0.10, P=0.08",
        title="4140 V/CU/AL/P TEST",
        comp=SteelComposition("4140PV", s4140.C, s4140.Mn, s4140.Ni, s4140.Cr, s4140.Mo, s4140.Si, 0.25, 0.40, 0.10, 0.08),
        h10=qu["OIL"].h_values, quenchant_name="OIL", matl_source="CUSTOM", diameter_mm=30.0, aus_temp_c=860.0,
        temper_temp_c=400.0, temper_time_min=60.0,
    )

    # =========================================================================
    # GROUP D: Austenitizing Temp/Time & ASTM Grain Size (S040..S049 — 10 cases)
    # =========================================================================
    add_s(
        "AUS_DT30", "D_aust_gs", "Low superheat dT = T_aus - Ac3 < 50C (1095 at 830C)",
        title="1095 LOW SUPERHEAT 830C", comp=s1095, h10=qu["WATER"].h_values, quenchant_name="WATER",
        aus_temp_c=830.0,
    )
    add_s(
        "AUS_DT75", "D_aust_gs", "Mid superheat 50 < dT < 100C (1095 at 880C)",
        title="1095 MID SUPERHEAT 880C", comp=s1095, h10=qu["WATER"].h_values, quenchant_name="WATER",
        aus_temp_c=880.0,
    )
    add_s(
        "AUS_1050", "D_aust_gs", "High austenitizing 1050C (solubility cap & dT > 100C, 52100)",
        title="52100 HIGH AUS 1050C", comp=s52100, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=1050.0,
    )
    add_s(
        "INC_HYPO", "D_aust_gs", "Incomplete austenitizing hypoeutectoid 4130 at 770C",
        title="4130 INTERCRITICAL 770C", comp=s4130, h10=qu["WATER"].h_values, quenchant_name="WATER",
        aus_temp_c=770.0,
    )
    add_s(
        "INC_HYP2", "D_aust_gs", "Incomplete austenitizing hypereutectoid 52100 at 800C",
        title="52100 INCOMPLETE 800C", comp=s52100, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=800.0,
    )
    add_s(
        "ATIME_10", "D_aust_gs", "Short austenitizing time 10 min (clamped at 15 min?)",
        title="4140 AUS TIME 10 MIN", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=860.0, aus_time_min=10.0,
    )
    add_s(
        "ATIME150", "D_aust_gs", "Long austenitizing time 150 min (clamped at 100 min?)",
        title="52100 AUS TIME 150 MIN", comp=s52100, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=860.0, aus_time_min=150.0,
    )
    add_s(
        "GS4_5015", "D_aust_gs", "Coarse grain ASTM GS=4 (5015 OIL)",
        title="5015 OIL GS=4", comp=s5015, h10=qu["OIL"].h_values, quenchant_name="OIL", grain_size=4.0,
    )
    add_s(
        "GS55_414", "D_aust_gs", "Half-step grain ASTM GS=5.5 (4140 OIL 30mm)",
        title="4140 OIL GS=5.5", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=30.0, grain_size=5.5,
    )
    add_s(
        "GS10_107", "D_aust_gs", "Fine grain ASTM GS=10 (1070 OIL)",
        title="1070 OIL GS=10", comp=s1070, h10=qu["OIL"].h_values, quenchant_name="OIL", grain_size=10.0,
    )

    # =========================================================================
    # GROUP E: All 9 Quenchants, Modes 1/2/3, Geometry & Agitation (S050..S067 — 18 cases)
    # =========================================================================
    for qn in qu_names[:9]:
        add_s(
            f"Q_{qn[:5]}", "E_heat_transfer", f"QUDATA.LIB quenchant {qn} on 4140 25mm",
            title=f"4140 QUENCH {qn}", comp=s4140, h10=qu[qn].h_values, quenchant_name=qn,
            diameter_mm=25.0, aus_temp_c=860.0,
        )
    # Remaining 9 cases in Group E (Modes 1/2/3, Round/Flat sizes, Agitation)
    add_s(
        "ACC1_107", "E_heat_transfer", "1070 OIL 20mm accuracy_mode=1 (LOWEST)",
        title="1070 OIL ACC=1", comp=s1070, h10=qu["OIL"].h_values, quenchant_name="OIL", accuracy_mode=1,
    )
    add_s(
        "ACC2_107", "E_heat_transfer", "1070 OIL 20mm accuracy_mode=2 (STANDARD)",
        title="1070 OIL ACC=2", comp=s1070, h10=qu["OIL"].h_values, quenchant_name="OIL", accuracy_mode=2,
    )
    add_s(
        "ACC3_107", "E_heat_transfer", "1070 OIL 20mm accuracy_mode=3 (EXTENDED FDM)",
        title="1070 OIL ACC=3", comp=s1070, h10=qu["OIL"].h_values, quenchant_name="OIL", accuracy_mode=3,
    )
    add_s(
        "ACC3_414", "E_heat_transfer", "4140 OIL 30mm accuracy_mode=3 (EXTENDED FDM)",
        title="4140 OIL 30mm ACC=3", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=30.0, accuracy_mode=3, temper_temp_c=450.0, temper_time_min=60.0,
    )
    add_s(
        "FLAT_3W", "E_heat_transfer", "1070 OIL FLAT 3mm thin plate",
        title="1070 OIL FLAT 3mm", comp=s1070, h10=qu["OIL"].h_values, quenchant_name="OIL",
        geometry="flat", diameter_mm=3.0,
    )
    add_s(
        "FLAT_10W", "E_heat_transfer", "5015 WATER FLAT 10mm plate",
        title="5015 WATER FLAT 10mm", comp=s5015, h10=qu["WATER"].h_values, quenchant_name="WATER",
        geometry="flat", diameter_mm=10.0,
    )
    add_s(
        "RND_120O", "E_heat_transfer", "4340 OIL ROUND 120mm heavy bar",
        title="4340 OIL ROUND 120mm", comp=s4340, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=120.0,
    )
    add_s(
        "AGIT300M2", "E_heat_transfer", "1070 OIL Agitation=300 cm/s (Mode-2)",
        title="1070 OIL AGIT=300 M2", comp=s1070, h10=qu["OIL"].h_values, quenchant_name="OIL",
        agitation_cm_s=300.0, accuracy_mode=2,
    )
    add_s(
        "AGIT200M3", "E_heat_transfer", "4140 OIL Agitation=200 cm/s (Mode-3 FDM)",
        title="4140 OIL AGIT=200 M3", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        agitation_cm_s=200.0, accuracy_mode=3,
    )

    # =========================================================================
    # GROUP F: Variable Quench Bath & Cryogenic CURRENT.AMB (S068..S075 — 8 cases)
    # =========================================================================
    add_s(
        "VBATH_M2", "F_var_bath_cryo", "Variable bath Start=25C End=85C Amb=25C (Mode-2)",
        title="4140 VAR BATH M2 25->85", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        start_quench_temp_c=25.0, end_quench_temp_c=85.0, final_ambient_c=25.0, accuracy_mode=2,
    )
    add_s(
        "VBATH_M3", "F_var_bath_cryo", "Variable bath Start=25C End=90C Amb=25C (Mode-3 FDM)",
        title="4140 VAR BATH M3 25->90", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=25.0, start_quench_temp_c=25.0, end_quench_temp_c=90.0, final_ambient_c=25.0, accuracy_mode=3,
    )
    add_s(
        "MARTEMP", "F_var_bath_cryo", "Martempering hot bath Start=180C End=180C FinalAmb=25C",
        title="4340 MARTEMPER 180->25", comp=s4340, h10=qu["OIL"].h_values, quenchant_name="OIL",
        start_quench_temp_c=180.0, end_quench_temp_c=180.0, final_ambient_c=25.0,
    )
    add_s(
        "HOT_END", "F_var_bath_cryo", "Hot bath staying hot Start=120C End=150C FinalAmb=150C",
        title="4140 HOT QUENCH 120->150", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        start_quench_temp_c=120.0, end_quench_temp_c=150.0, final_ambient_c=150.0,
    )
    add_s(
        "CRYO_M40", "F_var_bath_cryo", "Cryogenic Final Ambient = -40C (1095 OIL)",
        title="1095 CRYO -40C", comp=s1095, h10=qu["OIL"].h_values, quenchant_name="OIL",
        start_quench_temp_c=25.0, end_quench_temp_c=25.0, final_ambient_c=-40.0,
    )
    add_s(
        "CRYO_M70", "F_var_bath_cryo", "Cryogenic Final Ambient = -70C (52100 OIL)",
        title="52100 CRYO -70C", comp=s52100, h10=qu["OIL"].h_values, quenchant_name="OIL",
        start_quench_temp_c=25.0, end_quench_temp_c=25.0, final_ambient_c=-70.0,
    )
    add_s(
        "CRYO_M120", "F_var_bath_cryo", "Deep cryogenic Final Ambient = -120C (52100 WATER)",
        title="52100 DEEP CRYO -120C", comp=s52100, h10=qu["WATER"].h_values, quenchant_name="WATER",
        start_quench_temp_c=25.0, end_quench_temp_c=25.0, final_ambient_c=-120.0,
    )
    add_s(
        "CRYO_M3", "F_var_bath_cryo", "Cryogenic Final Ambient = -60C in Mode-3 FDM (52100 OIL)",
        title="52100 CRYO -60C MODE-3", comp=s52100, h10=qu["OIL"].h_values, quenchant_name="OIL",
        start_quench_temp_c=25.0, end_quench_temp_c=25.0, final_ambient_c=-60.0, accuracy_mode=3,
    )

    # =========================================================================
    # GROUP G: Carburizing & Non-Uniform Profiles (S076..S083 — 8 cases)
    # =========================================================================
    add_s(
        "CARB_050", "G_carburizing", "5015 OIL carburized C_surf=0.50% case=3.0mm",
        title="5015 CARB 0.5% 3mm", comp=s5015, h10=qu["OIL"].h_values, quenchant_name="OIL",
        c_surface=0.50, case_depth_mm=3.0,
    )
    add_s(
        "CARB_100", "G_carburizing", "5015 OIL carburized C_surf=1.00% case=3.0mm",
        title="5015 CARB 1.0% 3mm", comp=s5015, h10=qu["OIL"].h_values, quenchant_name="OIL",
        c_surface=1.00, case_depth_mm=3.0,
    )
    add_s(
        "CARB_150", "G_carburizing", "5015 OIL carburized C_surf=1.50% case=3.0mm + TMPR 200C",
        title="5015 CARB 1.5% 3mm TMPR", comp=s5015, h10=qu["OIL"].h_values, quenchant_name="OIL",
        c_surface=1.50, case_depth_mm=3.0, temper_temp_c=200.0, temper_time_min=60.0,
    )
    add_s(
        "CARB_862", "G_carburizing", "8620 OIL 20mm carburized C_surf=0.90% case=1.5mm",
        title="8620 CARB 0.9% 1.5mm", comp=s8620, h10=qu["OIL"].h_values, quenchant_name="OIL",
        c_surface=0.90, case_depth_mm=1.5, temper_temp_c=180.0, temper_time_min=60.0,
    )
    add_s(
        "CARB_M3", "G_carburizing", "8620 OIL 20mm carburized C_surf=0.95% case=2.0mm Mode-3 FDM",
        title="8620 CARB MODE-3 FDM", comp=s8620, h10=qu["OIL"].h_values, quenchant_name="OIL",
        c_surface=0.95, case_depth_mm=2.0, accuracy_mode=3,
    )
    add_s(
        "CARB_FLT", "G_carburizing", "8620 OIL FLAT 12mm carburized C_surf=1.05% case=2.0mm",
        title="8620 FLAT CARB 1.05%", comp=s8620, h10=qu["OIL"].h_values, quenchant_name="OIL",
        geometry="flat", diameter_mm=12.0, c_surface=1.05, case_depth_mm=2.0,
    )
    # Decarburized surface (C_surf = 0.20 < C_core = 0.70)
    d_decarb = [i * (10.0 / 19.0) for i in range(20)]
    c_decarb = [0.20 + 0.50 * min(1.0, i / 8.0) for i in range(20)]
    add_s(
        "DECARB", "G_carburizing", "Decarburized 1070 custom profile (0.20% surf -> 0.70% core)",
        title="1070 DECARBURIZED", comp=s1070, h10=qu["WATER"].h_values, quenchant_name="WATER",
        custom_depths_mm=d_decarb, custom_carbon=c_decarb,
    )
    # Step carbon profile
    c_step = [0.85 if i < 6 else 0.25 for i in range(20)]
    add_s(
        "STEP_C", "G_carburizing", "Custom step carbon profile (0.85% outer -> 0.25% inner)",
        title="CUSTOM STEP CARBON", comp=s5015, h10=qu["OIL"].h_values, quenchant_name="OIL",
        custom_depths_mm=d_decarb, custom_carbon=c_step,
    )

    # =========================================================================
    # GROUP H: Tempering, Mo Boundary, Factor & dRA (S084..S095 — 12 cases)
    # =========================================================================
    s5015_06 = replace(s5015, name="5015C6", C=0.60)
    for tt in (200.0, 400.0, 600.0):
        add_s(
            f"5015T{int(tt)}", "H_tempering", f"AISI 5015 C=0.60% OIL tempered {int(tt)}C/100m",
            title=f"5015 C=0.6 TMPR {int(tt)}C", comp=s5015_06, h10=qu["OIL"].h_values, quenchant_name="OIL",
            matl_source="CUSTOM", temper_temp_c=tt, temper_time_min=100.0,
        )
    for mo_v in (0.03, 0.04, 0.05):
        add_s(
            f"MO_{int(round(mo_v*100)):02d}", "H_tempering", f"Tempering k_tmpr Mo boundary Mo={mo_v:.2f}% at 500C/100m",
            title=f"TMPR MO={mo_v:.2f} 500C",
            comp=SteelComposition(f"MO{int(round(mo_v*100)):02d}", 0.45, 0.80, 0.10, 0.50, mo_v, 0.25),
            h10=qu["WATER"].h_values, quenchant_name="WATER", matl_source="CUSTOM",
            temper_temp_c=500.0, temper_time_min=100.0,
        )
    for t_thr in (29.0, 30.0, 31.0):
        add_s(
            f"TTHR_{int(t_thr)}", "H_tempering", f"Tempering activation threshold T={int(t_thr)}C",
            title=f"TMPR THRESHOLD {int(t_thr)}C", comp=s4140, h10=qu["WATER"].h_values, quenchant_name="WATER",
            temper_temp_c=t_thr, temper_time_min=60.0,
        )
    for tf in (0.7, 1.25):
        add_s(
            f"TFAC{int(round(tf*100))}", "H_tempering", f"4140 tempered 450C/60m with TEMPERING FACTOR={tf}",
            title=f"4140 TMPR FACTOR={tf}", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
            temper_temp_c=450.0, temper_time_min=60.0, temper_factor=tf,
        )
    add_s(
        "DRA_HIGH", "H_tempering", "Retained austenite decomposition dRA on 52100 at 320C/180m",
        title="52100 RA DECOMP 320C", comp=s52100, h10=qu["WATER"].h_values, quenchant_name="WATER",
        aus_temp_c=950.0, temper_temp_c=320.0, temper_time_min=180.0,
    )

    # =========================================================================
    # GROUP I: Units (Imperial/HV) & Error Abort (S096..S100 — 5 cases)
    # =========================================================================
    add_s(
        "IMP_RC", "I_units_errors", "Imperial length (in) + Fahrenheit (F) + RC",
        title="4140 IMP IN/F/RC", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=25.4, temper_temp_c=400.0, temper_time_min=60.0,
        is_metric_length=False, is_celsius=False, hardness_scale="RC",
    )
    add_s(
        "IMP_HV", "I_units_errors", "Imperial length (in) + Fahrenheit (F) + Vickers (HV)",
        title="4140 IMP IN/F/HV", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=25.4, temper_temp_c=400.0, temper_time_min=60.0,
        is_metric_length=False, is_celsius=False, hardness_scale="HV",
    )
    add_s(
        "MET_HV", "I_units_errors", "Metric (mm, C) + Vickers (HV)",
        title="1070 METRIC MM/C/HV", comp=s1070, h10=qu["WATER"].h_values, quenchant_name="WATER",
        temper_temp_c=300.0, temper_time_min=60.0,
        is_metric_length=True, is_celsius=True, hardness_scale="HV",
    )
    add_s(
        "MIX_IN_C", "I_units_errors", "Mixed units: inches (in) + Celsius (C) + RC",
        title="4340 MIXED IN/C/RC", comp=s4340, h10=qu["OIL"].h_values, quenchant_name="OIL",
        diameter_mm=50.8, is_metric_length=False, is_celsius=True, hardness_scale="RC",
    )
    add_s(
        "BELOW_AC1", "I_units_errors", "Expected abort: 4140 austenitized at 650C (< Ac1)",
        expected_abort=True,
        title="4140 BELOW AC1 ABORT", comp=s4140, h10=qu["OIL"].h_values, quenchant_name="OIL",
        aus_temp_c=650.0,
    )

    assert len(registry) == 100, f"Expected 100 structured cases, got {len(registry)}"

    # =========================================================================
    # RANDOM SPLIT: 100 Seeded-Random Differential Cases (R001..R100)
    # =========================================================================
    rng = random.Random(RANDOM_SEED)
    # Fast Mode-3 safe quenchants (avoid slow AIR / extreme ratios in Mode 3)
    mode3_quenchants = [q for q in qu_names if q.upper() not in ("AIR",)]

    for r_i in range(1, 101):
        cid = f"R{r_i:03d}_RAND"
        # 60% from MATLDATA.LIB (all 173 steels), 40% random valid steel chemistry
        if rng.random() < 0.60:
            sname = rng.choice(steel_names)
            comp = steels[sname]
            msrc = "LIBRARY"
        else:
            c_v = round(rng.uniform(0.10, 1.15), 2)
            mn_v = round(rng.uniform(0.20, 2.00), 2)
            ni_v = round(rng.choice([0.0, 0.0, rng.uniform(0.05, 3.50)]), 2)
            cr_v = round(rng.choice([0.0, rng.uniform(0.05, 2.20)]), 2)
            mo_v = round(rng.choice([0.0, 0.0, rng.uniform(0.02, 0.80)]), 2)
            si_v = round(rng.uniform(0.05, 2.00), 2)
            v_v = round(rng.choice([0.0, 0.0, 0.0, rng.uniform(0.05, 0.25)]), 2)
            cu_v = round(rng.choice([0.0, 0.0, 0.0, rng.uniform(0.05, 0.35)]), 2)
            al_v = round(rng.choice([0.0, 0.0, 0.0, rng.uniform(0.01, 0.08)]), 2)
            p_v = round(rng.choice([0.0, 0.02, 0.04]), 2)
            comp = SteelComposition(f"RND{r_i:03d}", c_v, mn_v, ni_v, cr_v, mo_v, si_v, v_v, cu_v, al_v, p_v)
            msrc = "CUSTOM"

        # Accuracy mode: 10% Mode-1, 78% Mode-2, 12% Mode-3
        u_acc = rng.random()
        if u_acc < 0.10:
            acc = 1
        elif u_acc < 0.88:
            acc = 2
        else:
            acc = 3

        qn = rng.choice(mode3_quenchants if acc == 3 else qu_names)
        h10 = qu[qn].h_values
        geom = rng.choice(["round", "round", "flat"])
        diam = round(rng.choice([4, 6, 10, 15, 20, 25, 35, 50, 75, 100, rng.uniform(5.0, 90.0)]), 1)
        aus_t = round(rng.uniform(790.0, 1020.0), 1)
        aus_min = round(rng.choice([15, 30, 60, 90, 120]), 1)
        gs = rng.choice([4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])

        # Quench bath & agitation
        agit = round(rng.choice([0.0, 0.0, 0.0, 50.0, 150.0, 300.0, 500.0]), 1)
        q_start = round(rng.choice([20.0, 25.0, 40.0, 60.0]), 1)
        if rng.random() < 0.18:
            q_end = round(q_start + rng.uniform(10.0, 65.0), 1)
            q_amb = q_start
        elif rng.random() < 0.10:
            q_end = q_start
            q_amb = round(rng.choice([-70.0, -40.0, 0.0]), 1)
        else:
            q_end = q_start
            q_amb = q_start

        # Tempering (~65% tempered)
        if rng.random() < 0.65:
            t_tmpr = round(rng.uniform(150.0, 640.0), 1)
            t_tmin = round(rng.choice([15.0, 30.0, 60.0, 120.0, 240.0]), 1)
            t_fac = round(rng.choice([1.0, 1.0, 1.0, 0.8, 0.9, 1.1, 1.2]), 2)
        else:
            t_tmpr, t_tmin, t_fac = 21.0, 1.0, 1.0

        # Carburizing (~18% when C <= 0.35 and diam >= 10)
        c_surf = None
        c_depth = 0.0
        if comp.C <= 0.35 and diam >= 10.0 and rng.random() < 0.35:
            c_surf = round(rng.uniform(max(0.60, comp.C + 0.30), 1.30), 2)
            c_depth = round(rng.uniform(0.8, min(4.0, diam / 4.0)), 2)

        # Units (~12% non-metric or HV)
        is_mm = rng.random() > 0.10
        is_c = rng.random() > 0.10
        h_scale = "HV" if rng.random() < 0.12 else "RC"

        desc = (
            f"Rand {comp.name}(C={comp.C:.2f},Si={comp.Si:.2f}) {qn} {geom} {diam}mm "
            f"M{acc} Aus={aus_t}C GS={gs}"
            + (f" Carb={c_surf}/{c_depth}mm" if c_surf else "")
            + (f" Tmpr={t_tmpr}C*{t_fac}" if t_tmpr > 30 else "")
            + (f" [{'' if is_mm else 'in'}{'' if is_c else 'F'}{h_scale}]" if (not is_mm or not is_c or h_scale == "HV") else "")
        )
        write_ac3_file(
            CASES_DIR / f"{cid}.AC3",
            title=f"RAND {r_i:03d} {comp.name} {qn}",
            comp=comp, h10=h10, quenchant_name=qn, matl_source=msrc,
            geometry=geom, diameter_mm=diam, aus_temp_c=aus_t, aus_time_min=aus_min,
            grain_size=gs, start_quench_temp_c=q_start, end_quench_temp_c=q_end,
            final_ambient_c=q_amb, agitation_cm_s=agit, temper_temp_c=t_tmpr,
            temper_time_min=t_tmin, temper_factor=t_fac, accuracy_mode=acc,
            is_metric_length=is_mm, is_celsius=is_c, hardness_scale=h_scale,
            c_surface=c_surf, case_depth_mm=c_depth,
        )
        registry.append({
            "id": cid, "split": "random", "group": f"R_random_M{acc}",
            "description": desc, "expected_abort": False, "source": f"seed:{RANDOM_SEED}",
        })

    assert len(registry) == 200, f"Expected 200 total cases, got {len(registry)}"
    return registry


def main() -> int:
    registry = build_all_200_cases()
    case_paths = [CASES_DIR / f"{entry['id']}.AC3" for entry in registry]
    print(f"Generated {len(case_paths)} Golden .AC3 cases (100 structured + 100 random) in {CASES_DIR}")
    print("Capturing all 200 native AC3.EXE outputs via 6 parallel headless DOSBox workers...")

    def _run_one(item):
        entry, ac3_path = item
        try:
            res_list, dt = run_ac3_batch([ac3_path], out_dir=OUTPUTS_DIR, headless=True, timeout_s=180.0)
            return entry, res_list[0], dt, None
        except Exception as exc:
            return entry, None, -1.0, str(exc)

    t0 = time.perf_counter()
    outcomes = []
    done_cnt = 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        for entry, res, dt, err in ex.map(_run_one, zip(registry, case_paths)):
            outcomes.append((entry, res, dt, err))
            done_cnt += 1
            if err:
                print(f"  [{done_cnt:3d}/200] [ERR ] {entry['id']:16s}: {err}", flush=True)
            elif res and res.succeeded:
                if done_cnt <= 10 or done_cnt % 20 == 0 or done_cnt == 200:
                    print(f"  [{done_cnt:3d}/200] [OK  ] {entry['id']:16s}: {len(res.prn_bytes):5d} B ({dt:5.2f}s)", flush=True)
            else:
                print(f"  [{done_cnt:3d}/200] [ABRT] {entry['id']:16s}: no .PRN ({dt:5.2f}s)", flush=True)

    wall_s = time.perf_counter() - t0
    manifest_cases = []
    timeouts = 0
    for entry, res, dt, err in outcomes:
        ac3_path = CASES_DIR / f"{entry['id']}.AC3"
        prn_path = OUTPUTS_DIR / f"{entry['id']}.PRN"
        succeeded = bool(res is not None and res.succeeded and prn_path.is_file())
        if err is not None:
            timeouts += 1
            continue
        # For random cases, if AC3.EXE cleanly aborted (e.g., random T_aus < Ac1), record expected_abort=True!
        exp_abort = bool(entry["expected_abort"]) or (entry["split"] == "random" and not succeeded)
        manifest_cases.append({
            **entry,
            "expected_abort": exp_abort,
            "ac3_relpath": f"cases/{entry['id']}.AC3",
            "ac3_sha256": sha256_file(ac3_path),
            "ac3_bytes": ac3_path.stat().st_size,
            "prn_produced": succeeded,
            "prn_relpath": f"outputs/{entry['id']}.PRN" if succeeded else None,
            "prn_sha256": sha256_file(prn_path) if succeeded else None,
            "prn_bytes": prn_path.stat().st_size if succeeded else 0,
            "oracle_seconds": round(dt, 2),
        })

    manifest = {
        "schema_version": 2,
        "oracle_binary": "AC3.EXE (MMI AC3 v1.2, native headless batch mode)",
        "random_seed": RANDOM_SEED,
        "total_cases": len(manifest_cases),
        "structured_cases": sum(1 for c in manifest_cases if c["split"] == "structured"),
        "random_cases": sum(1 for c in manifest_cases if c["split"] == "random"),
        "prn_cases": sum(1 for c in manifest_cases if c["prn_produced"]),
        "abort_cases": sum(1 for c in manifest_cases if c["expected_abort"]),
        "total_capture_seconds": round(wall_s, 2),
        "cases": manifest_cases,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nLocked {manifest['total_cases']} Golden cases "
        f"({manifest['structured_cases']} structured + {manifest['random_cases']} random, "
        f"{manifest['prn_cases']} .PRN + {manifest['abort_cases']} abort, {timeouts} timeouts) "
        f"in {MANIFEST_PATH} (wall time: {wall_s:.1f}s)"
    )
    return 0 if timeouts == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
