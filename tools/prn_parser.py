"""
Parser for AC3.EXE text outputs (*.PRN and *.TMP) and ANSYS benchmarks (*.LIS).
"""
from dataclasses import dataclass
from pathlib import Path
import re
import numpy as np


@dataclass
class NodeResult:
    node: int
    depth_mm: float
    carbon: float
    fe3c: float
    martensite: float
    bainite: float
    pearlite: float
    ferrite: float
    austenite: float
    asqu_rc: float
    tmpr_rc: float


@dataclass
class PRNOutput:
    title: str
    nodes: list[NodeResult]
    times_s: np.ndarray          # shape (N_steps,)
    quen_temps: np.ndarray       # shape (N_steps,)
    htcoefs: np.ndarray          # shape (N_steps,)
    temps_c: np.ndarray          # shape (N_steps, 20)


def parse_prn(path: Path) -> PRNOutput:
    lines = path.read_text(encoding="ascii", errors="ignore").splitlines()
    title = lines[0].strip() if lines else ""
    nodes: list[NodeResult] = []
    times, qtemps, hts, trows = [], [], [], []

    section = None
    for line in lines:
        s = line.strip()
        if "METALLURGICAL RESULTS" in s:
            section = "MET"
            continue
        if "COOLING DATA" in s:
            section = "COOL"
            continue
        if not s or s.startswith("-") or s.startswith("NODE") or s.startswith("TIME") or s.startswith("(") or s.startswith("TEMPERATURE") or s.startswith("\\/"):
            continue

        parts = s.split()
        if section == "MET" and len(parts) == 11:
            try:
                nodes.append(NodeResult(
                    node=int(parts[0]),
                    depth_mm=float(parts[1]),
                    carbon=float(parts[2]),
                    fe3c=float(parts[3]),
                    martensite=float(parts[4]),
                    bainite=float(parts[5]),
                    pearlite=float(parts[6]),
                    ferrite=float(parts[7]),
                    austenite=float(parts[8]),
                    asqu_rc=float(parts[9]),
                    tmpr_rc=float(parts[10]),
                ))
            except ValueError:
                pass
        elif section == "COOL" and len(parts) == 23:
            try:
                times.append(float(parts[0]))
                qtemps.append(float(parts[1]))
                hts.append(float(parts[2]))
                trows.append([float(x) for x in parts[3:23]])
            except ValueError:
                pass

    return PRNOutput(
        title=title,
        nodes=nodes,
        times_s=np.array(times, dtype=float),
        quen_temps=np.array(qtemps, dtype=float),
        htcoefs=np.array(hts, dtype=float),
        temps_c=np.array(trows, dtype=float),
    )


def parse_ansys_lis(path: Path):
    """Parse ANSYS POST26 AXISYM.LIS / PLANE.LIS (TIME, T_center, T_surface)."""
    times, t_core, t_surf = [], [], []
    for line in path.read_text(encoding="ascii", errors="ignore").splitlines():
        parts = line.split()
        if len(parts) == 3:
            try:
                t, t1, t2 = float(parts[0]), float(parts[1]), float(parts[2])
                times.append(t)
                t_core.append(t1)
                t_surf.append(t2)
            except ValueError:
                pass
    return np.array(times), np.array(t_core), np.array(t_surf)


if __name__ == "__main__":
    from pathlib import Path
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from ac3_engine.data_loader import load_matldata, load_qudata, load_ac3_case

    from tools.paths import get_ac3_data_dir
    ac3_dir = get_ac3_data_dir()
    steels = load_matldata(ac3_dir / "MATLDATA.LIB")
    quenchants = load_qudata(ac3_dir / "QUDATA.LIB")
    print(f"Loaded {len(steels)} steels, {len(quenchants)} quenchants")
    for fn in ["EN15.PRN", "CNV1000.PRN"]:
        prn = parse_prn(ac3_dir / fn)
        print(f"{fn}: title={prn.title!r}, nodes={len(prn.nodes)}, time_steps={len(prn.times_s)}, "
              f"surf_ASQU={prn.nodes[0].asqu_rc}, core_ASQU={prn.nodes[-1].asqu_rc}, "
              f"surf_TMPR={prn.nodes[0].tmpr_rc}")
    for fn in ["AXISYM.LIS", "PLANE.LIS"]:
        t, tc, ts = parse_ansys_lis(ac3_dir / fn)
        print(f"{fn}: {len(t)} ANSYS points, T0=({tc[0]}, {ts[0]}), Tend=({tc[-1]}, {ts[-1]})")
