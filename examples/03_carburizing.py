"""Example 03: Carburized AISI 8620 Gear Shaft (C_surf=1.00%, Case=2.0 mm, Oil Quench)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine import DATA_DIR, load_matldata, load_qudata, run_simulation

steels = load_matldata(DATA_DIR / "MATLDATA.LIB")
qu = load_qudata(DATA_DIR / "QUDATA.LIB")

sim = run_simulation(
    steels["8620"], qu["OIL"].h_values, diameter_mm=20.0,
    c_surface=1.00, case_depth_mm=2.0, aus_temp_c=860.0,
    temper_temp_c=180.0, temper_time_min=120.0,
)
print("Node  Depth(mm)   %C    Mart%   RA%   ASQU(RC)  TMPR(RC)")
for n in sim.nodes[::4] + [sim.nodes[-1]]:
    print(f"{n.node:4d}  {n.depth_mm:9.3f}  {n.carbon:4.2f}  {n.phases.martensite:6.1f}  {n.phases.austenite:4.1f}  {n.asqu_rc:8.1f}  {n.tmpr_rc:8.1f}")
