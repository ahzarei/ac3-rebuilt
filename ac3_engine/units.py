"""
Exact verbatim unit conversions and utility functions from `3A.OBJ` of AC3.EXE.

Verified subroutines (see `tools/decompiled/3A_subs.txt`):
  - DDEPTH    (0000:8038..8083): mm <-> in display depth
  - DTEMP     (0000:84E0..8533): C <-> F display temperature
  - DUNIT     (0000:8533..856E): ' (mm)' / ' (in)'
  - FILESPACE (0000:856E..85D2): CRLF if n == 0 else ' ' * n
  - FTOC      (0000:85D2..862D): F -> C input conversion
  - INTOMM    (0000:8951..899C): in -> mm input conversion
  - RCREG     (0000:899C..8A46): HV -> RC cubic (or identity if HV)
  - TENTOTHE  (0000:8AA2..8B29): clamped 10**x for x in [-30, 30]
  - TUNIT     (0000:8DAB..8DE6): ' C' / ' F'
  - ZEROCLOSE (0000:8DE6..8E46): 0 if abs(x) < 1e-5 else x
"""
from __future__ import annotations

import numpy as np


def ftoc(temp: float, is_celsius: bool) -> float:
    """Exact verbatim FTOC (0000:85D2..862D)."""
    if is_celsius:
        return float(temp)
    return ((float(temp) * 5.0) - 160.0) / 9.0


def dtemp(temp_c: float | np.ndarray, is_celsius: bool) -> float | np.ndarray:
    """Exact verbatim DTEMP (0000:84E0..8533)."""
    if is_celsius:
        return temp_c
    return (temp_c * 1.8) + 32.0


def intomm(length: float, is_metric: bool) -> float:
    """Exact verbatim INTOMM (0000:8951..899C)."""
    if is_metric:
        return float(length)
    return float(length) * 25.4


def ddepth(depth_mm: float | np.ndarray, is_metric: bool) -> float | np.ndarray:
    """Exact verbatim DDEPTH (0000:8038..8083)."""
    if is_metric:
        return depth_mm
    return depth_mm / 25.4


def dunit(is_metric: bool) -> str:
    """Exact verbatim DUNIT (0000:8533..856E)."""
    return " (mm)" if is_metric else " (in)"


def tunit(is_celsius: bool) -> str:
    """Exact verbatim TUNIT (0000:8DAB..8DE6)."""
    return " C" if is_celsius else " F"


def tentothe(x: float) -> float:
    """Exact verbatim TENTOTHE (0000:8AA2..8B29)."""
    v = float(x)
    if v > 30.0:
        v = 30.0
    if v < -30.0:
        v = -30.0
    return 10.0 ** v


def zeroclose(x: float) -> float:
    """Exact verbatim ZEROCLOSE (0000:8DE6..8E46)."""
    v = float(x)
    return 0.0 if abs(v) < 1e-5 else v


def filespace(n: int) -> str:
    """Exact verbatim FILESPACE (0000:856E..85D2): CRLF for 0, else n spaces."""
    if n == 0:
        return "\r\n"
    return " " * int(n)


def rcreg(hv: float, hardness_scale: str = "RC") -> float:
    """Exact verbatim RCREG (0000:899C..8A46, DGROUP+0x6c96..0x6cae): HV passthrough or cubic HV -> RC."""
    if hardness_scale.strip().upper() == "HV":
        return float(hv)
    v = float(hv)
    v2 = v * v
    return (((v * 0.26368752595) - (v2 * 0.00027121847)) - 28.079556126) + ((v * v2) * 1.0629e-07)
