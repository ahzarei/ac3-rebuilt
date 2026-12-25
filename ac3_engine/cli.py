"""
Command-Line Interface (`ac3`, `T174`–`T179`) for MMI AC3 v1.2 Rebuilt Engine.

Subcommands:
  - `ac3 run <case.ac3>`     : Run an `.AC3` case with `--prn/--tmp/--csv/--json/--xlsx/--pdf/--plots-dir`
  - `ac3 sim`                : Parameter-driven simulation (`--steel`, `--quenchant`, `--diameter`, ...)
  - `ac3 cct`                : Compute/plot CCT diagram (`--steel`, `--aus-temp`, `--out`, `--json`)
  - `ac3 sweep`              : Run 1D parametric sweep (`--steel`, `--param`, `--values`, `--metric`)
  - `ac3 batch <dir>`        : Run all `.AC3` files in a directory and export summary CSV
  - `ac3 compare <c1> <c2>`  : Compare two `.AC3` cases side-by-side
  - `ac3 diff-prn <c> <prn>` : Compute 3-tier (`C/A/B`) residuals against an `AC3.EXE` `.PRN` file
  - `ac3 lib`                : Browse/search/show `MATLDATA.LIB` steels and `QUDATA.LIB` quenchants
  - `ac3 convert`            : Exact AC3 unit conversions (`F<->C`, `in<->mm`, `HV->RC`)
  - `ac3 validate <case>`    : Validate `.AC3` file against `3A.OBJ` bounds
  - `ac3 plot <case.ac3>`    : Generate publication or classic_dos PNG plots
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Sequence

import numpy as np

from . import DATA_DIR, __version__
from .cct_diagram import build_cct_diagram
from .data_loader import SteelComposition, load_ac3_case, load_matldata, load_qudata
from .exceptions import AC3Error
from .exporters import (
    export_csv_cooling,
    export_csv_nodes,
    export_pdf,
    export_prn,
    export_tmp,
    export_xlsx,
    simulation_to_json,
)
from .simulator import SimulationResult, run_case, run_simulation
from .sweep import sweep_1d
from .units import ddepth, dtemp, ftoc, intomm, rcreg
from .validation import validate_case


def _default_lib_dir() -> Path:
    if (DATA_DIR / "MATLDATA.LIB").is_file():
        return DATA_DIR
    return Path("C:/AC3")


def _print_summary(sim: SimulationResult) -> None:
    s0, sc = sim.nodes[0], sim.nodes[-1]
    print(f"Title   : {sim.title}")
    print(f"CCT Surf: Ac1={sim.cct_surface.ac1:.1f}C Ac3={sim.cct_surface.ac3:.1f}C Ms={sim.cct_surface.ms:.1f}C Mf={sim.cct_surface.mf:.1f}C")
    print(f"Surface : ASQU={s0.asqu_rc:.1f} RC  TMPR={s0.tmpr_rc:.1f} RC | M={s0.phases.martensite:.1f} B={s0.phases.bainite:.1f} P={s0.phases.pearlite:.1f} F={s0.phases.ferrite:.1f} RA={s0.phases.austenite:.1f}")
    print(f"Core    : ASQU={sc.asqu_rc:.1f} RC  TMPR={sc.tmpr_rc:.1f} RC | M={sc.phases.martensite:.1f} B={sc.phases.bainite:.1f} P={sc.phases.pearlite:.1f} F={sc.phases.ferrite:.1f} RA={sc.phases.austenite:.1f}")


def _write_exports(sim: SimulationResult, args: argparse.Namespace) -> None:
    if getattr(args, "prn", None):
        Path(args.prn).write_bytes(export_prn(sim).encode("ascii"))
    if getattr(args, "tmp", None):
        Path(args.tmp).write_bytes(export_tmp(sim).encode("ascii"))
    if getattr(args, "json", None):
        Path(args.json).write_text(simulation_to_json(sim), encoding="utf-8")
    if getattr(args, "csv", None):
        p = Path(args.csv)
        p.write_text(export_csv_nodes(sim), encoding="utf-8")
        p.with_name(p.stem + "_cooling.csv").write_text(export_csv_cooling(sim), encoding="utf-8")
    if getattr(args, "xlsx", None):
        export_xlsx(sim, Path(args.xlsx))
    if getattr(args, "pdf", None):
        export_pdf(sim, Path(args.pdf), theme=getattr(args, "theme", "publication"))
    if getattr(args, "plots_dir", None):
        import matplotlib.pyplot as plt
        from .plotting import (
            plot_cct_diagram,
            plot_cooling_curves,
            plot_dashboard_4panel,
            plot_hardness_profile,
            plot_microstructure_profile,
        )
        out_dir = Path(args.plots_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        theme = getattr(args, "theme", "publication")
        for name, fn in [
            ("dashboard.png", lambda: plot_dashboard_4panel(sim, theme=theme)),
            ("cct.png", lambda: plot_cct_diagram(sim, theme=theme, is_celsius=sim.is_celsius)),
            ("hardness.png", lambda: plot_hardness_profile(sim, theme=theme)),
            ("microstructure.png", lambda: plot_microstructure_profile(sim, theme=theme)),
            ("cooling.png", lambda: plot_cooling_curves(sim, theme=theme)),
        ]:
            fig = fn()
            fig.savefig(out_dir / name)
            plt.close(fig)


def _cmd_run(args: argparse.Namespace) -> int:
    case = load_ac3_case(Path(args.case))
    sim = run_case(case, strict_f32=args.strict_f32)
    _print_summary(sim)
    _write_exports(sim, args)
    return 0


def _cmd_sim(args: argparse.Namespace) -> int:
    lib_dir = Path(args.lib_dir) if args.lib_dir else _default_lib_dir()
    steels = load_matldata(lib_dir / "MATLDATA.LIB")
    qu = load_qudata(lib_dir / "QUDATA.LIB")
    sname = args.steel.strip().upper()
    qname = args.quenchant.strip().upper()
    if sname not in steels:
        print(f"Error: unknown steel '{args.steel}'", file=sys.stderr)
        return 2
    if qname not in qu:
        print(f"Error: unknown quenchant '{args.quenchant}'", file=sys.stderr)
        return 2
    comp: SteelComposition = steels[sname]
    for item in args.set or []:
        if "=" not in item:
            print(f"Error: invalid --set '{item}', expected EL=VAL", file=sys.stderr)
            return 2
        el, val_s = item.split("=", 1)
        comp = replace(comp, **{el.strip(): float(val_s)})
    sim = run_simulation(
        comp,
        qu[qname].h_values,
        diameter_mm=args.diameter,
        geometry=args.geom,
        aus_temp_c=args.aus_temp,
        aus_time_min=args.aus_time,
        quench_temp_c=args.quench_temp,
        agitation_cm_s=args.agitation,
        grain_size=args.grain_size,
        temper_temp_c=args.temper_temp,
        temper_time_min=args.temper_time,
        temper_factor=args.temper_factor,
        c_surface=args.c_surface,
        case_depth_mm=args.case_depth,
        solver_mode=args.accuracy,
        title=f"{comp.name} {qname} {args.diameter}mm",
        strict_f32=args.strict_f32,
    )
    _print_summary(sim)
    _write_exports(sim, args)
    return 0


def _cmd_cct(args: argparse.Namespace) -> int:
    lib_dir = Path(args.lib_dir) if args.lib_dir else _default_lib_dir()
    steels = load_matldata(lib_dir / "MATLDATA.LIB")
    qu = load_qudata(lib_dir / "QUDATA.LIB")
    sim = run_simulation(
        steels[args.steel.strip().upper()],
        qu[args.quenchant.strip().upper()].h_values,
        diameter_mm=args.diameter,
        aus_temp_c=args.aus_temp,
        grain_size=args.grain_size,
    )
    diag = build_cct_diagram(sim)
    print(f"CCT {args.steel}: Ac1={diag.surface.ac1_c:.1f}C Ac3={diag.surface.ac3_c:.1f}C Bs={diag.surface.bs_c:.1f}C Ms={diag.surface.ms_c:.1f}C Mf={diag.surface.mf_c:.1f}C")
    if args.out:
        import matplotlib.pyplot as plt
        from .plotting import plot_cct_diagram
        fig = plot_cct_diagram(diag, theme=args.theme)
        fig.savefig(args.out)
        plt.close(fig)
    return 0


def _cmd_sweep(args: argparse.Namespace) -> int:
    lib_dir = Path(args.lib_dir) if args.lib_dir else _default_lib_dir()
    steels = load_matldata(lib_dir / "MATLDATA.LIB")
    qu = load_qudata(lib_dir / "QUDATA.LIB")
    vals = [float(x) for x in args.values.split(",")]
    res = sweep_1d(
        steels[args.steel.strip().upper()],
        qu[args.quenchant.strip().upper()].h_values,
        args.param,
        vals,
        diameter_mm=args.diameter,
        aus_temp_c=args.aus_temp,
    )
    y = res.extract_metric(args.metric)
    for xv, yv in zip(res.param_values, y):
        print(f"  {args.param}={xv:8.3f} -> {args.metric}={yv:8.2f}")
    if args.out:
        import matplotlib.pyplot as plt
        from .plotting import plot_sweep_1d
        fig = plot_sweep_1d(res, metric=args.metric)
        fig.savefig(args.out)
        plt.close(fig)
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    src_dir = Path(args.dir)
    files = sorted(src_dir.glob("*.AC3")) + sorted(src_dir.glob("*.ac3"))
    seen = set()
    rows = []
    for p in files:
        key = str(p.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        try:
            sim = run_case(load_ac3_case(p), strict_f32=args.strict_f32)
            rows.append((p.name, "OK", sim.nodes[0].asqu_rc, sim.nodes[-1].asqu_rc))
        except Exception as exc:
            rows.append((p.name, f"ERR:{type(exc).__name__}", float("nan"), float("nan")))
    for name, st, s_rc, c_rc in rows:
        print(f"{name:20s} | {st:16s} | Surf={s_rc:5.1f} RC | Core={c_rc:5.1f} RC")
    if args.csv:
        lines = ["file,status,surf_asqu_rc,core_asqu_rc"] + [f"{n},{s},{a:.2f},{c:.2f}" for n, s, a, c in rows]
        Path(args.csv).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    s1 = run_case(load_ac3_case(Path(args.case1)), strict_f32=args.strict_f32)
    s2 = run_case(load_ac3_case(Path(args.case2)), strict_f32=args.strict_f32)
    print(f"Case 1: {s1.title} | Surf={s1.nodes[0].asqu_rc:.1f} RC | Core={s1.nodes[-1].asqu_rc:.1f} RC")
    print(f"Case 2: {s2.title} | Surf={s2.nodes[0].asqu_rc:.1f} RC | Core={s2.nodes[-1].asqu_rc:.1f} RC")
    print(f"Delta : Surf={s2.nodes[0].asqu_rc - s1.nodes[0].asqu_rc:+.1f} RC | Core={s2.nodes[-1].asqu_rc - s1.nodes[-1].asqu_rc:+.1f} RC")
    return 0


def _cmd_diff_prn(args: argparse.Namespace) -> int:
    root = Path(__file__).resolve().parents[1]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tools.scorecard import evaluate_case

    entry = {
        "id": Path(args.case).stem,
        "split": "cli",
        "group": "cli",
        "description": str(args.case),
        "expected_abort": False,
        "ac3_relpath": str(Path(args.case).resolve()),
        "prn_relpath": str(Path(args.prn).resolve()),
    }
    m = evaluate_case(entry)
    print(
        f"Best={m.best_tier} (C={m.pass_c} A={m.pass_a} B={m.pass_b}) | "
        f"T_int={m.temp_int_max:.0f} ({m.temp_exact_pct:.1f}%) | "
        f"QUEN={m.quen_max:.0f} | HT={m.ht_max:.4f} | "
        f"Phase={m.phase_max:.1f}% (MAE={m.phase_mae:.4f}) | "
        f"ASQU={m.asqu_max:.1f} | TMPR={m.tmpr_max:.1f}"
    )
    return 0 if m.pass_c else 1


def _cmd_lib(args: argparse.Namespace) -> int:
    lib_dir = Path(args.lib_dir) if args.lib_dir else _default_lib_dir()
    if args.kind == "steels":
        steels = load_matldata(lib_dir / "MATLDATA.LIB")
        if args.action == "list":
            print(f"Total steels: {len(steels)}")
            print(", ".join(sorted(steels.keys())[:40]) + (" ..." if len(steels) > 40 else ""))
        elif args.action == "search":
            q = (args.query or "").upper()
            hits = [k for k in sorted(steels.keys()) if q in k.upper()]
            print(f"Matches ({len(hits)}): " + ", ".join(hits[:50]))
        elif args.action == "show":
            s = steels[args.query.strip().upper()]
            print(json.dumps(s.__dict__, indent=2))
    else:
        qu = load_qudata(lib_dir / "QUDATA.LIB")
        if args.action in ("list", "search"):
            q = (args.query or "").upper()
            hits = [k for k in sorted(qu.keys()) if q in k.upper()]
            print(f"Quenchants ({len(hits)}): " + ", ".join(hits))
        elif args.action == "show":
            qobj = qu[args.query.strip().upper()]
            print(json.dumps({"name": qobj.name, "h_values": qobj.h_values}, indent=2))
    return 0


def _cmd_convert(args: argparse.Namespace) -> int:
    v = float(args.value)
    mode = args.mode.lower()
    if mode == "f2c":
        out = ftoc(v, False)
    elif mode == "c2f":
        out = float(dtemp(v, False))
    elif mode == "in2mm":
        out = intomm(v, False)
    elif mode == "mm2in":
        out = float(ddepth(v, False))
    elif mode == "hv2rc":
        out = rcreg(v, "RC")
    else:
        print(f"Unknown conversion mode '{args.mode}'", file=sys.stderr)
        return 2
    print(f"{out:.4f}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    case = load_ac3_case(Path(args.case))
    issues = validate_case(case)
    if not issues:
        print(f"VALID: {args.case}")
        return 0
    for msg in issues:
        print(f"ISSUE: {msg}")
    return 1


def _cmd_plot(args: argparse.Namespace) -> int:
    case = load_ac3_case(Path(args.case))
    sim = run_case(case, strict_f32=args.strict_f32)
    args.plots_dir = args.out
    _write_exports(sim, args)
    print(f"Plots written to {args.out}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ac3", description="MMI AC3 v1.2 Exact Decompiled Heat-Treatment Simulator")
    p.add_argument("--version", action="version", version=f"ac3-rebuilt {__version__}")
    p.add_argument("--strict-f32", action="store_true", help="Enable QuickBASIC 4.5 /FPa float32 arithmetic mode")
    p.add_argument("--lib-dir", default=None, help="Directory containing MATLDATA.LIB and QUDATA.LIB")
    sub = p.add_subparsers(dest="command", required=True)

    # run
    sp = sub.add_parser("run", help="Run an .AC3 input file")
    sp.add_argument("case", help="Path to .AC3 file")
    sp.add_argument("--prn", help="Write .PRN report")
    sp.add_argument("--tmp", help="Write .TMP cooling file")
    sp.add_argument("--csv", help="Write tidy CSV files")
    sp.add_argument("--json", help="Write JSON report")
    sp.add_argument("--xlsx", help="Write Excel workbook")
    sp.add_argument("--pdf", help="Write multi-page PDF report")
    sp.add_argument("--plots-dir", help="Write PNG plot suite to directory")
    sp.add_argument("--theme", choices=["publication", "classic_dos"], default="publication")
    sp.set_defaults(func=_cmd_run)

    # sim
    sp = sub.add_parser("sim", help="Run parameter-driven simulation")
    sp.add_argument("--steel", required=True)
    sp.add_argument("--quenchant", default="OIL")
    sp.add_argument("--diameter", type=float, default=20.0)
    sp.add_argument("--geom", choices=["round", "flat"], default="round")
    sp.add_argument("--aus-temp", type=float, default=860.0)
    sp.add_argument("--aus-time", type=float, default=60.0)
    sp.add_argument("--quench-temp", type=float, default=25.0)
    sp.add_argument("--agitation", type=float, default=0.0)
    sp.add_argument("--grain-size", type=float, default=7.0)
    sp.add_argument("--temper-temp", type=float, default=21.0)
    sp.add_argument("--temper-time", type=float, default=1.0)
    sp.add_argument("--temper-factor", type=float, default=1.0)
    sp.add_argument("--c-surface", type=float, default=None)
    sp.add_argument("--case-depth", type=float, default=0.0)
    sp.add_argument("--accuracy", type=int, choices=[1, 2, 3], default=2)
    sp.add_argument("--set", action="append", help="Override element, e.g. --set C=0.60")
    sp.add_argument("--prn"); sp.add_argument("--tmp"); sp.add_argument("--csv")
    sp.add_argument("--json"); sp.add_argument("--xlsx"); sp.add_argument("--pdf")
    sp.add_argument("--plots-dir"); sp.add_argument("--theme", default="publication")
    sp.set_defaults(func=_cmd_sim)

    # cct
    sp = sub.add_parser("cct", help="Compute/plot CCT diagram")
    sp.add_argument("--steel", required=True)
    sp.add_argument("--quenchant", default="OIL")
    sp.add_argument("--diameter", type=float, default=20.0)
    sp.add_argument("--aus-temp", type=float, default=860.0)
    sp.add_argument("--grain-size", type=float, default=7.0)
    sp.add_argument("--out", help="Output PNG path")
    sp.add_argument("--theme", choices=["publication", "classic_dos"], default="publication")
    sp.set_defaults(func=_cmd_cct)

    # sweep
    sp = sub.add_parser("sweep", help="Run 1D parametric sweep")
    sp.add_argument("--steel", required=True)
    sp.add_argument("--quenchant", default="OIL")
    sp.add_argument("--param", required=True)
    sp.add_argument("--values", required=True, help="Comma-separated float values")
    sp.add_argument("--metric", default="core_asqu_rc")
    sp.add_argument("--diameter", type=float, default=20.0)
    sp.add_argument("--aus-temp", type=float, default=860.0)
    sp.add_argument("--out", help="Optional PNG plot path")
    sp.set_defaults(func=_cmd_sweep)

    # batch
    sp = sub.add_parser("batch", help="Run all .AC3 cases in a directory")
    sp.add_argument("dir")
    sp.add_argument("--csv", help="Output summary CSV path")
    sp.set_defaults(func=_cmd_batch)

    # compare
    sp = sub.add_parser("compare", help="Compare two .AC3 cases")
    sp.add_argument("case1")
    sp.add_argument("case2")
    sp.set_defaults(func=_cmd_compare)

    # diff-prn
    sp = sub.add_parser("diff-prn", help="Compare .AC3 simulation against AC3.EXE .PRN")
    sp.add_argument("case")
    sp.add_argument("prn")
    sp.set_defaults(func=_cmd_diff_prn)

    # lib
    sp = sub.add_parser("lib", help="Inspect MATLDATA.LIB / QUDATA.LIB")
    sp.add_argument("kind", choices=["steels", "quenchants"])
    sp.add_argument("action", choices=["list", "search", "show"])
    sp.add_argument("query", nargs="?", default="")
    sp.set_defaults(func=_cmd_lib)

    # convert
    sp = sub.add_parser("convert", help="AC3 unit conversions")
    sp.add_argument("mode", choices=["f2c", "c2f", "in2mm", "mm2in", "hv2rc"])
    sp.add_argument("value", type=float)
    sp.set_defaults(func=_cmd_convert)

    # validate
    sp = sub.add_parser("validate", help="Validate .AC3 input bounds")
    sp.add_argument("case")
    sp.set_defaults(func=_cmd_validate)

    # plot
    sp = sub.add_parser("plot", help="Generate full PNG plot suite for an .AC3 file")
    sp.add_argument("case")
    sp.add_argument("--out", required=True)
    sp.add_argument("--theme", choices=["publication", "classic_dos"], default="publication")
    sp.set_defaults(func=_cmd_plot)

    return p


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except AC3Error as exc:
        print(f"AC3 Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
