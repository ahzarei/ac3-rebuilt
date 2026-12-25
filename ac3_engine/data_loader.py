"""
Data loaders & writer for AC3 plain-text files (verbatim from `3A.OBJ`):
  - MATLDATA.LIB (173 steels, 10-element order verified from 0000:2D17..2D8F)
  - QUDATA.LIB   (9 quenchants with 10-point h(T) curves)
  - *.AC3 v1.2   (28-line simulation case input files, LOAD 0000:2B56..2EE0, SAVE 0000:27F1..2B28)

Exact element column order verified against `0000:2D17..2D8F` and `MATLDATA.LIB`:
  1: C (0x4CD6), 2: Mn (0x4D20), 3: Ni (0x4D30), 4: Cr (0x4CDA), 5: Mo (0x4D24),
  6: Si (0x4D3C), 7: V (0x4D64), 8: Cu (0x4CDE), 9: Al_W (0x4EC4), 10: P (0x4E0C, Phosphorus)
"""
from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass, field
from pathlib import Path

from .exceptions import AC3FileFormatError


def _default_data_path(filename: str) -> Path:
    env_dir = os.environ.get("AC3_DATA_DIR")
    if env_dir:
        candidate = Path(env_dir) / filename
        if candidate.is_file():
            return candidate
    bundled = Path(__file__).resolve().parent / "data" / filename
    if bundled.is_file():
        return bundled
    return Path(r"C:\AC3") / filename


@dataclass
class SteelComposition:
    name: str
    C: float
    Mn: float
    Ni: float
    Cr: float
    Mo: float
    Si: float
    V: float = 0.0
    Cu: float = 0.0
    Al_W: float = 0.0
    P: float = 0.0  # Column 10 = Phosphorus (DGROUP:0x4E0C, verified at 0000:2D83)

    @property
    def B(self) -> float:
        """Deprecated alias for `P` (Phosphorus)."""
        return self.P


@dataclass
class Quenchant:
    name: str
    # 10 h(T) values from 0°C to 900°C in 100°C steps (cal / cm^2 / s / °C)
    h_values: list[float]


@dataclass
class AC3Case:
    version: str                    # Line 0: "1.2" (0x4E5E)
    # Line 1 (0000:2BCE..2C06)
    temper_factor: float            # 0x4D82 (formerly misread as int `geometry`)
    geom_flag: int                  # 0x4E4A: 0 = Round (cylinder), -1 = Flat (plate)
    end_quench_temp: float          # 0x4C9A: bath temp at end of quench (°C)
    accuracy_mode: int              # 0x4DFE: 1=LOWEST, 2=STANDARD, 3=EXTENDED FDM
    quench_source: str              # 0x4E50: "LIBRARY", "MANUAL", etc.
    # Line 2 (0000:2C14..2C85)
    h_table: list[float]            # 0x10A8..0x10C8: 9 h(T) values (100..900°C)
    # Line 3 (0000:2C8E..2CFD)
    is_metric_length: bool          # 0x4DD8: -1/True = mm, 0/False = in
    is_celsius: bool                # 0x4DDA: -1/True = C, 0/False = F
    hardness_scale: str             # 0x4E1E: "RC" or "HV"
    c_surface: float                # 0x4DC6: carburizing surface carbon (%)
    case_depth_mm: float            # 0x4DCA: case depth (mm)
    aus_time_line3: float           # 0x4D48: austenitizing time (min)
    diameter: float                 # 0x4D60: full diameter (Round) or thickness (Flat) (mm)
    matl_source: str                # 0x4D58: "LIBRARY", "MANUAL", etc.
    matl_name: str                  # 0x4D68: steel name (stripped)
    # Line 4 (0000:2D0B..2D8F)
    composition: SteelComposition
    grain_size: float               # 0x4E08: ASTM grain size # (4..10)
    # Line 5 (0000:2D9D..2DFE)
    carbon_mode: str                # 0x4E00: "UNIFORM" or "NON-UNIFORM"
    start_quench_temp: float        # 0x4C96: bath temp at start of quench (°C)
    final_ambient_temp: float       # 0x4C9E: final ambient temperature (°C)
    aus_temp: float                 # 0x4CB6: austenitizing temperature (°C)
    aus_time: float                 # 0x4D48: austenitizing time (min)
    hrd_scale_max_1: float          # 0x4E1A: hardness plot max (RC/HV)
    hrd_scale_max_2: float          # 0x4E36: hardness plot max 2
    carb_scale_max: float           # 0x4D8A: carbon plot max (%)
    # Line 6 (0000:2E0C..2E56)
    title: str                      # 0x4DD4
    quenchant_name: str             # 0x4DDE
    h_min: float                    # 0x10A4: h(0°C)
    agitation: float                # 0x4E16: agitation (cm/s) — Line 6 field 3!
    temper_temp: float              # 0x4DE2: tempering temperature (°C)
    temper_time: float              # 0x4DE6: tempering time (min)
    # Line 7 (0000:2E64..2E88)
    #   0x4F96: saved float (unused in headless calc, read/written in MAIN)
    #   0x4F9A: saved i16   (initialized to 0 in MAIN:514B)
    #   0x4ECC: custom_carbon_flag (0 = regenerate via 1A8E, -1 = preserve stored lines 8..27 e.g. CARB-CALC)
    line7_f32: float = 0.0
    line7_i16: int = 0
    custom_carbon_flag: int = 0
    # Lines 8..27 (0000:2E98..2EDF)
    depths_mm: list[float] = field(default_factory=list)
    carbon_profile: list[float] = field(default_factory=list)
    # Preserve raw padded names for lossless round-trip
    matl_name_raw: str = ""
    quenchant_name_raw: str = ""

    # Backward-compatible aliases
    @property
    def unit_flag(self) -> int:
        return self.accuracy_mode

    @property
    def quench_temp(self) -> float:
        return self.start_quench_temp

    @property
    def geometry(self) -> int:
        return 1

    @property
    def carbon_base(self) -> float:
        return self.c_surface


