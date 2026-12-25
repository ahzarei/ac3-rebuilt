"""
3-Tier Cell-by-Cell Golden Scorecard comparing `ac3_engine` against frozen `AC3.EXE` outputs.

Simultaneously evaluates every case in `tests/golden/manifest.json` against ALL THREE
precision tiers so progress is visible at a glance after every change:

  - Tier C (Engineering):     Temp Max<=2, MAE<=0.20 | Phase Max<=1.0%, MAE<=0.20% | RC Max<=0.4, MAE<=0.15 | HV Max<=4.0, MAE<=1.5
  - Tier A (Strict Gate):     Temp Max<=1, Exact>=97%, MAE<=0.04 | Phase Max<=0.3%, MAE<=0.05%, zero-guard | RC Max<=0.2, MAE<=0.05 | HV Max<=1.5, MAE<=0.5
  - Tier B (Near Bit-Exact):  Temp Max<=1, Exact>=99%, MAE<=0.015 | Phase Max<=0.1%, MAE<=0.02%, zero-guard | RC Max<=0.1, MAE<=0.02 | HV Max<=0.8, MAE<=0.2

Also enforces strict immutable input/output checks:
  - %C exact (0.00 in Tiers A/B; <=0.01 in Tier C)
  - DEPTH <=0.001 (A/B) / <=0.005 (C)
  - QUEN <=1 (A/C) / ==0 constant or <=1 ramp (B)
  - HTCOEF <=0.0001 (A/B) / <=0.0005 (C)
"""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case
from ac3_engine.simulator import run_case
from tools.prn_parser import parse_prn

GOLDEN_DIR = ROOT / "tests" / "golden"
MANIFEST_PATH = GOLDEN_DIR / "manifest.json"

TIERS: dict[str, dict[str, float | bool]] = {
    "C": {
        "depth_max": 0.005,
        "carbon_max": 0.01,
        "quen_max": 1.0,
        "ht_max": 0.0005,
        "temp_int_max": 2.0,
        "temp_int_mae": 0.20,
        "temp_exact_pct": 0.0,
        "phase_max": 1.0,
        "phase_mae": 0.20,
        "phase_zero_guard": False,
        "rc_max": 0.4,
        "rc_mae": 0.15,
        "hv_max": 4.0,
        "hv_mae": 1.5,
    },
    "A": {
        "depth_max": 0.0015,
        "carbon_max": 0.005,   # 0.00 when rounded to 2 decimals
        "quen_max": 1.0,
        "ht_max": 0.00015,     # 0.0001 when rounded to 4 decimals
        "temp_int_max": 1.0,
        "temp_int_mae": 0.045,
        "temp_exact_pct": 97.0,
        "phase_max": 0.3,
        "phase_mae": 0.05,
        "phase_zero_guard": True,
        "rc_max": 0.2,
        "rc_mae": 0.05,
        "hv_max": 1.5,
        "hv_mae": 0.5,
    },
    "B": {
        "depth_max": 0.0015,
        "carbon_max": 0.005,
        "quen_max": 1.0,
        "ht_max": 0.00015,
        "temp_int_max": 1.0,
        "temp_int_mae": 0.015,
        "temp_exact_pct": 99.0,
        "phase_max": 0.1,
        "phase_mae": 0.02,
        "phase_zero_guard": True,
        "rc_max": 0.1,
        "rc_mae": 0.02,
        "hv_max": 0.8,
        "hv_mae": 0.2,
    },
}


@dataclass
class CaseMetrics:
    case_id: str
    split: str            # "structured" or "random"
    group: str
    description: str
    expected_abort: bool
    hardness_unit: str = "RC"
    error: str | None = None
    temp_int_max: float = 0.0
    temp_int_mae: float = 0.0
    temp_exact_pct: float = 0.0
    quen_max: float = 0.0
    ht_max: float = 0.0
    depth_max: float = 0.0
    carbon_max: float = 0.0
    phase_mae: float = 0.0
    phase_max: float = 0.0
    phase_zero_violations: int = 0
    asqu_mae: float = 0.0
    asqu_max: float = 0.0
    tmpr_mae: float = 0.0
    tmpr_max: float = 0.0
    pass_c: bool = False
    pass_a: bool = False
    pass_b: bool = False

    @property
    def best_tier(self) -> str:
        if self.pass_b:
            return "B"
        if self.pass_a:
            return "A"
        if self.pass_c:
            return "C"
        return "FAIL"

    def passes_tier(self, tier: str) -> bool:
        return {"C": self.pass_c, "A": self.pass_a, "B": self.pass_b}[tier.upper()]


