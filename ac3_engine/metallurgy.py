"""
Metallurgical Transformation Model (Verbatim Decompiled from MMI AC3 v1.2).
Implements the exact decompiled subroutines from AC32A.OBJ and AC33A.OBJ:
  - CCTCTRL  (08E5:1540..5AEE): Ac1, Ac3/Acm, Ms/Mf, CCT noses, rows 14..35 (F_eq, FE3C_eq, C-curve coeffs)
  - JHISI    (08E5:86D1..90B5): High-Silicon steel CCT model (Si > 0.6%)
  - SBJPEAR  (08E5:A9BC..AD14): Exact Ferrite/Carbide + Pearlite C-curve nose (Jp_t, Jp_T) for any PCT
  - JBAIN    (08E5:78BB..7F20): Exact Bainite C-curve nose (Jb_t, Jb_T) for any PCT
  - JAREA3   (13BB:0052..494D): Step-by-step cooling-curve integrator with exact C-curve equations:
      * EVAL_PEARL_CURVE (2947): log10(t) - (log10(Jp_t) + 4 * ((T - Jp_T)/(Ac3 - Jp_T))^2)
      * EVAL_BAIN_CURVE  (2A65): log10(t) - (log10(Jb_t) + ((T - Jb_T)/((T_top - Jb_T)*k_side))^3)
      * Cumulative phase bookkeeping (229C..25AD) & Koistinen-Marburger exp(-0.016*(Ms - T)) (0CAE)
"""
from dataclasses import dataclass, field, replace
import math
import numpy as np
from .data_loader import SteelComposition

LN10 = 2.303

# Exact verbatim Grossmann DI(C, GS) cubic polynomials from CCTCTRL (08E5:0D31..128E)
# DI(C) = a0 + a1*C + a2*C^2 + a3*C^3 for ASTM Grain Size 4.0..10.0 in 0.5 steps
GROSSMANN_DI_POLY: dict[float, tuple[float, float, float, float]] = {
    4.0:  (0.148, 1.50, 1.230, -2.84),
    4.5:  (0.136, 1.48, 1.100, -2.63),
    5.0:  (0.126, 1.46, 1.000, -2.45),
    5.5:  (0.097, 1.64, 0.407, -1.94),
    6.0:  (0.089, 1.57, 0.625, -2.24),
    6.5:  (0.087, 1.51, 0.671, -2.28),
    7.0:  (0.086, 1.44, 0.717, -2.29),
    7.5:  (0.108, 1.18, 1.250, -2.65),
    8.0:  (0.101, 1.22, 0.820, -2.04),
    8.5:  (0.086, 1.27, 0.607, -1.87),
    9.0:  (0.072, 1.29, 0.540, -1.86),
    9.5:  (0.076, 1.19, 0.732, -2.03),
    10.0: (0.078, 1.09, 0.927, -2.22),
}


def calc_grain_size_effective_carbon(c_orig: float, grain_size: float) -> float:
    """
    Exact verbatim CCTCTRL ASTM Grain Size carbon-equivalent shift (08E5:0B05..0CED & 0D31..128E):
      Matches Grossmann DI(c_orig, GS) to DI(c_eff, 7.0) in 0.01% C steps within |dc| <= 0.09%
      for c_orig <= 0.80%, rounded to 0.01%.
    """
    gs = max(4.0, min(10.0, int(2.0 * grain_size + 0.5) / 2.0))
    if gs == 7.0 or c_orig > 0.8:
        return c_orig
    a0, a1, a2, a3 = GROSSMANN_DI_POLY[gs]
    di_target = a0 + a1 * c_orig + a2 * (c_orig ** 2) + a3 * (c_orig ** 3)
    b0, b1, b2, b3 = GROSSMANN_DI_POLY[7.0]
    c = c_orig
    while True:
        di7 = b0 + b1 * c + b2 * (c ** 2) + b3 * (c ** 3)
        if abs(di7 - di_target) < 0.01:
            break
        c += 0.01 if di7 < di_target else -0.01
        # Exact 08E5:0C37..0C84: continue while |c - c_orig| <= 0.09 and 0.01 <= c <= 0.80
        if abs(c - c_orig) > 0.09 + 1e-9 or c < 0.01 - 1e-9 or c > 0.80 + 1e-9:
            break
    return int(c * 100.0 + 0.5) / 100.0


def cap_solubility_carbon(comp: SteelComposition, c_val: float, aus_temp_c: float) -> float:
    """
    Exact verbatim CCTCTRL carbon solubility cap G_4CE6 (08E5:1324..14F8):
    Caps effective dissolved carbon at the austenite solubility limit for T_cap = max(935, aus_temp_c if > 900).
    """
    T_cap = aus_temp_c if aus_temp_c > 900.0 else 935.0
    Mn, Cr, Mo, Ni = comp.Mn, comp.Cr, comp.Mo, comp.Ni
    c_max = (T_cap - 513.0 - 13.0 * Mn - 68.0 * Cr - 59.0 * Mo - 25.0 * Ni) / (311.0 - 38.0 * Ni)
    if c_max < 0.9:
        c_max = (
            (T_cap - 764.7 + 4.0 * Mn - 1.9 * Cr - 18.0 * Mo + 4.5 * Ni)
            / (17.0 * Mn + 28.2 + 66.1 * Cr + 41.0 * Mo - 4.7 * Ni)
        ) * 0.2 + 0.7
    return min(c_val, c_max)


@dataclass
class CCTParameters:
    ac1: float
    ac3: float
    ms: float
    mf: float
    t_ferr_nose_c: float
    t_pearl_nose_c: float
    t_carb_nose_c: float
    bs: float
    b_nose_c: float
    t_ferr_nose_s: float
    t_pearl_nose_s: float
    t_carb_nose_s: float
    t_bain_nose_s: float
    # Extended CCTCTRL rows 14..35 & ARR_1584 parameters
    r14_pro_flag: int       # -1 = Ferrite, 0 = Eutectoid, +1 = Carbide
    r18_bs_flag: float
    r19_ms_flag: float
    r20_bn_ms_cmp: int
    r22_bain_ms_t: float
    r23_pro_eq_pct: float   # Exact F_eq or FE3C_eq (%)
    r25_ms_slope: float
    r26_bain_span: float
    r30_p_quad: float
    r31_p_log_end: float
    r32_p_T: float
    r33_p_T_quad: float
    r34_pro_quad: float
    km_alpha: float         # -0.016 (ARR_1584 +0xA8)
    bain_tan_scale: float   # 0.5424..0.6215 (ARR_1584 +0xFC)
    pro_nose_c: float       # Tf if r14==-1, Tc if r14==+1, Tp if r14==0
    pro_nose_s: float       # tf if r14==-1, tc if r14==+1, tp if r14==0
    c_eutectoid: float
    fe3c_eq_pct: float
    ac3_cc: float = 0.0
    ms_cc: float = 0.0
    _jbain_cache: dict[float, tuple[float, float]] = field(default_factory=dict, repr=False, compare=False)
    _pear_cache: dict[float, tuple[float, float]] = field(default_factory=dict, repr=False, compare=False)
    _jbain_d10_d14: tuple[np.float32, np.float32] | None = field(default=None, repr=False, compare=False)


@dataclass
class PhaseFractions:
    fe3c: float
    martensite: float
    bainite: float
    pearlite: float
    ferrite: float
    austenite: float


