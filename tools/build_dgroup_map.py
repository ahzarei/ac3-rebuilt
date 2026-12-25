"""
Build the complete COMMON SHARED DGROUP symbol map (`tools/dgroup_map.json`)
naming 100% of active scalar globals (`0x4C00..0x519E`) and active arrays
(`0x0000..0x4BFF`) referenced across 3A.OBJ, 32A.OBJ, and 33A.OBJ.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.paths import DGROUP_ARRAYS_JSON, DGROUP_MAP_JSON, XREFS_JSON

# Verified semantic names from decompilation (with byte sizes and types)
KNOWN_SCALARS: dict[int, tuple[str, str, int, str]] = {
    0x4C96: ("QUEN_TEMP", "f32", 4, "Start quench bath temperature (C)"),
    0x4C9A: ("END_QUENCH_TEMP", "f32", 4, "End quench bath temperature (C)"),
    0x4C9E: ("AMB_TEMP", "f32", 4, "Final ambient temperature (C)"),
    0x4CA6: ("Ac1", "f32", 4, "Ac1 critical temperature (C)"),
    0x4CAA: ("Ac3", "f32", 4, "Ac3/Acm critical temperature (C)"),
    0x4CB2: ("FLG_P", "i16", 2, "Pearlite nose flag"),
    0x4CB6: ("AUS_TEMP", "f32", 4, "Austenitizing temperature (C)"),
    0x4CBA: ("Bn_temp", "f32", 4, "Bainite nose temperature (C)"),
    0x4CBE: ("Bs", "f32", 4, "Bainite start temperature (C)"),
    0x4CC2: ("tb_nose", "f32", 4, "Bainite nose time (s)"),
    0x4CC6: ("Jb_t", "f32", 4, "JBAIN transition time (s)"),
    0x4CCA: ("Jb_T", "f32", 4, "JBAIN transition temperature (C)"),
    0x4CCE: ("FLG_B", "i16", 2, "Bainite flag"),
    0x4CD2: ("C_cur", "f32", 4, "Current node effective carbon (%)"),
    0x4CD6: ("C", "f32", 4, "Base steel carbon (%)"),
    0x4CDA: ("Cr", "f32", 4, "Chromium (%)"),
    0x4CDE: ("Cu", "f32", 4, "Copper (%)"),
    0x4CE2: ("tc_nose", "f32", 4, "Cementite/carbide nose time (s)"),
    0x4CEA: ("Tc_nose", "f32", 4, "Cementite/carbide nose temp (C)"),
    0x4CF6: ("log_slope", "f32", 4, "Log cooling slope in JAREA3"),
    0x4CFA: ("FLG_JB1", "i16", 2, "JBAIN1 flag"),
    0x4D06: ("X_t", "f32", 4, "Pearlite/bainite overlap time X"),
    0x4D0A: ("X_T", "f32", 4, "Pearlite/bainite overlap temp X"),
    0x4D12: ("tf_nose", "f32", 4, "Ferrite nose time (s)"),
    0x4D16: ("Tf_nose", "f32", 4, "Ferrite nose temp (C)"),
    0x4D20: ("Mn", "f32", 4, "Manganese (%)"),
    0x4D24: ("Mo", "f32", 4, "Molybdenum (%)"),
    0x4D28: ("Ms", "f32", 4, "Martensite start temperature (C)"),
    0x4D2C: ("Mf", "f32", 4, "Martensite finish temperature (C)"),
    0x4D30: ("Ni", "f32", 4, "Nickel (%)"),
    0x4D34: ("Tp_nose", "f32", 4, "Pearlite nose temp (C)"),
    0x4D38: ("tp_nose", "f32", 4, "Pearlite nose time (s)"),
    0x4D3C: ("Si", "f32", 4, "Silicon (%)"),
    0x4D40: ("Y_t", "f32", 4, "Overlap time Y"),
    0x4D44: ("Y_T", "f32", 4, "Overlap temp Y"),
    0x4D48: ("AUS_TIME", "f32", 4, "Austenitizing time (min)"),
    0x4D50: ("T_jb1", "f32", 4, "JBAIN1 temperature (C)"),
    0x4D54: ("LN10", "f32", 4, "Natural log of 10 constant (2.303f)"),
    0x4D60: ("DIAM", "f32", 4, "Part diameter/thickness"),
    0x4D64: ("V", "f32", 4, "Vanadium (%)"),
    0x4D7A: ("PCT", "f32", 4, "Shared percent transformed in JAREA3"),
    0x4D7E: ("t_jb1", "f32", 4, "JBAIN1 time (s)"),
    0x4D82: ("TEMPER_FACTOR", "f32", 4, "Tempering factor (AC3 line 1 field 1)"),
    0x4D8A: ("CARB_SCALE_MAX", "f32", 4, "Carbon axis max (AC3 line 5)"),
    0x4DB0: ("dT_dt", "f32", 4, "Cooling rate dT/dt"),
    0x4DC6: ("C_SURFACE", "f32", 4, "Surface carbon target (AC3 line 3)"),
    0x4DCA: ("CASE_DEPTH", "f32", 4, "Case depth (AC3 line 3)"),
    0x4DD8: ("IS_METRIC_LEN", "i16", 2, "Metric length flag (mm vs in)"),
    0x4DDA: ("IS_CELSIUS", "i16", 2, "Celsius temperature flag (C vs F)"),
    0x4DE2: ("TMPR_TEMP", "f32", 4, "Tempering temperature (C)"),
    0x4DE6: ("TMPR_TIME", "f32", 4, "Tempering time (min)"),
    0x4DEE: ("Jp_t", "f32", 4, "SBJPEAR transition time (s)"),
    0x4DF2: ("Jp_T", "f32", 4, "SBJPEAR transition temp (C)"),
    0x4DF6: ("ERROR_ABORT_FLAG", "i16", 2, "Calculation abort/error flag"),
    0x4DFE: ("ACCURACY_MODE", "i16", 2, "Heat transfer accuracy mode (1/2/3)"),
    0x4E00: ("CARBON_MODE", "str_desc", 4, "UNIFORM vs NON-UNIFORM carbon mode"),
    0x4E08: ("GS", "f32", 4, "ASTM grain size number"),
    0x4E0C: ("P_PHOSPHORUS", "f32", 4, "Phosphorus (%)"),
    0x4E16: ("AGIT", "f32", 4, "Quenchant agitation (AC3 line 6 field 3)"),
    0x4E1A: ("HRD_SCALE_MAX1", "f32", 4, "Hardness plot scale max 1"),
    0x4E1E: ("HARDNESS_SCALE", "str_desc", 4, "Hardness scale RC vs HV"),
    0x4E36: ("HRD_SCALE_MAX2", "f32", 4, "Hardness plot scale max 2"),
    0x4E4A: ("GEOM_FLAG", "i16", 2, "Geometry flag (round/flat)"),
    0x4E50: ("QUENCH_SOURCE", "str_desc", 4, "Quenchant source name/LIB"),
    0x4E56: ("BATCH_MODE", "i16", 2, "Headless CLI batch flag (0xFFFF)"),
    0x4EC4: ("Al_W", "f32", 4, "Aluminum (%)"),
}

KNOWN_ARRAYS: dict[int, tuple[str, str, str]] = {
    0x10A4: ("H_TBL", "f32", "Quenchant h(T) table"),
    0x14DC: ("t_eff", "f32", "Effective cooling time per node"),
    0x26D0: ("t_prev", "f32", "Previous step time per node"),
    0x2724: ("T_prev", "f32", "Previous step temp per node"),
    0x2778: ("t_curr", "f32", "Current step time per node"),
    0x27CC: ("T_curr", "f32", "Current step temp per node"),
    0x2820: ("CCT", "f32", "CCT parameter matrix (35 x 20)"),
    0x33F0: ("ASQU_HV", "f32", "As-quenched Vickers hardness (20 nodes)"),
    0x3444: ("TMPR_HV", "f32", "Tempered Vickers hardness (20 nodes)"),
    0x361A: ("PH", "f32", "Phase fraction matrix (6 x 20)"),
}


def build_dgroup_map() -> dict[str, Any]:
    xrefs = json.loads(XREFS_JSON.read_text(encoding="utf-8"))
    arrays_db = json.loads(DGROUP_ARRAYS_JSON.read_text(encoding="utf-8"))
    dg_xrefs = xrefs["dgroup_xrefs"]

    scalars: dict[str, dict[str, Any]] = {}
    arrays: dict[str, dict[str, Any]] = {}

    # Seed all known verified scalars first
    for off, (name, dtype, size, desc) in sorted(KNOWN_SCALARS.items()):
        key = f"0x{off:04X}"
        xr = dg_xrefs.get(key, {"reads": [], "writes": [], "types": [], "ref_count": 0})
        scalars[key] = {
            "offset": off,
            "name": name,
            "type": dtype,
            "size": size,
            "description": desc,
            "verified": True,
            "reads": xr["reads"],
            "writes": xr["writes"],
            "ref_count": xr["ref_count"],
        }

    # Add EVERY remaining active scalar in 0x4C00..0x519E from XREFs
    for key, xr in sorted(dg_xrefs.items(), key=lambda kv: kv[1]["offset"]):
        off = int(xr["offset"])
        if 0x4C00 <= off <= 0x519E and key not in scalars:
            types = xr["types"]
            if "str_desc" in types:
                dtype, size = "str_desc", 4
            elif "f64" in types:
                dtype, size = "f64", 8
            elif "f32" in types:
                dtype, size = "f32", 4
            elif "i16" in types:
                dtype, size = "i16", 2
            else:
                dtype, size = "unknown", 2
            # Derive concise prefix based on sole/primary user subroutine
            owner_pool = xr["writes"] or xr["reads"]
            owner = owner_pool[0] if owner_pool else "GLOBAL"
            owner_tag = owner.replace(".", "_")[:6].upper()
            scalars[key] = {
                "offset": off,
                "name": f"G_{off:04X}_{owner_tag}",
                "type": dtype,
                "size": size,
                "description": f"Active scalar referenced by {', '.join(sorted(set(xr['reads'] + xr['writes']))[:4])}",
                "verified": False,
                "reads": xr["reads"],
                "writes": xr["writes"],
                "ref_count": xr["ref_count"],
            }

    # Populate arrays from KNOWN_ARRAYS + dump_arrays.py + XREFs in 0x0000..0x4BFF
    for a in arrays_db["arrays"]:
        off = int(a["base"])
        key = f"0x{off:04X}"
        if off in KNOWN_ARRAYS:
            name, dtype, desc = KNOWN_ARRAYS[off]
            verified = True
        else:
            name, dtype, desc = a["name"], a["elem_type"], f"{a['dims']}D array ({a['max_size_bytes']} B max)"
            verified = False
        xr = dg_xrefs.get(key, {"reads": a["subroutines"], "writes": [], "ref_count": a["ref_count"]})
        arrays[key] = {
            "offset": off,
            "name": name,
            "type": dtype,
            "dims": a["dims"],
            "elem_stride": a["elem_stride"],
            "row_stride_bytes": a["row_stride_bytes"],
            "max_size_bytes": a["max_size_bytes"],
            "description": desc,
            "verified": verified,
            "reads": xr["reads"],
            "writes": xr["writes"],
            "ref_count": max(int(a["ref_count"]), int(xr["ref_count"])),
        }

    for key, xr in sorted(dg_xrefs.items(), key=lambda kv: kv[1]["offset"]):
        off = int(xr["offset"])
        if off < 0x4C00 and key not in arrays:
            if off in KNOWN_ARRAYS:
                name, dtype, desc = KNOWN_ARRAYS[off]
                verified = True
            else:
                name, dtype, desc = f"ARR_{off:04X}", "f32", "Array base referenced in code"
                verified = False
            arrays[key] = {
                "offset": off,
                "name": name,
                "type": dtype,
                "dims": 1,
                "elem_stride": 4,
                "row_stride_bytes": None,
                "max_size_bytes": None,
                "description": desc,
                "verified": verified,
                "reads": xr["reads"],
                "writes": xr["writes"],
                "ref_count": xr["ref_count"],
            }

    # Check coverage strictly against XREFs
    active_scalars = [k for k, xr in dg_xrefs.items() if 0x4C00 <= int(xr["offset"]) <= 0x519E]
    active_arrays = [k for k, xr in dg_xrefs.items() if int(xr["offset"]) < 0x4C00]
    missing_scalars = [k for k in active_scalars if k not in scalars]
    missing_arrays = [k for k in active_arrays if k not in arrays]

    return {
        "scalar_region": "0x4C00..0x519E",
        "array_region": "0x0000..0x4BFF",
        "scalar_count": len(scalars),
        "verified_scalar_count": sum(1 for v in scalars.values() if v["verified"]),
        "array_count": len(arrays),
        "verified_array_count": sum(1 for v in arrays.values() if v["verified"]),
        "active_scalars_covered": f"{len(active_scalars) - len(missing_scalars)}/{len(active_scalars)}",
        "active_arrays_covered": f"{len(active_arrays) - len(missing_arrays)}/{len(active_arrays)}",
        "missing_scalars": missing_scalars,
        "missing_arrays": missing_arrays,
        "scalars": dict(sorted(scalars.items(), key=lambda kv: kv[1]["offset"])),
        "arrays": dict(sorted(arrays.items(), key=lambda kv: kv[1]["offset"])),
    }


def export_dgroup_map(out_path: Path = DGROUP_MAP_JSON) -> dict[str, Any]:
    data = build_dgroup_map()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    data = export_dgroup_map()
    print(f"Built DGROUP map -> {DGROUP_MAP_JSON}")
    print(f"  Scalars: {data['scalar_count']} ({data['verified_scalar_count']} verified), active covered: {data['active_scalars_covered']}")
    print(f"  Arrays : {data['array_count']} ({data['verified_array_count']} verified), active covered: {data['active_arrays_covered']}")
    return 0 if not data["missing_scalars"] and not data["missing_arrays"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
