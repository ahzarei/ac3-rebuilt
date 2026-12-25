"""
Inspect, unpack, and verify Microsoft EXEPACK in AC3.EXE to recover the exact
16-bit code, data segment (DGROUP), and relocation table.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from capstone import CS_ARCH_X86, CS_MODE_16, Cs

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.parse_nb00 import load_nb00_symbols
from tools.paths import get_ac3_exe, get_unpacked_bin

EXPECTED_RELOC_COUNT = 10193
EXPECTED_TARGET_SEGMENTS = {
    0x0000, 0x08E5, 0x13BB, 0x1C33, 0x24A2, 0x24A9, 0x271F, 0x2737, 0x279D
}


def parse_exepack_header(data: bytes) -> dict[str, Any]:
    """Parse MZ and Microsoft EXEPACK stub header from AC3.EXE."""
    (
        magic, cblp, cp, crlc, cparhdr, minalloc, maxalloc,
        ss, sp, csum, ip, cs, lfarlc, ovno
    ) = struct.unpack_from("<2sHHHHHHHHHHHHH", data, 0)
    hdr = cparhdr * 16
    img_end = cp * 512 - (512 - cblp if cblp else 0)
    stub_off = hdr + cs * 16
    rb_pos = data.find(b"RB", stub_off, stub_off + 32)
    if rb_pos == stub_off + 16:
        real_ip, real_cs, mem_start, exepack_size, real_sp, real_ss, dest_len, skip_len = struct.unpack_from(
            "<HHHHHHHH", data, stub_off
        )
        version = 2
    elif rb_pos == stub_off + 14:
        real_ip, real_cs, mem_start, exepack_size, real_sp, real_ss, dest_len = struct.unpack_from(
            "<HHHHHHH", data, stub_off
        )
        skip_len = 1
        version = 1
    else:
        raise ValueError(f"Unsupported or missing EXEPACK header at 0x{stub_off:05X}")
    return {
        "magic": magic.decode("ascii", errors="replace"),
        "hdr": hdr,
        "img_end": img_end,
        "stub_off": stub_off,
        "version": version,
        "real_cs": real_cs,
        "real_ip": real_ip,
        "real_ss": real_ss,
        "real_sp": real_sp,
        "exepack_size": exepack_size,
        "dest_len": dest_len,
        "dest_size": dest_len * 16,
        "skip_len": skip_len,
    }


def parse_exepack_relocations(data: bytes, stub_off: int) -> tuple[list[tuple[int, int]], int]:
    """Decode the 16-bucket EXEPACK relocation table following 'Packed file is corrupt'."""
    corrupt_str = data.find(b"Packed file is corrupt", stub_off)
    if corrupt_str == -1:
        raise ValueError("EXEPACK relocation table marker not found")
    rel_pos = corrupt_str + len(b"Packed file is corrupt")
    relocs: list[tuple[int, int]] = []
    for seg_idx in range(16):
        if rel_pos + 2 > len(data):
            raise ValueError(f"Truncated relocation table at bucket {seg_idx}")
        cnt = struct.unpack_from("<H", data, rel_pos)[0]
        rel_pos += 2
        for _ in range(cnt):
            off = struct.unpack_from("<H", data, rel_pos)[0]
            rel_pos += 2
            relocs.append((seg_idx * 0x1000, off))
    return relocs, rel_pos


def unpack_exepack(data: bytes) -> tuple[bytes, dict[str, Any]]:
    """Unpack backward-RLE EXEPACK payload into raw image bytes."""
    info = parse_exepack_header(data)
    hdr = info["hdr"]
    stub_off = info["stub_off"]
    dest_size = info["dest_size"]

    src_end = stub_off - 1
    while src_end >= hdr and data[src_end] == 0xFF:
        src_end -= 1

    out = bytearray(dest_size)
    si = src_end
    di = dest_size - 1
    while si >= hdr:
        cmd = data[si]
        si -= 1
        is_last = (cmd & 1) != 0
        op = cmd & 0xFE
        count = struct.unpack_from("<H", data, si - 1)[0]
        si -= 2
        if op == 0xB0:  # RLE fill
            fill = data[si]
            si -= 1
            for _ in range(count):
                if di >= 0:
                    out[di] = fill
                di -= 1
        elif op == 0xB2:  # literal copy
            for _ in range(count):
                if di >= 0 and si >= hdr:
                    out[di] = data[si]
                di -= 1
                si -= 1
        else:
            raise ValueError(f"Unknown EXEPACK opcode 0x{cmd:02X} at si=0x{si+3:05X}, di=0x{di:05X}")
        if is_last:
            break

    if si >= hdr and di >= 0:
        rem = min(si - hdr + 1, di + 1)
        out[di - rem + 1:di + 1] = data[si - rem + 1:si + 1]
    return bytes(out), info


def verify_relocations(
    exe_data: bytes,
    unpacked: bytes,
    nb00_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Verify EXEPACK relocation fixups against the unpacked image and NB00 symbols:
      1. Relocation table contains all 10,193 entries and ends exactly at NB00 offset.
      2. Every relocation points inside the unpacked image and targets expected segment bases.
      3. Every NB00 module segment base matches the unpacked image.
      4. Every far `lcall` across 3A.OBJ, 32A.OBJ, and 33A.OBJ resolves to a known NB00 symbol.
    """
    info = parse_exepack_header(exe_data)
    relocs, rel_end = parse_exepack_relocations(exe_data, info["stub_off"])
    nb00_off = exe_data.find(b"NB00")

    target_segs: Counter[int] = Counter()
    oob_count = 0
    for seg, off in relocs:
        addr = seg * 16 + off
        if addr + 2 <= len(unpacked):
            val = struct.unpack_from("<H", unpacked, addr)[0]
            target_segs[val] += 1
        else:
            oob_count += 1

    if nb00_data is None:
        nb00_data = load_nb00_symbols()

    sym_map = {(int(p["seg"]), int(p["off"])): str(p["name"]) for p in nb00_data["publics"]}
    nb00_mod_segs = {int(m["seg"]) for m in nb00_data["modules"]}
    reloc_seg_set = set(target_segs.keys())

    # Resilient scan of all lcall instructions across user modules
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    lcall_total = 0
    unresolved_lcalls: list[str] = []
    skipped_bytes = 0
    for mname in ("3A.OBJ", "32A.OBJ", "33A.OBJ"):
        minfo = nb00_data["user_modules"][mname]
        seg = int(minfo["seg"])
        length = int(minfo["len"])
        code = unpacked[seg * 16:seg * 16 + length]
        pos = 0
        while pos < length:
            progressed = False
            for ins in md.disasm(code[pos:], pos):
                progressed = True
                pos = ins.address + ins.size
                if ins.mnemonic == "lcall":
                    m = re.match(r"0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)", ins.op_str)
                    if m:
                        lcall_total += 1
                        ts, to = int(m.group(1), 16), int(m.group(2), 16)
                        if (ts, to) not in sym_map:
                            unresolved_lcalls.append(f"{seg:04X}:{ins.address:04X} -> {ts:04X}:{to:04X}")
            if not progressed:
                pos += 1
                skipped_bytes += 1

    ok = (
        len(relocs) == EXPECTED_RELOC_COUNT
        and rel_end == nb00_off
        and oob_count == 0
        and reloc_seg_set == EXPECTED_TARGET_SEGMENTS
        and nb00_mod_segs.issubset(reloc_seg_set)
        and len(unresolved_lcalls) == 0
    )
    return {
        "ok": ok,
        "reloc_count": len(relocs),
        "reloc_end_offset": rel_end,
        "reloc_end_hex": f"0x{rel_end:05X}",
        "nb00_offset": nb00_off,
        "nb00_offset_hex": f"0x{nb00_off:05X}",
        "oob_relocs": oob_count,
        "unpacked_size": len(unpacked),
        "target_segments": {f"0x{s:04X}": c for s, c in sorted(target_segs.items())},
        "nb00_module_segments_match": nb00_mod_segs.issubset(reloc_seg_set),
        "lcall_total": lcall_total,
        "unresolved_lcalls": unresolved_lcalls,
        "skipped_padding_bytes": skipped_bytes,
    }