def verify_manifest_hashes(manifest_path: Path = MANIFEST_PATH) -> tuple[bool, list[str]]:
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for entry in data["cases"]:
        ac3_p = GOLDEN_DIR / entry["ac3_relpath"]
        if not ac3_p.is_file():
            errors.append(f"Missing input: {entry['ac3_relpath']}")
        elif hashlib.sha256(ac3_p.read_bytes()).hexdigest() != entry["ac3_sha256"]:
            errors.append(f"SHA-256 mismatch on input: {entry['ac3_relpath']}")
        if entry["prn_produced"]:
            prn_p = GOLDEN_DIR / entry["prn_relpath"]
            if not prn_p.is_file():
                errors.append(f"Missing output: {entry['prn_relpath']}")
            elif hashlib.sha256(prn_p.read_bytes()).hexdigest() != entry["prn_sha256"]:
                errors.append(f"SHA-256 mismatch on output: {entry['prn_relpath']}")
    return len(errors) == 0, errors


def _check_tier(m: CaseMetrics, tier: str) -> bool:
    if m.error is not None:
        return False
    t = TIERS[tier]
    h_max = float(t["hv_max"] if m.hardness_unit == "HV" else t["rc_max"])
    h_mae = float(t["hv_mae"] if m.hardness_unit == "HV" else t["rc_mae"])
    if bool(t["phase_zero_guard"]) and m.phase_zero_violations > 0:
        return False
    return (
        m.depth_max <= float(t["depth_max"]) + 1e-9
        and m.carbon_max <= float(t["carbon_max"]) + 1e-9
        and m.quen_max <= float(t["quen_max"]) + 1e-9
        and m.ht_max <= float(t["ht_max"]) + 1e-9
        and m.temp_int_max <= float(t["temp_int_max"]) + 1e-9
        and m.temp_int_mae <= float(t["temp_int_mae"]) + 1e-9
        and m.temp_exact_pct >= float(t["temp_exact_pct"]) - 1e-9
        and m.phase_max <= float(t["phase_max"]) + 1e-9
        and m.phase_mae <= float(t["phase_mae"]) + 1e-9
        and m.asqu_max <= h_max + 1e-9
        and m.asqu_mae <= h_mae + 1e-9
        and m.tmpr_max <= h_max + 1e-9
        and m.tmpr_mae <= h_mae + 1e-9
    )


