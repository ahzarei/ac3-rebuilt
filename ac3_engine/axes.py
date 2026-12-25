"""
Exact Decompiled Plot Axis Tick Generators (`3A.OBJ` `CARBON.AXIS`, `DEPTH.AXIS`, `HARDNESS.AXIS`).

Verbatim transcriptions from `ac3_rebuilt/tools/decompiled/3A_subs.txt`:
  - `CARBON.AXIS`   (`0000:7A0B..7C88`, 637 B): minor 0.1% C ticks, major 0.5% / 1.0% C labels
  - `DEPTH.AXIS`    (`0000:8083..84E0`, 1,117 B): 1-2-5 decade minor/major ticks in mm or in
  - `HARDNESS.AXIS` (`0000:862D..8951`, 804 B): HV (step 100) or RC (step 10 via `RCREG`) ticks
"""
from __future__ import annotations

from dataclasses import dataclass

from .units import ddepth, dunit, rcreg


@dataclass(frozen=True)
class AxisSpec:
    """Tick & label specification matching AC3.EXE's axis subroutines."""

    label: str
    vmin: float
    vmax: float
    minor_ticks: list[float]
    major_ticks: list[float]
    fmt: str


def carbon_axis_ticks(carb_scale_max: float = 1.5) -> AxisSpec:
    """
    Exact verbatim `CARBON.AXIS` (`0000:7A0B..7C88`):
      - Steps in `0.1% C` increments from `0.0` to `carb_scale_max`.
      - Minor ticks every `0.1% C`; medium tick every `0.5% C`.
      - Labeled major ticks every `0.5% C` if `carb_scale_max <= 2.0`, else every `1.0% C`.
    """
    c_max = max(0.5, float(carb_scale_max))
    n_tenths = int(round(c_max * 10.0))
    minor = [round(i * 0.1, 2) for i in range(n_tenths + 1)]
    major_step = 5 if (c_max <= 2.0 + 1e-9) else 10
    major = [round(i * 0.1, 2) for i in range(0, n_tenths + 1, major_step)]
    return AxisSpec(
        label="%C",
        vmin=0.0,
        vmax=c_max,
        minor_ticks=minor,
        major_ticks=major,
        fmt="{:.2f}",
    )


def depth_axis_ticks(max_depth_mm: float, is_metric_length: bool = True) -> AxisSpec:
    """
    Exact verbatim `DEPTH.AXIS` (`0000:8083..84E0`):
      - Converts `max_depth_mm` to inches when `not is_metric_length` (`0000:80DF`).
      - Starts minor step `loc_12 = 0.05` (mm) or `0.001` (in), multiplying by alternating `5 / 2`
        until `loc_12 > max_val / 125` (`0000:8142..81C6`).
      - Starts major step `loc_1E = loc_12`, multiplying by alternating `2 / 5`
        until `loc_1E > max_val / 10` (`0000:81C8..826F`).
    """
    max_val = max(1e-3, float(ddepth(max_depth_mm, is_metric_length)))
    minor_step = 0.05 if is_metric_length else 0.001
    lim_minor = max_val / 125.0
    mult = 5.0
    while minor_step <= lim_minor:
        minor_step *= mult
        mult = 2.0 if mult == 5.0 else 5.0

    major_step = minor_step
    lim_major = max_val / 10.0
    mult = 2.0
    while major_step <= lim_major:
        major_step *= mult
        mult = 2.0 if mult == 5.0 else 5.0

    minor: list[float] = []
    v = 0.0
    while v <= max_val + 1e-9:
        minor.append(round(v, 5))
        v += minor_step

    major: list[float] = []
    v = 0.0
    while v <= max_val + 1e-9:
        major.append(round(v, 5))
        v += major_step

    if max_val < 0.999:
        fmt = "{:.3f}"
    elif max_val < 99.9:
        fmt = "{:.1f}"
    else:
        fmt = "{:.0f}"

    return AxisSpec(
        label=f"DEPTH{dunit(is_metric_length)}",
        vmin=0.0,
        vmax=max_val,
        minor_ticks=minor,
        major_ticks=major,
        fmt=fmt,
    )


def hardness_axis_ticks(max_hv: float = 983.0, hardness_scale: str = "RC") -> AxisSpec:
    """
    Exact verbatim `HARDNESS.AXIS` (`0000:862D..8951`):
      - `HV` scale (`86B3..86CB`): `n_ticks = round(max_hv / 100)`, ticks every `100 HV`, labels every `100` or `300 HV`.
      - `RC` scale (`86CE..86EE`): converts `max_hv` via `RCREG`, `n_ticks = round(max_rc / 10)`, ticks every `10 RC`.
    """
    hs = (hardness_scale or "RC").strip().upper()
    if hs == "HV":
        vmax = max(100.0, float(max_hv))
        n_ticks = max(1, int(round(vmax / 100.0)))
        minor = [float(i * 100) for i in range(n_ticks + 1)]
        step = 1 if (n_ticks / 10.0) <= 2.0 else 2
        major = [float(i * 100) for i in range(0, n_ticks + 1, step)]
        return AxisSpec(
            label="HARDNESS (HV)",
            vmin=0.0,
            vmax=float(n_ticks * 100),
            minor_ticks=minor,
            major_ticks=major,
            fmt="{:.0f}",
        )
    max_rc = max(10.0, float(rcreg(max_hv, "RC")))
    n_ticks = max(1, int(round(max_rc / 10.0)))
    minor = [float(i * 10) for i in range(n_ticks + 1)]
    major = [float(i * 10) for i in range(0, n_ticks + 1, 1 if n_ticks <= 8 else 2)]
    return AxisSpec(
        label="HARDNESS (RC)",
        vmin=0.0,
        vmax=float(n_ticks * 10),
        minor_ticks=minor,
        major_ticks=major,
        fmt="{:.0f}",
    )