def inspect_exepack(data: bytes, out_bin: Path | None = None) -> bytes:
    """Unpack AC3.EXE, write output image, and print relocation summary."""
    unpacked, info = unpack_exepack(data)
    print(f"EXEPACK v{info['version']}: real_CS:IP={info['real_cs']:04X}:{info['real_ip']:04X}, "
          f"real_SS:SP={info['real_ss']:04X}:{info['real_sp']:04X}, "
          f"dest_size={info['dest_size']} bytes")
    if out_bin is not None:
        out_bin.parent.mkdir(parents=True, exist_ok=True)
        out_bin.write_bytes(unpacked)
        print(f"Wrote unpacked image ({len(unpacked)} bytes) to {out_bin}")
    res = verify_relocations(data, unpacked)
    print(f"Relocations: {res['reloc_count']} (end={res['reloc_end_hex']}, NB00={res['nb00_offset_hex']}), oob={res['oob_relocs']}")
    print(f"Target segments ({len(res['target_segments'])}): {res['target_segments']}")
    print(f"User lcalls: {res['lcall_total']} resolved, {len(res['unresolved_lcalls'])} unresolved, ok={res['ok']}")
    return unpacked


def main() -> int:
    parser = argparse.ArgumentParser(description="Unpack and verify EXEPACK relocations in AC3.EXE")
    parser.add_argument("--ac3-exe", type=Path, default=None, help="Path to AC3.EXE")
    parser.add_argument("--out", type=Path, default=None, help="Output unpacked image path")
    parser.add_argument("--verify-only", action="store_true", help="Verify existing unpacked image without rewriting")
    args = parser.parse_args()

    exe_path = args.ac3_exe if args.ac3_exe is not None else get_ac3_exe()
    out_path = args.out if args.out is not None else get_unpacked_bin()
    exe_data = exe_path.read_bytes()

    if args.verify_only:
        unpacked = out_path.read_bytes()
        res = verify_relocations(exe_data, unpacked)
        print(f"Verify-only: relocs={res['reloc_count']}, end={res['reloc_end_hex']} (NB00={res['nb00_offset_hex']})")
        print(f"Segments ({len(res['target_segments'])}): {res['target_segments']}")
        print(f"lcalls={res['lcall_total']}, unresolved={len(res['unresolved_lcalls'])}, ok={res['ok']}")
        return 0 if res["ok"] else 1

    unpacked = inspect_exepack(exe_data, out_bin=out_path)
    res = verify_relocations(exe_data, unpacked)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