def compute_cct_parameters(
    comp: SteelComposition,
    aus_temp_c: float,
    aus_time_min: float,
    grain_size: float = 7.0,
    carbon_override: float | None = None,
) -> CCTParameters:
    """Exact verbatim transcription of CCTCTRL (08E5:1540..5AEE) & JHISI (08E5:86D1..90B5)."""
    C_actual = cap_solubility_carbon(comp, comp.C if carbon_override is None else carbon_override, aus_temp_c)
    Mn, Ni, Cr, Mo, Si = comp.Mn, comp.Ni, comp.Cr, comp.Mo, comp.Si
    # Exact CCTCTRL 08E5:2916..2948: only replaces AUS_TIME <= 0.0 with 15.0 (keeps 10.0 intact!)
    aus_time = min(100.0, 15.0 if aus_time_min <= 0.0 else float(aus_time_min))
    gs = max(4.0, min(10.0, round(grain_size * 2.0) / 2.0))

    # Exact verbatim ASTM Grain Size shift (08E5:089A -> 0AF5) followed by
    # 0.80% carbon clamp (08E5:08B2..08D7: CMP_F(0.8, loc_16); ja -> loc_16 = 0.8)
    # before calling 1319/3FB4, while preserving original Ac1, Ac3/Acm, Ms, Mf (08E5:0533, 096C..09C4).
    Cc = min(0.8, calc_grain_size_effective_carbon(C_actual, grain_size))

    # Exact verbatim 08E5:0533 + 08F7 + 1515..1560:
    # Ac1/Ac3/Ms/Mf evaluate JHISI on C_actual (call 0533), while CCT noses evaluate JHISI on Cc (call 08F7).
    jhisi_ac = Si > 0.45 and 0.25 <= C_actual <= 0.55
    jhisi_cct = Si > 0.45 and 0.25 <= Cc <= 0.55

    if jhisi_ac:
        ac1 = 738.0 - 15.0 * Mn + 10.0 * Cr - 25.0 * Mo - 18.0 * Ni + 7.0 * Si + 3.4 * Cr * Ni
        ac3 = 899.0 - 422.0 * C_actual + 308.0 * (C_actual ** 2) - 3.0 * Mn + 3.7 * Cr - 5.0 * Mo - 13.0 * Ni + 26.0 * Si + 52.0 * Mo * Si
        ms = 599.0 - 622.0 * C_actual + 298.0 * (C_actual ** 2) - 45.0 * Mn - 17.0 * Cr - 7.0 * Mo - 20.0 * Ni - 11.0 * Si
        mf = ms - 215.0
    else:
        C = C_actual
        # 1. Ac1 (08E5:15FC)
        ac1 = 735.0 - 13.0 * Mn + 7.0 * Cr - 10.0 * Mo - 8.0 * Ni - 1.7 * (Ni ** 2)

        # 2. Ac3 / Acm (08E5:1621..186C)
        if C <= 0.7:
            ac3 = 905.0 - 416.0 * C + 25.0 * Ni * C + 308.0 * (C ** 2) - 4.0 * Mn + 1.9 * Cr + 18.0 * Mo - 22.0 * Ni
        elif C >= 0.9:
            ac3 = 311.0 * C - 38.0 * Ni * C + 513.0 + 13.0 * Mn + 68.0 * Cr + 59.0 * Mo + 25.0 * Ni
        else:
            ac3 = (
                (764.7 - 4.0 * Mn + 1.9 * Cr + 18.0 * Mo - 4.5 * Ni)
                + (5.0 * C - 3.5) * (17.0 * Mn + 28.2 + 66.1 * Cr + 41.0 * Mo - 4.7 * Ni)
            )

        # 3. Ms & Mf (08E5:18BC..1C09)
        if C <= 0.5:
            ms = 512.0 - 453.0 * C - 17.5 * Mn * C - 67.6 * Cr * C + 217.0 * (C ** 2) - 16.9 * Ni + 15.0 * Cr - 9.5 * Mo
        else:
            q = ((C - 1.1) ** 2) / 0.36 if C < 1.1 else 0.0
            a = 436.0 + 40.0 * Cr - 5.0 * Mo - 7.0 * Ni - (96.25 + 35.75 * Mn + 58.8 * Cr + 4.5 * Mo + 9.9 * Ni) * q
            b = (1.0 - q) * (0.339 + 0.023 * (Cr * Ni + Mn))
            dT = aus_temp_c - ac3
            if dT < 50.0:
                ms = a - b * aus_temp_c
            elif dT < 100.0:
                ms = a - (ac3 + 75.0) * b + ((dT - 100.0) ** 2) * b / 100.0
            else:
                ms = a - (ac3 + 75.0) * b
        mf = ms - 215.0

    if jhisi_cct:
        t_ferr_c = 655.0 - 56.0 * Cc - 38.0 * Mn + 5.0 * Cr + 132.0 * Mo - 13.0 * Ni + 10.0 * Si - 86.0 * (Mo ** 2)
        t_pearl_c = 654.0 - 53.0 * Cc - 39.0 * Mn - 12.0 * Cr + 12.0 * Mo - 18.0 * Ni + 4.0 * Si + 11.0 * (Cr ** 2) - 1.6 * (Ni ** 2) + 29.0 * Mo * Ni
        b_nose_c = 659.0 - 330.0 * Cc - 56.0 * Mo * Cc - 27.0 * Ni * Cc - 4.0 * Mn - 77.0 * Cr - 90.0 * Mo - 9.0 * Ni + 85.0 * Si - 102.0 * Mn * Si
        bs = 786.0 - 207.0 * Cc - 86.0 * Mn - 85.0 * Cr - 74.0 * Mo - 31.0 * Ni - 14.0 * Mn * Si + 9.0 * (Cr ** 2)
        t_carb_c = 0.0
        lt_f = 5.38 * Cc - 2.7 + 1.03 * Mn + 0.71 * Cr + 5.78 * Mo + 0.56 * Ni + 0.01 * Si - 4.04 * (Mo ** 2) + 0.046 * (Ni ** 2)
        lt_p = (0.583 * Mo - 0.123 + 0.127 * Ni) / max(0.05, Cc) + 0.16 + 1.1 * Mn + 0.67 * Cr + 2.11 * Mo + 0.263 * Ni + 0.13 * Si
        lt_b = 11.7 * Cc - 9.8 * (Cc ** 2) - 4.08 + 1.05 * Mn + 0.96 * Cr + 1.62 * Mo + 0.47 * Ni + 0.41 * Si
        t_ferr_s, t_pearl_s, t_bain_s, t_carb_s = 10.0 ** lt_f, 10.0 ** lt_p, 10.0 ** lt_b, 1e-3
        # Exact JHISI 08E5:8EBD..90B0: austenitizing temp/time multiplier when (AUS_TEMP - Ac3) > 100
        # NOTE: uses raw AUS_TIME (clamped only to 1.0 if <= 0 at 8F01; [15,100] clamp is at 291E after JHISI).
        ac3_jh = 899.0 - 422.0 * Cc + 308.0 * (Cc ** 2) - 3.0 * Mn + 3.7 * Cr - 5.0 * Mo - 13.0 * Ni + 26.0 * Si + 52.0 * Mo * Si
        if (aus_temp_c - ac3_jh - 100.0) > 0.0:
            # CCTCTRL 08E5:0388..0440 calls 1319->2948 clamping global AUS_TIME <= 100.0 before JHISI runs;
            # JHISI 8F01 replaces <= 0 with 1.0 (while 291E replaces <= 0 with 15.0 afterwards).
            t_aus_jh = min(100.0, 1.0 if aus_time_min <= 0.0 else float(aus_time_min))
            log_term = (math.log(t_aus_jh) * aus_temp_c) / LN10 - (ac3_jh + 50.0)
            d_t = aus_temp_c - ac3_jh
            t_ferr_s *= 10.0 ** max(-6.0, min(6.0, (d_t * 0.00177 - 0.0885) + log_term * 0.00061))
            t_pearl_s *= 10.0 ** max(-6.0, min(6.0, (d_t * 0.00202 - 0.101) + log_term * 0.00012))
            t_bain_s *= 10.0 ** max(-6.0, min(6.0, (d_t * 0.00071 - 0.0355) + log_term * 0.00019))
    else:

        # 4. Ferrite & Carbide Nose Temperatures (08E5:1C1E..1D94)
        if Cc <= 0.65:
            t_ferr_c = 617.0 - 80.0 * Cc - 23.0 * Mn * Cr + 39.0 * Cr + 167.0 * Mo - 12.0 * Ni - 111.0 * (Mo ** 2)
            t_carb_c = 0.0
        elif Cc >= 0.8:
            t_carb_c = 25.0 * Cc + 413.0 + 45.0 * Mn - 245.0 * Cr * Mo + 188.0 * Mo - 13.0 * Ni + 0.172 * aus_temp_c
            t_ferr_c = 0.0
        else:
            t_ferr_c = 0.0
            t_carb_c = 0.0

        # 5. Pearlite Nose Temperature (08E5:1DA9..1FBD)
        if Cc <= 0.5:
            t_pearl_c = 578.0 - 191.0 * Cc + 173.0 * (Cc ** 2) + 17.0 * Mn + 46.0 * Cr + 83.0 * Mo - 11.0 * Ni
        elif Cc < 0.8:
            t_pearl_c = (
                (525.8 + 17.0 * Mn + 46.0 * Cr + 83.0 * Mo - 11.0 * Ni)
                + ((Cc - 0.5) * (7.0 * Mn - 28.8 + 35.0 * Cr + 17.0 * Mo - Ni)) / 0.3
            )
        else:
            t_pearl_c = 497.0 - 95.0 * Cr * Cc + 125.0 * Mo * Cc + 26.0 * Mn + 157.0 * Cr - 12.0 * Ni

        # 6. Bainite Start Bs (08E5:1FD2..24D8)
        if Cc <= 0.4:
            bs = 808.0 - 253.0 * Cc - 95.0 * Mn - 73.0 * Cr - 79.0 * Mo - 28.0 * Ni - 2.1 * (Ni ** 2)
        elif Cc >= 0.8:
            bs = 223.0 * Cc + 490.0 + 122.0 * Mo * Cc - 84.0 * (Cc ** 2) - 16.0 * Ni - 78.0 * Mo * Cr - 0.126 * aus_temp_c
        else:
            bs_ac = 668.9 - 95.0 * Mn - 73.0 * Cr - 79.0 * Mo - 28.0 * Ni - 2.1 * (Ni ** 2)
            bs_b0 = 614.6 + 97.6 * Mo - 16.0 * Ni - 78.0 * Cr * Mo - 0.126 * aus_temp_c
            if (10.0 - bs_b0 + bs_ac) > 0.0:
                bs_ac = bs_b0 - 10.0
            bs_b4 = ((706.8 - 95.0 * Mn - 73.0 * Cr - 79.0 * Mo - 28.0 * Ni - 2.1 * (Ni ** 2)) - bs_ac) / 0.09
            if Cc <= 0.7:
                bs = ((Cc - 0.7) ** 2) * bs_b4 + bs_ac
            else:
                b8 = 122.0 * Mo + 88.6
                bc = ((bs_ac - bs_b0) * 20.0 + b8) * 100.0
                c0 = (bs_b0 - bs_ac) * 100.0 - bc * 2.2
                c4 = -(c0 * 1.4 + bc * 1.47)
                c8 = bs_ac - (c4 * 0.7 + c0 * 0.49 + bc * 0.343)
                bs = c8 + c4 * Cc + c0 * (Cc ** 2) + bc * (Cc ** 3)

        # 7. Bainite Nose Temperature (08E5:24ED..2911)
        if Cc <= 0.6:
            b_nose_c = 563.0 - 141.0 * Cc - 113.0 * Cr * Cc - 31.0 * Mn - 58.0 * Mo - 15.0 * Ni - 9.0 * Cr * Ni
        elif Cc >= 0.8:
            b_nose_c = 232.0 * Cc + 426.0 + 113.0 * Mo * Cc - 81.0 * (Cc ** 2) - 150.0 * Mo - 18.0 * Ni - 27.0 * Mo * Ni - 0.141 * aus_temp_c
        else:
            c0 = (Mo - Cr) * 2825.0 - 965.0 + (-81.4 - 31.0 * Mn - 67.8 * Cr + 1.6 * Mo + 3.0 * Ni - 9.0 * Cr * Ni + 27.0 * Mo * Ni + 0.141 * aus_temp_c) * 10.0
            c4 = ((Mo + Cr) * 113.0 - c0 * 0.84) * 2.5 + 608.5
            c8 = -141.0 - 113.0 * Cr - (c4 * 1.2 + c0 * 1.08)
            ac = (478.4 - 31.0 * Mn - 67.8 * Cr - 58.0 * Mo - 15.0 * Ni - 9.0 * Cr * Ni) - c8 * 0.6 - c4 * 0.36 - c0 * 0.216
            b_nose_c = ac + c8 * Cc + c4 * (Cc ** 2) + c0 * (Cc ** 3)

        # 8. Ferrite Nose Time (08E5:297A..2F9A)
        if Cc <= 0.65:
            p_f = 3.0 if (Cr > 1.0 or Mo > 1.0 or Ni > 1.0) else (1.21 * Cr + 3.5 * Mo + 0.19 * Ni - 1.48 * Cr * Mo)
            d4_f = (p_f - 3.99) + 3.77 * Cc + 0.95 * Mn + 0.00222 * aus_temp_c
            if p_f <= 0.795:
                lt_f = d4_f
            else:
                if Cc <= 0.25:
                    d8_f = (
                        4.52 * Cc - 4.33 + 1.06 * Mn + 0.53 * Cr + 4.06 * Mo
                        + 0.3 * Ni - 2.55 * (Mo ** 2) + 0.59 * Mo * Ni + 0.33 * Cr * Ni + 0.00249 * aus_temp_c
                    )
                elif Cc < 0.30:
                    d8_f = (
                        (1.06 * Mn - 3.2 + 0.53 * Cr + 4.06 * Mo + 0.3 * Ni - 2.55 * (Mo ** 2) + 0.59 * Mo * Ni + 0.33 * Cr * Ni + 0.00249 * aus_temp_c)
                        + (20.0 * Cc - 5.0) * (
                            0.11 - 0.05 * Mn + 0.52 * Cr + 0.47 * Mo + 0.55 * Ni - 0.055 * (Ni ** 2)
                            + 0.97 * (Mo ** 2) - (0.82 * Cr + 0.59 * Ni) * Mo - 0.33 * Cr * Ni - 0.00025 * aus_temp_c
                        )
                    )
                else:
                    d8_f = (
                        4.36 * Cc - 4.4 + 1.01 * Mn + 1.05 * Cr + 4.53 * Mo
                        + 0.85 * Ni - 0.055 * (Ni ** 2) - 1.58 * (Mo ** 2) - 0.82 * Mo * Cr + 0.00224 * aus_temp_c
                    )
                lt_f = d4_f + (p_f - 0.795) * (d8_f - d4_f) / 1.425 if p_f <= 2.22 else d8_f
            t_ferr_s = 10.0 ** lt_f
        else:
            t_ferr_s = 1e-3

        # 9. Carbide Nose Time (08E5:2FAF..30E5)
        if Cc >= 0.7:
            lt_c = (
                (-6.76 - 0.11 * Mn - 0.16 * Cr + 1.69 * Mo - 0.06 * Ni) / Cc
                - 1.24 + 3.42 / (Cc ** 2) + (0.00602 * aus_temp_c) / Cc
                + (math.log(aus_time) / ((Cc ** 2) * LN10)) * 0.00047 * aus_temp_c
            )
            t_carb_s = 10.0 ** lt_c
        else:
            t_carb_s = 1e-3

        # 10. Pearlite Nose Time (08E5:3128..36CA)
        p_p = 4.0 if (Cr > 1.0 or Mo > 1.0 or Ni > 1.0) else (1.32 * Cr + 3.8 * Mo + 0.25 * Ni)
        e8 = 1.26 * Mn + 1.52 * Cr + 4.54 * Mo + 0.98 * Ni - 0.3 * (Cr ** 2) - 1.45 * Cr * Mo + 0.00233 * aus_temp_c
        ec = 1.34 * Mn + p_p + 0.00156 * aus_temp_c
        f0 = 0.73 * Mn + 0.54 * Cr + 3.33 * Mo + 0.65 * Ni + 0.0034 * aus_temp_c

        if Cc >= 0.8:
            d8_p = 0.95 / Cc - 3.96 + f0
            d4_p = 0.95 / Cc - 3.62 + ec
        elif Cc <= 0.6:
            d8_p = 2.77 * Cc - 3.45 + 2.63 * Mo * Cc - 0.75 * Ni * Cc - 3.0 * (Cc ** 2) + e8
            d4_p = 3.43 * Cc - 2.88 + 3.95 * Mo * Cc - 4.25 * (Cc ** 2) + ec
        else:
            f4 = 1.578 * Mo - 0.45 * Ni - 0.708 + e8
            f8 = f0 - 2.773
            d8_p = (5.0 * Cc - 3.0) * (f8 - f4) + f4
            fc = 2.37 * Mo - 2.352 + ec
            f100 = ec - 2.433
            d4_p = (5.0 * Cc - 3.0) * (f100 - fc) + fc

        if p_p <= 0.91:
            lt_p = d4_p
        elif p_p <= 3.22:
            lt_p = d4_p + (p_p - 0.91) * (d8_p - d4_p) / 2.31
        else:
            lt_p = d8_p
        t_pearl_s = 10.0 ** lt_p

        # 11. Bainite Nose Time (08E5:36DF..3D10)
        p_b = 1.0 if (Cr > 1.0 or Mo > 1.0 or Ni > 1.0) else (0.61 * Cr + 1.47 * (Mo ** 2) + 0.47 * Ni)
        c10c = p_b - 2.42 + 0.78 * Mn + ((math.log(aus_time) * 0.0002401 / LN10) + 0.00049) * aus_temp_c
        c112 = 1.56 * Mn + 0.79 * Cr + 0.92 * Mo + 0.41 * Ni + 0.32 * Mo * Ni + ((math.log(aus_time) / LN10) + 2.762) * aus_temp_c * 0.00021
        c116 = (Mn + Cr) * 0.57 + 1.81 * Mo + 0.93 * Ni + 0.0065 * aus_temp_c

        if Cc >= 0.85:
            lt_b = (1.69 - 0.36 * Ni) / Cc - 7.3 + c116
        else:
            if Cc <= 0.5:
                d4_b = 4.54 * Cc - 2.21 * (Cc ** 2) + c10c
                d8_b = 8.68 * Cc - 1.7 * Mn * Cc - 5.35 * (Cc ** 2) - 3.79 + c112
            else:
                ac_b = -5.31 - 0.424 * Ni + c116 - (0.498 * Ni - 2.339) / 40.0
                b4_lo = c10c + 1.72
                b4_hi = -0.79 - 0.85 * Mn + c112
                ac_lo = max(ac_b, b4_lo + 0.5) if (ac_b - b4_lo) < 0.5 else ac_b
                ac_hi = max(ac_b, b4_hi + 0.5) if (ac_b - b4_hi) < 0.5 else ac_b
                if Cc <= 0.8:
                    d4_b = ((b4_lo - ac_lo) * ((Cc - 0.8) ** 2)) / 0.09 + ac_lo
                    d8_b = ((b4_hi - ac_hi) * ((Cc - 0.8) ** 2)) / 0.09 + ac_hi
                else:
                    b0_b = -5.31 - 0.424 * Ni + c116
                    d4_b = ((b0_b - ac_lo) * ((Cc - 0.8) ** 2)) * 400.0 + ac_lo
                    d8_b = ((b0_b - ac_hi) * ((Cc - 0.8) ** 2)) * 400.0 + ac_hi

            if p_b <= 0.775:
                lt_b = d4_b
            elif p_b <= 0.978:
                lt_b = d4_b + (p_b - 0.775) * (d8_b - d4_b) / 0.203
            else:
                lt_b = d8_b
        t_bain_s = 10.0 ** lt_b

    # Exact clamping rules (08E5:3D25..3FAF)
    ac1 = max(500.0, min(850.0, ac1))
    bs = max(300.0, min(ac1 - 100.0, bs))
    ms = min(ac1 - 100.0, ms)
    mf = ms - 215.0
    ac3 = max(ac1 + 20.0, ac3)
    b_nose_c = min(bs - 50.0, b_nose_c)
    if t_ferr_c > 0.0:
        t_ferr_c = max(bs, min(ac1 - 20.0, t_ferr_c))
    t_pearl_c = max(bs, min(ac1 - 20.0, t_pearl_c))
    if t_carb_c > 0.0:
        t_carb_c = max(bs, min(ac1 + 20.0, t_carb_c))

    # ARR_1584 (+0xA8 = -0.016, +0xFC = bain_tan_scale) (08E5:419C..423A)
    km_alpha = -0.016
    if Cc <= 0.20:
        bain_tan_scale = 0.6215
    elif Cc < 0.30:
        bain_tan_scale = 0.6215 - (0.791 * Cc - 0.1582)
    else:
        bain_tan_scale = 0.5424

    # Exact CCT[r14] (proeutectoid flag) & CCT[r23] (proeutectoid equilibrium %) (08E5:424F..4E36)
    c_eut = (416.0 - 25.0 * Ni) / 616.0
    r14 = 0
    r23 = 0.0
    fe3c_eq = 0.0
    if Cc >= 0.7 and t_carb_s < t_pearl_s:
        a_q = 0.73 * Mn - 2.72 + 0.54 * Cr + 3.33 * Mo + 0.65 * Ni + 0.0034 * aus_temp_c
        b_q = 0.11 * Mn + 7.71 + 0.16 * Cr - 1.69 * Mo + 0.06 * Ni - 0.00602 * aus_temp_c
        c_q = -3.42 - (math.log(aus_time) * 0.00047 * aus_temp_c) / LN10
        disc = b_q * b_q - 4.0 * a_q * c_q
        if disc > 0.0 and abs(a_q) > 1e-6:
            c_eut = (-b_q + math.sqrt(disc)) / (2.0 * a_q)
            r14 = 1
            r23 = max(0.0, ((Cc - c_eut) / (6.689 - c_eut)) * 100.0)
            fe3c_eq = r23
    elif Cc <= 0.65 and t_ferr_s < t_pearl_s:
        # Exact 08E5:4788..4E36 ferrite eutectoid carbon & F_eq = ((C_eut - C)/(C_eut - 0.02))^0.7 * 100
        if Cr > 1.0 or Mo > 1.0 or Ni > 1.0:
            pf, pp = 3.0, 4.0
        else:
            pf = 1.21 * Cr + 3.5 * Mo + 0.19 * Ni - 1.48 * Cr * Mo
            pp = 1.32 * Cr + 3.8 * Mo + 0.25 * Ni
        a_f = (pf - 3.99) + 0.95 * Mn + 0.00222 * aus_temp_c
        b_f = 3.77
        if pf > 0.795:
            a_f2 = 1.01 * Mn - 4.4 + 1.05 * Cr + 4.53 * Mo + 0.85 * Ni - 0.055 * (Ni ** 2) - 1.58 * (Mo ** 2) - 0.82 * Cr * Mo + 0.00224 * aus_temp_c
            if pf < 2.22:
                a_f = a_f + (pf - 0.795) * (a_f2 - a_f) / 1.425
                b_f = pf * 0.414 + 3.44087
            else:
                a_f = a_f2
                b_f = 4.36
        c2_p = -3.0
        c1_p = 2.63 * Mo - 0.75 * Ni + 2.77
        c0_p = 1.26 * Mn - 3.45 + 1.52 * Cr + 4.54 * Mo + 0.98 * Ni - 0.3 * (Cr ** 2) - 1.45 * Cr * Mo + 0.00233 * aus_temp_c
        if pp < 3.22:
            c1_p2 = 3.95 * Mo + 3.43
            c0_p2 = (pp - 2.88) + 1.34 * Mn + 0.00156 * aus_temp_c
            dp = pp - 0.91
            if dp > 0.0:
                c2_p = dp * 0.5411 - 4.25
                c1_p = c1_p2 + (c1_p - c1_p2) * dp / 2.31
                c0_p = c0_p2 + (c0_p - c0_p2) * dp / 2.31
            else:
                c2_p, c1_p, c0_p = -4.25, c1_p2, c0_p2
        disc = (c1_p - b_f) ** 2 - 4.0 * (c0_p - a_f) * c2_p
        if disc > 0.0 and abs(c2_p) > 1e-6:
            c_eut = 0.5 * ((b_f - c1_p) - math.sqrt(disc)) / c2_p
        r14 = -1
        if Cc < c_eut and c_eut > 0.02:
            r23 = (((c_eut - Cc) / (c_eut - 0.02)) ** 0.7) * 100.0
        else:
            r23 = 0.0

    # Active proeutectoid nose (CCT[r0] in CCTCTRL)
    if r14 == -1:
        pro_nose_c, pro_nose_s = t_ferr_c, t_ferr_s
    elif r14 == 1:
        pro_nose_c, pro_nose_s = t_carb_c, t_carb_s
    else:
        pro_nose_c, pro_nose_s = t_pearl_c, t_pearl_s

    # Exact CCTCTRL 08E5:08F4..09C4: 3FB4 computes CCT rows 17..35 using Cc (GS-shifted, <=0.8),
    # while CCT[Ac1, Ac3, Ms, Mf] are restored from C_actual (0533).
    if jhisi_cct:
        ac1_cc = 738.0 - 15.0 * Mn + 10.0 * Cr - 25.0 * Mo - 18.0 * Ni + 7.0 * Si + 3.4 * Cr * Ni
        ac3_cc = 899.0 - 422.0 * Cc + 308.0 * (Cc ** 2) - 3.0 * Mn + 3.7 * Cr - 5.0 * Mo - 13.0 * Ni + 26.0 * Si + 52.0 * Mo * Si
        ms_cc = 599.0 - 622.0 * Cc + 298.0 * (Cc ** 2) - 45.0 * Mn - 17.0 * Cr - 7.0 * Mo - 20.0 * Ni - 11.0 * Si
    else:
        ac1_cc = 735.0 - 13.0 * Mn + 7.0 * Cr - 10.0 * Mo - 8.0 * Ni - 1.7 * (Ni ** 2)
        if Cc <= 0.7:
            ac3_cc = 905.0 - 416.0 * Cc + 25.0 * Ni * Cc + 308.0 * (Cc ** 2) - 4.0 * Mn + 1.9 * Cr + 18.0 * Mo - 22.0 * Ni
        elif Cc >= 0.9:
            ac3_cc = 311.0 * Cc - 38.0 * Ni * Cc + 513.0 + 13.0 * Mn + 68.0 * Cr + 59.0 * Mo + 25.0 * Ni
        else:
            ac3_cc = (
                (764.7 - 4.0 * Mn + 1.9 * Cr + 18.0 * Mo - 4.5 * Ni)
                + (5.0 * Cc - 3.5) * (17.0 * Mn + 28.2 + 66.1 * Cr + 41.0 * Mo - 4.7 * Ni)
            )
        if Cc <= 0.5:
            ms_cc = 512.0 - 453.0 * Cc - 17.5 * Mn * Cc - 67.6 * Cr * Cc + 217.0 * (Cc ** 2) - 16.9 * Ni + 15.0 * Cr - 9.5 * Mo
        else:
            q_c = ((Cc - 1.1) ** 2) / 0.36 if Cc < 1.1 else 0.0
            a_c = 436.0 + 40.0 * Cr - 5.0 * Mo - 7.0 * Ni - (96.25 + 35.75 * Mn + 58.8 * Cr + 4.5 * Mo + 9.9 * Ni) * q_c
            b_c = (1.0 - q_c) * (0.339 + 0.023 * (Cr * Ni + Mn))
            dT_c = aus_temp_c - ac3_cc
            if dT_c < 50.0:
                ms_cc = a_c - b_c * aus_temp_c
            elif dT_c < 100.0:
                ms_cc = a_c - (ac3_cc + 75.0) * b_c + ((dT_c - 100.0) ** 2) * b_c / 100.0
            else:
                ms_cc = a_c - (ac3_cc + 75.0) * b_c
    ac1_cc = max(500.0, min(850.0, ac1_cc))
    ms_cc = min(ac1_cc - 100.0, ms_cc)
    ac3_cc = max(ac1_cc + 20.0, ac3_cc)

    # Exact CCT rows 18..34 (08E5:5085..5AE9)
    t_mid_18 = 1.5 * pro_nose_c - 0.5 * ac3_cc
    if t_mid_18 < bs:
        r18 = 1.0 if (t_mid_18 + 50.0) <= bs else (bs - t_mid_18) / 50.0
    else:
        r18 = 0.0

    t_b_bot = 3.0 * b_nose_c - 2.0 * bs
    if t_b_bot <= ms_cc:
        r19 = 1.0
    elif (t_b_bot - ms_cc) < 50.0:
        r19 = 1.0 - (t_b_bot - ms_cc) / 50.0
    else:
        r19 = 0.0

    r20 = -1 if b_nose_c < ms_cc else (0 if abs(b_nose_c - ms_cc) < 1e-6 else 1)
    r26 = (bs - b_nose_c) * 1.45

    if r19 <= 0.0:
        r22 = 1e7
        r25 = 0.0
    else:
        exp_val = ((b_nose_c - ms_cc) / max(1.0, (bs - b_nose_c) * 2.0)) ** 3
        r22 = (10.0 ** max(-6.0, min(6.0, exp_val))) * t_bain_s
        t_ref = (5.0 * ms_cc + t_b_bot) / 6.0
        # Exact CCTCTRL 08E5:555B..5597: no >= 1.001 clamp (negative ln gives negative r25!)
        arg = (10.0 / max(1e-6, r22)) * t_bain_s
        denom = math.log(arg) if arg > 1e-9 else 0.0
        r25 = ((t_ref - ms_cc) / denom) * LN10 if abs(denom) > 1e-6 else 0.0

    # Exact SBJPEAR curve coefficients rows 30..34 (08E5:55C5..58E7)
    if r23 <= 50.0:
        r30 = (1.0 - r23 / 100.0) / max(1.0, (100.0 - r23) ** 2)
        r31 = math.log(max(1e-6, t_pearl_s)) / LN10 + (1.0 - r23 / 100.0)
    else:
        r30 = math.log(max(1e-6, t_pearl_s / max(1e-6, pro_nose_s))) / (max(1.0, r23 ** 2) * LN10)
        r31 = math.log(max(1e-6, (t_pearl_s ** 2) / max(1e-6, pro_nose_s))) / LN10

    r32 = t_pearl_c
    if r23 > 0.0:
        r34 = math.log(max(1e-6, t_pearl_s / max(1e-6, pro_nose_s))) / (max(1.0, r23 ** 2) * LN10)
        r33 = (pro_nose_c - t_pearl_c) / max(1.0, r23 ** 2)
    else:
        r34 = 0.0
        r33 = 0.0

    cct = CCTParameters(
        ac1=ac1, ac3=ac3, ms=ms, mf=mf,
        t_ferr_nose_c=t_ferr_c, t_pearl_nose_c=t_pearl_c, t_carb_nose_c=t_carb_c,
        bs=bs, b_nose_c=b_nose_c,
        t_ferr_nose_s=t_ferr_s, t_pearl_nose_s=t_pearl_s, t_carb_nose_s=t_carb_s, t_bain_nose_s=t_bain_s,
        r14_pro_flag=r14, r18_bs_flag=r18, r19_ms_flag=r19, r20_bn_ms_cmp=r20,
        r22_bain_ms_t=r22, r23_pro_eq_pct=r23, r25_ms_slope=r25, r26_bain_span=r26,
        r30_p_quad=r30, r31_p_log_end=r31, r32_p_T=r32, r33_p_T_quad=r33, r34_pro_quad=r34,
        km_alpha=km_alpha, bain_tan_scale=bain_tan_scale,
        pro_nose_c=pro_nose_c, pro_nose_s=pro_nose_s,
        c_eutectoid=c_eut, fe3c_eq_pct=fe3c_eq,
        ac3_cc=ac3_cc, ms_cc=ms_cc,
    )
    # 08E5:5AB3..5AE9: adjust r26 using JBAIN(100)
    _, jb_T100 = _sb_jbain(cct, 100.0)
    if (bs - cct.r26_bain_span - 10.0) < jb_T100:
        cct.r26_bain_span = max(10.0, bs - jb_T100 - 10.0)
    return cct


