"""
Typed exceptions matching AC3.EXE error/abort flags (`[0x4DF6]`, `G_4E54`).

Verified binary abort sites:
  - CCTCTRL (08E5:1891..18A7): T_aus <= Ac1 -> G_4E54 = 2, [0x4DF6] = -1
  - JPRAT2  (08E5:A097..A0E2): explicit FDM safety > 3.0 -> G_4E54 = 1, [0x4DF6] = -1
"""
from __future__ import annotations


class AC3Error(Exception):
    """Base exception for AC3 calculation, validation, and file-format errors."""


class BelowAc1Error(AC3Error):
    """Raised when austenitizing temperature is at or below Ac1 (CCTCTRL 08E5:1891..18A7)."""


class HeatTransferDivergenceError(AC3Error):
    """Raised when explicit FDM heat-transfer solver diverges (JPRAT2 08E5:A097..A0E2)."""


class AC3ValidationError(AC3Error):
    """Raised when simulation inputs violate AC3 v1.2 range constraints."""


class AC3FileFormatError(AC3Error):
    """Raised when an `.AC3`, `.LIB`, or `CARB-CALC` file is malformed or truncated."""
