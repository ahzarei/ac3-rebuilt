"""
Extract all embedded QuickBASIC 4.5 DATA / READ (B$RSTB / B$RDR4) tables from
AC3.EXE's DGROUP into `dgroup_data_tables.json`.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols, load_public_symbol_map
from tools.paths import DGROUP_DATA_TABLES_JSON, get_unpacked_bin

DGROUP_LINEAR = 0x279D0
DATA_BLOCK_START = 0x7A70


def _find_rstb_callers(img: bytes) -> list[dict[str, Any]]:
    nb00 = load_nb00_symbols()
    sym_map = load_public_symbol_map()
    rstb_targets = {k for k, v in sym_map.items() if v == "B$RSTB"}
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    callers: list[dict[str, Any]] = []
    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00["user_modules"][mname]
        seg = int(minfo["seg"])
        length = int(minfo["len"])
        code = img[seg * 16:seg * 16 + length]
        pos = 0
        last_ax = None
        while pos < length:
            progressed = False
            for ins in md.disasm(code[pos:], pos):
                progressed = True
                pos = ins.address + ins.size
                if ins.mnemonic == "mov" and ins.op_str.startswith("ax, 0x"):
                    last_ax = int(ins.op_str[6:], 16)
                elif ins.mnemonic == "lcall":
                    parts = [p.strip() for p in ins.op_str.split(",")]
                    if len(parts) == 2 and parts[0].startswith("0x") and parts[1].startswith("0x"):
                        tgt = (int(parts[0], 16), int(parts[1], 16))
                        if tgt in rstb_targets:
                            callers.append({
                                "module": mname,
                                "call_site": f"{seg:04X}:{ins.address:04X}",
                                "restore_code_off": last_ax,
                                "restore_code_off_hex": f"0x{last_ax:04X}" if last_ax is not None else None,
                            })
            if not progressed:
                pos += 1
    return callers


def _parse_numeric_list(text: str) -> list[float]:
    vals: list[float] = []
    for tok in text.split(","):
        s = tok.strip()
        if not s:
            continue
        vals.append(float(s))
    return vals


def extract_data_tables(unpacked: bytes | None = None) -> dict[str, Any]:
    img = unpacked if unpacked is not None else get_unpacked_bin().read_bytes()
    dg = img[DGROUP_LINEAR:]
    callers = _find_rstb_callers(img)

    tables: list[dict[str, Any]] = []
    pos = DATA_BLOCK_START
    while pos + 3 <= len(dg):
        code_off = struct.unpack_from("<H", dg, pos)[0]
        if code_off in (0xFFFF, 0x0000):
            break
        nul = dg.find(b"\x00", pos + 2)
        if nul == -1:
            break
        raw_text = dg[pos + 2:nul].decode("ascii", errors="replace").strip()
        values = _parse_numeric_list(raw_text)
        name = f"DATA_0x{pos + 2:04X}"
        if code_off == 0x1B5D and len(values) == 20:
            name = "carburizing_weights"
        elif code_off == 0x50DD and len(values) == 10:
            name = "default_oil_ht"
        matched_callers = [c["call_site"] for c in callers if c["restore_code_off"] == code_off]
        tables.append({
            "name": name,
            "dgroup_header_off": pos,
            "dgroup_header_off_hex": f"0x{pos:04X}",
            "dgroup_data_off": pos + 2,
            "dgroup_data_off_hex": f"0x{pos + 2:04X}",
            "restore_code_off": code_off,
            "restore_code_off_hex": f"0x{code_off:04X}",
            "raw_text": raw_text,
            "count": len(values),
            "values": values,
            "callers": matched_callers,
        })
        pos = nul + 1

    return {
        "dgroup_linear": f"0x{DGROUP_LINEAR:05X}",
        "data_block_start_hex": f"0x{DATA_BLOCK_START:04X}",
        "table_count": len(tables),
        "rstb_callers": callers,
        "tables": tables,
    }


def export_data_tables(out_path: Path = DGROUP_DATA_TABLES_JSON) -> dict[str, Any]:
    data = extract_data_tables()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    data = export_data_tables()
    print(f"Extracted {data['table_count']} DATA tables ({len(data['rstb_callers'])} B$RSTB callers) "
          f"-> {DGROUP_DATA_TABLES_JSON}")
    for t in data["tables"]:
        print(f"  {t['name']} @ {t['dgroup_data_off_hex']} (code {t['restore_code_off_hex']}): "
              f"{t['count']} values, callers={t['callers']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