def find_eutectoid_carbon_ac3(comp: SteelComposition, aus_temp_c: float, aus_time_min: float) -> float:
    """Exact verbatim CCTCTRL (08E5:0388..0492): scans C = 0.1..1.1 (step 0.025) for minimum Ac3."""
    best_t = 2000.0
    best_c = 0.1
    c = 0.1
    while c <= 1.1001:
        t3 = compute_cct_parameters(comp, aus_temp_c, aus_time_min, 7.0, carbon_override=c).ac3
        if t3 < best_t:
            best_t = t3
            best_c = c
        c += 0.025
    if abs(best_c - 0.1) < 1e-4 or abs(best_c - 1.1) < 1e-4:
        best_c = 0.65
    return best_c


def compute_undissolved_phases_and_cct(
    comp: SteelComposition,
    aus_temp_c: float,
    aus_time_min: float,
    grain_size: float = 7.0,
    carbon_override: float | None = None,
    c_eut_override: float | None = None,
) -> tuple[CCTParameters, SteelComposition, float, float]:
    """
    Exact verbatim CCTCTRL incomplete-austenitizing adjustment (08E5:063B..0885):
    When aus_temp_c < Ac3/Acm:
      - Hypereutectoid (C > c_eut): computes undissolved Fe3C % (ARR_392E), adjusts matrix alloy & C.
      - Hypoeutectoid  (C < c_eut): computes undissolved Ferrite % (ARR_38DA).
    Returns (cct_effective, comp_effective, fe3c_undissolved_pct, ferr_undissolved_pct).
    """
    c_node = comp.C if carbon_override is None else carbon_override
    cct0 = compute_cct_parameters(comp, aus_temp_c, aus_time_min, grain_size, carbon_override=c_node)
    frac = (aus_temp_c - cct0.ac1) / max(1e-6, cct0.ac3 - cct0.ac1)
    if frac >= 1.0:
        return cct0, comp, 0.0, 0.0

    c_eut = find_eutectoid_carbon_ac3(comp, aus_temp_c, aus_time_min) if c_eut_override is None else c_eut_override
    fe3c_und = 0.0
    ferr_und = 0.0
    comp_eff = comp
    c_eff = c_node
    if c_node > c_eut:
        f_max = (c_node - c_eut) / (6.67 - c_eut)
        fe3c_und = max(0.0, f_max * (1.0 - frac) * 100.0)
        m_f = max(0.05, (100.0 - fe3c_und) / 100.0)
        comp_eff = replace(
            comp,
            Ni=comp.Ni / m_f,
            Mn=comp.Mn / m_f,
            Si=comp.Si / m_f,
            Cr=comp.Cr * m_f,
            Mo=comp.Mo * m_f,
        )
        c_eff = c_eut + (c_node - c_eut) * max(0.0, frac)
        cct_eff = compute_cct_parameters(comp_eff, aus_temp_c, aus_time_min, grain_size, carbon_override=c_eff)
        cct_eff = replace(cct_eff, ac1=cct0.ac1, ac3=cct0.ac3)
        return cct_eff, comp_eff, fe3c_und, 0.0
    elif c_node < c_eut:
        f_max = (c_eut - c_node) / max(0.05, c_eut - 0.025)
        ferr_und = max(0.0, f_max * (1.0 - frac) * 100.0)
    return cct0, comp, fe3c_und, ferr_und


