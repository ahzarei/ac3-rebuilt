"""
Parse Microsoft CodeView NB00 debug information embedded in AC3.EXE overlay (29,316 bytes).
Extracts all .OBJ modules, public SUB/FUNCTION names, libraries, symbols, types,
and source lines (if present) into a structured JSON database (`nb00_symbols.json`).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.paths import NB00_SYMBOLS_JSON, get_ac3_exe

SST_NAMES = {
    0x101: "sstModule",
    0x102: "sstPublics",
    0x103: "sstTypes",
    0x104: "sstSymbols",
    0x105: "sstSrcLines",
    0x106: "sstLibraries",
}

USER_MODULE_NAMES = ("3A.OBJ", "32A.OBJ", "33A.OBJ")


def _parse_symbols_blob(ov: bytes, lfo: int, cb: int, imod: int) -> list[dict[str, Any]]:
    p = lfo
    end = lfo + cb
    syms: list[dict[str, Any]] = []
    while p + 2 <= end:
        rec_len = ov[p]
        if rec_len == 0 or p + 1 + rec_len > end:
            break
        rec_type = ov[p + 1]
        body = ov[p + 2:p + 1 + rec_len]
        p += 1 + rec_len
        if rec_type == 0x04 and len(body) >= 14:
            off, typ, plen = struct.unpack_from("<HHH", body, 0)
            nlen = body[13]
            name = body[14:14 + nlen].decode("ascii", errors="replace")
            syms.append({"imod": imod, "kind": "S_PROC", "off": off, "type": typ, "len": plen, "name": name})
        elif rec_type == 0x01 and len(body) >= 5:
            off, typ = struct.unpack_from("<hH", body, 0)
            nlen = body[4]
            name = body[5:5 + nlen].decode("ascii", errors="replace")
            syms.append({"imod": imod, "kind": "S_BPREL16", "off": off, "type": typ, "name": name})
        elif rec_type == 0x05 and len(body) >= 7:
            off, seg, typ = struct.unpack_from("<HHH", body, 0)
            nlen = body[6]
            name = body[7:7 + nlen].decode("ascii", errors="replace")
            syms.append({"imod": imod, "kind": "S_STATIC", "seg": seg, "off": off, "type": typ, "name": name})
        elif rec_type == 0x0B and len(body) >= 4:
            off = struct.unpack_from("<H", body, 0)[0]
            nlen = body[3]
            name = body[4:4 + nlen].decode("ascii", errors="replace")
            syms.append({"imod": imod, "kind": "S_LABEL", "off": off, "name": name})
        else:
            txt = "".join(chr(b) if 32 <= b < 127 else "." for b in body)
            syms.append({"imod": imod, "kind": f"REC_0x{rec_type:02X}", "raw_text": txt})
    return syms


def _parse_libraries_blob(ov: bytes, lfo: int, cb: int) -> list[str]:
    p = lfo
    end = lfo + cb
    libs: list[str] = []
    while p < end:
        nlen = ov[p]
        p += 1
        if nlen == 0 or p + nlen > end:
            break
        libs.append(ov[p:p + nlen].decode("ascii", errors="replace"))
        p += nlen
    return libs


def parse_nb00(data: bytes) -> dict[str, Any]:
    """Parse NB00 CodeView debug overlay from AC3.EXE bytes into a structured dict."""
    nb_off = data.find(b"NB00")
    if nb_off == -1:
        raise ValueError("NB00 signature not found in binary")
    ov = data[nb_off:]
    lfo_dir = struct.unpack_from("<I", ov, 4)[0]
    if lfo_dir >= len(ov):
        raise ValueError(f"NB00 directory offset 0x{lfo_dir:X} out of bounds ({len(ov)})")

    c_dir = struct.unpack_from("<H", ov, lfo_dir)[0]
    pos = lfo_dir + 2
    entries: list[tuple[int, int, int, int]] = []
    sst_counts: Counter[str] = Counter()
    for _ in range(c_dir):
        sst, imod, lfo, cb = struct.unpack_from("<HHIH", ov, pos)
        pos += 10
        entries.append((sst, imod, lfo, cb))
        sst_counts[SST_NAMES.get(sst, f"0x{sst:03X}")] += 1

    modules: list[dict[str, Any]] = []
    publics: list[dict[str, Any]] = []
    libraries: list[str] = []
    symbols: list[dict[str, Any]] = []
    types: list[dict[str, Any]] = []
    src_lines: list[dict[str, Any]] = []

    for sst, imod, lfo, cb in entries:
        if sst == 0x101:  # sstModule
            raw = ov[lfo:lfo + cb]
            cs_base, cs_off, cs_len, ovl, ilib, cseg = struct.unpack_from("<HHHHHH", raw, 0)
            nlen = raw[14] if len(raw) > 14 else 0
            name = raw[15:15 + nlen].decode("ascii", errors="replace")
            lin_start = cs_base * 16 + cs_off
            modules.append({
                "imod": imod,
                "seg": cs_base,
                "off": cs_off,
                "len": cs_len,
                "ovl": ovl,
                "ilib": ilib,
                "cseg": cseg,
                "name": name,
                "linear_start": lin_start,
                "linear_end": lin_start + cs_len,
            })
        elif sst == 0x102:  # sstPublics
            p = lfo
            end = lfo + cb
            while p + 7 <= end:
                off, seg, typ = struct.unpack_from("<HHH", ov, p)
                p += 6
                nlen = ov[p]
                p += 1
                name = ov[p:p + nlen].decode("ascii", errors="replace")
                p += nlen
                publics.append({
                    "imod": imod,
                    "seg": seg,
                    "off": off,
                    "type": typ,
                    "name": name,
                    "linear": seg * 16 + off,
                })
        elif sst == 0x103:  # sstTypes
            types.append({"imod": imod, "lfo": lfo, "cb": cb})
        elif sst == 0x104:  # sstSymbols
            symbols.extend(_parse_symbols_blob(ov, lfo, cb, imod))
        elif sst == 0x105:  # sstSrcLines
            src_lines.append({"imod": imod, "lfo": lfo, "cb": cb})
        elif sst == 0x106:  # sstLibraries
            libraries.extend(_parse_libraries_blob(ov, lfo, cb))

    # Build exact [start_off, end_off) ranges for the 3 user modules
    user_modules: dict[str, Any] = {}
    mod_by_name = {m["name"]: m for m in modules}
    for mname in USER_MODULE_NAMES:
        mod = mod_by_name.get(mname)
        if mod is None:
            continue
        mod_pubs = sorted(
            [p for p in publics if p["imod"] == mod["imod"]],
            key=lambda x: x["off"],
        )
        subroutines: list[dict[str, Any]] = []
        for idx, pub in enumerate(mod_pubs):
            end_off = mod_pubs[idx + 1]["off"] if idx + 1 < len(mod_pubs) else mod["len"]
            subroutines.append({
                "name": pub["name"],
                "seg": pub["seg"],
                "start_off": pub["off"],
                "end_off": end_off,
                "len": end_off - pub["off"],
                "addr": f"{pub['seg']:04X}:{pub['off']:04X}",
                "range": f"{pub['seg']:04X}:{pub['off']:04X}..{end_off:04X}",
            })
        user_modules[mname] = {
            "imod": mod["imod"],
            "seg": mod["seg"],
            "seg_hex": f"0x{mod['seg']:04X}",
            "len": mod["len"],
            "main_end_off": mod_pubs[0]["off"] if (mname == "3A.OBJ" and mod_pubs) else None,
            "subroutines": subroutines,
        }

    return {
        "nb00_file_offset": nb_off,
        "nb00_file_offset_hex": f"0x{nb_off:05X}",
        "overlay_size": len(ov),
        "lfo_dir": lfo_dir,
        "c_dir": c_dir,
        "sst_counts": dict(sst_counts),
        "modules": modules,
        "publics": publics,
        "libraries": libraries,
        "symbols": symbols,
        "types": types,
        "src_lines": src_lines,
        "user_modules": user_modules,
    }


def export_nb00_json(
    ac3_exe: Path | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Parse AC3.EXE NB00 info and write `nb00_symbols.json`."""
    exe_path = Path(ac3_exe) if ac3_exe is not None else get_ac3_exe()
    dest = Path(out_path) if out_path is not None else NB00_SYMBOLS_JSON
    parsed = parse_nb00(exe_path.read_bytes())
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(parsed, indent=2), encoding="utf-8")
    return parsed