def load_matldata(path: Path | None = None) -> dict[str, SteelComposition]:
    src = Path(path) if path is not None else _default_data_path("MATLDATA.LIB")
    try:
        lines = src.read_text(encoding="ascii", errors="ignore").splitlines()
    except OSError as exc:
        raise AC3FileFormatError(f"Cannot read MATLDATA.LIB at {src}: {exc}") from exc
    if not lines:
        raise AC3FileFormatError(f"Empty MATLDATA.LIB file: {src}")
    steels: dict[str, SteelComposition] = {}
    for line_no, line in enumerate(lines[1:], start=2):
        line = line.strip()
        if not line:
            continue
        try:
            row = next(csv.reader([line]))
            name = row[0].strip()
            vals = [float(x) for x in row[1:11]]
            if len(vals) != 10:
                raise ValueError(f"expected 10 element columns, got {len(vals)}")
            steels[name] = SteelComposition(name, *vals)
        except Exception as exc:
            raise AC3FileFormatError(f"Malformed MATLDATA.LIB line {line_no}: {exc}") from exc
    return steels


def load_qudata(path: Path | None = None) -> dict[str, Quenchant]:
    src = Path(path) if path is not None else _default_data_path("QUDATA.LIB")
    try:
        lines = src.read_text(encoding="ascii", errors="ignore").splitlines()
    except OSError as exc:
        raise AC3FileFormatError(f"Cannot read QUDATA.LIB at {src}: {exc}") from exc
    if not lines:
        raise AC3FileFormatError(f"Empty QUDATA.LIB file: {src}")
    quenchants: dict[str, Quenchant] = {}
    for line_no, line in enumerate(lines[1:], start=2):
        line = line.strip()
        if not line:
            continue
        try:
            row = next(csv.reader([line]))
            name = row[0].strip()
            raw_vals = [float(x) for x in row[1:11]]
            if len(raw_vals) != 10:
                raise ValueError(f"expected 10 h(T) values, got {len(raw_vals)}")
            # In QUDATA.LIB, values > 1 are stored in 1e-4 cal/(cm^2*s*C) units
            vals = [v * 1e-4 if max(raw_vals) > 1.0 else v for v in raw_vals]
            quenchants[name] = Quenchant(name=name, h_values=vals)
        except Exception as exc:
            raise AC3FileFormatError(f"Malformed QUDATA.LIB line {line_no}: {exc}") from exc
    return quenchants