def apply_undissolved_normalization(
    phases: PhaseFractions,
    fe3c_undissolved_pct: float,
    ferr_undissolved_pct: float,
    round_output: bool = True,
) -> PhaseFractions:
    """Exact verbatim PRGST7HD (13BB:4D35..4E20) undissolved carbide/ferrite phase mixing."""
    if fe3c_undissolved_pct <= 0.0 and ferr_undissolved_pct <= 0.0:
        return phases
    denom = (fe3c_undissolved_pct + 100.0 + ferr_undissolved_pct) / 100.0
    fe3c = phases.fe3c / denom + fe3c_undissolved_pct / denom
    mart = phases.martensite / denom
    bain = phases.bainite / denom
    pearl = phases.pearlite / denom
    ferr = phases.ferrite / denom + ferr_undissolved_pct / denom
    aust = phases.austenite / denom
    if round_output:
        return PhaseFractions(
            fe3c=round(fe3c, 1),
            martensite=round(mart, 1),
            bainite=round(bain, 1),
            pearlite=round(pearl, 1),
            ferrite=round(ferr, 1),
            austenite=round(aust, 1),
        )
    return PhaseFractions(
        fe3c=fe3c,
        martensite=mart,
        bainite=bain,
        pearlite=pearl,
        ferrite=ferr,
        austenite=aust,
    )


def _sb_pear(cct: CCTParameters, pct: float) -> tuple[float, float]:
    """Exact verbatim SBJPEAR (08E5:A9BC..AD14): returns (Jp_t, Jp_T) for given PCT in [0..100]."""
    cached = cct._pear_cache.get(pct)
    if cached is not None:
        return cached
    r23 = cct.r23_pro_eq_pct
    if cct.r14_pro_flag != 0 and pct <= r23:
        log_d = cct.r34_pro_quad * ((pct - r23) ** 2)
        jp_t = cct.t_pearl_nose_s / (10.0 ** max(-6.0, min(6.0, log_d)))
    elif cct.r14_pro_flag != 0 and r23 > 50.0:
        log_t = cct.r31_p_log_end - cct.r30_p_quad * ((2.0 * r23 - pct) ** 2)
        jp_t = 10.0 ** max(-6.0, min(8.0, log_t))
    else:
        log_t = cct.r31_p_log_end - cct.r30_p_quad * ((100.0 - pct) ** 2)
        jp_t = 10.0 ** max(-6.0, min(8.0, log_t))

    if pct < r23:
        jp_T = cct.r32_p_T + cct.r33_p_T_quad * ((pct - r23) ** 2)
    else:
        jp_T = cct.r32_p_T
    if jp_T < cct.bs:
        jp_T = cct.bs
    res = (max(1e-6, jp_t), jp_T)
    if len(cct._pear_cache) < 4096:
        cct._pear_cache[pct] = res
    return res


def _sb_jbain(cct: CCTParameters, pct: float) -> tuple[float, float]:
    """Exact verbatim JBAIN (08E5:78BB..7F20) in IEEE-754 float32 (QuickBASIC SINGLE)."""
    key = round(pct, 5)
    cached = cct._jbain_cache.get(key)
    if cached is not None:
        return cached
    f32 = np.float32
    ln10_f = f32(LN10)
    tb_f = f32(cct.t_bain_nose_s)
    if cct._jbain_d10_d14 is None:
        r18 = f32(cct.r18_bs_flag)
        r19 = f32(cct.r19_ms_flag)
        # Exact 08E5:78E3 & 79B4..79BB:
        #   IF r18 <= 0 OR r19 < 1.0 -> branch 78ED (d10 = 45 - 25*r19, d14 = 25 - 10*r19)
        #   ELSE (r18 > 0 AND r19 >= 1.0) -> branch 79BE (d14 = 15, d10 interpolated by log10(t_ref/tb))
        if float(r18) <= 0.0 or float(r19) < 1.0:
            d10 = f32(f32(45.0) - f32(r19 * f32(25.0))) if float(r19) != 0.0 else f32(45.0)
            d14 = f32(f32(25.0) - f32(r19 * f32(10.0))) if float(r19) != 0.0 else f32(25.0)
        else:
            d14 = f32(15.0)
            t_ref = f32(
                cct.t_ferr_nose_s if cct.r14_pro_flag < 0
                else (cct.t_carb_nose_s if cct.r14_pro_flag > 0 else cct.t_pearl_nose_s)
            )
            lr = f32(f32(math.log(max(1e-6, float(f32(t_ref / max(1e-6, float(tb_f))))))) / ln10_f)
            if float(lr) >= 0.25:
                d10 = f32(f32(45.0) - f32(f32(f32(1.0) - r18) * f32(25.0)))
            elif float(lr) <= -0.25:
                d10 = f32(20.0)
            else:
                d10 = f32(f32(f32(f32(lr * f32(50.0)) + f32(12.5)) * r18) + f32(20.0))
        cct._jbain_d10_d14 = (d10, d14)
    else:
        d10, d14 = cct._jbain_d10_d14

    pf = f32(pct)
    bn = f32(cct.b_nose_c)
    if float(pf) < 25.0:
        t1 = f32(f32(f32(f32(3.0) * d10 - d14) * pf) / f32(25.0))
        t2 = f32(f32(f32(d14 - f32(2.0) * d10) * f32(pf * pf)) / f32(625.0))
        jb_T = f32(f32(bn - t1) - t2)
    else:
        jb_T = f32(f32(bn - d10) - f32(f32(f32(pf - f32(25.0)) * d14) / f32(50.0)))

    # 08E5:7CD9..7D0E: tan((100 - 40)/63.662) = tan(0.9425 rad) = 1.376 (finite at 100%)
    pc = f32(min(100.0, max(0.0, float(pf))))
    bts = f32(cct.bain_tan_scale)
    log_shift = f32(bts * f32(f32(math.tan(float(f32(f32(pc - f32(40.0)) / f32(63.662))))) + f32(0.7265)))
    jb_t = f32(tb_f * f32(10.0 ** max(-6.0, min(8.0, float(log_shift)))))

    r25 = f32(cct.r25_ms_slope)
    r22 = f32(cct.r22_bain_ms_t)
    ms = f32(cct.ms)
    if float(r25) < 0.0:
        if cct.r20_bn_ms_cmp == 0:
            jb_T = f32(ms + f32(r25 * f32(f32(math.log(max(1e-6, float(f32(jb_t / max(1e-6, float(r22))))))) / ln10_f)))
        elif cct.r20_bn_ms_cmp < 0:
            jb_t = f32(f32(r22 / max(1e-6, float(tb_f))) * jb_t)
            jb_T = f32(ms + f32(r25 * f32(f32(math.log(max(1e-6, float(f32(jb_t / max(1e-6, float(r22))))))) / ln10_f)))
        elif float(jb_t) > float(r22):
            t_alt = f32(ms + f32(r25 * f32(f32(math.log(max(1e-6, float(f32(jb_t / max(1e-6, float(r22))))))) / ln10_f)))
            if float(t_alt) > float(jb_T):
                jb_T = t_alt
    res = (max(1e-6, float(jb_t)), float(jb_T))
    if len(cct._jbain_cache) < 8192:
        cct._jbain_cache[key] = res
    return res


