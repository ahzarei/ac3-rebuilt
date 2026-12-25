"""
Generate all 5 annotated pseudo-BASIC disassembly files under `tools/decompiled/`:
  - T016: 3A_subs.txt      (all 19 public SUB/FUNCTIONs of 3A.OBJ, 0000:7061..8E46)
  - T017: 3A_main.txt      (3A.OBJ MAIN, 0000:0000..7061)
  - T018: 32A_all.txt      (all 13 public SUB/FUNCTIONs of 32A.OBJ, 08E5:0052..AD52)
  - T019: 33A_jarea3.txt   (JAREA3, 13BB:0052..4953)
  - T020: 33A_prgst7hd.txt (ALL of PRGST7HD, 13BB:4953..8780)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.disasm_qb import decompile_range_text, reload_metadata_caches
from tools.parse_nb00 import load_nb00_symbols
from tools.paths import DECOMPILED_DIR, get_unpacked_bin


def generate_all(out_dir: Path = DECOMPILED_DIR) -> dict[str, int]:
    reload_metadata_caches()
    out_dir.mkdir(parents=True, exist_ok=True)
    img = get_unpacked_bin().read_bytes()
    nb00 = load_nb00_symbols()
    sizes: dict[str, int] = {}

    # T016: 3A.OBJ 19 public subroutines
    mod_3a = nb00["user_modules"]["3A.OBJ"]
    parts_3a_subs = [
        f"# 3A.OBJ Public Subroutines (seg 0x0000, 19 routines, 0000:{mod_3a['main_end_off']:04X}..{mod_3a['len']:04X})\n"
    ]
    for s in mod_3a["subroutines"]:
        parts_3a_subs.append(
            decompile_range_text(0x0000, int(s["start_off"]), int(s["end_off"]), title=str(s["name"]), img=img)
        )
    p = out_dir / "3A_subs.txt"
    txt = "\n".join(parts_3a_subs)
    p.write_text(txt, encoding="utf-8")
    sizes[p.name] = len(txt.splitlines())

    # T017: 3A.OBJ MAIN
    p = out_dir / "3A_main.txt"
    txt = "# 3A.OBJ MAIN (seg 0x0000:0000..7061)\n\n" + decompile_range_text(
        0x0000, 0x0000, int(mod_3a["main_end_off"]), title="MAIN", img=img
    )
    p.write_text(txt, encoding="utf-8")
    sizes[p.name] = len(txt.splitlines())

    # T018: 32A.OBJ all 13 public subroutines
    mod_32a = nb00["user_modules"]["32A.OBJ"]
    parts_32a = [
        f"# 32A.OBJ Public Subroutines (seg 0x08E5, 13 routines, 08E5:0052..{mod_32a['len']:04X})\n"
    ]
    for s in mod_32a["subroutines"]:
        parts_32a.append(
            decompile_range_text(0x08E5, int(s["start_off"]), int(s["end_off"]), title=str(s["name"]), img=img)
        )
    p = out_dir / "32A_all.txt"
    txt = "\n".join(parts_32a)
    p.write_text(txt, encoding="utf-8")
    sizes[p.name] = len(txt.splitlines())

    # T019: 33A.OBJ JAREA3
    mod_33a = nb00["user_modules"]["33A.OBJ"]
    jarea3_sub = next(s for s in mod_33a["subroutines"] if s["name"] == "JAREA3")
    p = out_dir / "33A_jarea3.txt"
    txt = "# 33A.OBJ JAREA3 (13BB:0052..4953)\n\n" + decompile_range_text(
        0x13BB, int(jarea3_sub["start_off"]), int(jarea3_sub["end_off"]), title="JAREA3", img=img
    )
    p.write_text(txt, encoding="utf-8")
    sizes[p.name] = len(txt.splitlines())

    # T020: 33A.OBJ PRGST7HD (full: prologue 4953..4FF0 + core 4FF0..7040 + tail 7040..8780)
    prgst_sub = next(s for s in mod_33a["subroutines"] if s["name"] == "PRGST7HD")
    p = out_dir / "33A_prgst7hd.txt"
    txt = "\n".join([
        "# 33A.OBJ PRGST7HD FULL (13BB:4953..8780 — prologue + core + tail)\n",
        decompile_range_text(0x13BB, int(prgst_sub["start_off"]), 0x4FF0, title="PRGST7HD [PROLOGUE]", img=img),
        decompile_range_text(0x13BB, 0x4FF0, 0x7040, title="PRGST7HD [CORE HARDNESS/TEMPERING]", img=img),
        decompile_range_text(0x13BB, 0x7040, int(prgst_sub["end_off"]), title="PRGST7HD [TAIL]", img=img),
    ])
    p.write_text(txt, encoding="utf-8")
    sizes[p.name] = len(txt.splitlines())

    return sizes


def main() -> int:
    sizes = generate_all()
    print(f"Generated {len(sizes)} annotated disassembly files in {DECOMPILED_DIR}:")
    for fname, nlines in sizes.items():
        print(f"  {fname:20s}: {nlines:6d} lines")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