def load_ac3_case(path: Path) -> AC3Case:
    """
    Exact verbatim `.AC3` v1.2 reader transcribed from `3A.OBJ` `0000:2B56..2EE0`.
    """
    src = Path(path)
    try:
        lines = [l.strip() for l in src.read_text(encoding="ascii", errors="ignore").splitlines() if l.strip()]
    except OSError as exc:
        raise AC3FileFormatError(f"Cannot read AC3 file {src}: {exc}") from exc
    if len(lines) < 28:
        raise AC3FileFormatError(f"Truncated .AC3 file {src}: expected >= 28 non-empty lines, got {len(lines)}")

    def parse_csv(line: str) -> list[str]:
        return next(csv.reader(io.StringIO(line)))

    try:
        # Line 0: version (0000:2B6C)
        version = parse_csv(lines[0])[0]

        # Line 1 (0000:2BCE..2C06): temper_factor, geom_flag, end_quench_temp, accuracy_mode, quench_source
        r1 = parse_csv(lines[1])
        temper_factor = float(r1[0])
        geom_flag = int(r1[1])
        end_quench_temp = float(r1[2])
        accuracy_mode = int(r1[3])
        quench_source = r1[4]

        # Line 2 (0000:2C14..2C85): h_table[1..9] (100..900 C)
        h_table = [float(x) for x in parse_csv(lines[2])]
        if len(h_table) != 9:
            raise ValueError(f"Line 2 expected 9 h(T) values, got {len(h_table)}")

        # Line 3 (0000:2C8E..2CFD)
        r3 = parse_csv(lines[3])
        is_metric_length = int(r3[0]) != 0
        is_celsius = int(r3[1]) != 0
        hardness_scale = r3[2].strip().upper()
        c_surface = float(r3[3])
        case_depth_mm = float(r3[4])
        aus_time_line3 = float(r3[5])
        diameter = float(r3[6])
        matl_source = r3[7]
        matl_name_raw = r3[8]
        matl_name = matl_name_raw.strip()

        # Line 4 (0000:2D0B..2D8F): C, Mn, Ni, Cr, Mo, Si, V, Cu, Al_W, P, GS
        r4 = [float(x) for x in parse_csv(lines[4])]
        if len(r4) != 11:
            raise ValueError(f"Line 4 expected 11 values, got {len(r4)}")
        comp = SteelComposition(
            name=matl_name,
            C=r4[0], Mn=r4[1], Ni=r4[2], Cr=r4[3], Mo=r4[4],
            Si=r4[5], V=r4[6], Cu=r4[7], Al_W=r4[8], P=r4[9],
        )
        grain_size = r4[10]

        # Line 5 (0000:2D9D..2DFE)
        r5 = parse_csv(lines[5])
        carbon_mode = r5[0].strip().upper()
        start_quench_temp = float(r5[1])
        final_ambient_temp = float(r5[2])
        aus_temp = float(r5[3])
        aus_time = float(r5[4])
        hrd_scale_max_1 = float(r5[5])
        hrd_scale_max_2 = float(r5[6])
        carb_scale_max = float(r5[7])

        # Line 6 (0000:2E0C..2E56)
        r6 = parse_csv(lines[6])
        title = r6[0]
        quenchant_name_raw = r6[1]
        quenchant_name = quenchant_name_raw.strip()
        h_min = float(r6[2])
        agitation = float(r6[3])
        temper_temp = float(r6[4])
        temper_time = float(r6[5])

        # Line 7 (0000:2E64..2E88): 0x4F96 (f32), 0x4F9A (i16), 0x4ECC (custom_carbon_flag i16)
        r7 = parse_csv(lines[7])
        line7_f32 = float(r7[0])
        line7_i16 = int(r7[1])
        custom_carbon_flag = int(r7[2])

        # Lines 8..27 (0000:2E98..2EDF): 20 (depth_mm, %C) pairs
        depths: list[float] = []
        carbons: list[float] = []
        for line in lines[8:28]:
            d, c = [float(x) for x in parse_csv(line)]
            depths.append(d)
            carbons.append(c)
    except Exception as exc:
        raise AC3FileFormatError(f"Malformed .AC3 file {src}: {exc}") from exc

    return AC3Case(
        version=version,
        temper_factor=temper_factor,
        geom_flag=geom_flag,
        end_quench_temp=end_quench_temp,
        accuracy_mode=accuracy_mode,
        quench_source=quench_source,
        h_table=h_table,
        is_metric_length=is_metric_length,
        is_celsius=is_celsius,
        hardness_scale=hardness_scale,
        c_surface=c_surface,
        case_depth_mm=case_depth_mm,
        aus_time_line3=aus_time_line3,
        diameter=diameter,
        matl_source=matl_source,
        matl_name=matl_name,
        composition=comp,
        grain_size=grain_size,
        carbon_mode=carbon_mode,
        start_quench_temp=start_quench_temp,
        final_ambient_temp=final_ambient_temp,
        aus_temp=aus_temp,
        aus_time=aus_time,
        hrd_scale_max_1=hrd_scale_max_1,
        hrd_scale_max_2=hrd_scale_max_2,
        carb_scale_max=carb_scale_max,
        title=title,
        quenchant_name=quenchant_name,
        h_min=h_min,
        agitation=agitation,
        temper_temp=temper_temp,
        temper_time=temper_time,
        line7_f32=line7_f32,
        line7_i16=line7_i16,
        custom_carbon_flag=custom_carbon_flag,
        depths_mm=depths,
        carbon_profile=carbons,
        matl_name_raw=matl_name_raw,
        quenchant_name_raw=quenchant_name_raw,
    )


