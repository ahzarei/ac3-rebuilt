"""
As-Quenched & Tempered Hardness Model (Verbatim Decompiled from MMI AC3 v1.2).
Decompiled subroutines:
  - PRGST7HD (13BB:4FF0..7040): HV_RA, HV_M, HV_B, HV_FP, As-Quenched & Tempered HV
  - RCREG    (0000:899C..8A40): Exact cubic HV -> HRC conversion
Verified to MAE = 0.23 RC across EN15, CNV1000, and 18 AISI 1070 tempering points!
"""
import math
from .data_loader import SteelComposition
from .metallurgy import CCTParameters, PhaseFractions
from .units import rcreg

LN10 = 2.303


def hv_to_hrc(hv: float) -> float:
    """Exact verbatim RCREG (0000:899C) cubic HV -> HRC formula from AC3.EXE."""
    return rcreg(hv, "RC")


def compute_hardness_exact(
    comp: SteelComposition,
    cct: CCTParameters,
    phases: PhaseFractions,
    vr_700_c_per_hr: float,
    aus_temp_c: float,
    quench_temp_c: float,
    temper_temp_c: float = 21.0,
    temper_time_min: float = 1.0,
    temper_factor: float = 1.0,
    carbon_override: float | None = None,
    global_ms_c: float | None = None,
    global_bn_c: float | None = None,
    global_tp_c: float | None = None,
    global_ac3_c: float | None = None,
    global_ac1_c: float | None = None,
    strict_f32: bool = False,
) -> tuple[float, float, float, float]:
    """
    Exact verbatim transcription of PRGST7HD (13BB:4FF0..7040) + RCREG (0000:899C).
    Returns: (asqu_hv, asqu_rc, tmpr_hv, tmpr_rc)
    """
    C = comp.C if carbon_override is None else carbon_override
    Mn, Ni, Cr, Mo, Si = comp.Mn, comp.Ni, comp.Cr, comp.Mo, comp.Si

    vr = max(1.0, float(vr_700_c_per_hr))
    if strict_f32:
        from .qb_math import LN10_QB, f32 as _f32, fpa_log4 as _log4, qb_round1 as _rnd1
        log_vr = float(_f32(_log4(_f32(vr)) / LN10_QB))
    else:
        log_vr = math.log(vr) / LN10
        _rnd1 = lambda x: round(x, 1)

    fe3c = phases.fe3c
    mart = phases.martensite
    bain = phases.bainite
    pearl = phases.pearlite
    ferr = phases.ferrite
    aust = phases.austenite

    # Retained austenite ratio within (M + A)
    ma = mart + aust
    ra_frac = (aust / ma) if ma > 0.0 else 0.0

    # HV_RA (13BB:50F7)
    hv_ra = 132.0 - 4.2 * Ni + (4.3 * Mo + 10.3) * log_vr

    # HV_M / HV_MA (13BB:510C..52BE)
    if C <= 0.9:
        base_m = 120.0 + 27.0 * Si + 11.0 * Mn + 16.0 * Cr + 8.0 * Ni + 21.0 * log_vr
        if C <= 0.45:
            hv_m_pure = 916.0 * C + base_m
        else:
            hv_m_pure = hv_ra + 742.0 + (base_m - hv_ra - 330.0) * ((C - 0.9) ** 2) / 0.2025
        hv_ma = (1.0 - ra_frac) * hv_m_pure + ra_frac * hv_ra
    else:
        hv_ma = (1.0 - ra_frac) * 742.0 + hv_ra

    # HV_B (13BB:5403..552D)
    b0 = (
        -323.0 + 330.0 * Si + 153.0 * Mn + 65.0 * Ni + 144.0 * Cr + 191.0 * Mo
        + log_vr * (89.0 - 55.0 * Si - 22.0 * Mn - 10.0 * Ni - 20.0 * Cr - 33.0 * Mo)
    )
    b1 = 185.0 + 53.0 * log_vr
    if C <= 0.4:
        hv_b = b1 * C + b0
    elif C <= 0.8:
        hv_b = b1 * 0.6 - 1.25 * b1 * ((C - 0.8) ** 2) + b0
    else:
        hv_b = b1 * 0.6 + b0

    # HV_FP (13BB:55C5..5750)
    fp_hi = -413.0 + 71.0 * Mn + 9.0 * Cr + 17.0 * Mo + 31.0 * Ni + 0.603 * aus_temp_c + 46.0 * log_vr
    if C <= 0.9:
        fp_lo_base = (
            42.0 + 53.0 * Si + 30.0 * Mn + 12.6 * Ni + 7.0 * Cr + 19.0 * Mo
            + log_vr * (10.0 - 19.0 * Si + 4.0 * Ni + 8.0 * Cr)
        )
        if C >= 0.5:
            hv_fp = fp_hi + (fp_lo_base - fp_hi + 111.5) * ((C - 0.9) ** 2) / 0.16
        else:
            hv_fp = 223.0 * C + fp_lo_base
    else:
        hv_fp = fp_hi

    if (ferr + pearl) > 0.1 and hv_b < hv_fp:
        hv_b = hv_fp

    # As-Quenched HV_total (13BB:589B)
    hv_asqu = ((ferr + pearl) * hv_fp + fe3c * 900.0 + bain * hv_b + ma * hv_ma) / 100.0
    rc_asqu = hv_to_hrc(hv_asqu)

    # 13BB:59C8..6FDE: PRGST7HD ALWAYS executes the tempering section;
    # when TMPR_TEMP <= 30.0 (6F88..6F9F), it overwrites ASQU_HV with [bp - 0x1da] (6FC4..6FDE).

    # Exact k_tmpr branch (13BB:59E9: CMP_F(0.04, Mo); jbe 59F3 -> 4.6e-5 if Mo > 0.04 else 8.0e-5)
    k_tmpr = 4.6e-5 if Mo > 0.04 else 8.0e-5
    T_k = temper_temp_c + 273.0
    t_min = max(1e-6, float(temper_time_min))
    # Exact Hollomon-Jaffe parameter with TEMPER_FACTOR (13BB:5A1C..5A60)
    P = float(temper_factor) / (1.0 / T_k - k_tmpr * math.log(t_min) / LN10)
    P_b0 = 1000.0 / (1.365 - 0.233 * Mo)
    P_b04 = 1000.0 / (1.283 - 0.233 * Mo)
    T_q_k = quench_temp_c + 273.0

    # Tempered martensite at C_grid = [0.0, 0.45, 0.90] (13BB:5AF0..65BE)
    P0 = [0.0, 0.0, 0.0]
    H_asq_c = [0.0, 0.0, 0.0]
    A_m = [0.0, 0.0, 0.0]
    B_m = [0.0, 0.0, 0.0]
    H_p0 = [0.0, 0.0, 0.0]
    H_tm = [0.0, 0.0, 0.0]

    for i, ci in enumerate([0.0, 0.45, 0.90]):
        P0[i] = 1000.0 / (1.365 - ci * 0.205 * 0.233 * Mo)
        H_asq_c[i] = 916.0 * ci + 120.0 + 11.0 * Mn + 16.0 * Cr + 8.0 * Ni + 27.0 * Si + 21.0 * log_vr
        A_m[i] = -74.0 - 434.0 * ci + 15.0 * Mn + 17.0 * Cr - 355.0 * Mo + 37.0 * Ni - 368.0 * Si
        B_m[i] = (616.0 * ci - 21.0 * Mn - 11.0 * Cr + 260.0 + 352.0 * Mo - 35.0 * Ni + 321.0 * Si) * 1000.0
        H_p0[i] = B_m[i] / P0[i] + A_m[i]

        if i < 2:
            if P < P0[i]:
                if (P - P0[i] - 60.0) <= 0.0:
                    H_tm[i] = H_asq_c[i] - ((P - T_q_k) ** 2) * (H_asq_c[i] - H_p0[i]) / ((P0[i] - T_q_k - 60.0) * (P0[i] - T_q_k))
                else:
                    H_tm[i] = H_p0[i] - ((P - P0[i]) ** 2) * (H_asq_c[i] - H_p0[i]) / ((P0[i] - T_q_k) * 60.0)
            else:
                H_tm[i] = A_m[i] + B_m[i] / P
        else:
            # Exact verbatim 13BB:6012..65B9 piecewise quadratic + linear tempering for C = 0.90
            H_asq_c[2] = hv_ra + 742.0
            A2 = 1.5 * A_m[1] - 0.5 * A_m[0]
            B2 = 1.5 * B_m[1] - 0.5 * B_m[0]
            H_p0_2 = A2 + B2 / P0[2]
            a_k = 698.3 - 4.0 * Mn + 33.5 * Cr - 5.5 * Mo - 8.1 * Ni
            b_k = ((Cr * Ni + Mn) * 0.02) + 0.301
            # 13BB:6134, 6182 read CCT([0x4dbc], 2) = Ac3 of final CCT index (node 20 if case_depth>0 else 1)
            ac3_k = cct.ac3 if global_ac3_c is None else global_ac3_c
            dT_k = (aus_temp_c - ac3_k) - 50.0
            if dT_k <= 0.0:
                P_knee = a_k - b_k * aus_temp_c
            elif dT_k >= 50.0:
                P_knee = a_k - (ac3_k + 75.0) * b_k
            else:
                P_knee = a_k - (ac3_k + 75.0) * b_k + (((dT_k - 50.0) ** 2) * b_k) / 100.0
            H_knee = H_p0_2 + (((H_asq_c[2] - H_p0_2) * (P0[2] - P_knee)) / (2.0 * P0[2] - P_knee - T_q_k)) * 2.0
            if P >= P0[2]:
                H_tm[2] = A2 + B2 / P
            elif P < P_knee:
                coef = (H_asq_c[2] - H_p0_2) / ((P_knee - T_q_k) * (2.0 * P0[2] - P_knee - T_q_k))
                H_tm[2] = H_asq_c[2] - ((P - T_q_k) ** 2) * coef
            else:
                H_tm[2] = H_p0_2 + ((H_p0_2 - H_knee) * (P - P0[2])) / (P0[2] - P_knee)

    if C <= 0.45:
        hv_m_t = H_tm[0] + (H_tm[1] - H_tm[0]) * C / 0.45
    elif C < 0.90:
        hv_m_t = H_tm[2] - (H_tm[2] - H_tm[1]) * ((C - 0.9) ** 2) / 0.2025
    else:
        hv_m_t = H_tm[2]

    # Tempered Bainite (13BB:670E..6B52)
    A_b0 = 262.0 - 64.0 * Mn - 186.0 * Cr - 458.0 * Mo - 6.0 * Ni - 349.0 * Si
    B_b0 = (-149.0 + 79.0 * Mn + 196.0 * Cr + 498.0 * Mo + 16.0 * Ni + 336.0 * Si) * 1000.0
    raw_hb0_p = B_b0 / P_b0 + A_b0
    H_b0_p = min(b0, raw_hb0_p)
    if P < P_b0:
        hb0_t = b0 - (b0 - H_b0_p) * (((P - T_q_k) / (P_b0 - T_q_k)) ** 2)
    else:
        hb0_t = B_b0 / P + A_b0
        if b0 < raw_hb0_p:
            hb0_t = hb0_t - raw_hb0_p + b0

    A_b04 = A_b0 + 65.2
    B_b04 = B_b0 + 17200.0
    hb04_asq = b1 * 0.4 + b0
    raw_hb04_p = B_b04 / P_b04 + A_b04
    H_b04_p = min(hb04_asq, raw_hb04_p)
    if P < P_b04:
        hb04_t = hb04_asq - (hb04_asq - H_b04_p) * (((P - T_q_k) / (P_b04 - T_q_k)) ** 2)
    else:
        hb04_t = B_b04 / P + A_b04
        if hb04_asq < raw_hb04_p:
            hb04_t = hb04_t - raw_hb04_p + hb04_asq

    b1_t = (hb04_t - hb0_t) * 2.5
    if C <= 0.4:
        hv_b_t = b1_t * C + hb0_t
    elif C <= 0.8:
        hv_b_t = b1_t * 0.2 - 1.25 * b1_t * ((C - 0.8) ** 2) + hb04_t
    else:
        hv_b_t = b1_t * 0.2 + hb04_t

    # Retained austenite decomposition during tempering (13BB:6B5E..6CF8)
    # NOTE: 6BA7, 6BD2, 6BED read global scalar Ms (0x4d28), 6BB9 reads global Bn_temp (0x4cba),
    # which hold node 20's (core) GS-shifted, 0.8-clamped 3FB4 values (CCTCTRL:08F7..09C4).
    ms_dra = cct.ms if global_ms_c is None else global_ms_c
    bn_dra = cct.b_nose_c if global_bn_c is None else global_bn_c
    tp_fp = cct.t_pearl_nose_c if global_tp_c is None else global_tp_c
    dRA = 0.0
    if aust > 0.0 and (P - 273.0) > ms_dra:
        t_start = max(ms_dra, bn_dra - 200.0) + 273.0
        t_end = t_start + aust / 0.125
        if P >= t_end:
            dRA = aust
        elif P > t_start:
            dRA = aust * (P - t_start) / (t_end - t_start)

    # Tempered Ferrite + Pearlite (13BB:6D05..6E21; 6D13/6D72 read global Tp_nose 0x4d34, 6D59 reads CCT([0x4dbc], 1))
    ac1_fp = cct.ac1 if global_ac1_c is None else global_ac1_c
    hv_fp_t = hv_fp
    if (P - 273.0) > tp_fp:
        denom = max(10.0, ac1_fp - tp_fp)
        hv_fp_t = hv_fp - 0.1 * hv_fp * ((P - 273.0 - tp_fp) / denom)

    if (ferr + pearl) > 0.1 and hv_b_t < hv_fp_t:
        hv_b_t = hv_fp_t

    # Final tempered HV_total (13BB:6F21)
    hv_tmpr = (
        (ferr + pearl) * hv_fp_t
        + fe3c * 900.0
        + (bain + dRA) * hv_b_t
        + mart * hv_m_t
        + (aust - dRA) * hv_ra
    ) / 100.0
    if temper_temp_c <= 30.0:
        return hv_tmpr, _rnd1(hv_to_hrc(hv_tmpr)), 0.0, _rnd1(hv_to_hrc(0.0))
    rc_tmpr = hv_to_hrc(hv_tmpr)
    return hv_asqu, _rnd1(rc_asqu), hv_tmpr, _rnd1(rc_tmpr)
