"""
Cross-reference analyzer for AC3.EXE (3A.OBJ, 32A.OBJ, 33A.OBJ).
Generates:
  - Caller/callee graphs covering far `lcall`, near `call`, and `B$GOSA` GOSUBs
  - DGROUP read/write XREFs for every referenced global scalar & array offset
Outputs `tools/xrefs.json`.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols, load_public_symbol_map
from tools.paths import XREFS_JSON, get_unpacked_bin

READ_FPU = {"__flds", "__fldd", "__fadds", "__faddd", "__fsubs", "__fsubd", "__fsubsr", "__fsubdr", "__fmuls", "__fmuld", "__fdivs", "__fdivd", "__fdivsr", "__fdivdr", "__elds", "__eldd", "__slds", "__sldd"}
WRITE_FPU = {"__fstsp", "__fstdp", "__fsts", "__fstd", "__estsp", "__estdp", "__ests", "__estd", "__sstsp", "__sstdp", "__ssts", "__sstd"}
READ_INT = {"B$FIL2", "__fldw", "B$FILD", "__fldl"}
WRITE_IO = {"B$RDR4", "B$RDI2", "B$RDSD"}
READ_IO = {"B$PSR4", "B$PER4", "B$PSI2", "B$PEI2", "B$PSSD", "B$PESD"}


def _iter_insns(img: bytes, seg: int, start_off: int, end_off: int):
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    code = img[seg * 16 + start_off:seg * 16 + end_off]
    pos = 0
    length = len(code)
    while pos < length:
        progressed = False
        for ins in md.disasm(code[pos:], start_off + pos):
            progressed = True
            pos = (ins.address - start_off) + ins.size
            yield ins
        if not progressed:
            pos += 1


def _partition_subroutines(nb00: dict[str, Any]) -> list[dict[str, Any]]:
    subs: list[dict[str, Any]] = []
    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00["user_modules"][mname]
        seg = int(minfo["seg"])
        if mname == "3A.OBJ":
            subs.append({
                "module": mname,
                "name": "MAIN",
                "seg": seg,
                "start_off": 0,
                "end_off": int(minfo["main_end_off"]),
            })
        for s in minfo["subroutines"]:
            subs.append({
                "module": mname,
                "name": str(s["name"]),
                "seg": seg,
                "start_off": int(s["start_off"]),
                "end_off": int(s["end_off"]),
            })
    return subs


def analyze_xrefs(unpacked: bytes | None = None) -> dict[str, Any]:
    img = unpacked if unpacked is not None else get_unpacked_bin().read_bytes()
    nb00 = load_nb00_symbols()
    sym_map = load_public_symbol_map()
    user_sub_names = {
        str(s["name"])
        for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ")
        for s in nb00["user_modules"][mname]["subroutines"]
    }

    subs = _partition_subroutines(nb00)
    call_graph: dict[str, set[str]] = defaultdict(set)
    callers_of: dict[str, set[str]] = defaultdict(set)
    gosubs: dict[str, set[str]] = defaultdict(set)
    dgroup_xrefs: dict[int, dict[str, Any]] = defaultdict(lambda: {
        "reads": set(),
        "writes": set(),
        "types": set(),
        "ref_count": 0,
    })

    for sub in subs:
        sname_cur = sub["name"]
        seg = sub["seg"]
        last_bx_imm: int | None = None
        last_ax_imm: int | None = None
        pushed_imms: list[int] = []
        ax_adds: list[int] = []

        for ins in _iter_insns(img, seg, sub["start_off"], sub["end_off"]):
            mnem = ins.mnemonic
            op = ins.op_str

            # Track direct word ptr [0xXXXX] reads/writes
            if "word ptr [0x" in op:
                m = re.search(r"word ptr \[0x([0-9a-fA-F]{4})\]", op)
                if m:
                    off = int(m.group(1), 16)
                    if off < 0x86F0:
                        xr = dgroup_xrefs[off]
                        xr["types"].add("i16")
                        xr["ref_count"] += 1
                        if mnem in ("mov", "inc", "dec", "add", "sub", "and", "or", "xor") and op.startswith("word ptr [0x"):
                            xr["writes"].add(sname_cur)
                        else:
                            xr["reads"].add(sname_cur)

            # Track array base chains: shl ax,1 -> add ax, ... -> mov bx, ax
            if mnem == "shl" and op.startswith("ax"):
                ax_adds = []
            elif mnem == "add" and op.startswith("ax, 0x"):
                ax_adds.append(int(op[6:], 16))
            elif mnem == "mov" and op == "bx, ax" and ax_adds:
                base = ax_adds[-1]
                if 0x0020 <= base < 0x4C00:
                    xr = dgroup_xrefs[base]
                    xr["types"].add("array")
                    xr["ref_count"] += 1
                    xr["reads"].add(sname_cur)
                last_bx_imm = None
                ax_adds = []
            elif mnem == "mov" and re.match(r"bx,\s*0x([0-9a-fA-F]+)$", op):
                last_bx_imm = int(op.split("0x", 1)[1], 16)
                if 0x0020 <= last_bx_imm < 0x4C00:
                    xr = dgroup_xrefs[last_bx_imm]
                    xr["types"].add("array")
                    xr["ref_count"] += 1
                    xr["reads"].add(sname_cur)
            elif mnem == "mov" and op.startswith("bx, "):
                last_bx_imm = None
            elif mnem == "mov" and re.match(r"ax,\s*0x([0-9a-fA-F]+)$", op):
                last_ax_imm = int(op.split("0x", 1)[1], 16)
                ax_adds = []
            elif mnem == "mov" and op.startswith("ax, "):
                last_ax_imm = None
                ax_adds = []
            elif mnem == "push":
                if op == "bx" and last_bx_imm is not None:
                    pushed_imms.append(last_bx_imm)
                elif op == "ax" and last_ax_imm is not None:
                    pushed_imms.append(last_ax_imm)
                elif re.match(r"0x([0-9a-fA-F]+)$", op):
                    pushed_imms.append(int(op, 16))
                if len(pushed_imms) > 6:
                    pushed_imms.pop(0)
            elif mnem == "call" and op.startswith("0x"):
                toff = int(op, 16)
                if seg == 0x0000 and toff == 0x0033:
                    tgt = "B$SASS"
                elif seg == 0x0000 and toff == 0x0041:
                    tgt = "B$SCAT"
                else:
                    tgt = sym_map.get((seg, toff), f"NEAR_{seg:04X}:{toff:04X}")
                call_graph[sname_cur].add(tgt)
                callers_of[tgt].add(sname_cur)
                pushed_imms.clear()
            elif mnem == "lcall":
                m_far = re.match(r"0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)", op)
                if m_far:
                    ts, to = int(m_far.group(1), 16), int(m_far.group(2), 16)
                    callee = sym_map.get((ts, to), f"{ts:04X}:{to:04X}")
                    if callee in user_sub_names or callee in ("B$OPEN", "B$CLOS", "B$RSTB", "B$USNG"):
                        call_graph[sname_cur].add(callee)
                        callers_of[callee].add(sname_cur)
                    if callee == "B$GOSA" and last_ax_imm is not None:
                        lbl = f"{seg:04X}:{last_ax_imm:04X}"
                        gosubs[sname_cur].add(lbl)
                        call_graph[sname_cur].add(f"GOSUB_{lbl}")
                        callers_of[f"GOSUB_{lbl}"].add(sname_cur)
                    if callee in READ_FPU and last_bx_imm is not None and last_bx_imm < 0x86F0:
                        xr = dgroup_xrefs[last_bx_imm]
                        xr["reads"].add(sname_cur)
                        xr["types"].add("f64" if callee.endswith("d") else "f32")
                        xr["ref_count"] += 1
                    elif callee in WRITE_FPU and last_bx_imm is not None and last_bx_imm < 0x86F0:
                        xr = dgroup_xrefs[last_bx_imm]
                        xr["writes"].add(sname_cur)
                        xr["types"].add("f64" if "d" in callee else "f32")
                        xr["ref_count"] += 1
                    elif callee in READ_INT and last_ax_imm is not None and 0x4C00 <= last_ax_imm < 0x5190:
                        xr = dgroup_xrefs[last_ax_imm]
                        xr["reads"].add(sname_cur)
                        xr["types"].add("i16")
                        xr["ref_count"] += 1
                    elif callee in WRITE_IO and pushed_imms:
                        off = pushed_imms[-1]
                        if 0x4C00 <= off < 0x5190:
                            xr = dgroup_xrefs[off]
                            xr["writes"].add(sname_cur)
                            xr["types"].add("str_desc" if callee.endswith("SD") else ("i16" if callee.endswith("I2") else "f32"))
                            xr["ref_count"] += 1
                    elif callee in READ_IO and pushed_imms:
                        off = pushed_imms[-1]
                        if 0x4C00 <= off < 0x5190:
                            xr = dgroup_xrefs[off]
                            xr["reads"].add(sname_cur)
                            xr["types"].add("str_desc" if callee.endswith("SD") else ("i16" if callee.endswith("I2") else "f32"))
                            xr["ref_count"] += 1
                    elif callee in ("B$SASS", "B$SCAT", "B$SCMP"):
                        for off in pushed_imms[-2:]:
                            if 0x4C00 <= off < 0x5190:
                                xr = dgroup_xrefs[off]
                                xr["types"].add("str_desc")
                                (xr["writes"] if callee == "B$SASS" and off == pushed_imms[-1] else xr["reads"]).add(sname_cur)
                                xr["ref_count"] += 1
                    if not callee.startswith("__"):
                        pushed_imms.clear()

    # Format JSON output
    dgroup_out = {}
    for off in sorted(dgroup_xrefs.keys()):
        xr = dgroup_xrefs[off]
        dgroup_out[f"0x{off:04X}"] = {
            "offset": off,
            "reads": sorted(xr["reads"]),
            "writes": sorted(xr["writes"]),
            "types": sorted(xr["types"]),
            "ref_count": xr["ref_count"],
        }

    return {
        "subroutine_count": len(subs),
        "user_subroutines": [f"{s['name']} ({s['seg']:04X}:{s['start_off']:04X}..{s['end_off']:04X})" for s in subs],
        "call_graph": {k: sorted(v) for k, v in sorted(call_graph.items())},
        "callers_of": {k: sorted(v) for k, v in sorted(callers_of.items())},
        "gosubs": {k: sorted(v) for k, v in sorted(gosubs.items())},
        "dgroup_xref_count": len(dgroup_out),
        "dgroup_xrefs": dgroup_out,
    }


def export_xrefs(out_path: Path = XREFS_JSON) -> dict[str, Any]:
    data = analyze_xrefs()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    data = export_xrefs()
    print(f"Analyzed {data['subroutine_count']} routines, "
          f"{data['dgroup_xref_count']} DGROUP XREFs, "
          f"{sum(len(v) for v in data['gosubs'].values())} GOSUB targets -> {XREFS_JSON}")
    for k, v in sorted(data["callers_of"].items()):
        if not k.startswith(("GOSUB_", "B$", "NEAR_")):
            print(f"  {k:16s} called by: {', '.join(v)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
