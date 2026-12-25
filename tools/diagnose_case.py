"""
Targeted single-case diagnostic helper comparing `ac3_engine` against a frozen
Golden `.PRN` case from `tests/golden/manifest.json`.

Usage:
    python ac3_rebuilt/tools/diagnose_case.py S001_EN15
    python ac3_rebuilt/tools/diagnose_case.py S037_52100_O --all-nodes
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ac3_engine.data_loader import load_ac3_case
from ac3_engine.simulator import run_case
from tools.prn_parser import parse_prn
from tools.scorecard import GOLDEN_DIR, MANIFEST_PATH, TIERS, evaluate_case

PHASE_NAMES = ("Fe3C", "M", "B", "P", "F", "RA")


def diagnose_case(case_id: str, all_nodes: bool = False) -> dict[str, Any]:
    """Run and return structured diagnostics for a single Golden case ID."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    entry = next((e for e in manifest["cases"] if e["id"] == case_id), None)
    if entry is None:
        raise KeyError(f"Case ID not found in manifest: {case_id}")

    m = evaluate_case(entry)
    ac3_path = GOLDEN_DIR / entry["ac3_relpath"]
    info: dict[str, Any] = {
        "case_id": case_id,
        "group": entry["group"],
        "split": entry.get("split", "structured"),
        "description": entry["description"],
        "expected_abort": bool(entry["expected_abort"]),
        "best_tier": m.best_tier,
        "pass_c": m.pass_c,
        "pass_a": m.pass_a,
        "pass_b": m.pass_b,
        "error": m.error,
    }
    if m.expected_abort or m.error is not None or not entry["prn_produced"]:
        return info

    case = load_ac3_case(ac3_path)
    sim = run_case(case)
    gt = parse_prn(GOLDEN_DIR / entry["prn_relpath"])
    unit = (case.hardness_scale or "RC").strip().upper()

    c = case.composition
    info["inputs"] = {
        "steel": case.matl_name,
        "comp": {
            "C": c.C, "Mn": c.Mn, "Ni": c.Ni, "Cr": c.Cr, "Mo": c.Mo,
            "Si": c.Si, "V": c.V, "Cu": c.Cu, "Al": c.Al_W, "P": c.P,
        },
        "quenchant": case.quenchant_name,
        "geom": case.geometry,
        "diameter": case.diameter,
        "unit_flag": case.unit_flag,
        "carbon_mode": getattr(case, "carbon_mode", None),
        "agitation": case.agitation,
        "aus_temp": case.aus_temp,
        "aus_time": case.aus_time,
        "grain_size": case.grain_size,
        "quench_temp": case.quench_temp,
        "ambient_temp": getattr(case, "ambient_temp", case.quench_temp),
        "temper_temp": case.temper_temp,
        "temper_time": case.temper_time,
        "hardness_scale": unit,
    }

    # Intermediate CCT parameters for Surface (node 0) and Core (node 19)
    cct_surf = sim.cct_surface
    cct_core = sim.cct_core
    def _cct_dict(p):
        return {
            "Ac1": round(p.ac1, 2), "Ac3": round(p.ac3, 2),
            "Ms": round(p.ms, 2), "Mf": round(p.mf, 2),
            "Bs": round(p.bs, 2), "Bn": round(p.b_nose_c, 2),
            "Tf": round(p.t_ferr_nose_c, 2), "Tp": round(p.t_pearl_nose_c, 2), "Tc": round(p.t_carb_nose_c, 2),
            "tf": round(p.t_ferr_nose_s, 4), "tp": round(p.t_pearl_nose_s, 4),
            "tc": round(p.t_carb_nose_s, 4), "tb": round(p.t_bain_nose_s, 4),
        }
    info["cct_surface"] = _cct_dict(cct_surf)
    info["cct_core"] = _cct_dict(cct_core)

    # Worst thermal cells
    t_diff = sim.heat.temps_c - gt.temps_c
    t_int_diff = np.rint(sim.heat.temps_c) - np.rint(gt.temps_c)
    flat_idx = np.argsort(np.abs(t_int_diff).ravel())[::-1][:5]
    worst_t = []
    for fi in flat_idx:
        si, ni = divmod(int(fi), 20)
        worst_t.append({
            "step": si, "time_s": float(gt.times_s[si]), "node": ni + 1,
            "sim": round(float(sim.heat.temps_c[si, ni]), 2),
            "gt": round(float(gt.temps_c[si, ni]), 2),
            "diff": round(float(t_diff[si, ni]), 2),
            "int_diff": float(t_int_diff[si, ni]),
        })
    info["worst_thermal"] = worst_t
    info["thermal_summary"] = {
        "int_max": m.temp_int_max, "int_mae": round(m.temp_int_mae, 4),
        "exact_pct": round(m.temp_exact_pct, 2),
        "quen_max": m.quen_max, "ht_max": round(m.ht_max, 5),
    }

    # Worst phase cells
    ph_sim = np.array([
        [n.phases.fe3c, n.phases.martensite, n.phases.bainite, n.phases.pearlite, n.phases.ferrite, n.phases.austenite]
        for n in sim.nodes
    ], dtype=float)
    ph_gt = np.array([
        [n.fe3c, n.martensite, n.bainite, n.pearlite, n.ferrite, n.austenite]
        for n in gt.nodes
    ], dtype=float)
    ph_diff = ph_sim - ph_gt
    p_idx = np.argsort(np.abs(ph_diff).ravel())[::-1][:6]
    worst_p = []
    for fi in p_idx:
        ni, pi = divmod(int(fi), 6)
        worst_p.append({
            "node": ni + 1, "phase": PHASE_NAMES[pi],
            "sim": round(float(ph_sim[ni, pi]), 1),
            "gt": round(float(ph_gt[ni, pi]), 1),
            "diff": round(float(ph_diff[ni, pi]), 2),
        })
    info["worst_phases"] = worst_p
    info["phase_summary"] = {
        "max": round(m.phase_max, 2), "mae": round(m.phase_mae, 4),
        "zero_violations": m.phase_zero_violations,
    }

    # Hardness nodes
    asqu_sim = np.array([n.asqu_hv if unit == "HV" else n.asqu_rc for n in sim.nodes])
    asqu_gt = np.array([n.asqu_rc for n in gt.nodes])
    tmpr_sim = np.array([n.tmpr_hv if unit == "HV" else n.tmpr_rc for n in sim.nodes])
    tmpr_gt = np.array([n.tmpr_rc for n in gt.nodes])

    wi_a = int(np.argmax(np.abs(asqu_sim - asqu_gt)))
    wi_t = int(np.argmax(np.abs(tmpr_sim - tmpr_gt)))
    info["hardness_summary"] = {
        "unit": unit,
        "depth_max": round(m.depth_max, 4),
        "carbon_max": round(m.carbon_max, 3),
        "asqu_max": round(m.asqu_max, 2), "asqu_mae": round(m.asqu_mae, 3),
        "asqu_worst": {"node": wi_a + 1, "sim": round(float(asqu_sim[wi_a]), 1), "gt": float(asqu_gt[wi_a]), "diff": round(float(asqu_sim[wi_a] - asqu_gt[wi_a]), 2)},
        "tmpr_max": round(m.tmpr_max, 2), "tmpr_mae": round(m.tmpr_mae, 3),
        "tmpr_worst": {"node": wi_t + 1, "sim": round(float(tmpr_sim[wi_t]), 1), "gt": float(tmpr_gt[wi_t]), "diff": round(float(tmpr_sim[wi_t] - tmpr_gt[wi_t]), 2)},
    }

    # Tier A failing reasons
    ta = TIERS["A"]
    h_max = float(ta["hv_max"] if unit == "HV" else ta["rc_max"])
    h_mae = float(ta["hv_mae"] if unit == "HV" else ta["rc_mae"])
    fails = []
    if m.depth_max > float(ta["depth_max"]): fails.append(f"depth_max={m.depth_max:.4f}>{ta['depth_max']}")
    if m.carbon_max > float(ta["carbon_max"]): fails.append(f"carbon_max={m.carbon_max:.3f}>{ta['carbon_max']}")
    if m.quen_max > float(ta["quen_max"]): fails.append(f"quen_max={m.quen_max:.1f}>{ta['quen_max']}")
    if m.ht_max > float(ta["ht_max"]): fails.append(f"ht_max={m.ht_max:.5f}>{ta['ht_max']}")
    if m.temp_int_max > float(ta["temp_int_max"]): fails.append(f"T_int_max={m.temp_int_max:.0f}>{ta['temp_int_max']}")
    if m.temp_exact_pct < float(ta["temp_exact_pct"]): fails.append(f"T_exact={m.temp_exact_pct:.1f}%<{ta['temp_exact_pct']}%")
    if m.temp_int_mae > float(ta["temp_int_mae"]): fails.append(f"T_MAE={m.temp_int_mae:.3f}>{ta['temp_int_mae']}")
    if m.phase_zero_violations > 0: fails.append(f"zero_violations={m.phase_zero_violations}")
    if m.phase_max > float(ta["phase_max"]): fails.append(f"phase_max={m.phase_max:.2f}%>{ta['phase_max']}%")
    if m.phase_mae > float(ta["phase_mae"]): fails.append(f"phase_MAE={m.phase_mae:.3f}%>{ta['phase_mae']}%")
    if m.asqu_max > h_max: fails.append(f"ASQU_max={m.asqu_max:.1f}>{h_max}")
    if m.asqu_mae > h_mae: fails.append(f"ASQU_MAE={m.asqu_mae:.3f}>{h_mae}")
    if m.tmpr_max > h_max: fails.append(f"TMPR_max={m.tmpr_max:.1f}>{h_max}")
    if m.tmpr_mae > h_mae: fails.append(f"TMPR_MAE={m.tmpr_mae:.3f}>{h_mae}")
    info["tier_a_failures"] = fails

    if all_nodes:
        nodes_tbl = []
        for i in range(20):
            nodes_tbl.append({
                "node": i + 1,
                "depth_sim": round(sim.nodes[i].depth_mm, 3), "depth_gt": gt.nodes[i].depth_mm,
                "c_sim": round(sim.nodes[i].carbon, 2), "c_gt": gt.nodes[i].carbon,
                "asqu_sim": round(float(asqu_sim[i]), 1), "asqu_gt": float(asqu_gt[i]),
                "tmpr_sim": round(float(tmpr_sim[i]), 1), "tmpr_gt": float(tmpr_gt[i]),
            })
        info["nodes"] = nodes_tbl

    return info


