"""
Unit tests for Phase 2 exact unit conversions & QuickBASIC math helpers (`ac3_engine/units.py`).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ac3_engine.units import (
    ddepth,
    dtemp,
    dunit,
    filespace,
    ftoc,
    intomm,
    rcreg,
    tentothe,
    tunit,
    zeroclose,
)


def test_temperature_conversions():
    assert ftoc(843.3, True) == 843.3
    assert math.isclose(ftoc(32.0, False), 0.0, abs_tol=1e-9)
    assert math.isclose(ftoc(212.0, False), 100.0, abs_tol=1e-9)
    assert math.isclose(ftoc(1580.0, False), 860.0, abs_tol=1e-9)

    assert dtemp(25.0, True) == 25.0
    assert math.isclose(dtemp(25.0, False), 77.0, abs_tol=1e-9)
    assert math.isclose(dtemp(860.0, False), 1580.0, abs_tol=1e-9)
    arr = dtemp(np.array([0.0, 100.0]), False)
    assert np.allclose(arr, [32.0, 212.0])


def test_length_and_unit_labels():
    assert intomm(20.0, True) == 20.0
    assert math.isclose(intomm(1.0, False), 25.4, abs_tol=1e-9)
    assert ddepth(25.4, True) == 25.4
    assert math.isclose(ddepth(25.4, False), 1.0, abs_tol=1e-9)
    assert math.isclose(ddepth(intomm(0.5, False), False), 0.5, abs_tol=1e-9)

    assert dunit(True) == " (mm)"
    assert dunit(False) == " (in)"
    assert tunit(True) == " C"
    assert tunit(False) == " F"


def test_rcreg_tentothe_zeroclose_filespace():
    assert rcreg(500.0, "HV") == 500.0
    assert rcreg(500.0, "hv") == 500.0
    expected_rc = -28.079556126 + 0.26368752595 * 500.0 - 0.00027121847 * 250000.0 + 1.0629e-7 * 125000000.0
    assert math.isclose(rcreg(500.0, "RC"), expected_rc, rel_tol=1e-12)

    assert tentothe(0.0) == 1.0
    assert tentothe(35.0) == 10.0 ** 30.0
    assert tentothe(-35.0) == 10.0 ** -30.0
    assert math.isclose(tentothe(2.5), 10.0 ** 2.5, rel_tol=1e-12)

    assert zeroclose(0.0) == 0.0
    assert zeroclose(9e-6) == 0.0
    assert zeroclose(-9e-6) == 0.0
    assert zeroclose(1e-4) == 1e-4

    assert filespace(0) == "\r\n"
    assert filespace(4) == "    "
