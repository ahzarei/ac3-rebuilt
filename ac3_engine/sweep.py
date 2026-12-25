"""
Parallel 1D & 2D Parametric Sweep Engine (`T163`) for MMI AC3 v1.2.

Supports sweeping any composition element (`C`, `Mn`, `Ni`, `Cr`, `Mo`, `Si`, `V`, `Cu`, `Al_W`, `P`)
or process parameter (`diameter_mm`, `agitation_cm_s`, `aus_temp_c`, `aus_time_min`, `grain_size`,
`quench_temp_c`, `temper_temp_c`, `temper_time_min`, `temper_factor`, `c_surface`, `case_depth_mm`)
across threads with zero shared mutable state.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from typing import Any, Sequence

import numpy as np

from .data_loader import SteelComposition
from .simulator import SimulationResult, run_simulation

COMPOSITION_FIELDS = {"C", "Mn", "Ni", "Cr", "Mo", "Si", "V", "Cu", "Al_W", "P"}


@dataclass
class Sweep1DResult:
    param_name: str
    param_values: list[float]
    simulations: list[SimulationResult]

    def extract_metric(self, metric: str = "core_asqu_rc") -> np.ndarray:
        return np.array([_extract_scalar(s, metric) for s in self.simulations], dtype=float)


@dataclass
class Sweep2DResult:
    param_x: str
    values_x: list[float]
    param_y: str
    values_y: list[float]
    simulations: list[list[SimulationResult]]  # shape [len(values_y)][len(values_x)]

    def extract_grid(self, metric: str = "core_asqu_rc") -> np.ndarray:
        return np.array(
            [[_extract_scalar(sim, metric) for sim in row] for row in self.simulations],
            dtype=float,
        )


def _extract_scalar(sim: SimulationResult, metric: str) -> float:
    m = metric.lower()
    surf, core = sim.nodes[0], sim.nodes[-1]
    mapping = {
        "surf_asqu_rc": surf.asqu_rc,
        "core_asqu_rc": core.asqu_rc,
        "surf_tmpr_rc": surf.tmpr_rc,
        "core_tmpr_rc": core.tmpr_rc,
        "surf_asqu_hv": surf.asqu_hv,
        "core_asqu_hv": core.asqu_hv,
        "surf_martensite": surf.phases.martensite,
        "core_martensite": core.phases.martensite,
        "surf_bainite": surf.phases.bainite,
        "core_bainite": core.phases.bainite,
        "surf_pearlite": surf.phases.pearlite,
        "core_pearlite": core.phases.pearlite,
        "surf_ferrite": surf.phases.ferrite,
        "core_ferrite": core.phases.ferrite,
        "surf_austenite": surf.phases.austenite,
        "core_austenite": core.phases.austenite,
        "surf_fe3c": surf.phases.fe3c,
        "core_fe3c": core.phases.fe3c,
    }
    if m not in mapping:
        raise ValueError(f"Unknown sweep metric '{metric}'. Valid: {sorted(mapping)}")
    return float(mapping[m])


def _apply_override(
    comp: SteelComposition, kwargs: dict[str, Any], name: str, val: float
) -> tuple[SteelComposition, dict[str, Any]]:
    if name in COMPOSITION_FIELDS:
        return replace(comp, **{name: float(val)}), dict(kwargs)
    new_kw = dict(kwargs)
    new_kw[name] = float(val)
    return comp, new_kw


def sweep_1d(
    base_comp: SteelComposition,
    quenchant_h10: list[float],
    param_name: str,
    values: Sequence[float],
    max_workers: int = 4,
    **base_kwargs: Any,
) -> Sweep1DResult:
    """Run a parallel 1D parametric sweep over `param_name`."""
    vals = [float(v) for v in values]

    def _run_one(v: float) -> SimulationResult:
        c, kw = _apply_override(base_comp, base_kwargs, param_name, v)
        return run_simulation(c, quenchant_h10, **kw)

    if max_workers <= 1 or len(vals) <= 1:
        sims = [_run_one(v) for v in vals]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            sims = list(ex.map(_run_one, vals))
    return Sweep1DResult(param_name=param_name, param_values=vals, simulations=sims)


def sweep_2d(
    base_comp: SteelComposition,
    quenchant_h10: list[float],
    param_x: str,
    values_x: Sequence[float],
    param_y: str,
    values_y: Sequence[float],
    max_workers: int = 4,
    **base_kwargs: Any,
) -> Sweep2DResult:
    """Run a parallel 2D grid parametric sweep over `(param_x, param_y)`."""
    vx = [float(v) for v in values_x]
    vy = [float(v) for v in values_y]
    pairs = [(y, x) for y in vy for x in vx]

    def _run_pair(pair: tuple[float, float]) -> SimulationResult:
        yv, xv = pair
        c1, kw1 = _apply_override(base_comp, base_kwargs, param_x, xv)
        c2, kw2 = _apply_override(c1, kw1, param_y, yv)
        return run_simulation(c2, quenchant_h10, **kw2)

    if max_workers <= 1 or len(pairs) <= 1:
        flat = [_run_pair(p) for p in pairs]
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            flat = list(ex.map(_run_pair, pairs))

    nx = len(vx)
    grid = [flat[r * nx : (r + 1) * nx] for r in range(len(vy))]
    return Sweep2DResult(
        param_x=param_x, values_x=vx, param_y=param_y, values_y=vy, simulations=grid
    )
