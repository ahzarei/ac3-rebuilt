"""Example 04: Parallel 1D Diameter Sweep on AISI 4140 Oil Quench."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine import DATA_DIR, load_matldata, load_qudata, sweep_1d

steels = load_matldata(DATA_DIR / "MATLDATA.LIB")
qu = load_qudata(DATA_DIR / "QUDATA.LIB")

res = sweep_1d(steels["4140"], qu["OIL"].h_values, "diameter_mm", [10, 20, 40, 60, 100], max_workers=4)
for d, rc, m in zip(res.param_values, res.extract_metric("core_asqu_rc"), res.extract_metric("core_martensite")):
    print(f"Diameter={d:5.1f} mm -> Core ASQU={rc:4.1f} RC | Martensite={m:5.1f}%")
