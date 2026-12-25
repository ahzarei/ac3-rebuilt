"""Example 01: Basic Quench Simulation (AISI 4140, 25 mm Round, Oil Quench)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine import DATA_DIR, load_matldata, load_qudata, run_simulation

steels = load_matldata(DATA_DIR / "MATLDATA.LIB")
quenchants = load_qudata(DATA_DIR / "QUDATA.LIB")

sim = run_simulation(
    steels["4140"],
    quenchants["OIL"].h_values,
    diameter_mm=25.0,
    geometry="round",
    aus_temp_c=860.0,
    aus_time_min=60.0,
    temper_temp_c=400.0,
    temper_time_min=60.0,
    title="AISI 4140 25mm OIL + 400C/60m",
)
print(f"Title   : {sim.title}")
print(f"CCT     : Ac1={sim.cct_surface.ac1:.1f}C, Ac3={sim.cct_surface.ac3:.1f}C, Ms={sim.cct_surface.ms:.1f}C")
print(f"Surface : ASQU={sim.nodes[0].asqu_rc:.1f} RC, TMPR={sim.nodes[0].tmpr_rc:.1f} RC, M={sim.nodes[0].phases.martensite:.1f}%")
print(f"Core    : ASQU={sim.nodes[-1].asqu_rc:.1f} RC, TMPR={sim.nodes[-1].tmpr_rc:.1f} RC, M={sim.nodes[-1].phases.martensite:.1f}%")
