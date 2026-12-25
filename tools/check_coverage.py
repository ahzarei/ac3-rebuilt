"""
Report decoded code byte coverage, call-target resolution rate, and active
DGROUP symbol coverage across 3A.OBJ, 32A.OBJ, and 33A.OBJ.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols, load_public_symbol_map
from tools.paths import DGROUP_MAP_JSON, XREFS_JSON, get_unpacked_bin


def compute_coverage() -> dict[str, Any]:
    img = get_unpacked_bin().read_bytes()
    nb00 = load_nb00_symbols()
    sym_map = load_public_symbol_map()
    xrefs = json.loads(XREFS_JSON.read_text(encoding="utf-8"))
    dmap = json.loads(DGROUP_MAP_JSON.read_text(encoding="utf-8"))
    md = Cs(CS_ARCH_X86, CS_MODE_16)

    per_module: dict[str, Any] = {}
    tot_bytes = tot_decoded = tot_skipped = 0
    tot_lcall = tot_lcall_res = 0
    tot_ncall = tot_ncall_res = 0

    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00["user_modules"][mname]
        seg = int(minfo["seg"])
        length = int(minfo["len"])
        code = img[seg * 16:seg * 16 + length]
        pos = 0
        decoded = skipped = 0
        lcall_n = lcall_res = 0
        ncall_n = ncall_res = 0
        while pos < length:
            progressed = False
            for ins in md.disasm(code[pos:], pos):
                progressed = True
                decoded += ins.size
                pos = ins.address + ins.size
                if ins.mnemonic == "lcall":
                    m = re.match(r"0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)", ins.op_str)
                    if m:
                        lcall_n += 1
                        if (int(m.group(1), 16), int(m.group(2), 16)) in sym_map:
                            lcall_res += 1
                elif ins.mnemonic == "call" and ins.op_str.startswith("0x"):
                    ncall_n += 1
                    toff = int(ins.op_str, 16)
                    if (seg == 0x0000 and toff in (0x0033, 0x0041)) or (seg, toff) in sym_map or (0 <= toff < length):
                        ncall_res += 1
            if not progressed:
                skipped += 1
                pos += 1

        pct = decoded * 100.0 / length if length else 100.0
        per_module[mname] = {
            "seg": f"0x{seg:04X}",
            "total_bytes": length,
            "decoded_bytes": decoded,
            "skipped_bytes": skipped,
            "byte_coverage_pct": round(pct, 4),
            "lcall_total": lcall_n,
            "lcall_resolved": lcall_res,
            "lcall_pct": round(lcall_res * 100.0 / lcall_n, 4) if lcall_n else 100.0,
            "ncall_total": ncall_n,
            "ncall_resolved": ncall_res,
        }
        tot_bytes += length
        tot_decoded += decoded
        tot_skipped += skipped
        tot_lcall += lcall_n
        tot_lcall_res += lcall_res
        tot_ncall += ncall_n
        tot_ncall_res += ncall_res

    dg_xrefs = xrefs["dgroup_xrefs"]
    active_scalars = [k for k, xr in dg_xrefs.items() if 0x4C00 <= int(xr["offset"]) <= 0x519E]
    active_arrays = [k for k, xr in dg_xrefs.items() if int(xr["offset"]) < 0x4C00]
    scalars_mapped = sum(1 for k in active_scalars if k in dmap["scalars"])
    arrays_mapped = sum(1 for k in active_arrays if k in dmap["arrays"])

    return {
        "modules": per_module,
        "total_bytes": tot_bytes,
        "total_decoded_bytes": tot_decoded,
        "total_skipped_bytes": tot_skipped,
        "total_byte_coverage_pct": round(tot_decoded * 100.0 / tot_bytes, 4),
        "total_lcall": tot_lcall,
        "total_lcall_resolved": tot_lcall_res,
        "total_lcall_pct": round(tot_lcall_res * 100.0 / tot_lcall, 4) if tot_lcall else 100.0,
        "total_ncall": tot_ncall,
        "total_ncall_resolved": tot_ncall_res,
        "active_scalars_total": len(active_scalars),
        "active_scalars_mapped": scalars_mapped,
        "active_scalars_pct": round(scalars_mapped * 100.0 / len(active_scalars), 2) if active_scalars else 100.0,
        "active_arrays_total": len(active_arrays),
        "active_arrays_mapped": arrays_mapped,
        "active_arrays_pct": round(arrays_mapped * 100.0 / len(active_arrays), 2) if active_arrays else 100.0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Report AC3.EXE binary disassembly & symbol coverage")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    cov = compute_coverage()
    if args.json:
        print(json.dumps(cov, indent=2))
    else:
        print("=== AC3.EXE Static Disassembly & Symbol Coverage ===")
        for mname, st in cov["modules"].items():
            print(f"  {mname:8s} ({st['seg']}): {st['decoded_bytes']:5d}/{st['total_bytes']:5d} B "
                  f"({st['byte_coverage_pct']:.3f}%, skipped={st['skipped_bytes']}) | "
                  f"lcall {st['lcall_resolved']}/{st['lcall_total']} ({st['lcall_pct']:.1f}%) | "
                  f"ncall {st['ncall_resolved']}/{st['ncall_total']}")
        print(f"  TOTAL   : {cov['total_decoded_bytes']}/{cov['total_bytes']} B "
              f"({cov['total_byte_coverage_pct']:.3f}%, skipped={cov['total_skipped_bytes']}) | "
              f"lcall {cov['total_lcall_resolved']}/{cov['total_lcall']} ({cov['total_lcall_pct']:.1f}%)")
        print(f"  DGROUP scalars: {cov['active_scalars_mapped']}/{cov['active_scalars_total']} ({cov['active_scalars_pct']:.1f}%)")
        print(f"  DGROUP arrays : {cov['active_arrays_mapped']}/{cov['active_arrays_total']} ({cov['active_arrays_pct']:.1f}%)")

    ok = (cov["total_lcall_pct"] == 100.0) and (cov["total_byte_coverage_pct"] >= 99.5)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