def load_nb00_symbols(json_path: Path | None = None) -> dict[str, Any]:
    """Load structured NB00 symbols from JSON (generating if missing)."""
    src = Path(json_path) if json_path is not None else NB00_SYMBOLS_JSON
    if src.is_file():
        return json.loads(src.read_text(encoding="utf-8"))
    return export_nb00_json(out_path=src)


def load_public_symbol_map(json_path: Path | None = None) -> dict[tuple[int, int], str]:
    """Return {(seg, off): name} mapping for all NB00 public symbols."""
    db = load_nb00_symbols(json_path)
    return {(int(p["seg"]), int(p["off"])): str(p["name"]) for p in db["publics"]}


def main() -> int:
    parser = argparse.ArgumentParser(description="Export CodeView NB00 symbols from AC3.EXE to JSON")
    parser.add_argument("--ac3-exe", type=Path, default=None, help="Path to AC3.EXE")
    parser.add_argument("--out", type=Path, default=NB00_SYMBOLS_JSON, help="Output JSON path")
    parser.add_argument("--quiet", action="store_true", help="Suppress detailed printout")
    args = parser.parse_args()

    parsed = export_nb00_json(ac3_exe=args.ac3_exe, out_path=args.out)
    if not args.quiet:
        print(f"NB00 at {parsed['nb00_file_offset_hex']} ({parsed['overlay_size']} B), "
              f"dirs={parsed['c_dir']}, sst={parsed['sst_counts']}")
        print(f"Exported {len(parsed['modules'])} modules, {len(parsed['publics'])} publics, "
              f"{len(parsed['libraries'])} libs, {len(parsed['symbols'])} symbols -> {args.out}")
        for mname, info in parsed["user_modules"].items():
            print(f"  {mname} (seg {info['seg_hex']}, {info['len']} B): {len(info['subroutines'])} publics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
