"""
1D Heat Transfer Solver (Verbatim Decompiled from MMI AC3 v1.2).

Decompiled subroutines from `3A.OBJ` (`0000:`) and `32A.OBJ` (`08E5:`):
  - `CALC.AGIT` (`08E5:0052..0088`): h_eff = h(T) + 0.0008 * agitation_cm_s
  - `CALC.HCP`  (`08E5:0088..01BC`): Fe-C molar specific heat capacity * 0.9991
  - `CALC.HT`   (`08E5:01BC..02DD`): 10-point linear interpolation 0..900 C (INT floor)
  - `CALC.K`    (`08E5:02DD..036F`): k = (36.1 - 7.84*C - 0.00789*T - 0.815*Ni - 1.93*Cr) / 242.0
  - `AC3A:51B3..53C4`: Effective constant Mode-2 h_bar (`G_4D1A`) in IEEE-754 float32
  - `CURRENT.AMB` (`0000:7C88..8038`): Variable quench-bath temperature from enthalpy loss
  - `JPRAT2`    (`08E5:90C0..A40C`):
      * Modes 1/2 (`accuracy_mode != 3`, `08E5:919B..9792`): Analytical 1D Fourier series
        with k=0.075, cp=0.15, rho=7.82, L_eff = R_cm * (1.0 flat / 0.6 round).
      * Mode 3 (`accuracy_mode == 3`, `08E5:9797..A401`): N=8 Explicit FDM with ghost node
        T[N]=T[N-2], `ARR_35F0` carbon mapping over nodes 1..19, `CURRENT.AMB`, oscillation
        restart (`safety = safety^2`, abort if `safety > 3.0`), and early exit at
        `T <= T_amb + 0.2777 C`.
      * Shared final ambient ramp (`08E5:92D0..93F4`) for both analytical and FDM modes.
  - `JPROT2`    (`08E5:A40C..A5F5`): Transcendental root finder (m*pi + beta)*inv_Bi = cot(beta)
  - `JTCOOL`    (`08E5:A5F5..A9BC`): CCT-screen cooling-curve log-time projection past Ac3
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math

import numpy as np

from .data_loader import SteelComposition
from .exceptions import HeatTransferDivergenceError
from .units import tentothe


RHO_STEEL = 7.82  # g/cm^3 (exact 08E5:9174: G_4D02 = 7.82)
LN10_QB = 2.303   # exact 0000:4D0E: LN10 = 2.303


@dataclass
class HeatTransferResult:
    times_s: np.ndarray          # shape (54,) exact AC3 .PRN output grid
    depths_mm: np.ndarray        # shape (20,), node 0 = surface (0 mm), node 19 = core (R mm)
    temps_c: np.ndarray          # shape (54, 20)
    htcoefs: np.ndarray          # shape (54,) printed surface h(t) (NO agitation, 0000:6105..6143)
    cooling_rate_700: np.ndarray # shape (20,) cooling rate at 700°C in °C/hr
    t8_5_s: np.ndarray           # shape (20,) cooling time 800->500°C in seconds
    fine_times_s: np.ndarray     # alias/grid for compatibility
    fine_temps_c: np.ndarray     # alias/grid for compatibility
    quen_temps_c: np.ndarray = field(default_factory=lambda: np.zeros(54, dtype=float))


def ac3_time_grid(n_steps: int = 54) -> np.ndarray:
    """Exact 54-step AC3 logarithmic time grid (`0000:4ED7..4F2E`): t[0]=0, t[k]=1.25^(k-1)."""
    t = np.zeros(n_steps, dtype=float)
    t[1:] = 1.25 ** np.arange(n_steps - 1)
    return t


def calc_agit_exact(h_val: float, agitation_cm_s: float) -> float:
    """Exact decompiled `CALC.AGIT` (`08E5:0052..0088`): h_eff = h(T) + 0.0008 * AGIT."""
    return float(h_val) + 0.0008 * float(agitation_cm_s)


def calc_k_exact(C: float, T_c: np.ndarray, Ni: float, Cr: float) -> np.ndarray:
    """
    Exact decompiled `CALC.K` (`08E5:02DD..036F`) in cal/(cm*s*°C).
    No artificial 0.03 floor exists in AC3.EXE; use only a 1e-6 numerical guard.
    """
    k_btu = 36.1 - 7.84 * C - 0.00789 * T_c - 0.815 * Ni - 1.93 * Cr
    return np.maximum(1e-6, k_btu / 242.0)


def calc_hcp_exact(C: float, T_c: np.ndarray) -> np.ndarray:
    """
    Exact decompiled `CALC.HCP` (`08E5:0088..01BC`) in cal/(g*°C).
    No artificial 0.08 floor exists in AC3.EXE; use only a 1e-6 numerical guard.
    """
    cp_fe = 0.001932 * T_c - 4.278e-7 * (T_c ** 2) + 6.156
    n_c = C / 12.0
    x_c = n_c / ((100.0 - C) / 55.85 + n_c)
    x_fe = 1.0 - x_c
    cp = ((x_c * 12.0) + (x_fe * cp_fe)) / (C * 0.12 + (100.0 - C) * 0.5585)
    return np.maximum(1e-6, cp * 0.9991)


def calc_ht_exact(T_surf_c: float, h_values_10: np.ndarray) -> float:
    """
    Exact decompiled `CALC.HT` (`08E5:01BC..02DD`): 10-point linear interpolation 0..900°C.
    Uses QuickBASIC `INT()` floor (`08E5:01D4: B$INT4`) so negative cryo temps map to `idx <= 0`.
    """
    t = float(T_surf_c)
    idx = int(math.floor(t / 100.0))
    if idx <= 0 or float(h_values_10[1]) == 0.0:
        return float(h_values_10[0])
    if idx >= 9:
        return float(h_values_10[9])
    a = float(h_values_10[idx + 1]) - float(h_values_10[idx])
    b = float(h_values_10[idx]) - idx * a
    return (t * a) / 100.0 + b


def _calc_ht_f32(T_surf_c: np.float32, h_values_10_f32: np.ndarray) -> np.float32:
    """IEEE-754 single-precision `CALC.HT` (`08E5:01BC..02DD`) used by `AC3A:52DC`."""
    idx = int(math.floor(float(T_surf_c / np.float32(100.0))))
    if idx <= 0 or float(h_values_10_f32[1]) == 0.0:
        return np.float32(h_values_10_f32[0])
    if idx >= 9:
        return np.float32(h_values_10_f32[9])
    a = np.float32(h_values_10_f32[idx + 1] - h_values_10_f32[idx])
    b = np.float32(h_values_10_f32[idx] - np.float32(idx) * a)
    return np.float32(np.float32(np.float32(T_surf_c * a) / np.float32(100.0)) + b)


def calc_h_eff_mode2(h_values_10: list[float] | np.ndarray, aus_temp: float, quench_temp: float) -> float:
    """
    Exact decompiled `AC3A:51B3..53C4` effective constant heat transfer coefficient `G_4D1A`.

    In `AC3.EXE`, the caller supplies `END_QUENCH_TEMP` (`[0x4C9A]`) as the lower bound
    (passed here as `quench_temp` for backward-compatible signature). The loop accumulates
    `T = T + step` in QuickBASIC IEEE-754 single precision (`np.float32`), which causes
    10 iterations vs 11 iterations depending on float32 rounding at `AUS_TEMP`
    (e.g. `S008_XC80H333` 10 iters -> 0.0080 vs `R021_RAND` 11 iters -> 0.0084).
    """
    pts = np.asarray(h_values_10, dtype=float)
    if len(pts) == 9:
        pts = np.concatenate([[pts[0]], pts])
    pts32 = pts.astype(np.float32)

    if float(pts32[1]) == 0.0:  # 0000:51C3..520D
        return float(pts32[0])

    aus32 = np.float32(aus_temp)
    end32 = np.float32(quench_temp)
    span32 = np.float32(aus32 - end32)
    step32 = np.float32(span32 / np.float32(10.0))
    if step32 == np.float32(0.0):
        return float(_calc_ht_f32(aus32, pts32))

    h_sum = np.float32(0.0)
    h_max = np.float32(0.0)
    T = end32
    for _ in range(25):  # 0000:52C9..539B
        if step32 > np.float32(0.0):
            if T > aus32:
                break
        else:
            if T < aus32:
                break
        hv = _calc_ht_f32(T, pts32)
        if hv > h_max:
            h_max = hv
        h_sum = np.float32(h_sum + hv)
        T = np.float32(T + step32)

    return float(np.float32(np.float32(np.float32(h_sum / np.float32(10.0)) + h_max) / np.float32(2.0)))


def current_ambient_exact(
    temps_vec: np.ndarray,
    geometry: str,
    radius_mm: float,
    aus_temp: float,
    start_quench_temp: float,
    end_quench_temp: float,
    use_uniform_dx: bool = False,
    dx_mm: float = 0.0,
    depths_mm: np.ndarray | None = None,
) -> float:
    """
    Exact decompiled `CURRENT.AMB` (`0000:7C88..8038`).

    Computes instantaneous quench-bath temperature from the part's remaining enthalpy
    above `END_QUENCH_TEMP` (`[0x4C9A]`) normalized by `G_4E4C` (`08E5:910A..9164`).
    For round bars (`GEOM_FLAG == 0`, `0000:7E08..7F86`), AC3.EXE computes
    `sqrt((T[k] - end_qt) * (T[k+1] - end_qt))` — note that when both nodes cool below
    `end_qt` during the final ambient ramp, the product is positive so bath temp drops
    slightly below `end_qt` (verified in `S068_VBATH_M2` / `S069_VBATH_M3` step 53).
    """
    start_qt = float(start_quench_temp)
    end_qt = float(end_quench_temp)
    r = float(radius_mm)
    g_4e4c = (float(aus_temp) - end_qt) * (r if geometry == "flat" else r * r)  # 08E5:910A..9164

    if end_qt == start_qt or g_4e4c == 0.0:  # 0000:7C90..7CE3
        return start_qt

    n = len(temps_vec)
    rem = 0.0
    if geometry == "flat":  # GEOM_FLAG != 0 (0000:7D00..7E05)
        for k in range(n - 1):
            t_avg = ((float(temps_vec[k]) - end_qt) + (float(temps_vec[k + 1]) - end_qt)) / 2.0
            dv = float(dx_mm) if use_uniform_dx else float(depths_mm[k + 1] - depths_mm[k])
            rem += t_avg * dv
    else:  # round, GEOM_FLAG == 0 (0000:7E08..7F86)
        for k in range(n - 1):
            prod = (float(temps_vec[k]) - end_qt) * (float(temps_vec[k + 1]) - end_qt)
            t_geom = math.sqrt(max(0.0, prod))
            if use_uniform_dx:
                r0 = r - k * float(dx_mm)
                r1 = r - (k + 1) * float(dx_mm)
            else:
                r0 = r - float(depths_mm[k])
                r1 = r - float(depths_mm[k + 1])
            rem += t_geom * (r0 * r0 - r1 * r1)

    amb = ((g_4e4c - rem) * (end_qt - start_qt) / g_4e4c) + start_qt  # 0000:7F89..7FC1
    if amb > end_qt:  # 0000:7FC6..7FEB
        amb = end_qt
    if amb < start_qt:  # 0000:7FF0..8015
        amb = start_qt
    return float(amb)


def _apply_final_ambient_ramp_92d0(
    temps_out: np.ndarray,
    end_quench_temp: float,
    final_ambient_temp: float,
) -> None:
    """
    Exact shared final-ambient cooling ramp (`08E5:92D0..93F4`, jumped to by Mode-3 at `08E5:A3FE`).
    """
    n_steps = temps_out.shape[0]
    loc_24 = n_steps  # 1-based scan from 54 down to 1
    while loc_24 >= 1:
        if abs(float(temps_out[loc_24 - 1, -1]) - end_quench_temp) <= 0.2777:  # 08E5:92D6..9307
            loc_24 -= 1
        else:
            break
    loc_24 += 1  # 08E5:9318
    if loc_24 <= n_steps - 1:  # 08E5:931B..9321
        dT = (end_quench_temp - final_ambient_temp) / float(n_steps - loc_24)  # 08E5:9324..9347
        for k in range(loc_24 + 1, n_steps + 1):  # 08E5:934C..939A
            temps_out[k - 1, 0] = temps_out[k - 2, 0] - dT
            temps_out[k - 1, 1:] = temps_out[k - 1, 0]  # 08E5:93A2..93F2


def _jprot2_pair(m_base: int, inv_Bi: float) -> tuple[tuple[float, float], tuple[float, float]]:
    """
    Exact decompiled `JPROT2` (`08E5:A40C..A5F5`) solving `(m*pi + beta) * inv_Bi = cot(beta)`
    for the pair of 1-based root indices `(m_base, m_base + 1)`.
    """
    roots: list[tuple[float, float]] = []
    for m1 in (m_base, m_base + 1):
        base = float(m1 - 1) * 3.141593  # 08E5:A46C
        lo = 0.0                          # 08E5:A487
        hi = 1.5708                       # 08E5:A497
        mid = 0.5 * (lo + hi)
        for _ in range(60):
            mid = 0.5 * (lo + hi)         # 08E5:A4B7
            if mid < 1e-12:
                f = -1e12
            else:
                f = (base + mid) * inv_Bi - (math.cos(mid) / math.sin(mid))  # 08E5:A4FB
            if (mid - lo) <= 1e-5:        # 08E5:A518..A535
                break
            if f < 0.0:                   # 08E5:A53A..A551
                lo = mid
            elif f == 0.0:                # 08E5:A554..A56B
                break
            else:                         # 08E5:A56E..A57E
                hi = mid
        roots.append((base + mid, mid))
    return roots[0], roots[1]


def compute_jtcool_curve(
    times_s: np.ndarray,
    temps_node_c: np.ndarray,
    ac3_c: float,
    log_t_min: float = 0.0,
) -> tuple[float, np.ndarray, np.ndarray]:
    """
    Exact decompiled `JTCOOL` (`08E5:A5F5..A9BC`): computes `t_zero` (crossing of `Ac3`)
    and projected `(log10(t - t_zero), T)` coordinates for CCT-screen cooling overlay.
    """
    t_min = float(tentothe(log_t_min))  # 08E5:A605..A615
    if float(temps_node_c[0]) < ac3_c:  # 08E5:A64C..A666
        t_zero = t_min
    elif float(temps_node_c[-1]) >= ac3_c:  # 08E5:A69B..A6B5
        t_zero = float(times_s[-1])
    else:  # 08E5:A6B8..A7C5
        t_zero = float(times_s[-1])
        for s in range(1, len(times_s)):
            if float(temps_node_c[s]) <= ac3_c:
                slope = (float(temps_node_c[s]) - float(temps_node_c[s - 1])) / (
                    float(times_s[s]) - float(times_s[s - 1])
                )
                t_zero = float(times_s[s]) - (float(temps_node_c[s]) - ac3_c) / slope
                break

    log_ts: list[float] = []
    valid_temps: list[float] = []
    started = False
    for s in range(len(times_s)):  # 08E5:A7C8..A9AE
        dt_eff = float(times_s[s]) - t_zero
        if dt_eff <= t_min:
            continue
        lt = math.log(dt_eff) / LN10_QB  # 08E5:A810..A835
        tv = float(temps_node_c[s])
        if not started:
            log_ts.append(lt)
            valid_temps.append(tv)
            started = True
        else:
            if lt > 2000.0 or tv < 50.0:  # 08E5:A8C8..A91C
                break
            log_ts.append(lt)
            valid_temps.append(tv)

    return t_zero, np.asarray(log_ts, dtype=float), np.asarray(valid_temps, dtype=float)


def build_h_function(h_values_10: list[float], agitation_cm_s: float = 0.0):
    """Exact decompiled `CALC.HT` + `CALC.AGIT` (`08E5:0052`): h_eff = h(T) + 0.0008 * AGIT."""
    pts = np.asarray(h_values_10, dtype=float)
    if len(pts) == 9:
        pts = np.concatenate([[pts[0]], pts])
    agit = max(0.0, float(agitation_cm_s))

    def h_func(T_surf: float) -> float:
        return calc_agit_exact(calc_ht_exact(T_surf, pts), agit)

    # Attach raw table & agitation so solve_heat_transfer can run Mode 2 & Mode 3 verbatim
    h_func._h_values_10 = pts
    h_func._agitation_cm_s = agit
    return h_func


def _compute_cooling_metrics(times_out: np.ndarray, temps_out: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    n_nodes = temps_out.shape[1]
    vr_700 = np.zeros(n_nodes)
    t8_5 = np.zeros(n_nodes)
    for j in range(n_nodes):
        Tj = temps_out[:, j]
        k700 = int(np.argmax(Tj < 700.0))
        if k700 > 0:
            dT = max(1e-3, Tj[k700 - 1] - Tj[k700])
            dt_step = max(1e-4, times_out[k700] - times_out[k700 - 1])
            vr_700[j] = (dT / dt_step) * 3600.0
        else:
            vr_700[j] = 1.0
        t800 = float(np.interp(800.0, Tj[::-1], times_out[::-1])) if Tj[0] >= 800.0 else 0.0
        t500 = float(np.interp(500.0, Tj[::-1], times_out[::-1]))
        t8_5[j] = max(0.05, t500 - t800)
    return vr_700, t8_5


def solve_jprat2_analytical(
    T0: float,
    T_quench: float,
    diameter_mm: float,
    geometry: str,
    h_values_10: np.ndarray,
    agitation_cm_s: float = 0.0,
    times_out: np.ndarray | None = None,
    n_nodes: int = 20,
    depths_mm: np.ndarray | None = None,
    end_quench_temp: float | None = None,
    final_ambient_temp: float | None = None,
    strict_f32: bool = False,
) -> HeatTransferResult:
    """
    Exact verbatim `JPRAT2` Mode-1/2 Analytical Fourier Series Solver (`08E5:919B..9792`
    + `JPROT2` `08E5:A40C..A5F5` + `AC3A:51B3..53C4` + `CURRENT.AMB` `0000:7C88..8038`).
    """
    # Exact verbatim QuickBASIC 4.5 single-precision (IEEE-754 float32) execution (08E5:919B..9792)
    f32 = np.float32
    if times_out is None:
        times_out = ac3_time_grid(54)
    times_f = np.zeros(len(times_out), dtype=np.float32)
    times_f[0] = f32(0.0)
    if len(times_f) > 1:
        times_f[1] = f32(1.0)
    for i in range(2, len(times_f)):
        times_f[i] = f32(times_f[i - 1] * f32(1.25))

    # GOSUB 515F (0000:515F..51AE) temperature clamps
    start_qt = f32(T_quench)
    end_qt = f32(max(float(start_qt if end_quench_temp is None else f32(end_quench_temp)), float(start_qt)))
    final_amb = f32(min(float(end_qt if final_ambient_temp is None else f32(final_ambient_temp)), float(end_qt)))

    k_const = f32(0.075)       # 08E5:91F3
    cp_const = f32(0.15)       # 08E5:9203
    rho = f32(RHO_STEEL)       # 08E5:9174 (7.82)
    alpha = f32(k_const / f32(cp_const * rho))

    R_mm = f32(f32(diameter_mm) / f32(2.0))
    R_cm = f32(f32(diameter_mm) / f32(20.0))
    geom_fac = f32(1.0) if geometry == "flat" else f32(0.6)  # 08E5:91B0 (1.0) vs 91C3 (0.6)
    L_eff = f32(R_cm * geom_fac)
    fo_rate = f32(alpha / f32(L_eff * L_eff))

    # h_bar WITHOUT agitation for printing (0000:6133..6143); h_eff WITH agitation for JPROT2 (A41E)
    h_bar = f32(calc_h_eff_mode2(h_values_10, float(T0), float(end_qt)))
    h_eff = f32(calc_agit_exact(float(h_bar), max(0.0, float(agitation_cm_s))))
    inv_Bi = f32(k_const / max(1e-12, float(f32(h_eff * L_eff))))  # JPROT2 [bp - 0x18]
    T0_f = f32(T0)
    T_mid = f32(f32(start_qt + end_qt) / f32(2.0))                 # 08E5:91C8..91E3

    if depths_mm is None:
        depths_arr = np.linspace(0.0, float(R_mm), n_nodes)
    else:
        depths_arr = np.asarray(depths_mm, dtype=float)
        n_nodes = len(depths_arr)

    temps_out = np.zeros((len(times_f), n_nodes), dtype=float)
    temps_out[0, :] = float(T0_f)

    # Cache JPROT2 root pairs across all 20 nodes (inv_Bi is constant for the run)
    cached_lams: list[np.float32] = []
    cached_betas: list[np.float32] = []

    def _ensure_roots(count: int) -> None:
        while len(cached_lams) < count:
            m_base = len(cached_lams) + 1
            r0, r1 = _jprot2_pair(m_base, float(inv_Bi))
            cached_lams.append(f32(r0[0]))
            cached_betas.append(f32(r0[1]))
            cached_lams.append(f32(r1[0]))
            cached_betas.append(f32(r1[1]))

    for j in range(n_nodes):  # 08E5:9236..92CD
        x_star = f32(f32(f32(R_cm - f32(f32(depths_arr[j]) / f32(10.0))) * geom_fac) / L_eff)  # 08E5:9267..941A
        As: list[np.float32] = []
        lams: list[np.float32] = []
        sum_A = f32(0.0)
        n_cur = 0
        if strict_f32:
            from .qb_math import fpa_cos4, fpa_exp4, fpa_sin4
            _sin32, _cos32, _exp32 = fpa_sin4, fpa_cos4, fpa_exp4
        else:
            _sin32 = lambda v: f32(math.sin(float(v)))
            _cos32 = lambda v: f32(math.cos(float(v)))
            _exp32 = lambda v: f32(math.exp(float(v)))
        while True:  # 08E5:945F..95E4
            _ensure_roots(n_cur + 2)
            for idx2 in range(2):
                lam = cached_lams[n_cur + idx2]
                b = cached_betas[n_cur + idx2]
                sin_b = _sin32(b)
                a = f32(
                    f32(f32(2.0) * f32(sin_b * _cos32(f32(lam * x_star))))
                    / f32(f32(sin_b * _cos32(b)) + lam)
                )
                if idx2 == 1:
                    a = f32(-a)
                lams.append(lam)
                As.append(a)
                sum_A = f32(sum_A + a)
            n_cur += 2
            if 0.995 <= float(sum_A) <= 1.005 or n_cur >= 498:  # 08E5:9592..95E4
                break

        lam2_arr = np.array(lams, dtype=np.float32) ** np.float32(2.0)
        As_arr = np.array(As, dtype=np.float32)
        if not strict_f32:
            # Fast vectorized IEEE-754 float32 summation with exact 08E5:9687 (>30) & 9705 (<=5e-5) breaks
            fo_vec = (times_f[1:] * fo_rate).astype(np.float32)
            arg_mat = (fo_vec[:, None] * lam2_arr[None, :]).astype(np.float32)
            over30 = arg_mat > np.float32(30.0)
            safe_arg = np.where(over30, np.float32(0.0), arg_mat)
            terms = np.where(over30, np.float32(0.0), (As_arr[None, :] * np.exp(-safe_arg, dtype=np.float32)).astype(np.float32))
            cs = np.cumsum(terms, axis=1, dtype=np.float32)
            prev_cs = np.empty_like(cs)
            prev_cs[:, 0] = np.float32(0.0)
            prev_cs[:, 1:] = cs[:, :-1]
            # Exact 08E5:9705..970C: break after adding term k when |(prev - theta)/theta| <= 5e-5
            with np.errstate(divide="ignore", invalid="ignore"):
                rel = np.where(cs != np.float32(0.0), np.abs((prev_cs - cs) / cs), np.float32(1.0))
            stop_after = (rel <= np.float32(5e-5)) & (~over30)
            # First k where either over30 (take prev_cs) or stop_after (take cs)
            any_stop = over30 | stop_after
            has_stop = np.any(any_stop, axis=1)
            first_k = np.argmax(any_stop, axis=1)
            row_idx = np.arange(len(fo_vec))
            theta_stop = np.where(over30[row_idx, first_k], prev_cs[row_idx, first_k], cs[row_idx, first_k])
            theta_vec = np.where(has_stop, theta_stop, cs[:, -1]).astype(np.float32)
            t_vec = ((T0_f - T_mid) * theta_vec + T_mid).astype(np.float32)
            t_vec = np.maximum(t_vec, end_qt)
            temps_out[1:, j] = t_vec.astype(float)
        else:
            lam2 = [f32(lv * lv) for lv in lams]
            for s in range(1, len(times_f)):  # 08E5:95F1..978F
                fo = f32(times_f[s] * fo_rate)
                theta = f32(0.0)
                for k in range(n_cur):  # 08E5:962F..971B
                    prev = theta
                    arg = f32(lam2[k] * fo)
                    if float(arg) > 30.0:  # 08E5:9687..968E
                        break
                    theta = f32(prev + f32(As[k] * _exp32(f32(-arg))))
                    if float(theta) != 0.0 and abs(float(f32(f32(prev - theta) / theta))) <= 5e-5:  # 08E5:9705..970C
                        break
                t_val = f32(f32(f32(T0_f - T_mid) * theta) + T_mid)  # 08E5:971E..9754
                if float(t_val) < float(end_qt):                      # 08E5:9769..9783
                    t_val = end_qt
                temps_out[s, j] = float(t_val)

    # Shared final ambient ramp (08E5:92D0..93F4)
    _apply_final_ambient_ramp_92d0(temps_out, float(end_qt), float(final_amb))

    # Printed HTCOEF in Mode 1/2 is G_4D1A WITHOUT agitation (0000:6133..6143)
    times_f64 = times_f.astype(float)
    ht_out = np.full(len(times_f64), float(h_bar), dtype=float)
    quen_out = np.array(
        [
            current_ambient_exact(
                temps_out[s],
                geometry=geometry,
                radius_mm=float(R_mm),
                aus_temp=float(T0_f),
                start_quench_temp=float(start_qt),
                end_quench_temp=float(end_qt),
                use_uniform_dx=False,
                depths_mm=depths_arr,
            )
            for s in range(len(times_f64))
        ],
        dtype=float,
    )
    vr_700, t8_5 = _compute_cooling_metrics(times_f64, temps_out)

    return HeatTransferResult(
        times_s=times_f64,
        depths_mm=depths_arr,
        temps_c=temps_out,
        htcoefs=ht_out,
        cooling_rate_700=vr_700,
        t8_5_s=t8_5,
        fine_times_s=times_f64,
        fine_temps_c=temps_out,
        quen_temps_c=quen_out,
    )


def solve_jprat2_fdm(
    T0: float,
    T_quench: float,
    diameter_mm: float,
    geometry: str,
    h_func,
    comp: SteelComposition | None = None,
    times_out: np.ndarray | None = None,
    n_nodes: int = 20,
    depths_mm: np.ndarray | None = None,
    end_quench_temp: float | None = None,
    final_ambient_temp: float | None = None,
    carbon_profile: np.ndarray | None = None,
    strict_f32: bool = False,
) -> HeatTransferResult:
    """
    Exact verbatim `JPRAT2` Mode-3 Explicit N=8 Finite-Difference Solver (`08E5:9797..A401`).
    """
    _dtype = np.float32 if strict_f32 else float
    if times_out is None:
        times_out = ac3_time_grid(54)

    # GOSUB 515F (0000:515F..51AE) temperature clamps
    start_qt = float(T_quench)
    end_qt = max(float(start_qt if end_quench_temp is None else end_quench_temp), start_qt)
    final_amb = min(float(end_qt if final_ambient_temp is None else final_ambient_temp), end_qt)

    C_base = float(comp.C) if comp is not None else 0.37
    Ni = float(comp.Ni) if comp is not None else 0.16
    Cr = float(comp.Cr) if comp is not None else 0.16

    N = 8  # Exact 08E5:9797: mov word ptr [bp - 0x74], 8
    R_mm = diameter_mm / 2.0
    R_cm = diameter_mm / 20.0
    dr = (diameter_mm / ((N - 1) * 2.0)) / 10.0  # 08E5:9815..9851
    dr2 = dr * dr                                 # 08E5:9870
    dr2_2 = 2.0 * dr                              # 08E5:988A
    dx_mm = dr * 10.0                             # 08E5:9A1C
    rho = RHO_STEEL                               # 08E5:9174 (7.82)

    if depths_mm is None:
        depths_mm = np.linspace(0.0, R_mm, n_nodes)
    else:
        depths_mm = np.asarray(depths_mm, dtype=float)
        n_nodes = len(depths_mm)

    if carbon_profile is not None and len(carbon_profile) == n_nodes:
        c_prof = np.asarray(carbon_profile, dtype=float)
    else:
        c_prof = np.full(n_nodes, C_base, dtype=float)

    # Exact `08E5:98A0..9923` (`ARR_35F0`) carbon mapping: scans ONLY nodes 1..19 (0..18),
    # leaving `c_fdm[i] = 0.0` (`ARR_34EC[0]`) when `d_pos > depths_mm[18]`!
    c_fdm = np.zeros(N, dtype=float)
    d_pos = 0.0
    for i in range(N):
        idx_found = 0
        for j in range(min(19, n_nodes)):  # 08E5:98F1: cmp ax, 0x13
            if float(depths_mm[j]) >= d_pos:
                idx_found = j + 1
                break
        c_fdm[i] = float(c_prof[idx_found - 1]) if idx_found > 0 else 0.0
        d_pos += dx_mm

    k_base_vec = 36.1 - 7.84 * c_fdm - 0.815 * Ni - 1.93 * Cr
    n_c_vec = c_fdm / 12.0
    x_c_vec = n_c_vec / ((100.0 - c_fdm) / 55.85 + n_c_vec)
    x_fe_vec = 1.0 - x_c_vec
    cp_den_vec = (c_fdm * 0.12 + (100.0 - c_fdm) * 0.5585) / 0.9991

    r_int = R_cm - np.arange(1, N - 1) * dr
    inv_r_dr2 = 1.0 / (r_int * dr2_2)
    is_flat = geometry == "flat"
    geom_dt_div = 1.0 if is_flat else 1.2  # 08E5:9B26..9B40
    var_bath = end_qt != start_qt

    h_pts = getattr(h_func, "_h_values_10", None)
    agit_add = float(getattr(h_func, "_agitation_cm_s", 0.0)) * 0.0008

    # Precompute interior interpolation indices (08E5:A1BE..A2D3)
    interp_idx = np.array(
        [int(math.floor(float(depths_mm[m]) / dx_mm + 1.0)) - 1 for m in range(1, n_nodes - 1)],
        dtype=int,
    )
    interp_idx = np.clip(interp_idx, 0, N - 2)
    interp_frac = (depths_mm[1:-1] / 10.0) - (interp_idx * dr)

    safety = 1.1  # 08E5:90D3
    temps_out = np.zeros((len(times_out), n_nodes), dtype=float)

    # Pure-Python scalar lists for the N=8 explicit loop (20x-40x faster than 8-elem NumPy dispatch)
    kb_l = [float(x) for x in k_base_vec]
    xc12_l = [float(x * 12.0) for x in x_c_vec]
    xfe_l = [float(x) for x in x_fe_vec]
    inv_cpden_l = [1.0 / float(x) for x in cp_den_vec]
    inv_r_dr2_l = [float(x) for x in inv_r_dr2]
    inv_242 = 1.0 / 242.0
    inv_rho = 1.0 / rho
    inv_dr2 = 1.0 / dr2
    inv_R_dr = 1.0 / (R_cm * dr)
    times_l = [float(x) for x in times_out]
    n_times = len(times_l)
    h_pts_l = [float(x) for x in h_pts] if h_pts is not None else None
    interp_idx_l = [int(x) for x in interp_idx]
    interp_frac_l = [float(x) for x in interp_frac]
    inv_dr = 1.0 / dr

    while safety < 3.0:
        temps_out[0, :] = T0
        T = [float(T0)] * (N + 1)
        T_new = [0.0] * (N + 1)
        t = 0.0
        out_i = 1
        restart = False
        steps = 0
        inv_s_g = 1.0 / (safety * geom_dt_div)
        t_target = times_l[1] if n_times > 1 else 0.0
        dt_cap = (times_l[1] - times_l[0]) if n_times > 1 else 0.0
        a_l = [0.0] * N

        while out_i < n_times and steps < 500000:
            steps += 1
            for i in range(N):
                ti = T[i]
                ki = (kb_l[i] - 0.00789 * ti) * inv_242
                if ki < 1e-6:
                    ki = 1e-6
                cpi = (xc12_l[i] + xfe_l[i] * (0.001932 * ti - 4.278e-7 * ti * ti + 6.156)) * inv_cpden_l[i]
                if cpi < 1e-6:
                    cpi = 1e-6
                a_l[i] = ki * inv_rho / cpi
                if i == 0:
                    k0 = ki

            t0_s = T[0]
            if h_pts_l is not None:
                ih = int(math.floor(t0_s * 0.01))
                if ih <= 0 or h_pts_l[1] == 0.0:
                    h1 = h_pts_l[0] + agit_add
                elif ih >= 9:
                    h1 = h_pts_l[9] + agit_add
                else:
                    ha = h_pts_l[ih + 1] - h_pts_l[ih]
                    h1 = (t0_s * ha) * 0.01 + (h_pts_l[ih] - ih * ha) + agit_add
            else:
                h1 = float(h_func(t0_s))

            if var_bath:  # 08E5:9A21..9A4D
                T_amb = current_ambient_exact(
                    np.asarray(T[:N], dtype=float),
                    geometry=geometry,
                    radius_mm=R_mm,
                    aus_temp=T0,
                    start_quench_temp=start_qt,
                    end_quench_temp=end_qt,
                    use_uniform_dx=True,
                    dx_mm=dx_mm,
                )
            else:
                T_amb = start_qt

            a0 = a_l[0]
            dt_surf = dr2 / (((h1 * dr / k0 + 1.0) * a0) * 2.0)  # 08E5:9A96
            dt_int = dr2 / (a0 * 2.0)                             # 08E5:9ABD
            dt = (dt_surf if dt_surf < dt_int else dt_int) * inv_s_g
            if dt > dt_cap:
                dt = dt_cap

            t += dt  # 08E5:9BC3
            adt0 = dt * a0
            h1_dr22_k0 = h1 * dr2_2 / k0

            # Surface node j=0 (08E5:9BEC..9D4C) — uses T_amb, NOT clamped to end_qt
            base_s = ((h1_dr22_k0 * T_amb + 2.0 * T[1] + (dr2 / adt0 - h1_dr22_k0 - 2.0) * t0_s) * adt0) * inv_dr2
            if is_flat:
                T_new[0] = base_s
                for i in range(1, N):
                    r_i = dt * a_l[i] * inv_dr2
                    T_new[i] = (T[i + 1] + T[i - 1]) * r_i + (1.0 - 2.0 * r_i) * T[i]
            else:
                T_new[0] = base_s - ((T[1] - t0_s) * inv_R_dr) * adt0
                for i in range(1, N - 1):
                    adti = dt * a_l[i]
                    T_new[i] = (
                        ((T[i + 1] + T[i - 1] - 2.0 * T[i]) * adti * inv_dr2)
                        - ((T[i + 1] - T[i - 1]) * inv_r_dr2_l[i - 1]) * adti
                        + T[i]
                    )
                T_new[N - 1] = (((T[N] + T[N - 2] - 2.0 * T[N - 1]) * 2.0) * (dt * a_l[N - 1]) * inv_dr2) + T[N - 1]

            # 08E5:A05B..A0E2: explicit oscillation guard (restart with safety^2; abort if safety > 3.0)
            osc = False
            for i in range(1, N):
                if T_new[i] - T[i] > 0.001:
                    osc = True
                    break
            if osc:
                safety = safety * safety
                if safety > 3.0:
                    raise HeatTransferDivergenceError(
                        f"Explicit FDM solver diverged (safety={safety:.3f} > 3.0, JPRAT2 08E5:A0C9..A0DF)"
                    )
                restart = True
                break

            # 08E5:A0E5..A11C: clamp ONLY interior/core nodes 1..N-1 to >= end_qt
            for i in range(1, N):
                if T_new[i] < end_qt:
                    T_new[i] = end_qt
            # 08E5:A131..A169: symmetry ghost node T[N] = T[N-2]
            T_new[N] = T_new[N - 2]

            # 08E5:A16E..A319: single `if t >= times_out[out_i]` BEFORE copying T = T_new
            if t >= t_target:
                temps_out[out_i, 0] = T_new[0]
                for m in range(n_nodes - 2):
                    ii = interp_idx_l[m]
                    temps_out[out_i, m + 1] = T_new[ii] + ((T_new[ii + 1] - T_new[ii]) * inv_dr) * interp_frac_l[m]
                temps_out[out_i, -1] = T_new[N - 1]
                out_i += 1
                if out_i < n_times:
                    t_target = times_l[out_i]
                    dt_cap = t_target - times_l[out_i - 1]

            T[:] = T_new  # 08E5:A31D..A368
            if out_i >= n_times:
                break

            # 08E5:A36A..A3FE: early exit when all nodes <= T_amb + 0.2777 C
            thr = T_amb + 0.2777
            done_cool = True
            for i in range(N):
                if T[i] > thr:
                    done_cool = False
                    break
            if done_cool:
                temps_out[out_i:, :] = end_qt
                break

        if not restart:
            break

    # Shared final ambient ramp (08E5:A3FE -> 08E5:92D0..93F4)
    _apply_final_ambient_ramp_92d0(temps_out, end_qt, final_amb)

    # Printed HTCOEF in Mode 3 is CALC.HT(T_surf) WITHOUT agitation (0000:610A..6130)
    if h_pts is not None:
        ht_out = np.array([calc_ht_exact(float(temps_out[s, 0]), h_pts) for s in range(len(times_out))], dtype=float)
    else:
        ht_out = np.array([float(h_func(float(temps_out[s, 0]))) - agit_add for s in range(len(times_out))], dtype=float)

    quen_out = np.array(
        [
            current_ambient_exact(
                temps_out[s],
                geometry=geometry,
                radius_mm=R_mm,
                aus_temp=T0,
                start_quench_temp=start_qt,
                end_quench_temp=end_qt,
                use_uniform_dx=False,
                depths_mm=depths_mm,
            )
            for s in range(len(times_out))
        ],
        dtype=float,
    )
    vr_700, t8_5 = _compute_cooling_metrics(times_out, temps_out)

    return HeatTransferResult(
        times_s=times_out,
        depths_mm=depths_mm,
        temps_c=temps_out,
        htcoefs=ht_out,
        cooling_rate_700=vr_700,
        t8_5_s=t8_5,
        fine_times_s=times_out,
        fine_temps_c=temps_out,
        quen_temps_c=quen_out,
    )


def solve_heat_transfer(
    T0: float,
    T_quench: float,
    diameter_mm: float,
    geometry: str,             # "round" or "flat"
    h_func,
    comp: SteelComposition | None = None,
    times_out: np.ndarray | None = None,
    n_nodes: int = 20,
    solver_mode: int = 3,
    depths_mm: np.ndarray | None = None,
    end_quench_temp: float | None = None,
    final_ambient_temp: float | None = None,
    carbon_profile: np.ndarray | None = None,
    strict_f32: bool = False,
) -> HeatTransferResult:
    """
    Dispatch to exact AC3.EXE `JPRAT2` solver mode (`08E5:9191..9198`):
      - `solver_mode != 3` (Modes 1 & 2): Analytical 1D Fourier series (`08E5:919B..9792`)
      - `solver_mode == 3` (Mode 3): N=8 Explicit Finite Difference (`08E5:9797..A401`)
    """
    h_pts = getattr(h_func, "_h_values_10", None)
    agit = getattr(h_func, "_agitation_cm_s", 0.0)
    if solver_mode != 3 and h_pts is not None:
        return solve_jprat2_analytical(
            T0=T0,
            T_quench=T_quench,
            diameter_mm=diameter_mm,
            geometry=geometry,
            h_values_10=h_pts,
            agitation_cm_s=agit,
            times_out=times_out,
            n_nodes=n_nodes,
            depths_mm=depths_mm,
            end_quench_temp=end_quench_temp,
            final_ambient_temp=final_ambient_temp,
            strict_f32=strict_f32,
        )
    return solve_jprat2_fdm(
        T0=T0,
        T_quench=T_quench,
        diameter_mm=diameter_mm,
        geometry=geometry,
        h_func=h_func,
        comp=comp,
        times_out=times_out,
        n_nodes=n_nodes,
        depths_mm=depths_mm,
        end_quench_temp=end_quench_temp,
        final_ambient_temp=final_ambient_temp,
        carbon_profile=carbon_profile,
        strict_f32=strict_f32,
    )