def _eval_pearl_curve(cct: CCTParameters, t_eff: float, T: float, jp_t: float, jp_T: float) -> float:
    """Exact verbatim JAREA3 13BB:2947..29EE: >0 means point is RIGHT of C-curve."""
    if t_eff <= 0.0:
        return -1e6
    denom = max(1.0, cct.ac3 - jp_T)
    log_curve = math.log(max(1e-9, jp_t)) / LN10 + 4.0 * (((T - jp_T) / denom) ** 2)
    return math.log(max(1e-9, t_eff)) / LN10 - log_curve


def _eval_bain_curve(cct: CCTParameters, t_eff: float, T: float, pct: float, jb_t: float, jb_T: float) -> float:
    """Exact verbatim JAREA3 13BB:2A65..2B78: >0 means point is RIGHT of Bainite C-curve."""
    if t_eff <= 0.0:
        return -1e6
    t_top = cct.bs - cct.r26_bain_span * (math.tan((min(100.0, max(0.0, pct)) - 50.0) / 40.0) * 0.166 + 0.5)
    if t_top < jb_T + 10.0:
        t_top = jb_T + 10.0
    k_side = -2.0 if T < jb_T else 1.0
    ratio = (T - jb_T) / ((t_top - jb_T) * k_side)
    # Signed cube preserves branch direction
    log_curve = math.log(max(1e-9, jb_t)) / LN10 + (ratio ** 3)
    return math.log(max(1e-9, t_eff)) / LN10 - log_curve


def _solve_pearl_pct(cct: CCTParameters, t_eff: float, T: float) -> float:
    """Exact solver equivalent to JAREA3 13BB:26F0..2937 (bisection on SBJPEAR + EVAL_PEARL_CURVE)."""
    jp_t0, jp_T0 = _sb_pear(cct, 0.0)
    if _eval_pearl_curve(cct, t_eff, T, jp_t0, jp_T0) <= 0.0:
        return 0.0
    jp_t100, jp_T100 = _sb_pear(cct, 100.0)
    if _eval_pearl_curve(cct, t_eff, T, jp_t100, jp_T100) >= 0.0:
        return 100.0
    lo, hi = 0.0, 100.0
    for _ in range(18):
        mid = 0.5 * (lo + hi)
        jt, jT = _sb_pear(cct, mid)
        if _eval_pearl_curve(cct, t_eff, T, jt, jT) > 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _compute_extra_cct_slopes(cct: CCTParameters, T_quench: float) -> tuple[float, float, float]:
    """
    Exact verbatim CCTCTRL r17, r21, r35 (08E5:4FF4, 543B, 591C):
      - r17: 0 if pro_nose_c <= Bs else 1
      - r21: cooling-curve log-time slope at Ms (used by 13BB:443F)
      - r35: cooling-curve log-time slope at (pro_nose_c + Bs)/2 (used by JBAIN1 & 13BB:3020)
    """
    # CCTCTRL 08E5:08F4..09C4: 3FB4 computes r17 (4FF4), r21 (543B), r35 (591C) using Cc-based Ac3/Ms
    ac3_s = cct.ac3_cc if cct.ac3_cc > 0.0 else cct.ac3
    ms_s = cct.ms_cc if cct.ac3_cc > 0.0 else cct.ms
    T_pro = cct.pro_nose_c
    r17 = 0.0 if T_pro <= cct.bs else 1.0
    if cct.r19_ms_flag <= 0.0 or T_quench >= ms_s:
        r21 = 0.0
    else:
        rad = (
            ((180.0 / (T_quench - ac3_s)) * ms_s)
            + (((T_quench + ac3_s) / (ac3_s - T_quench)) * 90.0)
        ) / 57.296
        r21 = 1.03 / (max(1e-6, math.cos(rad) ** 2) * (T_quench - ac3_s))
    T_mid = 0.5 * (T_pro + cct.bs)
    if T_quench < T_mid:
        rad = (
            ((180.0 / (T_quench - ac3_s)) * T_mid)
            + (((T_quench + ac3_s) / (ac3_s - T_quench)) * 90.0)
        ) / 57.296
        r35 = 1.03 / (max(1e-6, math.cos(rad) ** 2) * (T_quench - ac3_s))
    else:
        r35 = -0.1
    return r17, r21, r35


def _sb_jbain1(
    cct: CCTParameters,
    r35: float,
    pct: float,
    solver_mode: int = 2,
    g_4da2: int = 0,
) -> tuple[float, float, float]:
    """
    Exact verbatim JBAIN1 (08E5:7F26..86CB):
    Computes Bainite/Pearlite overlap boundary (FLG_JB1, t_jb1, T_jb1) for given PCT
    using QuickBASIC's exact decade-stepper (08E5:8365..8636) bounded by ACCURACY_MODE [0x4dfe].
    """
    jp_t, jp_T = _sb_pear(cct, pct)
    tb = cct.t_bain_nose_s
    Bn = cct.b_nose_c
    Bs = cct.bs

    if g_4da2 <= 0:
        d_bn = (math.log(max(1e-9, tb / jp_t)) / LN10) - ((Bn - jp_T) * r35)
        if d_bn >= 0.0:
            return -1.0, tb, Bn
        d_bs = (math.log(max(1e-9, tb / jp_t)) / LN10) + (1.0 - ((Bs - jp_T) * r35))
        if d_bs <= 0.0:
            t_jb1 = jp_t * (10.0 ** max(-6.0, min(6.0, (Bs - jp_T) * r35)))
            return 1.0, max(1e-6, t_jb1), Bs
    else:
        # 08E5:8117..8263 branch (G_4DA2 > 0: compare against Pearlite parabola)
        denom_p = max(1e-6, cct.ac3 - jp_T)
        d_bn = (math.log(max(1e-9, tb / jp_t)) / LN10) - 4.0 * (((Bn - jp_T) / denom_p) ** 2)
        if d_bn >= 0.0:
            return -1.0, tb, Bn
        d_bs = (math.log(max(1e-9, tb / jp_t)) / LN10) + (1.0 - 4.0 * (((Bs - jp_T) / denom_p) ** 2))
        if d_bs <= 0.0:
            t_jb1 = jp_t * (10.0 ** max(-6.0, min(6.0, 4.0 * (((Bs - jp_T) / denom_p) ** 2))))
            return 1.0, max(1e-6, t_jb1), Bs

    # Exact 08E5:8365..8636 decade-step root finder bounded by ACCURACY_MODE [0x4dfe]
    T_jb1 = Bs
    it_cnt = 0
    step = 50.0
    denom_b = max(1e-6, Bs - Bn)
    denom_p = max(1e-6, cct.ac3 - jp_T)
    while it_cnt < solver_mode:
        it_cnt += 1
        step = -step / 10.0
        for _ in range(250):
            T_jb1 = T_jb1 + step
            lhs = (math.log(max(1e-9, tb / jp_t)) / LN10) + (((T_jb1 - Bn) / denom_b) ** 3)
            if g_4da2 <= 0:
                val = (lhs - ((T_jb1 - jp_T) * r35)) * step
            else:
                val = (lhs - 4.0 * (((T_jb1 - jp_T) / denom_p) ** 2)) * step
            if val > 0.0:
                break
            if val == 0.0:
                it_cnt = solver_mode
                break
    t_jb1 = tb * (10.0 ** (((T_jb1 - Bn) / denom_b) ** 3))
    return 0.0, max(1e-6, t_jb1), T_jb1


def _helper_42e7(cct: CCTParameters, r27: float, pct: float) -> tuple[float, float]:
    """Exact verbatim JAREA3 13BB:42E7..443A: returns (G_4DA8 = t, G_4DAC = T)."""
    jb_t, jb_T = _sb_jbain(cct, pct)
    pct_c = min(100.0, max(0.0, pct))
    exp1 = cct.bain_tan_scale * (math.tan((pct_c - 40.0) / 63.662) + 0.7265)
    t_4da8 = r27 * (10.0 ** max(-6.0, min(8.0, exp1)))
    t_top = cct.bs - cct.r26_bain_span * (math.tan((pct_c - 50.0) / 40.0) * 0.166 + 0.5)
    ratio_log = math.log(max(1e-9, t_4da8 / max(1e-9, jb_t))) / LN10
    cbrt = (ratio_log ** (1.0 / 3.0)) if ratio_log >= 0.0 else -((-ratio_log) ** (1.0 / 3.0))
    T_4dac = (t_top - jb_T) * cbrt + jb_T
    return t_4da8, T_4dac


def _check_bain_overlap_324d(
    cct: CCTParameters,
    r35: float,
    cache: dict[str, float],
    t_eff: float,
    T_curr: float,
    state: dict[str, int],
    solver_mode: int,
) -> int:
    """
    Exact verbatim JAREA3 13BB:324D..3737 (CHECK_BAIN_OVERLAP):
    Uses the verbatim QuickBASIC decade-stepper (13BB:3422..3517) and updates state['bp_252'].
    Returns G_4D9C in {-1, 0, +1}.
    """
    if cache["r24"] >= 2.0:
        flg, t_jb1, _ = _sb_jbain1(cct, r35, 0.0, solver_mode=solver_mode)
        cache["r24"] = flg
        cache["r27"] = t_jb1

    r24 = cache["r24"]
    r27 = cache["r27"]
    if r24 <= 0.0:
        if t_eff <= r27:
            return 0
        _, jb_T100 = _sb_jbain(cct, 100.0)
        if T_curr <= jb_T100:
            return 0
        _, T0 = _helper_42e7(cct, r27, 0.0)
        if T_curr >= T0:
            return 1
        # Exact 13BB:3422..3517 decade-step root finder on T_4dac(PCT) == T_curr
        pct = 0.0
        step = -50.0
        state["bp_252"] = 0
        while state["bp_252"] < solver_mode:
            state["bp_252"] += 1
            step = -step / 10.0
            for _ in range(250):
                pct = pct + step
                t_c, T_c = _helper_42e7(cct, r27, pct)
                prod = (T_c - T_curr) * step
                if prod < 0.0:
                    break
                if prod == 0.0:
                    return 1 if t_eff > t_c else 0
                if pct >= 100.0:
                    return 0
        t_c, _ = _helper_42e7(cct, r27, pct)
        return 1 if t_eff > t_c else 0

    if T_curr > cct.bs - cct.r26_bain_span:
        flg_out = 1
        pct = math.atan((((cct.bs - T_curr) / max(1e-6, cct.r26_bain_span)) * 6.02) - 3.01) * 40.0 + 50.0
    else:
        flg_out = -1
        pct = 100.0
    pct_c = min(100.0, max(0.0, pct))
    exp_t = cct.bain_tan_scale * (math.tan((pct_c - 40.0) / 63.662) + 0.7265) + 1.0
    jb_t = cct.t_bain_nose_s * (10.0 ** max(-6.0, min(8.0, exp_t)))
    return 0 if t_eff < jb_t else flg_out