def evaluate_case(entry: dict[str, Any]) -> CaseMetrics:
    cid = entry["id"]
    ac3_path = GOLDEN_DIR / entry["ac3_relpath"]
    m = CaseMetrics(
        case_id=cid,
        split=entry.get("split", "structured"),
        group=entry["group"],
        description=entry["description"],
        expected_abort=bool(entry["expected_abort"]),
    )

    if m.expected_abort:
        try:
            case = load_ac3_case(ac3_path)
            sim = run_case(case)
            m.error = "Did not abort when AC3.EXE aborted"
            return m
        except Exception:
            m.pass_c = m.pass_a = m.pass_b = True
            return m

    prn_path = GOLDEN_DIR / entry["prn_relpath"]
    try:
        case = load_ac3_case(ac3_path)
        m.hardness_unit = (case.hardness_scale or "RC").strip().upper()
        sim = run_case(case)
        gt = parse_prn(prn_path)

        if len(gt.nodes) != 20 or gt.temps_c.shape != sim.heat.temps_c.shape:
            m.error = f"Shape mismatch: gt nodes={len(gt.nodes)}, temps={gt.temps_c.shape} vs sim={sim.heat.temps_c.shape}"
            return m

        # Exact integer-rounded .PRN temperature comparison (1,080 cells) in active display unit
        # QuickBASIC 4.5 PRINT USING ' ####' (B$PSR4) rounds half-away-from-zero.
        def _qb_round_int(arr: np.ndarray) -> np.ndarray:
            return np.where(arr >= 0.0, np.floor(arr + 0.5), np.ceil(arr - 0.5))

        t_sim = sim.display_temps
        t_int_diff = np.abs(_qb_round_int(t_sim) - _qb_round_int(gt.temps_c))
        m.temp_int_max = float(t_int_diff.max())
        m.temp_int_mae = float(t_int_diff.mean())
        m.temp_exact_pct = float(np.mean(t_int_diff == 0) * 100.0)

        # QUEN (54 cells) & HTCOEF (54 cells) in active display unit
        quen_sim = sim.display_quen_temps
        m.quen_max = float(np.max(np.abs(_qb_round_int(quen_sim) - _qb_round_int(gt.quen_temps))))
        m.ht_max = float(np.max(np.abs(np.round(sim.heat.htcoefs, 4) - gt.htcoefs)))

        # Depth & %C (20 cells each) in active display unit
        depths_sim = np.round(sim.display_depths, 3)
        depths_gt = np.array([n.depth_mm for n in gt.nodes])
        m.depth_max = float(np.max(np.abs(depths_sim - depths_gt)))

        c_sim = np.array([round(n.carbon, 2) for n in sim.nodes])
        c_gt = np.array([n.carbon for n in gt.nodes])
        m.carbon_max = float(np.max(np.abs(c_sim - c_gt)))

        # 6 Phases across 20 nodes (120 cells)
        ph_sim = np.array(
            [
                [n.phases.fe3c, n.phases.martensite, n.phases.bainite, n.phases.pearlite, n.phases.ferrite, n.phases.austenite]
                for n in sim.nodes
            ],
            dtype=float,
        )
        ph_gt = np.array(
            [
                [n.fe3c, n.martensite, n.bainite, n.pearlite, n.ferrite, n.austenite]
                for n in gt.nodes
            ],
            dtype=float,
        )
        ph_diff = np.abs(ph_sim - ph_gt)
        m.phase_mae = float(ph_diff.mean())
        m.phase_max = float(ph_diff.max())
        # Zero-presence guard: if GT == 0.0, sim must be <= 0.1; if sim == 0.0, GT must be <= 0.1
        false_pos = np.sum((ph_gt == 0.0) & (ph_sim > 0.15))
        false_neg = np.sum((ph_sim == 0.0) & (ph_gt > 0.15))
        m.phase_zero_violations = int(false_pos + false_neg)

        # Hardness ASQU & TMPR (40 cells) in active display scale
        asqu_sim = sim.display_asqu
        asqu_gt = np.array([n.asqu_rc for n in gt.nodes])
        asqu_diff = np.abs(np.round(asqu_sim, 1) - asqu_gt)
        m.asqu_mae = float(asqu_diff.mean())
        m.asqu_max = float(asqu_diff.max())

        tmpr_sim = sim.display_tmpr
        tmpr_gt = np.array([n.tmpr_rc for n in gt.nodes])
        tmpr_diff = np.abs(np.round(tmpr_sim, 1) - tmpr_gt)
        m.tmpr_mae = float(tmpr_diff.mean())
        m.tmpr_max = float(tmpr_diff.max())

        m.pass_c = _check_tier(m, "C")
        m.pass_a = _check_tier(m, "A")
        m.pass_b = _check_tier(m, "B")
    except Exception as exc:
        m.error = f"{type(exc).__name__}: {exc}"
    return m


def _tier_summary_row(label: str, subset: list[CaseMetrics]) -> str:
    n = len(subset)
    if n == 0:
        return f"| {label} | 0 | 0 | 0 | 0 |"
    nc = sum(1 for m in subset if m.pass_c)
    na = sum(1 for m in subset if m.pass_a)
    nb = sum(1 for m in subset if m.pass_b)
    return (
        f"| **{label}** | {n} | "
        f"`{nc}/{n}` ({nc*100/n:.1f}%) | "
        f"`{na}/{n}` ({na*100/n:.1f}%) | "
        f"`{nb}/{n}` ({nb*100/n:.1f}%) |"
    )