def _fmt_qb_num(val: float) -> str:
    """Format float compactly in QuickBASIC WRITE #1 style."""
    if val == int(val) and abs(val) < 1e7:
        return str(int(val))
    return f"{val:.7g}"


def save_ac3_case(case: AC3Case, path: Path) -> Path:
    """
    Exact verbatim `.AC3` v1.2 writer transcribed from `3A.OBJ` `0000:27F1..2B28`.
    Writes 28 CRLF-terminated QuickBASIC `WRITE #1` CSV lines.
    """
    dest = Path(path)
    matl_raw = case.matl_name_raw if case.matl_name_raw else f"{case.matl_name:>7s}"
    qu_raw = case.quenchant_name_raw if case.quenchant_name_raw else f"{case.quenchant_name:>7s}"
    c = case.composition

    depths = list(case.depths_mm) if len(case.depths_mm) == 20 else [0.0] * 20
    carbons = list(case.carbon_profile) if len(case.carbon_profile) == 20 else [c.C] * 20

    rows = [
        f'"{case.version}"',
        ",".join([
            _fmt_qb_num(case.temper_factor),
            str(int(case.geom_flag)),
            _fmt_qb_num(case.end_quench_temp),
            str(int(case.accuracy_mode)),
            f'"{case.quench_source}"',
        ]),
        ",".join(_fmt_qb_num(v) for v in case.h_table[:9]),
        ",".join([
            "-1" if case.is_metric_length else "0",
            "-1" if case.is_celsius else "0",
            f'"{case.hardness_scale}"',
            _fmt_qb_num(case.c_surface),
            _fmt_qb_num(case.case_depth_mm),
            _fmt_qb_num(case.aus_time_line3),
            _fmt_qb_num(case.diameter),
            f'"{case.matl_source}"',
            f'"{matl_raw}"',
        ]),
        ",".join(_fmt_qb_num(v) for v in [
            c.C, c.Mn, c.Ni, c.Cr, c.Mo, c.Si, c.V, c.Cu, c.Al_W, c.P, case.grain_size
        ]),
        ",".join([
            f'"{case.carbon_mode}"',
            _fmt_qb_num(case.start_quench_temp),
            _fmt_qb_num(case.final_ambient_temp),
            _fmt_qb_num(case.aus_temp),
            _fmt_qb_num(case.aus_time),
            _fmt_qb_num(case.hrd_scale_max_1),
            _fmt_qb_num(case.hrd_scale_max_2),
            _fmt_qb_num(case.carb_scale_max),
        ]),
        ",".join([
            f'"{case.title}"',
            f'"{qu_raw}"',
            _fmt_qb_num(case.h_min),
            _fmt_qb_num(case.agitation),
            _fmt_qb_num(case.temper_temp),
            _fmt_qb_num(case.temper_time),
        ]),
        ",".join([
            _fmt_qb_num(case.line7_f32),
            str(int(case.line7_i16)),
            str(int(case.custom_carbon_flag)),
        ]),
    ]
    for d, cp in zip(depths, carbons):
        rows.append(f"{_fmt_qb_num(d)},{_fmt_qb_num(cp)}")

    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(("\r\n".join(rows) + "\r\n").encode("ascii"))
    return dest