def _solve_overlap1_373c(
    cct: CCTParameters,
    g_4da4: float,
    t_eff: float,
    T_curr: float,
    state: dict[str, int],
    solver_mode: int,
) -> float:
    """Exact verbatim JAREA3 13BB:373C..3CA6 decade-step solver."""
    state["bp_252"] = 0
    pct = math.atan((((cct.bs - T_curr) / max(1e-6, cct.r26_bain_span)) * 6.02) - 3.01) * 40.0 + 55.1
    step = 50.0
    while state["bp_252"] < solver_mode:
        state["bp_252"] += 1
        step = -step / 10.0
        clamp_cnt = 0
        for _ in range(250):
            pct = pct + step
            if pct >= 100.0:
                pct = 100.0
                clamp_cnt += 1
                if clamp_cnt > 2:
                    return pct
            elif pct <= 0.0:
                pct = 0.0
                clamp_cnt += 1
                if clamp_cnt > 2:
                    return pct
            jp_t, jp_T = _sb_pear(cct, pct)
            if g_4da4 <= 1.0:
                t_p_adj = jp_t
            else:
                denom = cct.pro_nose_c - cct.bs
                t_p_adj = ((((g_4da4 - 1.0) * (jp_T - cct.bs)) / denom) + 1.0) * jp_t if abs(denom) > 1e-6 else jp_t
            pct_c = min(100.0, max(0.0, pct))
            jb_T = cct.bs - cct.r26_bain_span * (math.tan((pct_c - 50.0) / 40.0) * 0.166 + 0.5)
            exp_b = cct.bain_tan_scale * (math.tan((pct_c - 40.0) / 63.662) + 0.7265)
            jb_t = (cct.t_ferr_nose_s * g_4da4) * (10.0 ** max(-6.0, min(8.0, exp_b)))
            if jb_T >= T_curr:
                continue
            if abs(t_p_adj - jb_t) < 1e-9:
                g_4d9e = jb_t
            else:
                exp_lin = ((T_curr - jb_T) * math.log(max(1e-9, t_p_adj / max(1e-9, jb_t)))) / (max(1e-6, cct.bs - jb_T) * LN10)
                g_4d9e = jb_t * (10.0 ** max(-6.0, min(8.0, exp_lin)))
            prod = (t_eff - g_4d9e) * step
            if prod < 0.0:
                break
            if prod == 0.0:
                return pct
    return pct


def _solve_overlap2_3cab(
    cct: CCTParameters,
    r35: float,
    cache: dict[str, float],
    t_eff: float,
    T_curr: float,
    state: dict[str, int],
    solver_mode: int,
) -> float:
    """Exact verbatim JAREA3 13BB:3CAB..42E2 decade-step solver."""
    r24 = cache["r24"]
    r27 = cache["r27"]

    def _eval(pct: float) -> float | None:
        jb_t, jb_T = _sb_jbain(cct, pct)
        _, t_jb1, T_jb1 = _sb_jbain1(cct, r35, pct, solver_mode=solver_mode)
        if r24 >= 0.0:
            if r24 > 0.0:
                return None
            jb_t, jb_T = _helper_42e7(cct, r27, pct)
        if abs(T_jb1 - jb_T) < 1e-6:
            return t_jb1
        if t_jb1 <= jb_t:
            exp_v = (math.log(max(1e-9, t_jb1 / max(1e-9, jb_t))) * (T_curr - T_jb1)) / ((T_jb1 - jb_T) * LN10)
        else:
            T_mid = 0.5 * (T_jb1 + jb_T)
            scale = 11.343 / (T_jb1 - jb_T)
            exp_v = (
                math.log(max(1e-9, t_jb1 / max(1e-9, jb_t)))
                * (math.atan((T_curr - T_mid) * scale) * 57.296 - 80.0)
            ) / (LN10 * 160.0)
        return t_jb1 * (10.0 ** max(-6.0, min(8.0, exp_v)))

    state["bp_252"] = 0
    step = 50.0
    pct = 50.0
    g_4d9e = _eval(pct)
    if g_4d9e is None or t_eff == g_4d9e:
        return pct
    step = 5.0 if t_eff > g_4d9e else (-step / 10.0)

    while state["bp_252"] < solver_mode:
        state["bp_252"] += 1
        clamp_cnt = 0
        for _ in range(250):
            pct = pct + step
            if pct >= 100.0:
                pct = 100.0
                clamp_cnt += 1
                if clamp_cnt >= 2:
                    return pct
            elif pct <= 0.0:
                pct = 0.0
                clamp_cnt += 1
                if clamp_cnt >= 2:
                    return pct
            g_4d9e = _eval(pct)
            if g_4d9e is None:
                return pct
            prod = (t_eff - g_4d9e) * step
            if prod < 0.0:
                step = -step / 10.0
                break
            if prod == 0.0:
                return pct
    return pct


def _solve_bain_overlap_3020(
    cct: CCTParameters,
    r17: float,
    r35: float,
    cache: dict[str, float],
    t_eff: float,
    T_curr: float,
    state: dict[str, int],
    solver_mode: int,
) -> float:
    """Exact verbatim JAREA3 13BB:3020..3248."""
    if cache["r24"] <= 0.0:
        return _solve_overlap2_3cab(cct, r35, cache, t_eff, T_curr, state, solver_mode)
    pct = math.atan((((cct.bs - T_curr) / max(1e-6, cct.r26_bain_span)) * 6.02) - 3.01) * 40.0 + 50.0
    pct_c = min(100.0, max(0.0, pct))
    exp_b = cct.bain_tan_scale * (math.tan((pct_c - 40.0) / 63.662) + 0.7265)
    jb_t = cache["r27"] * (10.0 ** max(-6.0, min(8.0, exp_b)))
    if t_eff <= jb_t:
        return pct_c
    g_4da4 = 1.0 if r17 <= 0.0 else (10.0 ** max(-6.0, min(6.0, (cct.bs - cct.t_ferr_nose_c) * r35)))
    return _solve_overlap1_373c(cct, g_4da4, t_eff, T_curr, state, solver_mode)


def _solve_ms_bain_443f(
    cct: CCTParameters, r21: float, t_eff: float, T_curr: float, solver_mode: int = 2
) -> float:
    """
    Exact verbatim JAREA3 13BB:443F..4943 (Martensite/Bainite overlap below Ms).
    Uses QuickBASIC decade-step root finder with 99.9% clamp (13BB:45B1) and
    verified B$FCMP polarity: Tm < X_T < Ms (13BB:4674, 46F6).
    """
    m_km = 100.0 - 100.0 * math.exp(cct.km_alpha * (cct.ms - T_curr))
    if cct.r25_ms_slope >= 0.0 or r21 == 0.0:
        return m_km
    inv_r25 = 1.0 / cct.r25_ms_slope
    if abs(r21 - inv_r25) < 1e-9:
        return m_km

    pct = m_km
    bp_252 = 0
    step = -50.0
    while solver_mode > bp_252:
        bp_252 += 1
        clamp_cnt = 0
        step = -step / 10.0
        for _ in range(250):
            pct = pct + step
            if pct >= 99.9:
                if pct != 99.9:
                    pct = 99.9
                clamp_cnt += 1
                if clamp_cnt >= 2:
                    return pct
            jb_t, jb_T = _sb_jbain(cct, pct)
            X_T = (
                (math.log(max(1e-9, cct.r22_bain_ms_t / max(1e-9, jb_t))) / LN10)
                + (r21 * jb_T - cct.ms * inv_r25)
            ) / (r21 - inv_r25)
            # 13BB:4674: CMP_F(X_T, Ms); ja -> continue if Ms > X_T (else return m_km)
            if not (cct.ms > X_T):
                return m_km
            if pct >= 100.0:
                return m_km
            T_m = cct.ms - math.log(max(1e-9, 1.0 - pct / 100.0)) / cct.km_alpha
            # 13BB:46F6: CMP_F(T_m, X_T); ja -> continue if X_T > T_m (else return m_km)
            if not (X_T > T_m):
                return m_km
            X_t = jb_t * (10.0 ** max(-6.0, min(6.0, (X_T - jb_T) * r21)))
            log_r = math.log(max(1e-9, X_t / max(1e-9, cct.r22_bain_ms_t))) / LN10
            if abs(log_r) < 1e-9:
                return m_km
            coef = (X_T - T_m) / (log_r ** 2)
            # 13BB:47C3: CMP_F(T_m, T_curr); jbe -> backtrack if T_curr <= T_m
            if T_curr <= T_m:
                pct = pct - step
                step = -step
                break
            arg = (T_curr - T_m) / coef
            if arg < 0.0:
                return m_km
            g_4d9e = cct.r22_bain_ms_t * (10.0 ** min(8.0, math.sqrt(arg)))
            prod = (t_eff - g_4d9e) * step
            if prod == 0.0:
                return pct
            if prod < 0.0:
                break
    return pct


def _solve_pearl_26e4_verbatim(
    cct: CCTParameters, t_eff: float, T: float, pct_init: float, state: dict[str, int]
) -> tuple[float, float, float]:
    """
    Exact verbatim JAREA3 13BB:26E4..2937 (SOLVE_PEARL_PCT):
    Decade-step root finder (+/-5 -> +/-0.5 -> +/-0.05) sharing JAREA3's local
    pass counter [bp - 0x252] (which 13BB:26FD writes as float [bp - 0x250] = 0.0
    and therefore preserves across calls within the same JAREA3 invocation).
    """
    step = 50.0
    pct = float(pct_init)
    jp_t, jp_T = _sb_pear(cct, pct)
    flg = _eval_pearl_curve(cct, t_eff, T, jp_t, jp_T)
    if flg > 0.0:
        step = step / 10.0
    elif flg == 0.0:
        return pct, jp_t, jp_T
    else:
        step = -step / 10.0

    while state["bp_252"] < 3:
        state["bp_252"] += 1
        clamp_cnt = 0
        for _ in range(200):
            old_t, old_T = jp_t, jp_T
            pct = pct + step
            if pct > 100.0:
                pct = 100.0
                clamp_cnt += 1
                if clamp_cnt >= 2:
                    return pct, jp_t, jp_T
            elif pct < 0.0:
                pct = 0.0
                clamp_cnt += 1
                if clamp_cnt >= 2:
                    return pct, jp_t, jp_T
            jp_t, jp_T = _sb_pear(cct, pct)
            new_flg = _eval_pearl_curve(cct, t_eff, T, jp_t, jp_T)
            old_flg = _eval_pearl_curve(cct, t_eff, T, old_t, old_T)
            prod = new_flg * old_flg
            if prod < 0.0:
                step = -step / 10.0
                break
            if prod == 0.0:
                return pct, jp_t, jp_T
    return pct, jp_t, jp_T


