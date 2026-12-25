"""
Carburizing Carbon Diffusion Profile Generator & CARB-CALC Importer
(Verbatim Decompiled from MMI AC3 v1.2).

Decompiled subroutines:
  - AC3A.OBJ 0000:1B4F..1C81 & DGROUP+0x7A72: 20-node normalized profile table
    [.66, .65, .63, .60, .56, .51, .45, .38, .30, .23, .17, .12, .08, .05, .03, .02, .01, 0, 0, 0]
    Carbon at node i: C_core + w[i] * ((C_surface - C_core) / 0.66)
    Depth grid:
      nodes 0..18: i * (case_depth_mm / 17.0)
      node 19    : diameter_mm / 2.0 (core)
      (if radius - depth[18] < step, 0000:1C3E..1C78 switches step = radius / 19.0)
  - AC3A.OBJ 0000:1716..18EE: CARB-CALC file importer (`{{}}` marker, 500 pairs, 0.005% threshold)
"""
from __future__ import annotations

import math
from pathlib import Path
import numpy as np

from .exceptions import AC3FileFormatError

AC3_CARB_WEIGHTS = np.array(
    [0.66, 0.65, 0.63, 0.60, 0.56, 0.51, 0.45, 0.38, 0.30, 0.23,
     0.17, 0.12, 0.08, 0.05, 0.03, 0.02, 0.01, 0.00, 0.00, 0.00],
    dtype=float,
)


def _build_depth_grid_1baf(case_depth_mm: float, diameter_mm: float) -> np.ndarray:
    """Exact verbatim AC3.EXE depth grid generator (`0000:1BAF..1C78`)."""
    radius_mm = diameter_mm / 2.0
    if case_depth_mm <= 0.0:
        return np.linspace(0.0, radius_mm, 20)
    step = case_depth_mm / 17.0
    depths = np.empty(20, dtype=float)
    depths[0] = 0.0
    for i in range(1, 19):
        depths[i] = depths[i - 1] + step
    depths[19] = radius_mm
    # 0000:1C3E..1C78: if core-to-node19 gap < step, fall back to uniform spacing radius/19
    if (depths[19] - depths[18]) < step:
        return np.linspace(0.0, radius_mm, 20)
    return depths


def generate_ac3_carburized_profile(
    c_core: float,
    c_surface: float,
    case_depth_mm: float,
    diameter_mm: float = 20.0,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Exact verbatim AC3.EXE carburizing depth & carbon profile generator (AC3A:1B4F..1C81).
    Handles both carburizing (c_surface > c_core) and decarburizing (c_surface < c_core)
    when case_depth_mm > 0. Returns (depths_mm, carbon_profile), each of shape (20,).
    """
    radius_mm = diameter_mm / 2.0
    if case_depth_mm <= 0.0:
        return np.linspace(0.0, radius_mm, 20), np.full(20, float(c_core), dtype=float)

    scale = (c_surface - c_core) / 0.66
    c_profile = c_core + AC3_CARB_WEIGHTS * scale
    depths = _build_depth_grid_1baf(case_depth_mm, diameter_mm)
    return depths, c_profile


def load_carb_calc_profile(
    path: Path,
    diameter_mm: float = 20.0,
) -> tuple[np.ndarray, np.ndarray, float, float, float]:
    """
    Exact verbatim CARB-CALC file importer transcribed from `3A.OBJ` `0000:1716..18EE`.

    File format:
      - Header lines skipped until exact marker line `{{}}` (0000:173E)
      - Up to 501 lines (index 0..500), each with two floats `(a, b)` summed as `arr[i] = a + b`
      - Scans backwards from `i = 500` to find first index where `arr[i] > arr[500] + 0.005`
        -> `case_depth_mm = i * 25.4 / 1000.0` (0000:1807..1828)
      - Builds 20-node depth grid via `1BAF` (`0000:1839`)
      - Samples `arr[int(depth_mm * 1000.0 / 25.4 + 0.5)]` for nodes 0..18 and `arr[500]` for node 19

    Returns: `(depths_mm, carbon_profile, c_surface, c_core, case_depth_mm)`.
    """
    src = Path(path)
    try:
        lines = src.read_text(encoding="ascii", errors="ignore").splitlines()
    except OSError as exc:
        raise AC3FileFormatError(f"Cannot read CARB-CALC file {src}: {exc}") from exc

    marker_idx = None
    for idx, line in enumerate(lines):
        if line.strip() == "{{}}":
            marker_idx = idx
            break
    if marker_idx is None:
        raise AC3FileFormatError(f"CARB-CALC marker '{{{{}}}}' not found in {src}")

    arr = np.zeros(501, dtype=float)
    data_lines = [l.strip() for l in lines[marker_idx + 1:] if l.strip()]
    if not data_lines:
        raise AC3FileFormatError(f"CARB-CALC file {src} has no profile rows after '{{{{}}}}'")

    try:
        for i in range(min(501, len(data_lines))):
            parts = data_lines[i].replace(",", " ").split()
            if len(parts) < 2:
                raise ValueError(f"row {i} has fewer than 2 floats: {data_lines[i]!r}")
            arr[i] = float(parts[0]) + float(parts[1])
        if len(data_lines) < 501:
            arr[len(data_lines):] = arr[len(data_lines) - 1]
    except Exception as exc:
        raise AC3FileFormatError(f"Malformed CARB-CALC data in {src}: {exc}") from exc

    c_core = float(arr[500])
    case_depth_mm = 0.0
    for i in range(500, -1, -1):
        if arr[i] > c_core + 0.005:
            case_depth_mm = (float(i) * 25.4) / 1000.0
            break

    depths = _build_depth_grid_1baf(case_depth_mm, diameter_mm)
    c_profile = np.empty(20, dtype=float)
    for n in range(19):
        sample_idx = int((depths[n] * 1000.0) / 25.4 + 0.5)
        sample_idx = max(0, min(500, sample_idx))
        c_profile[n] = arr[sample_idx]
    c_profile[19] = c_core
    c_surface = float(c_profile[0])
    return depths, c_profile, c_surface, c_core, case_depth_mm


def generate_carburized_profile(
    depths_mm: np.ndarray,
    c_core: float,
    c_surface: float,
    case_depth_mm: float,
    c_case_criterion: float = 0.40,
) -> np.ndarray:
    """
    Analytical Fick's 2nd Law erfc carbon profile (legacy/reference helper).
    For exact AC3.EXE compatibility, use generate_ac3_carburized_profile().
    """
    if case_depth_mm <= 0.0 or c_surface <= c_core:
        return np.full_like(depths_mm, c_core, dtype=float)

    y_target = np.clip((c_case_criterion - c_core) / (c_surface - c_core), 0.05, 0.95)
    lo, hi = 0.0, 4.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        if math.erfc(mid) > y_target:
            lo = mid
        else:
            hi = mid
    two_sqrt_dt = case_depth_mm / max(1e-6, 0.5 * (lo + hi))
    scaled = np.asarray(depths_mm, dtype=float) / two_sqrt_dt
    erfc_vals = np.fromiter((math.erfc(float(v)) for v in scaled.flat), dtype=float, count=scaled.size).reshape(scaled.shape)
    return c_core + (c_surface - c_core) * erfc_vals
