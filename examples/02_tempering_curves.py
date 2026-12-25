"""Example 02: Tempering Curves for AISI 1070 Water-Quenched 20 mm Bar."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine import DATA_DIR, load_matldata, load_qudata, run_simulation

steels = load_matldata(DATA_DIR / "MATLDATA.LIB")
qu = load_qudata(DATA_DIR / "QUDATA.LIB")

for tt in (200.0, 300.0, 400.0, 500.0, 600.0):
    sim = run_simulation(
        steels["1070"], qu["WATER"].h_values, diameter_mm=20.0,
        temper_temp_c=tt, temper_time_min=60.0,
    )
    print(f"T_tmpr={tt:5.1f} C -> Surf={sim.nodes[0].tmpr_rc:4.1f} RC | Core={sim.nodes[-1].tmpr_rc:4.1f} RC")
