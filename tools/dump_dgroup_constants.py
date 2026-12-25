"""
Extract every IEEE-754 f32, f64, i16, and i32 value in DGROUP referenced by
3A.OBJ, 32A.OBJ, and 33A.OBJ into `dgroup_constants.json`.
"""
from __future__ import annotations

import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols, load_public_symbol_map
from tools.paths import DGROUP_CONSTANTS_JSON, get_unpacked_bin

DGROUP_LINEAR = 0x279D0

F32_OPS = {"__flds", "__fadds", "__fsubs", "__fsubsr", "__fmuls", "__fdivs", "__fdivsr", "__elds", "__fstsp", "__fsts", "__sadds", "__ssubs", "__ssubsr", "__smuls", "__sdivs", "__sdivsr", "__slds", "__sstsp", "__ssts", "__eadds", "__esubs", "__esubsr", "__emuls", "__edivs", "__edivsr", "__estsp", "__ests"}
F64_OPS = {"__fldd", "__faddd", "__fsubd", "__fsubdr", "__fmuld", "__fdivd", "__fdivdr", "__fstdp", "__fstd", "__eldd", "__eaddd", "__esubd", "__esubdr", "__emuld", "__edivd", "__edivdr", "__estdp", "__estd", "__sldd", "__sstdp"}
I16_OPS = {"B$FIL2", "__fldw", "__eldw", "__sldw", "B$RDI2", "B$PSI2", "B$PEI2", "B$STI2"}
I32_OPS = {"B$FILD", "__fldl", "__eldl", "__sldl", "B$RDI4", "B$PSI4", "B$PEI4", "B$STI4"}
F32_IO_OPS = {"B$RDR4", "B$PSR4", "B$PER4"}


def _iter_module_insns(img: bytes, seg: int, length: int):
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    code = img[seg * 16:seg * 16 + length]
    pos = 0
    while pos < length:
        progressed = False
        for ins in md.disasm(code[pos:], pos):
            progressed = True
            pos = ins.address + ins.size
            yield ins
        if not progressed:
            pos += 1


def _safe_float(v: float) -> float | None:
    if math.isfinite(v):
        return v
    return None


def extract_dgroup_constants(unpacked: bytes | None = None) -> dict[str, Any]:
    img = unpacked if unpacked is not None else get_unpacked_bin().read_bytes()
    dg = img[DGROUP_LINEAR:]
    dg_len = len(dg)

    nb00 = load_nb00_symbols()
    sym_map = load_public_symbol_map()

    refs: dict[str, dict[int, set[str]]] = {
        "f32": {},
        "f64": {},
        "i16": {},
        "i32": {},
    }

    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00["user_modules"][mname]
        seg = int(minfo["seg"])
        length = int(minfo["len"])
        last_reg_imm: dict[str, int] = {}
        pushed_imm: list[int] = []

        for ins in _iter_module_insns(img, seg, length):
            site = f"{seg:04X}:{ins.address:04X}"
            mnem = ins.mnemonic
            op = ins.op_str

            # Track direct memory operands [0xXXXX] for i16
            if mnem in ("mov", "cmp", "add", "sub", "inc", "dec", "test", "and", "or", "xor"):
                for m in re.finditer(r"word ptr \[0x([0-9a-fA-F]{4})\]", op):
                    off = int(m.group(1), 16)
                    if 0x4C00 <= off <= dg_len - 2:
                        refs["i16"].setdefault(off, set()).add(site)

            # Track register immediates: mov bx/ax/si/di, 0xXXXX
            m_mov = re.match(r"(bx|ax|si|di|cx|dx),\s*0x([0-9a-fA-F]+)$", op)
            if mnem == "mov" and m_mov:
                val = int(m_mov.group(2), 16)
                last_reg_imm[m_mov.group(1)] = val
            elif mnem == "mov" and re.match(r"(bx|ax|si|di),\s*", op):
                reg = op.split(",", 1)[0].strip()
                last_reg_imm.pop(reg, None)
            elif mnem == "lea" and op.startswith("bx, "):
                last_reg_imm.pop("bx", None)
            elif mnem == "push":
                m_p = re.match(r"(bx|ax|si|di|cx|dx)$", op)
                if m_p and m_p.group(1) in last_reg_imm:
                    pushed_imm.append(last_reg_imm[m_p.group(1)])
                    if len(pushed_imm) > 4:
                        pushed_imm.pop(0)
            elif mnem == "lcall":
                m_far = re.match(r"0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)", op)
                if m_far:
                    ts, to = int(m_far.group(1), 16), int(m_far.group(2), 16)
                    sname = sym_map.get((ts, to), "")
                    bx = last_reg_imm.get("bx")
                    if sname in F32_OPS and bx is not None and 0x4C00 <= bx <= dg_len - 4:
                        refs["f32"].setdefault(bx, set()).add(site)
                    elif sname in F64_OPS and bx is not None and 0x4C00 <= bx <= dg_len - 8:
                        refs["f64"].setdefault(bx, set()).add(site)
                    elif sname in I16_OPS:
                        cand = bx if (bx is not None and 0x4C00 <= bx <= dg_len - 2) else (pushed_imm[-1] if pushed_imm else None)
                        if cand is not None and 0x4C00 <= cand <= dg_len - 2:
                            refs["i16"].setdefault(cand, set()).add(site)
                    elif sname in I32_OPS:
                        cand = bx if (bx is not None and 0x4C00 <= bx <= dg_len - 4) else (pushed_imm[-1] if pushed_imm else None)
                        if cand is not None and 0x4C00 <= cand <= dg_len - 4:
                            refs["i32"].setdefault(cand, set()).add(site)
                    elif sname in F32_IO_OPS:
                        cand = pushed_imm[-1] if pushed_imm else bx
                        if cand is not None and 0x4C00 <= cand <= dg_len - 4:
                            refs["f32"].setdefault(cand, set()).add(site)
                    if not sname.startswith("__"):
                        pushed_imm.clear()

    def build_section(kind: str, fmt: str) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for off in sorted(refs[kind].keys()):
            raw = struct.unpack_from(fmt, dg, off)[0]
            if kind in ("f32", "f64"):
                val = _safe_float(float(raw))
                val_repr = val if val is not None else str(raw)
            else:
                val_repr = int(raw)
            sites = sorted(refs[kind][off])
            key = f"0x{off:04X}"
            out[key] = {
                "offset": off,
                "offset_hex": key,
                "value": val_repr,
                "raw_hex": dg[off:off + struct.calcsize(fmt)].hex(),
                "is_const_pool": off >= 0x5190,
                "ref_count": len(sites),
                "refs": sites[:16],
            }
        return out

    result = {
        "dgroup_linear": f"0x{DGROUP_LINEAR:05X}",
        "f32": build_section("f32", "<f"),
        "f64": build_section("f64", "<d"),
        "i16": build_section("i16", "<h"),
        "i32": build_section("i32", "<i"),
    }
    result["counts"] = {
        k: len(result[k]) for k in ("f32", "f64", "i16", "i32")
    }
    result["const_pool_counts"] = {
        k: sum(1 for v in result[k].values() if v["is_const_pool"])
        for k in ("f32", "f64", "i16", "i32")
    }
    return result


def export_dgroup_constants(out_path: Path = DGROUP_CONSTANTS_JSON) -> dict[str, Any]:
    data = extract_dgroup_constants()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    data = export_dgroup_constants()
    print(f"Extracted DGROUP constants/refs: total={data['counts']}, "
          f"const_pool={data['const_pool_counts']} -> {DGROUP_CONSTANTS_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
