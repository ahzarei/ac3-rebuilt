"""Example 05: Verify Engine Output Against Frozen Real AC3.EXE Golden .PRN File."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.paths import GOLDEN_DIR
from tools.scorecard import evaluate_case

for cid in ("S004_DEFAULT", "S006_A508", "S037_52100_O", "S077_CARB_100"):
    m = evaluate_case({
        "id": cid, "split": "structured", "group": "example", "description": cid,
        "expected_abort": False,
        "ac3_relpath": f"cases/{cid}.AC3",
        "prn_relpath": f"outputs/{cid}.PRN",
    })
    print(f"{cid:14s}: Best={m.best_tier} | T_exact={m.temp_exact_pct:5.1f}% | PhaseMax={m.phase_max:.1f}% | ASQU={m.asqu_max:.1f} | TMPR={m.tmpr_max:.1f}")
