"""
QuickBASIC 4.5 /FPa (Microsoft Alternate Math) Single-Precision Math Primitives.

Verbatim transcription of AC3.EXE's linked runtime library (`24A9:` + `DGROUP+0x7F19..0x808C`):
  - Elementary arithmetic (`+`, `-`, `*`, `/`): IEEE-754 float32 round-to-nearest-even (`24A9:0F3A..0F7E`)
  - `fpa_log4` / `fpa_log4_split` (`24A9:182C..18D6`): Cody-Waite single-precision natural log
  - `fpa_exp4` (`24A9:18DA..18FF`, `2296..22E9`): Cody-Waite single-precision exp
  - `fpa_pow4` (`24A9:1944..1A12`, `10C0..1104`): Cody-Waite x^y with 8+24-bit extended split
  - `fpa_sin4` / `fpa_cos4` (`24A9:1AF8..1BB0`): Cody-Waite single-precision sin/cos
  - `fpa_tan4` (`24A9:1AB2..1ADD`): sin(x) / cos(x)
  - `qb_cint`, `qb_int`: QuickBASIC `CINT` (round-half-to-even) and `INT` (floor)
"""
from __future__ import annotations

import math
import struct
import numpy as np

f32 = np.float32
LN10_QB = f32(2.303)  # DGROUP+0x646A (0x4013645A)

# Exact DGROUP+0x7F19..0x806C Cody-Waite constants from ac3_unpacked.bin
_SQRT_HALF = f32(0.7071067690849304)       # DGROUP+0x7F19
_LOG_P1 = f32(0.013600954785943031)        # DGROUP+0x7F27
_LOG_P0 = f32(-0.4649062156677246)         # DGROUP+0x7F2B
_LOG_Q0 = f32(-5.578873634338379)          # DGROUP+0x7F31
_LN2_HI = f32(0.693359375)                 # DGROUP+0x7F35 / 0x804C
_LN2_LO = f32(-0.00021219444170128554)     # DGROUP+0x7F39 / 0x8050
_INV_LN2 = f32(1.4426950216293335)         # DGROUP+0x7F47 / 0x803C
_INV_PI = f32(0.31830987334251404)         # DGROUP+0x7F4D
_PI_F64 = 3.141592653589793                # DGROUP+0x7F51 (IEEE-754 double)
_SIN_R4 = f32(2.6019031338364584e-06)      # DGROUP+0x7F5B
_SIN_R3 = f32(-0.00019807417993433774)     # DGROUP+0x7F5F
_SIN_R2 = f32(0.008333025500178337)        # DGROUP+0x7F63
_SIN_R1 = f32(-0.16666656732559204)        # DGROUP+0x7F67
_EXP_P1 = f32(0.004160288721323013)        # DGROUP+0x8056
_EXP_P0 = f32(0.25)                        # DGROUP+0x805A
_EXP_Q1 = f32(0.049987178295850754)        # DGROUP+0x8060
_EXP_Q0 = f32(0.5)                         # DGROUP+0x8064
_HALF = f32(0.5)                           # DGROUP+0x8068
_ONE = f32(1.0)                            # DGROUP+0x806C
_TWO = f32(2.0)


def qb_int(x: float) -> int:
    """QuickBASIC `INT(x)` floor semantics (`B$INT4`)."""
    return int(math.floor(float(x)))


def qb_cint(x: float) -> int:
    """QuickBASIC `CINT(x)` round-half-to-even semantics."""
    return int(round(float(x)))


def qb_round1(x: float) -> float:
    """
    Exact QuickBASIC 4.5 `PRINT USING "###.#"` (`B$PRTU`, `0000:60C0..6180`):
    formats IEEE-754 `SINGLE` (`np.float32`) to 1 decimal place with round-half-away-from-zero.
    """
    v = float(f32(x))
    if v >= 0.0:
        return math.floor(v * 10.0 + 0.5) / 10.0
    return -math.floor((-v) * 10.0 + 0.5) / 10.0


def _split_8_24(val_f64: float) -> tuple[np.float32, np.float32]:
    """
    Exact `24A9:10C0..1104` extended pack: truncates the 32-bit mantissa to its top 8 bits
    (`bh`, zeroing `bl:dh:dl` without rounding) for `[0x7EDF]`, and packs the exact
    remaining 24 bits into `[0x7EE3]`.
    """
    if val_f64 == 0.0:
        return f32(0.0), f32(0.0)
    neg = val_f64 < 0.0
    av = abs(val_f64)
    m, e = math.frexp(av)  # av = m * 2^e, m in [0.5, 1.0)
    # Top 8 mantissa bits (truncated, no carry): floor(m * 256) / 256
    m_hi = math.floor(m * 256.0) / 256.0
    hi_val = math.ldexp(m_hi, e)
    if neg:
        hi_val = -hi_val
    hi = f32(hi_val)
    lo = f32(val_f64 - float(hi))
    return hi, lo


