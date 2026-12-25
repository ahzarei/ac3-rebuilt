"""
Unit tests for Phase 2 input validation bounds & abort exceptions (`ac3_engine/validation.py`,
`ac3_engine/exceptions.py`).
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case
from ac3_engine.exceptions import AC3ValidationError, BelowAc1Error
from ac3_engine.simulator import run_case
from ac3_engine.validation import VALIDATION_BOUNDS, validate_case, validate_case_strict
from tools.paths import GOLDEN_DIR

EN15_AC3 = GOLDEN_DIR / "cases" / "S001_EN15.AC3"


def test_shipped_en15_passes_validation():
    case = load_ac3_case(EN15_AC3)
    assert validate_case(case) == []
    validate_case_strict(case)


def test_validation_bounds_catch_every_category():
    base = load_ac3_case(EN15_AC3)
    assert VALIDATION_BOUNDS["P"] == (0.0, 0.035)
    assert VALIDATION_BOUNDS["Ni"] == (0.0, 4.0)
    assert VALIDATION_BOUNDS["temper_factor"] == (0.7, 1.5)
    assert VALIDATION_BOUNDS["agitation_cm_s"] == (0.0, 999.0)

    bad_cases = [
        replace(base, composition=replace(base.composition, P=0.08)),
        replace(base, composition=replace(base.composition, C=2.5)),
        replace(base, composition=replace(base.composition, Ni=4.5)),
        replace(base, diameter=0.5),
        replace(base, diameter=800.0),
        replace(base, grain_size=3.0),
        replace(base, grain_size=11.0),
        replace(base, aus_temp=700.0),
        replace(base, aus_time=0.5),
        replace(base, agitation=1000.0),
        replace(base, temper_factor=0.5),
        replace(base, temper_factor=1.8),
        replace(base, temper_temp=10.0),
        replace(base, temper_time=7000.0),
        replace(base, start_quench_temp=-150.0),
        replace(base, accuracy_mode=9),
        replace(base, geom_flag=2),
        replace(base, h_min=1.5),
    ]
    for bad in bad_cases:
        errs = validate_case(bad)
        assert len(errs) >= 1
        with pytest.raises(AC3ValidationError):
            validate_case_strict(bad)


def test_below_ac1_raises_exact_abort_exception():
    base = load_ac3_case(EN15_AC3)
    too_cold = replace(base, aus_temp=680.0)
    with pytest.raises(BelowAc1Error):
        run_case(too_cold)