def _solve_bain_2b7d_verbatim(
    cct: CCTParameters, t_eff: float, T: float, pct_init: float, state: dict[str, int]
) -> tuple[float, float, float]:
    """
    Exact verbatim JAREA3 13BB:2B7D..2E47 (SOLVE_BAIN_PCT):
    Resets [bp - 0x252] = 0 and runs up to 3 decade passes (+/-5 -> +/-0.5 -> +/-0.05).
    """
    state["bp_252"] = 0
    jb_t0, jb_T0 = _sb_jbain(cct, 0.0)
    if _eval_bain_curve(cct, t_eff, T, 0.0, jb_t0, jb_T0) <= 0.0:
        state["bp_252"] = 3
        return 0.0, jb_t0, jb_T0
    jb_t100, jb_T100 = _sb_jbain(cct, 100.0)
    if _eval_bain_curve(cct, t_eff, T, 100.0, jb_t100, jb_T100) >= 0.0:
        state["bp_252"] = 3
        return 100.0, jb_t100, jb_T100

    step = 50.0
    pct = float(pct_init)
    jb_t, jb_T = _sb_jbain(cct, pct)
    flg = _eval_bain_curve(cct, t_eff, T, pct, jb_t, jb_T)
    if flg == 0.0:
        return pct, jb_t, jb_T
    step = (step / 10.0) if flg > 0.0 else (-step / 10.0)

    while state["bp_252"] < 3:
        state["bp_252"] += 1
        clamp_cnt = 0
        for _ in range(250):
            old_t, old_T, old_pct = jb_t, jb_T, pct
            pct = pct + step
            if pct > 100.0:
                pct = 100.0
                clamp_cnt += 1
                if clamp_cnt > 2:
                    step = -step / 10.0
                    break
            elif pct < 0.0:
                pct = 0.0
                clamp_cnt += 1
                if clamp_cnt > 2:
                    step = -step / 10.0
                    break
            jb_t, jb_T = _sb_jbain(cct, pct)
            new_flg = _eval_bain_curve(cct, t_eff, T, pct, jb_t, jb_T)
            old_flg = _eval_bain_curve(cct, t_eff, T, old_pct, old_t, old_T)
            prod = new_flg * old_flg
            if prod < 0.0:
                step = -step / 10.0
                break
            if prod == 0.0:
                return pct, jb_t, jb_T
    return pct, jb_t, jb_T


