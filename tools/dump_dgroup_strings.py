"""
Decode QuickBASIC 4.5 string descriptors `(len:u16, ptr:u16)` and raw ASCII
string literals across DGROUP (`0x0000..0x86F0`) into `dgroup_strings.json`.
"""
from __future__ import annotations

import json
import re
import struct
import sys
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols
from tools.paths import DGROUP_STRINGS_JSON, get_unpacked_bin

DGROUP_LINEAR = 0x279D0


def _is_printable_ascii(bs: bytes) -> bool:
    return all(32 <= b < 127 for b in bs)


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


def extract_dgroup_strings(unpacked: bytes | None = None) -> dict[str, Any]:
    """Scan DGROUP for string descriptors and raw printable literals."""
    img = unpacked if unpacked is not None else get_unpacked_bin().read_bytes()
    dg = img[DGROUP_LINEAR:]
    dg_len = len(dg)

    nb00 = load_nb00_symbols()
    # Collect DGROUP offsets referenced as immediates in code (mov reg, 0xXXXX / push 0xXXXX)
    imm_refs: dict[int, list[str]] = {}
    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00["user_modules"][mname]
        seg = int(minfo["seg"])
        length = int(minfo["len"])
        for ins in _iter_module_insns(img, seg, length):
            if ins.mnemonic in ("mov", "push", "lea"):
                for m in re.finditer(r"\b0x([4-8][0-9a-fA-F]{3})\b", ins.op_str):
                    off = int(m.group(1), 16)
                    if 0x4C00 <= off < dg_len - 4:
                        lst = imm_refs.setdefault(off, [])
                        if len(lst) < 8:
                            lst.append(f"{seg:04X}:{ins.address:04X}")

    descriptors: dict[str, dict[str, Any]] = {}
    covered = bytearray(dg_len)

    # Pass 1: inline string descriptors (ptr == off + 4) — QuickBASIC literal pool
    for off in range(0x5000, dg_len - 4, 1):
        ln, ptr = struct.unpack_from("<HH", dg, off)
        if 1 <= ln <= 255 and ptr == off + 4 and ptr + ln <= dg_len:
            raw = dg[ptr:ptr + ln]
            if _is_printable_ascii(raw):
                key = f"0x{off:04X}"
                descriptors[key] = {
                    "offset": off,
                    "offset_hex": key,
                    "length": ln,
                    "ptr": ptr,
                    "ptr_hex": f"0x{ptr:04X}",
                    "text": raw.decode("ascii"),
                    "inline": True,
                    "refs": imm_refs.get(off, []),
                }
                for k in range(off, ptr + ln):
                    covered[k] = 1

    # Pass 2: non-inline string descriptors explicitly referenced by code or aligned in 0x4C00..0x7B00
    for off in range(0x4C00, dg_len - 4, 2):
        key = f"0x{off:04X}"
        if key in descriptors or covered[off]:
            continue
        ln, ptr = struct.unpack_from("<HH", dg, off)
        if 1 <= ln <= 255 and 0x5000 <= ptr <= dg_len - ln:
            raw = dg[ptr:ptr + ln]
            if _is_printable_ascii(raw) and (off in imm_refs or (ln >= 2 and (ptr + ln < dg_len and dg[ptr + ln] == 0))):
                # Verify ptr is not strictly in the middle of an inline descriptor's text unless explicitly ref'd
                if not covered[ptr] or off in imm_refs:
                    descriptors[key] = {
                        "offset": off,
                        "offset_hex": key,
                        "length": ln,
                        "ptr": ptr,
                        "ptr_hex": f"0x{ptr:04X}",
                        "text": raw.decode("ascii"),
                        "inline": False,
                        "refs": imm_refs.get(off, []),
                    }
                    if not covered[ptr]:
                        for k in range(ptr, ptr + ln):
                            covered[k] = 1

    # Pass 3: raw ASCII string runs (len >= 4) not covered by descriptors
    raw_strings: list[dict[str, Any]] = []
    i = 0x5000
    while i < dg_len:
        if not covered[i] and 32 <= dg[i] < 127:
            j = i
            while j < dg_len and not covered[j] and 32 <= dg[j] < 127:
                j += 1
            if j - i >= 4:
                raw_strings.append({
                    "offset": i,
                    "offset_hex": f"0x{i:04X}",
                    "length": j - i,
                    "text": dg[i:j].decode("ascii"),
                })
            i = j
        else:
            i += 1

    return {
        "dgroup_linear": f"0x{DGROUP_LINEAR:05X}",
        "dgroup_size": dg_len,
        "descriptor_count": len(descriptors),
        "inline_descriptor_count": sum(1 for v in descriptors.values() if v["inline"]),
        "raw_string_count": len(raw_strings),
        "descriptors": dict(sorted(descriptors.items(), key=lambda kv: kv[1]["offset"])),
        "raw_strings": raw_strings,
    }


def export_dgroup_strings(out_path: Path = DGROUP_STRINGS_JSON) -> dict[str, Any]:
    data = extract_dgroup_strings()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def main() -> int:
    data = export_dgroup_strings()
    print(f"Extracted {data['descriptor_count']} string descriptors "
          f"({data['inline_descriptor_count']} inline) and {data['raw_string_count']} raw strings "
          f"-> {DGROUP_STRINGS_JSON}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