def _print_report(info: dict[str, Any]) -> None:
    print(f"=== {info['case_id']} [{info['group']} / {info['split']}] Best={info['best_tier']} "
          f"(C={'Y' if info['pass_c'] else '.'} A={'Y' if info['pass_a'] else '.'} B={'Y' if info['pass_b'] else '.'}) ===")
    print(f"  {info['description']}")
    if info.get("error"):
        print(f"  ERROR: {info['error']}")
        return
    if info.get("expected_abort"):
        print("  Expected abort case.")
        return

    inp = info["inputs"]
    print(f"  Steel={inp['steel']} C={inp['comp']['C']} Mn={inp['comp']['Mn']} Cr={inp['comp']['Cr']} "
          f"Ni={inp['comp']['Ni']} Mo={inp['comp']['Mo']} Si={inp['comp']['Si']} | "
          f"Qu={inp['quenchant']} {inp['geom']} {inp['diameter']} | Mode={inp['unit_flag']} "
          f"Agit={inp['agitation']} Aus={inp['aus_temp']}C/{inp['aus_time']}m GS={inp['grain_size']} "
          f"Tmpr={inp['temper_temp']}C/{inp['temper_time']}m [{inp['hardness_scale']}]")
    if info["tier_a_failures"]:
        print(f"  Tier-A FAILS: {', '.join(info['tier_a_failures'])}")
    print(f"  CCT Surf: {info['cct_surface']}")
    print(f"  CCT Core: {info['cct_core']}")
    ts = info["thermal_summary"]
    print(f"  Thermal : int_max={ts['int_max']:.0f}, exact={ts['exact_pct']:.1f}%, MAE={ts['int_mae']:.3f}, QUEN={ts['quen_max']:.0f}, HT={ts['ht_max']:.4f}")
    for w in info["worst_thermal"][:3]:
        print(f"    step {w['step']:2d} (t={w['time_s']:6.2f}s) n{w['node']:2d}: sim={w['sim']:.1f} gt={w['gt']:.1f} (diff={w['diff']:+.2f})")
    ps = info["phase_summary"]
    print(f"  Phases  : max={ps['max']:.1f}%, MAE={ps['mae']:.3f}%, zero_viol={ps['zero_violations']}")
    for w in info["worst_phases"][:4]:
        print(f"    n{w['node']:2d} {w['phase']:4s}: sim={w['sim']:5.1f}% gt={w['gt']:5.1f}% (diff={w['diff']:+.1f}%)")
    hs = info["hardness_summary"]
    print(f"  Hardness ({hs['unit']}): D={hs['depth_max']:.3f} %C={hs['carbon_max']:.2f} | "
          f"ASQU max={hs['asqu_max']:.1f} (MAE={hs['asqu_mae']:.3f}, worst n{hs['asqu_worst']['node']}: {hs['asqu_worst']['sim']} vs {hs['asqu_worst']['gt']}) | "
          f"TMPR max={hs['tmpr_max']:.1f} (MAE={hs['tmpr_mae']:.3f}, worst n{hs['tmpr_worst']['node']}: {hs['tmpr_worst']['sim']} vs {hs['tmpr_worst']['gt']})")
    if "nodes" in info:
        print("  Nodes (depth, %C, ASQU sim/gt, TMPR sim/gt):")
        for n in info["nodes"]:
            print(f"    n{n['node']:2d}: d={n['depth_sim']:6.3f}/{n['depth_gt']:6.3f}  C={n['c_sim']:4.2f}/{n['c_gt']:4.2f}  "
                  f"ASQU={n['asqu_sim']:5.1f}/{n['asqu_gt']:5.1f}  TMPR={n['tmpr_sim']:5.1f}/{n['tmpr_gt']:5.1f}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Diagnose a single AC3 Golden case")
    parser.add_argument("case_id", help="Golden case ID (e.g. S001_EN15, S037_52100_O)")
    parser.add_argument("--all-nodes", action="store_true", help="Print all 20 nodes")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    args = parser.parse_args()

    info = diagnose_case(args.case_id, all_nodes=args.all_nodes)
    if args.json:
        print(json.dumps(info, indent=2))
    else:
        _print_report(info)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