def fpa_log4_split(x_in: float | np.float32) -> tuple[np.float32, np.float32, np.float32]:
    """Exact `24A9:182C..18D6` Cody-Waite single-precision `ln(x)` -> `(hi, lo, total)`."""
    x = f32(x_in)
    if float(x) <= 0.0:
        raise ValueError(f"fpa_log4 domain error: x={x}")
    bits = struct.unpack("<I", struct.pack("<f", float(x)))[0]
    exp = ((bits >> 23) & 0xFF) - 126
    f_bits = (bits & 0x807FFFFF) | 0x3F000000
    f = f32(struct.unpack("<f", struct.pack("<I", f_bits))[0])
    if float(f) < float(_SQRT_HALF):
        exp -= 1
        f = f32(f * _TWO)
    znum = f32(f - _ONE)
    zden = f32(f32(f * _HALF) + _HALF)
    z_exact = float(znum) / float(zden)
    z_hi, z_lo = _split_8_24(z_exact)
    z = f32(z_exact)
    w = f32(z * z)
    p = f32(f32(_LOG_P1 * w) + _LOG_P0)
    q = f32(w + _LOG_Q0)
    rz_tail = f32(f32(z * f32(f32(w * p) / q)) + z_lo)
    n_f = f32(exp)
    lo_8037 = f32(f32(n_f * _LN2_LO) + rz_tail)
    hi_8033 = f32(f32(n_f * _LN2_HI) + z_hi)
    return hi_8033, lo_8037, f32(hi_8033 + lo_8037)


def fpa_log4(x_in: float | np.float32) -> np.float32:
    """Exact `24A9:182C` QuickBASIC 4.5 `/FPa` single-precision `LOG(x)`."""
    return fpa_log4_split(x_in)[2]


def _exp_core(g: np.float32, n: int) -> np.float32:
    """Shared Cody-Waite rational `exp` kernel (`24A9:22A7..22D4`, `18EE..18FF`)."""
    z = f32(g * g)
    gp = f32(g * f32(f32(_EXP_P1 * z) + _EXP_P0))
    q = f32(f32(_EXP_Q1 * z) + _EXP_Q0)
    r = f32(_HALF + f32(gp / f32(q - gp)))
    return f32(math.ldexp(float(r), n + 1))


def fpa_exp4(x_in: float | np.float32) -> np.float32:
    """Exact `24A9:18DA..18FF` QuickBASIC 4.5 `/FPa` single-precision `EXP(x)`."""
    x = f32(x_in)
    if abs(float(x)) < 2.0 ** -25:
        return _ONE
    n = int(math.floor(float(f32(f32(x * _INV_LN2) + f32(0.5 if float(x) >= 0.0 else -0.5)))))
    n_f = f32(n)
    g = f32(f32(x - f32(n_f * _LN2_HI)) - f32(n_f * _LN2_LO))
    return _exp_core(g, n)


def fpa_pow4(x_in: float | np.float32, y_in: float | np.float32) -> np.float32:
    """Exact `24A9:1944..1A12` QuickBASIC 4.5 `/FPa` single-precision `x ^ y`."""
    x = f32(x_in)
    y = f32(y_in)
    if float(y) == 0.0:
        return _ONE
    if float(x) == 0.0:
        return f32(0.0)
    hi, lo, _ = fpa_log4_split(x)
    # 24A9:19D2..19F5: extended split product y * hi -> (p_hi, p_rem), then p_lo = y * lo + p_rem
    p_hi, p_rem = _split_8_24(float(y) * float(hi))
    p_lo = f32(f32(y * lo) + p_rem)
    tot = f32(p_hi + p_lo)
    if abs(float(tot)) < 2.0 ** -25:
        return _ONE
    n = int(math.floor(float(f32(f32(tot * _INV_LN2) + f32(0.5 if float(tot) >= 0.0 else -0.5)))))
    n_f = f32(n)
    g = f32(f32(f32(p_hi - f32(n_f * _LN2_HI)) - f32(n_f * _LN2_LO)) + p_lo)
    return _exp_core(g, n)


def fpa_tentothe(x_in: float | np.float32) -> np.float32:
    """Exact `TENTOTHE` (`0000:8AA2..8B29`): `10 ^ clamp(x, -30, 30)` via `B$POW4`."""
    x = f32(x_in)
    if float(x) > 30.0:
        x = f32(30.0)
    if float(x) < -30.0:
        x = f32(-30.0)
    return fpa_pow4(f32(10.0), x)


def _sin_cos_core(x_in: float | np.float32, is_cos: bool) -> np.float32:
    """Exact `24A9:1AF8..1BB0` QuickBASIC 4.5 `/FPa` `SIN`/`COS`."""
    x = f32(x_in)
    ax = abs(float(x))
    if ax < 2.0 ** -12:
        return _ONE if is_cos else x
    neg = (float(x) < 0.0) and (not is_cos)
    y = f32(ax)
    scaled = f32(y * _INV_PI)
    if is_cos:
        scaled = f32(scaled + _HALF)
    n = int(math.floor(float(scaled) + 0.5))
    if n & 1:
        neg = not neg
    xn = float(n) - (0.5 if is_cos else 0.0)
    # 1B71..1B96: double-precision range reduction f = f32(float(y) - xn * pi)
    f = f32(float(y) - xn * _PI_F64)
    w = f32(f * f)
    p = f32(f32(f32(f32(f32(f32(_SIN_R4 * w) + _SIN_R3) * w) + _SIN_R2) * w) + _SIN_R1)
    res = f32(f + f32(f * f32(w * p)))
    return f32(-res) if neg else res


def fpa_sin4(x_in: float | np.float32) -> np.float32:
    """Exact `24A9:1B11` QuickBASIC 4.5 `/FPa` single-precision `SIN(x)`."""
    return _sin_cos_core(x_in, is_cos=False)


def fpa_cos4(x_in: float | np.float32) -> np.float32:
    """Exact `24A9:1AF8` QuickBASIC 4.5 `/FPa` single-precision `COS(x)`."""
    return _sin_cos_core(x_in, is_cos=True)


def fpa_tan4(x_in: float | np.float32) -> np.float32:
    """Exact `24A9:1AB2..1ADD` QuickBASIC 4.5 `/FPa` single-precision `TAN(x) = SIN/COS`."""
    return f32(fpa_sin4(x_in) / fpa_cos4(x_in))
