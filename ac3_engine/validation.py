"""
AC3 v1.2 Input Validation Bounds (verbatim from `3A.OBJ` `MAIN` `G_4F1C` / `G_4F20` pairs).

Verified sites in `tools/decompiled/3A_main.txt`:
  - Elements (default)  : 0000:14EE..1542 -> [0.0, 2.0] %
  - Phosphorus (P)      : 0000:14FB..1510 -> [0.0, 0.035] %
  - Nickel (Ni)         : 0000:151D..1532 -> [0.0, 4.0] %
  - Surface carbon      : 0000:1905..1915 -> [C_core, 2.0] %
  - Case depth          : 0000:19DB..19EB -> [0.0, radius_mm]
  - Diameter/thickness  : 0000:1DA3..1DED -> [1.0, 760.0] mm
  - Grain size (ASTM)   : 0000:546A..547A -> [4.0, 10.0]
  - Austenitizing time  : 0000:54FB..550B -> [1.0, 6000.0] min
  - Austenitizing temp  : 0000:559C..55E6 -> [750.0, 1050.0] C
  - Hardness max (HV)   : 0000:6471..6481 -> [238.0, 940.0] HV
  - Hardness max (RC)   : 0000:6494..64A4 -> [20.0, 70.0] RC
  - Carbon scale max    : 0000:6542..6552 -> [0.0, 5.0] %
  - h(T) coeff          : 0000:6900..6910 -> [0.0, 0.9999] cal/(cm^2*s*C)
  - Quench/end/amb temp : 0000:6B29..6B73, 6CF2..6D3C -> [-101.0, 232.0] C
  - Agitation           : 0000:6C51..6C61 -> [0.0, 999.0] cm/s
  - Tempering factor    : 0000:6E62..6E72 -> [0.7, 1.5]
  - Tempering temp      : 0000:6F03..6F4D -> [21.0, 676.0] C
  - Tempering time      : 0000:6FE6..6FF6 -> [1.0, 6000.0] min
"""
from __future__ import annotations

from .data_loader import AC3Case
from .exceptions import AC3ValidationError

VALIDATION_BOUNDS: dict[str, tuple[float, float]] = {
    "C": (0.0, 2.0),
    "Mn": (0.0, 2.0),
    "Ni": (0.0, 4.0),
    "Cr": (0.0, 2.0),
    "Mo": (0.0, 2.0),
    "Si": (0.0, 2.0),
    "V": (0.0, 2.0),
    "Cu": (0.0, 2.0),
    "Al_W": (0.0, 2.0),
    "P": (0.0, 0.035),
    "diameter_mm": (1.0, 760.0),
    "grain_size": (4.0, 10.0),
    "aus_time_min": (1.0, 6000.0),
    "aus_temp_c": (750.0, 1050.0),
    "hrd_scale_max_rc": (20.0, 70.0),
    "hrd_scale_max_hv": (238.0, 940.0),
    "carb_scale_max": (0.0, 5.0),
    "h_coeff": (0.0, 0.9999),
    "quench_temp_c": (-101.0, 232.0),
    "ambient_temp_c": (-101.0, 232.0),
    "agitation_cm_s": (0.0, 999.0),
    "temper_factor": (0.7, 1.5),
    "temper_temp_c": (21.0, 676.0),
    "temper_time_min": (1.0, 6000.0),
}


def validate_case(case: AC3Case) -> list[str]:
    """Return a list of validation error messages (empty list if case is within AC3 v1.2 bounds)."""
    errs: list[str] = []
    c = case.composition

    def _chk(label: str, val: float, bounds: tuple[float, float]) -> None:
        lo, hi = bounds
        if val < lo - 1e-9 or val > hi + 1e-9:
            errs.append(f"{label}={val} out of AC3 v1.2 range [{lo}, {hi}]")

    for el in ("C", "Mn", "Ni", "Cr", "Mo", "Si", "V", "Cu", "Al_W", "P"):
        _chk(f"comp.{el}", float(getattr(c, el)), VALIDATION_BOUNDS[el])

    _chk("diameter", case.diameter, VALIDATION_BOUNDS["diameter_mm"])
    _chk("grain_size", case.grain_size, VALIDATION_BOUNDS["grain_size"])
    _chk("aus_time", case.aus_time, VALIDATION_BOUNDS["aus_time_min"])
    _chk("aus_temp", case.aus_temp, VALIDATION_BOUNDS["aus_temp_c"])
    _chk("start_quench_temp", case.start_quench_temp, VALIDATION_BOUNDS["quench_temp_c"])
    _chk("end_quench_temp", case.end_quench_temp, VALIDATION_BOUNDS["quench_temp_c"])
    _chk("final_ambient_temp", case.final_ambient_temp, VALIDATION_BOUNDS["ambient_temp_c"])
    _chk("agitation", case.agitation, VALIDATION_BOUNDS["agitation_cm_s"])
    _chk("temper_factor", case.temper_factor, VALIDATION_BOUNDS["temper_factor"])
    _chk("temper_temp", case.temper_temp, VALIDATION_BOUNDS["temper_temp_c"])
    _chk("temper_time", case.temper_time, VALIDATION_BOUNDS["temper_time_min"])
    _chk("carb_scale_max", case.carb_scale_max, VALIDATION_BOUNDS["carb_scale_max"])
    _chk("h_min", case.h_min, VALIDATION_BOUNDS["h_coeff"])
    for idx, hv in enumerate(case.h_table, start=1):
        _chk(f"h_table[{idx}]", hv, VALIDATION_BOUNDS["h_coeff"])

    if case.accuracy_mode not in (1, 2, 3):
        errs.append(f"accuracy_mode={case.accuracy_mode} must be 1, 2, or 3")
    if case.geom_flag not in (0, -1):
        errs.append(f"geom_flag={case.geom_flag} must be 0 (round) or -1 (flat)")
    if case.case_depth_mm < 0.0 or case.case_depth_mm > (case.diameter / 2.0) + 1e-6:
        errs.append(f"case_depth_mm={case.case_depth_mm} out of range [0, {case.diameter / 2.0}]")
    if case.case_depth_mm > 0.0 and (case.c_surface < c.C - 1e-9 or case.c_surface > 2.0 + 1e-9):
        errs.append(f"c_surface={case.c_surface} out of range [{c.C}, 2.0]")
    return errs


def validate_case_strict(case: AC3Case) -> None:
    """Validate `case` and raise `AC3ValidationError` if any bound is violated."""
    errs = validate_case(case)
    if errs:
        raise AC3ValidationError("; ".join(errs))