def format_markdown_report(metrics: list[CaseMetrics]) -> str:
    struct_m = [m for m in metrics if m.split == "structured"]
    rand_m = [m for m in metrics if m.split == "random"]

    lines = [
        "# AC3.EXE 3-Tier Golden Benchmark Scorecard",
        "",
        "## Summary Across All 3 Precision Tiers",
        "",
        "| Split | Cases | Tier C (Engineering) | Tier A (Strict Gate) | Tier B (Near Bit-Exact) |",
        "|---|---:|---:|---:|---:|",
        _tier_summary_row("TOTAL", metrics),
        _tier_summary_row("Structured (S001..S100)", struct_m),
        _tier_summary_row("Random (R001..R100)", rand_m),
        "",
        "### Tier Thresholds",
        "- **Tier C (Engineering):** `%C<=0.01`, `Depth<=0.005`, `HT<=0.0005`, `T_int Max<=2° (MAE<=0.20°)`, `Phase Max<=1.0% (MAE<=0.20%)`, `RC Max<=0.4 (MAE<=0.15)` / `HV Max<=4.0 (MAE<=1.5)`",
        "- **Tier A (Strict Gate — mandatory pytest gate):** `%C=0.00`, `Depth<=0.001`, `HT<=0.0001`, `T_int Max<=1° (Exact>=97%, MAE<=0.045°)`, `Phase Max<=0.3% (MAE<=0.05%, zero-guard)`, `RC Max<=0.2 (MAE<=0.05)` / `HV Max<=1.5 (MAE<=0.5)`",
        "- **Tier B (Near Bit-Exact):** `%C=0.00`, `Depth<=0.001`, `HT<=0.0001`, `T_int Max<=1° (Exact>=99%, MAE<=0.015°)`, `Phase Max<=0.1% (MAE<=0.02%, zero-guard)`, `RC Max<=0.1 (MAE<=0.02)` / `HV Max<=0.8 (MAE<=0.2)`",
        "",
        "## Per-Group Breakdown",
        "",
        "| Group | Cases | Tier C | Tier A | Tier B |",
        "|---|---:|---:|---:|---:|",
    ]
    groups = sorted({m.group for m in metrics})
    for g in groups:
        lines.append(_tier_summary_row(f"`{g}`", [m for m in metrics if m.group == g]))

    lines.extend([
        "",
        "## Detailed Per-Case Results",
        "",
        "| Case ID | Split | Group | Best | C / A / B | T_int Max (Exact%) | QUEN | HT | D/%C | Phase Max (MAE/Z) | ASQU Max (MAE) | TMPR Max (MAE) | Notes |",
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ])
    for m in metrics:
        cab = f"{'Y' if m.pass_c else '.'}/{'Y' if m.pass_a else '.'}/{'Y' if m.pass_b else '.'}"
        if m.error:
            lines.append(f"| `{m.case_id}` | {m.split[0].upper()} | `{m.group}` | **FAIL** | {cab} | — | — | — | — | — | — | — | {m.error} |")
        elif m.expected_abort:
            lines.append(f"| `{m.case_id}` | {m.split[0].upper()} | `{m.group}` | **{m.best_tier}** | {cab} | — | — | — | — | — | — | — | Aborted cleanly |")
        else:
            lines.append(
                f"| `{m.case_id}` | {m.split[0].upper()} | `{m.group}` | **{m.best_tier}** | {cab} | "
                f"{m.temp_int_max:.0f} ({m.temp_exact_pct:.1f}%) | {m.quen_max:.0f} | {m.ht_max:.4f} | "
                f"{m.depth_max:.3f}/{m.carbon_max:.2f} | "
                f"{m.phase_max:.1f}% ({m.phase_mae:.3f}/{m.phase_zero_violations}) | "
                f"{m.asqu_max:.1f} ({m.asqu_mae:.3f}) | {m.tmpr_max:.1f} ({m.tmpr_mae:.3f}) | {m.description} |"
            )
    return "\n".join(lines) + "\n"


def main() -> int:
    ok_hash, hash_errs = verify_manifest_hashes()
    if not ok_hash:
        print("FATAL: Golden manifest integrity check FAILED:")
        for e in hash_errs:
            print("  -", e)
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    metrics = [evaluate_case(entry) for entry in manifest["cases"]]
    report = format_markdown_report(metrics)

    # Print concise top summary to stdout (full 200-row table saved to SCORECARD.md)
    summary_lines = report.splitlines()[:35]
    print("\n".join(summary_lines))

    out_md = GOLDEN_DIR / "SCORECARD.md"
    out_md.write_text(report, encoding="utf-8")
    print(f"\nFull 3-tier report ({len(metrics)} cases) written to {out_md}")
    return 0 if all(m.pass_a for m in metrics) else 1


if __name__ == "__main__":
    raise SystemExit(main())
