"""
AC3.EXE MZ / QuickBASIC 4.5 Binary Analyzer
Extracts DOS MZ structure, module segments, string map, and embedded IEEE-754 constants.
"""
import argparse
import struct
import re
from pathlib import Path
from collections import Counter

from tools.paths import get_ac3_exe

AC3_EXE = get_ac3_exe()


def parse_mz_header(data: bytes):
    (
        magic, cblp, cp, crlc, cparhdr, minalloc, maxalloc,
        ss, sp, csum, ip, cs, lfarlc, ovno
    ) = struct.unpack_from("<2sHHHHHHHHHHHHH", data, 0)
    header_size = cparhdr * 16
    image_size = cp * 512 - (512 - cblp if cblp else 0)
    code_size = image_size - header_size

    # Parse relocation table to discover segment boundaries
    relocs = []
    segs = Counter()
    for i in range(crlc):
        off, seg = struct.unpack_from("<HH", data, lfarlc + i * 4)
        relocs.append((seg, off))
        segs[seg] += 1

    # Also read target segment values pointed to by relocations
    target_segs = Counter()
    for seg, off in relocs:
        file_off = header_size + seg * 16 + off
        if file_off + 2 <= len(data):
            val = struct.unpack_from("<H", data, file_off)[0]
            target_segs[val] += 1

    return {
        "magic": magic.decode("ascii", errors="replace"),
        "header_size": header_size,
        "image_size": image_size,
        "code_size": code_size,
        "reloc_count": crlc,
        "entry_cs_ip": (cs, ip),
        "stack_ss_sp": (ss, sp),
        "reloc_segments": sorted(segs.items()),
        "target_segments": sorted(target_segs.items()),
    }


def find_known_constants(data: bytes, header_size: int):
    """Search for well-known metallurgical & heat-transfer IEEE-754 float/double constants."""
    targets = {
        # Andrews Ac1 / Ac3 / Ms
        "723.0 (Ac1 base)": 723.0,
        "910.0 (Ac3 base)": 910.0,
        "539.0 (Ms Andrews)": 539.0,
        "561.0 (Ms Grange/Steven)": 561.0,
        "512.0 (Ms)": 512.0,
        "423.0 (Ms C coeff)": 423.0,
        "474.0 (Ms C coeff)": 474.0,
        "30.4 (Ms Mn coeff)": 30.4,
        "17.7 (Ms Ni coeff)": 17.7,
        "12.1 (Ms Cr coeff)": 12.1,
        "203.0 (Ac3 sqrt C)": 203.0,
        "15.2 (Ac3 Ni)": 15.2,
        "44.7 (Ac3 Si)": 44.7,
        "31.5 (Ac3 Mo)": 31.5,
        "29.1 (Ac1 Si)": 29.1,
        "16.9 (Ac1 Cr)": 16.9,
        "10.7 (Ac1 Mn)": 10.7,
        # Koistinen-Marburger
        "0.011 (KM alpha)": 0.011,
        # Kirkaldy / Maynier / Blondeau / Hollomon-Jaffe
        "127.0 (Maynier HV M)": 127.0,
        "949.0 (Maynier HV M C)": 949.0,
        "323.0 (Maynier HV B)": 323.0,
        "185.0 (Maynier HV B C)": 185.0,
        "42.0 (Maynier HV FP)": 42.0,
        "223.0 (Maynier HV FP C)": 223.0,
        "20.0 (Hollomon-Jaffe C)": 20.0,
        "1.25 (Time step ratio)": 1.25,
        "0.23884 (cal/W conv)": 0.23884,
        "4.1868 (J/cal)": 4.1868,
        "7.85 (steel density)": 7.85,
        "7.86 (steel density)": 7.86,
        "7.87 (steel density)": 7.87,
        "830.0 (Bs base)": 830.0,
        "656.0 (Bs Kirkaldy)": 656.0,
        "59.0 (Kirkaldy)": 59.0,
        "1.987 (R gas cal)": 1.987,
        "8.314 (R gas J)": 8.314,
    }
    body = data[header_size:]
    hits = {}
    for name, val in targets.items():
        f32 = struct.pack("<f", val)
        f64 = struct.pack("<d", val)
        p32 = [m.start() + header_size for m in re.finditer(re.escape(f32), body)]
        p64 = [m.start() + header_size for m in re.finditer(re.escape(f64), body)]
        if p32 or p64:
            hits[name] = {"f32": [hex(x) for x in p32[:5]], "f64": [hex(x) for x in p64[:5]]}
    return hits


def dump_float_clusters(data: bytes, start: int, end: int, min_run: int = 6):
    """Find contiguous arrays of reasonable IEEE-754 32-bit floats (e.g. lookup tables)."""
    clusters = []
    i = start
    while i + 4 <= end:
        vals = []
        j = i
        while j + 4 <= end:
            v = struct.unpack_from("<f", data, j)[0]
            # Reasonable non-denormal float in physical range
            if v != 0.0 and (1e-5 <= abs(v) <= 1e5) and not (v != v):
                vals.append(round(v, 6))
                j += 4
            elif v == 0.0 and len(vals) > 0:
                vals.append(0.0)
                j += 4
            else:
                break
        non_zero = sum(1 for x in vals if x != 0.0)
        if non_zero >= min_run:
            clusters.append((i, len(vals), vals[:20]))
            i = j
        else:
            i += 4
    return clusters


def main():
    parser = argparse.ArgumentParser(description="Analyze AC3.EXE MZ header and constants")
    parser.add_argument("--ac3-exe", type=Path, default=None, help="Path to AC3.EXE")
    args = parser.parse_args()
    data = get_ac3_exe(args.ac3_exe.parent if args.ac3_exe else None).read_bytes() if args.ac3_exe is None else args.ac3_exe.read_bytes()
    info = parse_mz_header(data)
    print("=== MZ HEADER ===")
    for k, v in info.items():
        if k not in ("reloc_segments", "target_segments"):
            print(f"  {k}: {v}")
    print(f"  Unique target segments ({len(info['target_segments'])}):")
    for seg, cnt in info["target_segments"]:
        off = info["header_size"] + seg * 16
        print(f"    seg=0x{seg:04X} (file 0x{off:05X}) : {cnt} refs")

    print("\n=== KNOWN METALLURGICAL CONSTANTS FOUND IN AC3.EXE ===")
    hits = find_known_constants(data, info["header_size"])
    for name, locs in hits.items():
        print(f"  {name:30s} -> f32={locs['f32']}  f64={locs['f64']}")

    # Inspect the last ~64KB (DGROUP in QuickBASIC is at the end of the image)
    dgroup_start = max(info["header_size"], info["image_size"] - 65536)
    print(f"\n=== FLOAT CLUSTERS IN DGROUP (0x{dgroup_start:05X}..0x{info['image_size']:05X}) ===")
    clusters = dump_float_clusters(data, dgroup_start, info["image_size"], min_run=8)
    print(f"  Found {len(clusters)} clusters:")
    for off, length, sample in clusters[:25]:
        print(f"    0x{off:05X} (len={length:3d}): {sample[:10]}")


if __name__ == "__main__":
    main()