def _solve_bain_pct(cct: CCTParameters, t_eff: float, T: float) -> float:
    """Exact solver equivalent to JAREA3 13BB:2B89..2E47 (bisection on JBAIN + EVAL_BAIN_CURVE)."""
    jb_t0, jb_T0 = _sb_jbain(cct, 0.0)
    if _eval_bain_curve(cct, t_eff, T, 0.0, jb_t0, jb_T0) <= 0.0:
        return 0.0
    jb_t100, jb_T100 = _sb_jbain(cct, 100.0)
    if _eval_bain_curve(cct, t_eff, T, 100.0, jb_t100, jb_T100) >= 0.0:
        return 100.0
    lo, hi = 0.0, 100.0
    for _ in range(20):
        mid = 0.5 * (lo + hi)
        jt, jT = _sb_jbain(cct, mid)
        if _eval_bain_curve(cct, t_eff, T, mid, jt, jT) > 0.0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def compute_node_phases(
    comp: SteelComposition,
    cct: CCTParameters,
    times_s: np.ndarray,
    temps_c: np.ndarray,
    grain_size: float = 7.0,
    T_quench_c: float = 25.0,
    final_ambient_c: float | None = None,
    carbon_override: float | None = None,
    solver_mode: int = 2,
    round_output: bool = True,
    strict_f32: bool = False,
    history_out: np.ndarray | None = None,
) -> PhaseFractions:
    """
    Exact step-by-step cooling-curve integrator reproducing JAREA3 (13BB:0052..494D):
      - Tracks t_eff via exact 13BB:00E7..0258 logic (t_zero = t_Ac3 on Ac3-crossing step, else 0)
      - Tracks exact region state [0x4db6] (0=above Ac3, 1=left of C-curves, 2/3=F/P, 4/5=B, 6/7=M, 8=100%)
      - Evaluates Pearlite/Ferrite/Carbide C-curves (SBJPEAR + 2947 + verbatim 26E4 decade solver)
      - Evaluates exact Bainite/Pearlite overlap (JBAIN1 + 324D + 3020 + 373C + 3CAB + 42E7)
      - Evaluates exact Martensite/Bainite overlap (443F) and Koistinen-Marburger (0CAE)
      - Evaluates exact Pearlite nose intersection + 2E4C log walk (13E4..1711) & Bainite 11B0..13C6
      - Preserves exact JAREA3 shared pass counter [bp - 0x252] and solver_mode [0x4dfe] limits
      - Applies exact cumulative phase bookkeeping (13BB:229C..25AD)
    """
    r17, r21, r35 = _compute_extra_cct_slopes(cct, T_quench_c)
    overlap_cache: dict[str, float] = {"r24": 2.0, "r27": 0.0}

    T0_p, t0_p = cct.pro_nose_c, max(1e-6, cct.pro_nose_s)
    t100_p, T100_p = _sb_pear(cct, 100.0)
    t100_p = max(t0_p * 1.001, t100_p)
    tb100, Tb100 = _sb_jbain(cct, 100.0)
    slope_b = (
        (cct.bain_tan_scale / (Tb100 - cct.b_nose_c)) * 1.8068
        if abs(Tb100 - cct.b_nose_c) > 1e-6
        else 0.0
    )

    def _in_bainite_zone(t_val: float, T_val: float) -> bool:
        if T_val > cct.bs:
            return False
        if T_val > cct.ms:
            return True
        # Exact JAREA3 13BB:088B..09E2: uninitialized local int [bp - 0xa6] == 0
        # compares (0.0 - Ms) / r25 <= 10.0 before computing t_bm (else jumps to 0BE4 Martensite).
        if cct.r25_ms_slope < 0.0 and (0.0 - cct.ms) / cct.r25_ms_slope <= 10.0:
            exp_bm = (T_val - cct.ms) / cct.r25_ms_slope
            if t_val >= cct.r22_bain_ms_t * (10.0 ** exp_bm):
                return True
        return False

    def _do_1426_2e4c(
        T2: float, t_eff2: float, log_slope: float, dT_dt: float, cum_fp_in: float, state: dict[str, int]
    ) -> float:
        if abs(T100_p - T0_p) < 1e-4:
            X_T = T100_p
            X_t = t_eff2 * (10.0 ** ((X_T - T2) * log_slope))
        else:
            slope_n = math.log(t0_p / t100_p) / ((T0_p - T100_p) * LN10)
            denom = slope_n - log_slope
            if abs(denom) > 1e-9:
                X_T = ((math.log(t_eff2 / t100_p) / LN10) + (T100_p * slope_n - T2 * log_slope)) / denom
                X_t = t100_p * (10.0 ** ((X_T - T100_p) * slope_n))
            else:
                X_T, X_t = T100_p, t_eff2
        if X_t >= t100_p:
            return 100.0
        if X_t <= 0.0:
            return cum_fp_in
        if strict_f32:
            from .qb_math import f32 as _f32, fpa_pow4 as _pow4
            ratio_f = _pow4(_f32(_f32(t_eff2) / _f32(X_t)), _f32(0.1))
            tx_f, Tx_f = _f32(X_t), _f32(X_T)
            t_eff2_f = _f32(t_eff2)
            dT_dt_f = _f32(dT_dt)
            pct = cum_fp_in
            p_best = 0.0
            for _ in range(15):
                pct, _, _ = _solve_pearl_26e4_verbatim(cct, float(tx_f), float(Tx_f), pct, state)
                if pct <= p_best:
                    break
                p_best = pct
                if abs(float(ratio_f) - 1.0) < 1e-12:
                    break
                tx_new = _f32(tx_f * ratio_f)
                if (float(ratio_f) > 1.0 and float(_f32(tx_new - t_eff2_f)) >= 0.0) or (
                    float(ratio_f) < 1.0 and float(_f32(tx_new - t_eff2_f)) <= 0.0
                ):
                    break
                Tx_f = _f32(Tx_f + _f32(_f32(_f32(1.0) - _f32(_f32(1.0) / ratio_f)) * _f32(tx_new * dT_dt_f)))
                tx_f = tx_new
            return max(cum_fp_in, p_best)
        ratio = (t_eff2 / X_t) ** 0.1
        tx, Tx = X_t, X_T
        pct = cum_fp_in
        p_best = 0.0
        for _ in range(15):
            pct, _, _ = _solve_pearl_26e4_verbatim(cct, tx, Tx, pct, state)
            if pct <= p_best:
                break
            p_best = pct
            if abs(ratio - 1.0) < 1e-12:
                break
            tx_new = tx * ratio
            if (ratio > 1.0 and tx_new >= t_eff2) or (ratio < 1.0 and tx_new <= t_eff2):
                break
            Tx = Tx + (1.0 - 1.0 / ratio) * tx_new * dT_dt
            tx = tx_new
        return max(cum_fp_in, p_best)

    cum_fp = 0.0     # [bp - 0x6e]: cumulative (proeutectoid + pearlite) %
    cum_fpb = 0.0    # [bp - 0x72]: cumulative (fp + bainite) %
    cum_fpbm = 0.0   # [bp - 0x76]: cumulative (fp + b + martensite) %
    prev_region = 0  # [si + 0x16fe]: 0=above Ac3, 1=left, 2/3=F/P, 4/5=B, 6/7=M, 8=100%
    last_pct = 50.0  # DGROUP 0x4d7a persists across calls
    amb_stop = (T_quench_c if final_ambient_c is None else final_ambient_c) + 0.2778  # PRGST7HD:4AB0..4AC3

    def _bookkeep_vec(c_fp: float, c_fpb: float, c_fpbm: float) -> tuple[float, float, float, float, float, float]:
        cfp = min(100.0, max(0.0, c_fp))
        cfpb = min(100.0, max(cfp, c_fpb))
        cfpbm = min(100.0, max(cfpb, c_fpbm))
        fe3c_v = 0.0
        ferr_v = 0.0
        pearl_v = 0.0
        if cct.r14_pro_flag == -1:
            ferr_v = min(cfp, cct.r23_pro_eq_pct)
            pearl_v = max(0.0, cfp - ferr_v)
        elif cct.r14_pro_flag == 1:
            fe3c_v = min(cfp, cct.r23_pro_eq_pct)
            pearl_v = max(0.0, cfp - fe3c_v)
        else:
            pearl_v = cfp
        bain_v = max(0.0, cfpb - cfp)
        mart_v = max(0.0, cfpbm - cfpb)
        aust_v = max(0.0, 100.0 - (fe3c_v + ferr_v + pearl_v + bain_v + mart_v))
        if mart_v == 0.0 and aust_v < 0.2 and (fe3c_v + ferr_v + pearl_v + bain_v) > 99.0:
            pearl_v += aust_v
            aust_v = 0.0
        elif mart_v > 0.0 and aust_v < 0.1:
            aust_v = 0.1
            mart_v = (
                max(0.0, 100.0 - (round(fe3c_v, 1) + round(ferr_v, 1) + round(pearl_v, 1) + round(bain_v, 1) + 0.1))
                if round_output
                else max(0.0, 100.0 - (fe3c_v + ferr_v + pearl_v + bain_v + 0.1))
            )
        return fe3c_v, mart_v, bain_v, pearl_v, ferr_v, aust_v

    if history_out is not None and len(history_out) > 0:
        history_out[0, :] = (0.0, 0.0, 0.0, 0.0, 0.0, 100.0)

    last_step_written = 0
    for k in range(1, len(times_s)):
        T1 = float(temps_c[k - 1])
        T2 = float(temps_c[k])
        t1 = float(times_s[k - 1])
        t2 = float(times_s[k])
        if T2 >= cct.ac3:
            prev_region = 0
            if history_out is not None:
                history_out[k, :] = _bookkeep_vec(cum_fp, cum_fpb, cum_fpbm)
                last_step_written = k
            continue
        # Exact PRGST7HD:4B95..4BB1: call JAREA3 only while T_curr > AMB_TEMP + 0.2778
        if T2 <= amb_stop:
            break

        # Each JAREA3 call begins with a zeroed local stack frame ([bp - 0x252] = 0)
        state = {"bp_252": 0}

        # Exact 13BB:00F1..0258: t_zero is t_Ac3 ONLY on the Ac3-crossing step, else 0.0
        if T1 > cct.ac3:
            frac = (T1 - cct.ac3) / max(1e-6, T1 - T2)
            t_zero = t1 + frac * (t2 - t1)
        else:
            t_zero = 0.0

        t_eff2 = max(1e-4, t2 - t_zero)
        t_eff1 = t1 - t_zero
        dT_dt = (T2 - T1) / max(1e-6, t2 - t1)
        T1_adj = T1
        if t_eff1 <= 0.0:
            t_eff1 = 0.1
            T1_adj = T2 - (t_eff2 - 0.1) * dT_dt
        log_slope = (
            math.log(max(1e-6, t_eff2 / t_eff1)) / ((T2 - T1_adj) * LN10)
            if abs(T2 - T1_adj) > 1e-6
            else 0.0
        )

        # Region 1: Ferrite / Carbide / Pearlite (T2 >= Bs, 13BB:0AE9)
        if T2 >= cct.bs:
            f0 = _eval_pearl_curve(cct, t_eff2, T2, t0_p, T0_p)
            if f0 <= 0.0:
                curr_region = 1
                if prev_region == 2 and dT_dt < 0.0 and cum_fp > 0.0:
                    jp_t, jp_T = _sb_pear(cct, cum_fp)
                    if abs(T2 - jp_T) > 1e-6:
                        s_ray = math.log(max(1e-9, t_eff2 / jp_t)) / ((T2 - jp_T) * LN10)
                        if s_ray < log_slope:
                            cum_fp = _do_1426_2e4c(T2, t_eff2, log_slope, dT_dt, cum_fp, state)
            else:
                f100 = _eval_pearl_curve(cct, t_eff2, T2, t100_p, T100_p)
                if f100 >= 0.0:
                    cum_fp = 100.0
                    curr_region = 8
                else:
                    # 13BB:0FF7..1076: proeutectoid Ferrite initializes PCT by log-time interpolation
                    if cct.r14_pro_flag == -1:
                        p_init = (math.log(max(1e-9, t_eff2 / t0_p)) / max(1e-9, math.log(t100_p / t0_p))) * 100.0
                        p_init = max(0.0, min(100.0, p_init))
                    else:
                        p_init = last_pct
                    p2, jp_t, jp_T = _solve_pearl_26e4_verbatim(cct, t_eff2, T2, p_init, state)
                    last_pct = p2
                    if p2 > cum_fp:
                        cum_fp = p2
                    if T2 >= jp_T:
                        curr_region = 2
                    else:
                        curr_region = 3
                        if dT_dt < 0.0 and abs(T2 - jp_T) > 1e-6:
                            s_ray = math.log(max(1e-9, t_eff2 / jp_t)) / ((T2 - jp_T) * LN10)
                            if s_ray < log_slope:
                                cum_fp = _do_1426_2e4c(T2, t_eff2, log_slope, dT_dt, cum_fp, state)
        else:
            # Region 2: Bainite (13BB:0793..0CF0, including T2 < Ms when t_eff2 > t_bm!)
            jb_cur_t = 0.0
            jb_cur_T = 0.0
            if _in_bainite_zone(t_eff2, T2):
                jb_t0, jb_T0 = _sb_jbain(cct, 0.0)
                fb0 = _eval_bain_curve(cct, t_eff2, T2, 0.0, jb_t0, jb_T0)
                if fb0 <= 0.0:
                    curr_region = 1
                else:
                    ov_flg = _check_bain_overlap_324d(
                        cct, r35, overlap_cache, t_eff2, T2, state, solver_mode
                    )
                    if ov_flg < 0:
                        cum_fpb = 100.0
                        curr_region = 8
                    elif ov_flg > 0:
                        b_ov = _solve_bain_overlap_3020(
                            cct, r17, r35, overlap_cache, t_eff2, T2, state, solver_mode
                        )
                        last_pct = b_ov
                        if b_ov > cum_fpb:
                            cum_fpb = b_ov
                        curr_region = 4
                    else:
                        jb_t100, jb_T100 = _sb_jbain(cct, 100.0)
                        if _eval_bain_curve(cct, t_eff2, T2, 100.0, jb_t100, jb_T100) >= 0.0:
                            b2 = 100.0
                            jb_cur_t, jb_cur_T = jb_t100, jb_T100
                        else:
                            b2, jb_cur_t, jb_cur_T = _solve_bain_2b7d_verbatim(cct, t_eff2, T2, 50.0, state)
                            last_pct = b2
                        if b2 > cum_fpb:
                            cum_fpb = b2
                        curr_region = 4 if T2 >= jb_cur_T else 5
            else:
                # Region 3: Martensite (T2 <= Ms and t_eff <= t_bm, 13BB:0BE4..0CED)
                if t_eff2 > cct.r22_bain_ms_t:
                    curr_region = 6
                    m_tot = _solve_ms_bain_443f(cct, r21, t_eff2, T2, solver_mode=solver_mode)
                    state["bp_252"] = solver_mode
                else:
                    curr_region = 7
                    m_tot = 100.0 - 100.0 * math.exp(cct.km_alpha * (cct.ms - T2))
                if m_tot > cum_fpbm:
                    cum_fpbm = m_tot

            # Also track standard Koistinen-Marburger once T2 <= Ms
            if T2 <= cct.ms and curr_region not in (6, 7):
                m_tot = 100.0 - 100.0 * math.exp(cct.km_alpha * (cct.ms - T2))
                if m_tot > cum_fpbm:
                    cum_fpbm = m_tot

            # Exact 13BB:0EED / 1187 -> 13E4 -> 1426 -> 2E4C: Pearlite nose intersection & walk
            if prev_region in (2, 3) and curr_region in (1, 4, 6, 7, 8) and dT_dt < 0.0 and cum_fp < 100.0:
                cum_fp = _do_1426_2e4c(T2, t_eff2, log_slope, dT_dt, cum_fp, state)

            # Exact 13BB:1187, 0E52..0ECC, 1714..1876 -> 11A5..13C6 (Bainite walk):
            #   - 0CB9/0CE4 (curr in {6,7}) -> 1187: if prev_region in {4,5}: goto 11A5
            #   - 0E52..0ECC (curr == 5, dT_dt < 0): loc_10c = log10(Jb_t/t_eff2)/(Jb_T - T2) -> 1840
            #   - 1714..1867 (prev <= 3): T1 > Bn > T2, t_eff2 > tb, loc_10c < log_slope -> 11A5
            run_bain_walk = False
            if curr_region in (6, 7) and prev_region in (4, 5):
                run_bain_walk = True
            elif curr_region == 5 and dT_dt < 0.0 and prev_region <= 4 and jb_cur_t > 0.0 and abs(jb_cur_T - T2) > 1e-6:
                loc_10c = math.log(max(1e-9, jb_cur_t / t_eff2)) / ((jb_cur_T - T2) * LN10)
                if loc_10c < log_slope:
                    run_bain_walk = True
            elif (
                curr_region in (1, 4, 5, 6, 7)
                and prev_region <= 3
                and T1 > cct.b_nose_c
                and T2 < cct.b_nose_c
                and t_eff2 > cct.t_bain_nose_s
                and abs(cct.b_nose_c - T2) > 1e-6
            ):
                loc_10c = math.log(max(1e-9, cct.t_bain_nose_s / t_eff2)) / ((cct.b_nose_c - T2) * LN10)
                if loc_10c < log_slope:
                    run_bain_walk = True

            if run_bain_walk and cum_fpb < 100.0 and abs(slope_b - log_slope) > 1e-9:
                # Exact QuickBASIC 4.5 single-precision (float32) arithmetic in 13BB:11A5..13B0 & 2E4C..2F80
                f32 = np.float32
                sb_f = f32((f32(cct.bain_tan_scale) / f32(f32(Tb100) - f32(cct.b_nose_c))) * f32(1.8068))
                te2_f = f32(t_eff2)
                T2_f = f32(T2)
                t1_f = f32(t1)
                t2_f = f32(t2)
                T1_f = f32(T1)
                dT_f = f32(f32(T2_f - T1_f) / f32(t2_f - t1_f))
                ls_f = f32(f32(math.log(float(f32(te2_f / f32(t_eff1))))) / f32(f32(T2_f - f32(T1_adj)) * f32(LN10))) if abs(T2 - T1_adj) > 1e-6 else f32(0.0)
                tb100_f = f32(tb100)
                Tb100_f = f32(Tb100)
                X_T_f = f32(
                    f32(
                        f32(math.log(max(1e-6, float(f32(te2_f / tb100_f)))) / f32(LN10))
                        + f32(f32(sb_f * Tb100_f) - f32(T2_f * ls_f))
                    ) / f32(sb_f - ls_f)
                )
                X_T = float(X_T_f)
                if X_T <= Tb100:
                    cum_fpb = 100.0
                else:
                    exp_xt = max(-6.0, min(6.0, float(f32(f32(X_T_f - Tb100_f) * sb_f))))
                    X_t_f = f32(tb100_f * f32(10.0 ** exp_xt))
                    # Exact 13BB:1315..1352: when prev_region == 5, start from (t_eff1, T_prev)
                    if prev_region == 5:
                        X_T_f = T1_f
                        X_t_f = f32(max(1e-4, t_eff1))
                    if float(X_t_f) > 0.0:
                        ratio_f = f32(float(f32(te2_f / X_t_f)) ** float(f32(0.1)))
                        tx_f, Tx_f = X_t_f, X_T_f
                        b_prev = 0.0
                        pct_b = cum_fpb
                        for _ in range(15):
                            pct_b, _, _ = _solve_bain_2b7d_verbatim(cct, float(tx_f), float(Tx_f), pct_b, state)
                            if pct_b <= b_prev:
                                break
                            b_prev = pct_b
                            if abs(float(ratio_f) - 1.0) < 1e-12:
                                break
                            tx_next_f = f32(tx_f * ratio_f)
                            if (float(ratio_f) > 1.0 and float(tx_next_f) >= float(te2_f)) or (
                                float(ratio_f) < 1.0 and float(tx_next_f) <= float(te2_f)
                            ):
                                break
                            Tx_f = f32(Tx_f + f32(f32(f32(1.0) - f32(f32(1.0) / ratio_f)) * tx_next_f * dT_f))
                            tx_f = tx_next_f
                        if b_prev > cum_fpb:
                            cum_fpb = b_prev
            # Exact 13BB:13C6..13D2 & 1879..19D7: Pearlite/Ferrite nose-crossing jump -> 1426 (_do_1426_2e4c)
            # Runs even after Bainite walk when prev_region < 4; 196E uses SUB (t_eff2 - pro_nose_s), NOT DIV!
            if (
                (not run_bain_walk or prev_region < 4)
                and cum_fp < 100.0
                and T1 > T0_p
                and T2 < T0_p
                and t_eff2 > t0_p
                and abs(T2 - T0_p) > 1e-6
            ):
                loc_130 = math.log(t_eff2 - t0_p) / ((T2 - T0_p) * LN10)
                if loc_130 < log_slope:
                    cum_fp = _do_1426_2e4c(T2, t_eff2, log_slope, dT_dt, cum_fp, state)

        prev_region = curr_region
        if history_out is not None:
            history_out[k, :] = _bookkeep_vec(cum_fp, cum_fpb, cum_fpbm)
            last_step_written = k
        if cum_fp >= 99.95 or cum_fpb >= 99.95:
            break

    # Exact JAREA3 cumulative phase bookkeeping (13BB:229C..25AD)
    fe3c, mart, bain, pearl, ferr, aust = _bookkeep_vec(cum_fp, cum_fpb, cum_fpbm)
    if history_out is not None and last_step_written + 1 < len(history_out):
        history_out[last_step_written + 1 :, :] = (fe3c, mart, bain, pearl, ferr, aust)

    if round_output:
        return PhaseFractions(
            fe3c=round(fe3c, 1),
            martensite=round(mart, 1),
            bainite=round(bain, 1),
            pearlite=round(pearl, 1),
            ferrite=round(ferr, 1),
            austenite=round(aust, 1),
        )
    return PhaseFractions(
        fe3c=fe3c,
        martensite=mart,
        bainite=bain,
        pearlite=pearl,
        ferrite=ferr,
        austenite=aust,
    )
