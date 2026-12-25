"""
Identify static and dynamic QuickBASIC 4.5 arrays in DGROUP (`0x0000..0x4BFF`)
by tracing indexing arithmetic chains across 3A.OBJ, 32A.OBJ, and 33A.OBJ.
Outputs `dgroup_arrays.json`.
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols
from tools.paths import DGROUP_ARRAYS_JSON, get_unpacked_bin

KNOWN_ARRAY_INFO: dict[int, tuple[str, str, int]] = {
    0x10A4: ("H_TBL", "f32", 4),
    0x14DC: ("t_eff", "f32", 4),
    0x26D0: ("t_prev", "f32", 4),
    0x2724: ("T_prev", "f32", 4),
    0x2778: ("t_curr", "f32", 4),
    0x27CC: ("T_curr", "f32", 4),
    0x2820: ("CCT", "f32", 4),
    0x33F0: ("ASQU_HV", "f32", 4),
    0x3444: ("TMPR_HV", "f32", 4),
    0x361A: ("PH", "f32", 4),
}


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


def _sub_for_offset(nb00: dict[str, Any], mname: str, off: int) -> str:
    minfo = nb00["user_modules"][mname]
    if mname == "3A.OBJ" and off < int(minfo["main_end_off"]):
        return "MAIN"
    for s in minfo["subroutines"]:
        if int(s["start_off"]) <= off < int(s["end_off"]):
            return str(s["name"])
    return f"{mname}:{off:04X}"


def extract_arrays(unpacked: bytes | None = None) -> dict[str, Any]:
    img = unpacked if unpacked is not None else get_unpacked_bin().read_bytes()
    nb00 = load_nb00_symbols()

    base_stats: dict[int, dict[str, Any]] = defaultdict(lambda: {
        "shifts": Counter(),
        "row_offsets": set(),
        "subs": set(),
        "refs": [],
        "direct_count": 0,
    })

    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00["user_modules"][mname]
        seg = int(minfo["seg"])
        length = int(minfo["len"])

        # Track per-register index chain: reg -> (shift_count, adds_list)
        chain_shifts: dict[str, int] = {}
        chain_adds: dict[str, list[int]] = {}

        for ins in _iter_module_insns(img, seg, length):
            mnem = ins.mnemonic
            op = ins.op_str
            sub = _sub_for_offset(nb00, mname, ins.address)
            site = f"{seg:04X}:{ins.address:04X}"

            if mnem == "shl":
                m = re.match(r"(ax|bx|cx|dx|si|di),\s*1$", op)
                if m:
                    r = m.group(1)
                    chain_shifts[r] = chain_shifts.get(r, 0) + 1
            elif mnem == "add":
                m = re.match(r"(ax|bx|cx|dx|si|di),\s*0x([0-9a-fA-F]+)$", op)
                if m:
                    r = m.group(1)
                    val = int(m.group(2), 16)
                    if r in chain_shifts and chain_shifts[r] in (1, 2, 3):
                        lst = chain_adds.setdefault(r, [])
                        lst.append(val)
                        # If adding a plausible array base address in 0x0000..0x4BFF
                        if 0x0040 <= val < 0x4C00 and (len(lst) >= 1):
                            # Distinguish base vs row offset: row offset usually < 0x1000 and followed by base
                            pass
            elif mnem == "mov":
                # Commit chain on mov bx, reg (or mov si/di, reg)
                m = re.match(r"(bx|si|di),\s*(ax|cx|dx)$", op)
                if m:
                    src = m.group(2)
                    adds = chain_adds.pop(src, [])
                    sh = chain_shifts.pop(src, 0)
                    if adds:
                        base = adds[-1]
                        if 0x0020 <= base < 0x4C00:
                            st = base_stats[base]
                            st["shifts"][sh] += 1
                            st["subs"].add(sub)
                            if len(adds) >= 2:
                                st["row_offsets"].add(adds[-2])
                            if len(st["refs"]) < 12:
                                st["refs"].append(site)
                else:
                    # Direct immediate array base: mov ax/bx/si/di, 0xXXXX
                    m_imm = re.match(r"(ax|bx|si|di),\s*0x([0-9a-fA-F]+)$", op)
                    if m_imm:
                        r = m_imm.group(1)
                        val = int(m_imm.group(2), 16)
                        chain_shifts.pop(r, None)
                        chain_adds.pop(r, None)
                        if 0x0040 <= val < 0x4C00 and val in KNOWN_ARRAY_INFO:
                            st = base_stats[val]
                            st["direct_count"] += 1
                            st["subs"].add(sub)
                            if len(st["refs"]) < 12:
                                st["refs"].append(site)
                    else:
                        m_dst = re.match(r"(ax|bx|cx|dx|si|di),\s*", op)
                        if m_dst:
                            r = m_dst.group(1)
                            chain_shifts.pop(r, None)
                            chain_adds.pop(r, None)

    # Filter out spurious small row offsets that aren't true array bases
    # Keep all known bases + any base with >= 2 refs or in plausible aligned positions
    candidate_bases = sorted(
        b for b, st in base_stats.items()
        if b in KNOWN_ARRAY_INFO or (b >= 0x0100 and (sum(st["shifts"].values()) >= 2 or st["direct_count"] > 0))
    )

    arrays: list[dict[str, Any]] = []
    for idx, base in enumerate(candidate_bases):
        st = base_stats[base]
        next_base = candidate_bases[idx + 1] if idx + 1 < len(candidate_bases) else 0x4C00
        size_bytes = next_base - base
        if base in KNOWN_ARRAY_INFO:
            name, elem_type, elem_stride = KNOWN_ARRAY_INFO[base]
        else:
            common_sh = st["shifts"].most_common(1)[0][0] if st["shifts"] else 2
            elem_stride = 1 << common_sh if common_sh in (1, 2, 3) else 4
            elem_type = {2: "i16", 4: "f32", 8: "f64"}.get(elem_stride, "f32")
            name = f"ARR_{base:04X}"

        row_offs = sorted(r for r in st["row_offsets"] if 0 < r < 0x2000)
        dims = 2 if row_offs else 1
        row_stride_bytes = None
        if base == 0x2820:
            row_stride_bytes = 0x54
        elif base == 0x361A:
            row_stride_bytes = 0x54
        elif len(row_offs) >= 2:
            diffs = [row_offs[i + 1] - row_offs[i] for i in range(len(row_offs) - 1) if row_offs[i + 1] > row_offs[i]]
            if diffs:
                row_stride_bytes = Counter(diffs).most_common(1)[0][0]

        est_elems = size_bytes // elem_stride if elem_stride else 0
        arrays.append({
            "name": name,
            "base": base,
            "base_hex": f"0x{base:04X}",
            "next_base_hex": f"0x{next_base:04X}",
            "max_size_bytes": size_bytes,
            "dims": dims,
            "elem_type": elem_type,
            "elem_stride": elem_stride,
            "row_stride_bytes": row_stride_bytes,
            "estimated_elements": est_elems,
            "observed_row_offsets": [f"0x{r:X}" for r in row_offs[:40]],
            "subroutines": sorted(st["subs"]),
            "ref_count": sum(st["shifts"].values()) + st["direct_count"],
            "sample_refs": st["refs"],
        })

    return {
        "dgroup_array_region": "0x0000..0x4BFF",
        "array_count": len(arrays),
        "arrays": arrays,
    }


def export_dgroup_arrays(out_path: Path = DGROUP_ARRAYS_JSON) -> dict[str, Any]:
    data = extract_arrays()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    data = export_dgroup_arrays()
    print(f"Identified {data['array_count']} DGROUP arrays -> {DGROUP_ARRAYS_JSON}")
    for a in data["arrays"]:
        print(f"  {a['base_hex']}..{a['next_base_hex']} ({a['max_size_bytes']:5d} B) "
              f"{a['name']:12s} {a['dims']}D {a['elem_type']} refs={a['ref_count']:4d} subs={len(a['subroutines'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
