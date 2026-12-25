"""
T146, T147, T148: Property-Based Physics Invariants, Fuzz/Crash Suite, Determinism & Thread Safety.
"""
from __future__ import annotations

import math
import random
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import SteelComposition, load_ac3_case, load_matldata, load_qudata
from ac3_engine.exceptions import AC3Error, BelowAc1Error
from ac3_engine.exporters import export_prn, export_tmp
from ac3_engine.libraries import MaterialLibrary, QuenchantLibrary
from ac3_engine.simulator import run_case, run_simulation
from ac3_engine.units import ddepth, dtemp, ftoc, intomm, rcreg
from tools.paths import GOLDEN_DIR, get_ac3_data_dir
from tools.prn_parser import parse_prn

AC3_DIR = get_ac3_data_dir()


def test_t146_thermal_bounds_and_surface_cooler_than_core():
    """Surface cools at least as fast as core, and all temps stay within [T_amb, T_aus]."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    for mode in (1, 2, 3):
        sim = run_simulation(
            steels["4140"], qu["OIL"].h_values, diameter_mm=30.0,
            aus_temp_c=860.0, quench_temp_c=25.0, solver_mode=mode,
        )
        T = sim.heat.temps_c
        assert np.all(np.isfinite(T))
        assert float(T.min()) >= 25.0 - 1e-3
        assert float(T.max()) <= 860.0 + 1e-3
        # Surface (col 0) <= Core (col -1) at every step (within tiny numerical tolerance)
        assert np.all(T[:, 0] <= T[:, -1] + 0.5)
        # Core temperature decreases monotonically over time
        assert np.all(np.diff(T[:, -1]) <= 0.5)


def test_t146_monotonicity_diameter_agitation_tempering():
    """Physics monotonicity: larger diameter lowers core RC, higher agitation raises RC, higher temper T lowers RC."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    s1070 = steels["1070"]

    # Diameter monotonicity (1070 OIL: 3mm >= 10mm >= 50mm)
    rc_d = [
        run_simulation(s1070, qu["OIL"].h_values, diameter_mm=d).nodes[-1].asqu_rc
        for d in (3.0, 10.0, 50.0)
    ]
    assert rc_d[0] >= rc_d[1] >= rc_d[2]

    # Agitation monotonicity (1070 OIL 20mm: 0 <= 100 <= 300 <= 900)
    rc_ag = [
        run_simulation(s1070, qu["OIL"].h_values, diameter_mm=20.0, agitation_cm_s=ag).nodes[-1].asqu_rc
        for ag in (0.0, 100.0, 300.0, 900.0)
    ]
    assert rc_ag[0] <= rc_ag[1] <= rc_ag[2] <= rc_ag[3]

    # Tempering temperature monotonicity (1070 WATER 20mm: 200C >= 400C >= 600C)
    rc_t = [
        run_simulation(s1070, qu["WATER"].h_values, diameter_mm=20.0, temper_temp_c=tt, temper_time_min=60.0).nodes[0].tmpr_rc
        for tt in (200.0, 400.0, 600.0)
    ]
    assert rc_t[0] >= rc_t[1] >= rc_t[2]

    # Unit round-trips
    for v in (-120.0, 0.0, 25.0, 860.0, 1050.0):
        assert math.isclose(ftoc(dtemp(v, False), False), v, abs_tol=1e-9)
    for d in (0.0, 1.5, 25.4, 120.0):
        assert math.isclose(intomm(ddepth(d, False), False), d, abs_tol=1e-9)


def test_t145_all_173_steels_x_4_quenchants_692_combos():
    """All 173 MATLDATA.LIB steels x 4 core quenchants = 692 runs with zero NaNs and mass conservation."""
    steels = load_matldata(AC3_DIR / "MATLDATA.LIB")
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    q_list = [qu[k].h_values for k in ("BRINE", "WATER", "OIL", "AIR")]
    count = 0
    for s in steels.values():
        t_aus = 950.0 if s.C <= 0.25 else (900.0 if s.C >= 0.85 else 860.0)
        for h10 in q_list:
            sim = run_simulation(s, h10, diameter_mm=20.0, aus_temp_c=t_aus, solver_mode=2)
            assert np.all(np.isfinite(sim.heat.temps_c))
            for n in sim.nodes:
                p = n.phases
                vals = (p.fe3c, p.martensite, p.bainite, p.pearlite, p.ferrite, p.austenite)
                assert all(math.isfinite(v) and v >= -0.05 for v in vals)
                assert 99.7 <= sum(vals) <= 100.3, f"{s.name}: phase sum={sum(vals)}"
                assert math.isfinite(n.asqu_hv) and math.isfinite(n.asqu_rc)
            count += 1
    assert count >= 692


def test_t147_fuzz_500_random_valid_and_malformed_files():
    """Randomized valid simulation fuzzing + malformed .AC3/.LIB/.PRN parser fuzzing: zero crashes."""
    rng = random.Random(147147)
    qu = load_qudata(AC3_DIR / "QUDATA.LIB")
    q_vals = [q.h_values for q in qu.values()]

    for i in range(500):
        comp = SteelComposition(
            f"FZ{i}",
            C=round(rng.uniform(0.05, 1.30), 2),
            Mn=round(rng.uniform(0.05, 2.20), 2),
            Ni=round(rng.uniform(0.0, 4.0), 2),
            Cr=round(rng.uniform(0.0, 2.5), 2),
            Mo=round(rng.uniform(0.0, 1.2), 2),
            Si=round(rng.uniform(0.0, 2.2), 2),
            V=round(rng.uniform(0.0, 0.3), 2),
        )
        t_aus = rng.uniform(700.0, 1080.0)
        try:
            sim = run_simulation(
                comp,
                rng.choice(q_vals),
                diameter_mm=rng.uniform(2.0, 150.0),
                geometry=rng.choice(["round", "flat"]),
                aus_temp_c=t_aus,
                aus_time_min=rng.uniform(1.0, 200.0),
                quench_temp_c=rng.uniform(10.0, 180.0),
                final_ambient_temp_c=rng.uniform(-120.0, 150.0),
                agitation_cm_s=rng.uniform(0.0, 800.0),
                grain_size=rng.uniform(3.0, 11.0),
                temper_temp_c=rng.choice([21.0, rng.uniform(100.0, 680.0)]),
                temper_time_min=rng.uniform(1.0, 500.0),
                temper_factor=rng.uniform(0.5, 1.5),
                solver_mode=rng.choice([1, 2]),
            )
            assert np.all(np.isfinite(sim.heat.temps_c))
            for n in sim.nodes:
                tot = (
                    n.phases.fe3c + n.phases.martensite + n.phases.bainite
                    + n.phases.pearlite + n.phases.ferrite + n.phases.austenite
                )
                assert 99.5 <= tot <= 100.5
        except BelowAc1Error:
            pass  # Expected clean abort when random T_aus <= Ac1

    # Malformed parser fuzzing (must raise clean exceptions, never hang or segfault)
    payloads = [b"", b"\x00\xff\xfe", b'"1.2"\r\nnot,numbers\r\n', b"garbage\n" * 50, b'"1.2"\r\n1,2\r\n']
    with tempfile.TemporaryDirectory() as td:
        for idx, raw in enumerate(payloads):
            p = Path(td) / f"bad_{idx}.ac3"
            p.write_bytes(raw)
            with pytest.raises((AC3Error, ValueError, IndexError)):
                load_ac3_case(p)
            # parse_prn should either parse cleanly (empty) or raise cleanly
            try:
                parse_prn(p)
            except (AC3Error, ValueError, IndexError):
                pass


def test_t148_determinism_and_thread_safety():
    """Repeated calls yield bit-identical results and concurrent ThreadPoolExecutor runs are thread-safe."""
    case_ids = ["S001_EN15", "S006_A508", "S037_52100_O", "S077_CARB_100", "S096_IMP_RC"]
    cases = [load_ac3_case(GOLDEN_DIR / "cases" / f"{cid}.AC3") for cid in case_ids]

    baselines = [export_prn(run_case(c)) for c in cases]
    # Determinism check (second serial run)
    for c, base in zip(cases, baselines):
        assert export_prn(run_case(c)) == base

    # Thread safety check (20 concurrent runs across 5 threads)
    work = [(c, base) for _ in range(4) for c, base in zip(cases, baselines)]
    with ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(lambda item: export_prn(run_case(item[0])) == item[1], work))
    assert all(results)
