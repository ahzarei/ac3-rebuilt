"""
QuickBASIC 4.5 Symbolic Disassembler & FPU/Integer/String Decompiler for AC3.EXE.

Upgraded features (Phase 1, T008–T013):
  - Resilient Capstone x86-16 disassembly (never aborts on embedded padding bytes)
  - Resolves all NB00 public symbols (far `lcall` and near `call`), compiler thunks
    (`0000:0033` = STR_ASSIGN/B$SASS, `0000:0041` = STR_CONCAT/B$SCAT)
  - Loads `dgroup_map.json` & `dgroup_strings.json` for global names & string literals
  - Decodes IEEE-754 FPU stack expressions (`f32`/`f64`), `I2`/`I4` integer ops,
    QuickBASIC string ops, file/console I/O (`PRINT USING`, `INPUT#`, `OPEN`),
    `GOSUB`/`RETURN`/`ON ERROR`/`RESUME`, and `FOR`/`NEXT` loop intrinsics
  - Tracks `[bp - off]` local slots and `[bp + off]` call-by-reference parameters
  - Recovers basic-block labels (`L_XXXX:`) and branch conditions (`IF (a < b) GOTO L_XXXX`)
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

from tools.parse_nb00 import load_public_symbol_map
from tools.paths import (
    DGROUP_MAP_JSON,
    DGROUP_STRINGS_JSON,
    get_ac3_exe,
    get_unpacked_bin,
)

DGROUP_LINEAR = 0x279D0

# Default built-in names (merged with dgroup_map.json when available)
KNOWN_VARS: dict[int, str] = {
    0x4C96: "QUEN_TEMP",
    0x4C9A: "END_QUENCH_TEMP",
    0x4C9E: "AMB_TEMP",
    0x4CA6: "Ac1",
    0x4CAA: "Ac3",
    0x4CB2: "FLG_P",
    0x4CB6: "AUS_TEMP",
    0x4CBA: "Bn_temp",
    0x4CBE: "Bs",
    0x4CC2: "tb_nose",
    0x4CC6: "Jb_t",
    0x4CCA: "Jb_T",
    0x4CCE: "FLG_B",
    0x4CD2: "C_cur",
    0x4CD6: "C",
    0x4CDA: "Cr",
    0x4CDE: "Cu",
    0x4CE2: "tc_nose",
    0x4CEA: "Tc_nose",
    0x4CF6: "log_slope",
    0x4CFA: "FLG_JB1",
    0x4D06: "X_t",
    0x4D0A: "X_T",
    0x4D12: "tf_nose",
    0x4D16: "Tf_nose",
    0x4D20: "Mn",
    0x4D24: "Mo",
    0x4D28: "Ms",
    0x4D2C: "Mf",
    0x4D30: "Ni",
    0x4D34: "Tp_nose",
    0x4D38: "tp_nose",
    0x4D3C: "Si",
    0x4D40: "Y_t",
    0x4D44: "Y_T",
    0x4D48: "AUS_TIME",
    0x4D50: "T_jb1",
    0x4D54: "LN10",
    0x4D60: "DIAM",
    0x4D64: "V",
    0x4D7A: "PCT",
    0x4D7E: "t_jb1",
    0x4D82: "TEMPER_FACTOR",
    0x4D8A: "CARB_SCALE_MAX",
    0x4DB0: "dT_dt",
    0x4DC6: "C_SURFACE",
    0x4DCA: "CASE_DEPTH",
    0x4DD8: "IS_METRIC_LEN",
    0x4DDA: "IS_CELSIUS",
    0x4DE2: "TMPR_TEMP",
    0x4DE6: "TMPR_TIME",
    0x4DEE: "Jp_t",
    0x4DF2: "Jp_T",
    0x4DF6: "ERROR_ABORT_FLAG",
    0x4DFE: "ACCURACY_MODE",
    0x4E00: "CARBON_MODE",
    0x4E08: "GS",
    0x4E0C: "P_PHOSPHORUS",
    0x4E16: "AGIT",
    0x4E1A: "HRD_SCALE_MAX1",
    0x4E1E: "HARDNESS_SCALE",
    0x4E36: "HRD_SCALE_MAX2",
    0x4E4A: "GEOM_FLAG",
    0x4E50: "QUENCH_SOURCE",
    0x4E56: "BATCH_MODE",
    0x4EC4: "Al_W",
}

CCT_ROW_NAMES = {
    1: "Ac1", 2: "Ac3", 3: "Ms", 4: "Mf", 5: "Tf", 6: "Tp", 7: "Tc",
    8: "Bs", 9: "Bn", 10: "tf", 11: "tp", 12: "tc", 13: "tb",
}

PH_ROW_NAMES = {
    1: "FERR", 2: "PEARL", 3: "FE3C", 4: "BAIN", 5: "MART", 6: "AUST",
}

ARR_1D_NAMES: dict[int, str] = {
    0x10A4: "H_TBL",
    0x14DC: "t_eff",
    0x26D0: "t_prev",
    0x2724: "T_prev",
    0x2778: "t_curr",
    0x27CC: "T_curr",
    0x33F0: "ASQU_HV",
    0x3444: "TMPR_HV",
}

NEAR_THUNKS: dict[tuple[int, int], str] = {
    (0x0000, 0x0033): "STR_ASSIGN(B$SASS)",
    (0x0000, 0x0041): "STR_CONCAT(B$SCAT)",
}

# Branch condition mappings from signed/unsigned comparison
SIGNED_COND = {
    "je": "==", "jz": "==",
    "jne": "!=", "jnz": "!=",
    "jl": "<", "jnge": "<",
    "jle": "<=", "jng": "<=",
    "jg": ">", "jnle": ">",
    "jge": ">=", "jnl": ">=",
    "js": "<0?", "jns": ">=0?",
}
UNSIGNED_COND = {
    "je": "==", "jz": "==",
    "jne": "!=", "jnz": "!=",
    "jb": "<", "jc": "<", "jnae": "<",
    "jbe": "<=", "jna": "<=",
    "ja": ">", "jnbe": ">",
    "jae": ">=", "jnc": ">=", "jnb": ">=",
}

# Module-level cached metadata
_CACHED_SYMS: dict[tuple[int, int], str] | None = None
_CACHED_VARS: dict[int, str] | None = None
_CACHED_ARRAYS: dict[int, str] | None = None
_CACHED_STRINGS: dict[int, str] | None = None


def _get_vars_and_arrays() -> tuple[dict[int, str], dict[int, str]]:
    global _CACHED_VARS, _CACHED_ARRAYS
    if _CACHED_VARS is not None and _CACHED_ARRAYS is not None:
        return _CACHED_VARS, _CACHED_ARRAYS
    vmap = dict(KNOWN_VARS)
    amap = dict(ARR_1D_NAMES)
    if DGROUP_MAP_JSON.is_file():
        try:
            data = json.loads(DGROUP_MAP_JSON.read_text(encoding="utf-8"))
            for k, entry in data.get("scalars", {}).items():
                off = int(k, 16)
                vmap[off] = str(entry["name"])
            for k, entry in data.get("arrays", {}).items():
                off = int(k, 16)
                amap[off] = str(entry["name"])
        except Exception:
            pass
    _CACHED_VARS, _CACHED_ARRAYS = vmap, amap
    return vmap, amap


def _get_strings() -> dict[int, str]:
    global _CACHED_STRINGS
    if _CACHED_STRINGS is not None:
        return _CACHED_STRINGS
    smap: dict[int, str] = {}
    if DGROUP_STRINGS_JSON.is_file():
        try:
            data = json.loads(DGROUP_STRINGS_JSON.read_text(encoding="utf-8"))
            for k, entry in data.get("descriptors", {}).items():
                smap[int(k, 16)] = str(entry["text"])
        except Exception:
            pass
    _CACHED_STRINGS = smap
    return smap


def reload_metadata_caches() -> None:
    global _CACHED_SYMS, _CACHED_VARS, _CACHED_ARRAYS, _CACHED_STRINGS
    _CACHED_SYMS = None
    _CACHED_VARS = None
    _CACHED_ARRAYS = None
    _CACHED_STRINGS = None


def load_symbols() -> dict[tuple[int, int], str]:
    global _CACHED_SYMS
    if _CACHED_SYMS is not None:
        return _CACHED_SYMS
    _CACHED_SYMS = load_public_symbol_map()
    return _CACHED_SYMS


def read_f32(img: bytes, ds_off: int) -> float | None:
    lin = DGROUP_LINEAR + ds_off
    if 0x2A000 <= lin <= len(img) - 4:
        val = struct.unpack_from("<f", img, lin)[0]
        if val == 0.0 or (1e-12 <= abs(val) <= 1e12 and val == val):
            return val
    return None


def read_f64(img: bytes, ds_off: int) -> float | None:
    lin = DGROUP_LINEAR + ds_off
    if 0x2A000 <= lin <= len(img) - 8:
        val = struct.unpack_from("<d", img, lin)[0]
        if val == 0.0 or (1e-15 <= abs(val) <= 1e15 and val == val):
            return val
    return None


def resolve_array_expr(adds: list[int]) -> str | None:
    if not adds:
        return None
    _, amap = _get_vars_and_arrays()
    base = adds[-1]
    row_off = adds[-2] if len(adds) >= 2 else 0
    if base == 0x2820:
        row = row_off // 0x54
        rname = CCT_ROW_NAMES.get(row, f"r{row}")
        return f"CCT[{rname}]"
    if base == 0x361A:
        row = row_off // 0x54
        rname = PH_ROW_NAMES.get(row, f"r{row}")
        return f"PH[{rname}]"
    if base in amap:
        return f"{amap[base]}[n]"
    return f"ARR_{base:04X}(+0x{row_off:X})"


def _fmt_str_or_var(off: int) -> str | None:
    smap = _get_strings()
    if off in smap:
        txt = smap[off]
        if len(txt) > 56:
            txt = txt[:53] + "..."
        return f'"{txt}"'
    vmap, _ = _get_vars_and_arrays()
    if off in vmap:
        return vmap[off]
    return None


def _parse_bp_disp(op_str: str, sign_filter: str | None = None) -> list[tuple[str, int]]:
    out: list[tuple[str, int]] = []
    for m in re.finditer(r"\[bp ([+-]) (0x[0-9a-fA-F]+|\d+)\]", op_str):
        sign = m.group(1)
        if sign_filter and sign != sign_filter:
            continue
        val = int(m.group(2), 0)
        out.append((sign, val))
    return out


def fmt_operand(
    img: bytes,
    bx_expr: str,
    is_double: bool = False,
    param_map: dict[str, str] | None = None,
) -> str:
    if param_map and bx_expr in param_map:
        return param_map[bx_expr]
    bp_hits = _parse_bp_disp(bx_expr)
    if bp_hits:
        sign, val = bp_hits[0]
        key = f"bp{sign}{val:X}"
        prefix = "*" if bx_expr.startswith("*") else ""
        if param_map and key in param_map:
            return f"{prefix}{param_map[key]}"
        return f"{prefix}loc_{val:02X}" if sign == "-" else f"{prefix}arg_{val:02X}"
    if bx_expr.startswith("0x"):
        off = int(bx_expr, 16)
        vmap, amap = _get_vars_and_arrays()
        if off in vmap:
            return vmap[off]
        if off in amap:
            return amap[off]
        if off >= 0x5190:
            smap = _get_strings()
            if off in smap:
                return f'"{smap[off]}"'
            val = read_f64(img, off) if is_double else read_f32(img, off)
            if val is not None:
                return f"{val:.7g}"
        return f"G_{off:04X}"
    return bx_expr


def _disasm_resilient(code: bytes, start_off: int) -> list[Any]:
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    insns: list[Any] = []
    pos = 0
    length = len(code)
    while pos < length:
        progressed = False
        for ins in md.disasm(code[pos:], start_off + pos):
            progressed = True
            pos = (ins.address - start_off) + ins.size
            insns.append(ins)
        if not progressed:
            pos += 1
    return insns


def _analyze_frame(insns: list[Any]) -> tuple[dict[str, str], list[str], list[str]]:
    """Recover `[bp + off]` by-ref parameters and `[bp - off]` local slots."""
    pos_offs: set[int] = set()
    neg_offs: set[int] = set()
    for ins in insns:
        for sign, o in _parse_bp_disp(ins.op_str):
            if sign == "+" and 6 <= o <= 0x60 and o % 2 == 0:
                pos_offs.add(o)
            elif sign == "-" and 2 <= o <= 0x400:
                neg_offs.add(o)

    param_map: dict[str, str] = {}
    params_desc: list[str] = []
    # QuickBASIC pushes args left-to-right (Pascal convention): highest bp+offset is param_1
    for idx, o in enumerate(sorted(pos_offs, reverse=True), start=1):
        name = f"param_{idx}"
        param_map[f"bp+{o:X}"] = name
        params_desc.append(f"{name}=[bp+0x{o:X}]")

    locals_desc = [f"loc_{o:02X}=[bp-0x{o:X}]" for o in sorted(neg_offs)[:20]]
    return param_map, params_desc, locals_desc


def _collect_labels(insns: list[Any], start_off: int, end_off: int, syms: dict[tuple[int, int], str]) -> set[int]:
    """Pass 1: collect all internal jump, GOSUB, ON ERROR, and RESUME targets."""
    labels: set[int] = set()
    last_ax_imm: int | None = None
    for ins in insns:
        mnem = ins.mnemonic
        op = ins.op_str
        if mnem == "mov" and re.match(r"ax,\s*0x([0-9a-fA-F]+)$", op):
            last_ax_imm = int(op.split("0x", 1)[1], 16)
        elif (mnem == "jmp" or mnem.startswith("j")) and op.startswith("0x"):
            try:
                tgt = int(op, 16)
                if start_off <= tgt < end_off:
                    labels.add(tgt)
            except ValueError:
                pass
        elif mnem == "lcall":
            m_far = re.match(r"0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)", op)
            if m_far:
                sname = syms.get((int(m_far.group(1), 16), int(m_far.group(2), 16)), "")
                if sname in ("B$GOSA", "B$OEGA", "B$RESA") and last_ax_imm is not None:
                    if start_off <= last_ax_imm < end_off:
                        labels.add(last_ax_imm)
    return labels


def _fmt_mem_target(op_text: str, param_map: dict[str, str], vmap: dict[int, str]) -> str:
    m_glob = re.search(r"word ptr \[0x([0-9a-fA-F]+)\]", op_text)
    if m_glob:
        off = int(m_glob.group(1), 16)
        return vmap.get(off, f"G_{off:04X}")
    bp_hits = _parse_bp_disp(op_text)
    if bp_hits:
        sign, val = bp_hits[0]
        key = f"bp{sign}{val:X}"
        if key in param_map:
            return param_map[key]
        return f"loc_{val:02X}" if sign == "-" else f"arg_{val:02X}"
    return op_text.replace("word ptr ", "")


def decompile_range_text(
    seg: int,
    start_off: int,
    end_off: int,
    title: str = "",
    verbose: bool = False,
    img: bytes | None = None,
) -> str:
    """Return annotated pseudo-BASIC disassembly text for `seg:start_off..end_off`."""
    if img is None:
        img = get_unpacked_bin().read_bytes()
    syms = load_symbols()
    vmap, _ = _get_vars_and_arrays()
    code = img[seg * 16 + start_off:seg * 16 + end_off]
    insns = _disasm_resilient(code, start_off)
    param_map, params_desc, locals_desc = _analyze_frame(insns)
    labels = _collect_labels(insns, start_off, end_off, syms)

    lines: list[str] = [
        f"==================== {title} ({seg:04X}:{start_off:04X}..{end_off:04X}, {end_off - start_off} B) ===================="
    ]
    if params_desc:
        lines.append(f"  PARAMS ({len(params_desc)}): {', '.join(params_desc)}")
    if locals_desc:
        suffix = f" ... (+{len(locals_desc) - 12} more)" if len(locals_desc) > 12 else ""
        lines.append(f"  LOCALS: {', '.join(locals_desc[:12])}{suffix}")

    stack: list[str] = []
    arg_stack: list[str] = []
    last_bx = "?"
    last_ax = "?"
    last_ax_imm: int | None = None
    ax_adds: list[int] = []
    cx_adds: list[int] = []
    bp_ptr_map: dict[str, str] = {}
    last_cmp: tuple[str, str, bool] | None = None  # (lhs, rhs, is_signed)

    def pop1() -> str:
        return stack.pop() if stack else "ST?"

    def _resolve_arg(raw_arg: str) -> str:
        if raw_arg.startswith("0x"):
            off = int(raw_arg, 16)
            s = _fmt_str_or_var(off)
            if s:
                return s
        return raw_arg

    for insn in insns:
        addr = insn.address
        mnem = insn.mnemonic
        op = insn.op_str

        if addr in labels:
            lines.append(f"L_{addr:04X}:")
            last_cmp = None

        # Track register immediates and array indexing chains
        if mnem == "shl" and op.startswith("ax"):
            ax_adds = []
        elif mnem == "shl" and op.startswith("cx"):
            cx_adds = []
        elif mnem == "add" and op.startswith("ax, 0x"):
            ax_adds.append(int(op[6:], 16))
        elif mnem == "add" and op.startswith("cx, 0x"):
            cx_adds.append(int(op[6:], 16))
        elif mnem == "mov" and op.startswith("bx, "):
            src = op[4:].replace("word ptr ", "")
            if src == "ax" and ax_adds:
                resolved = resolve_array_expr(ax_adds)
                last_bx = resolved if resolved else "ax"
            elif src == "cx" and cx_adds:
                resolved = resolve_array_expr(cx_adds)
                last_bx = resolved if resolved else "cx"
            elif src in bp_ptr_map:
                last_bx = bp_ptr_map[src]
            elif re.match(r"\[bp \+ (0x[0-9a-fA-F]+|\d+)\]$", src):
                bp_hits = _parse_bp_disp(src, "+")
                key = f"bp+{bp_hits[0][1]:X}"
                last_bx = f"*{param_map.get(key, src)}"
            else:
                last_bx = src
        elif mnem == "mov" and op.endswith(", bx") and "[bp -" in op:
            slot = op.split(",")[0].replace("word ptr ", "").strip()
            bp_ptr_map[slot] = last_bx
        elif mnem == "lea" and op.startswith("bx, "):
            last_bx = op[4:]
        elif mnem == "mov" and op.startswith("ax, "):
            src = op[4:].replace("word ptr ", "")
            last_ax = src
            ax_adds = []
            if re.match(r"0x([0-9a-fA-F]+)$", src):
                last_ax_imm = int(src, 16)
            else:
                last_ax_imm = None
            # Emit global/local integer assignments directly
        elif mnem == "push":
            if op == "ax":
                arg_stack.append(_resolve_arg(last_ax))
            elif op == "bx":
                arg_stack.append(_resolve_arg(last_bx))
            elif re.match(r"0x([0-9a-fA-F]+)$", op):
                arg_stack.append(_resolve_arg(op))
            else:
                arg_stack.append(op)
            if len(arg_stack) > 8:
                arg_stack.pop(0)

        # Decode direct x86 integer ops on globals & locals (T008)
        if mnem == "mov" and (op.startswith("word ptr [0x") or (op.startswith("word ptr [bp ") and not op.endswith(", bx"))):
            lhs_raw, rhs_raw = [x.strip() for x in op.split(",", 1)]
            lhs = _fmt_mem_target(lhs_raw, param_map, vmap)
            rhs = last_ax if rhs_raw == "ax" else (rhs_raw if not rhs_raw.startswith("0x") else rhs_raw)
            if lhs_raw.startswith("word ptr [0x") or verbose:
                lines.append(f"  {addr:04X}: {lhs} = {rhs}  ; I2")
        elif mnem in ("inc", "dec") and ("word ptr [0x" in op or "word ptr [bp -" in op):
            tgt = _fmt_mem_target(op, param_map, vmap)
            delta = "+= 1" if mnem == "inc" else "-= 1"
            lines.append(f"  {addr:04X}: {tgt} {delta}  ; I2")
        elif mnem == "cmp":
            lhs_raw, rhs_raw = [x.strip() for x in op.split(",", 1)]
            lhs = _fmt_mem_target(lhs_raw, param_map, vmap)
            rhs = _fmt_mem_target(rhs_raw, param_map, vmap)
            if lhs == "ax":
                lhs = _fmt_mem_target(last_ax, param_map, vmap) if last_ax.startswith("word ptr") or "[bp" in last_ax else last_ax
            last_cmp = (lhs, rhs, True)
            if verbose:
                lines.append(f"  {addr:04X}: CMP_I2({lhs}, {rhs})")
        elif mnem == "test":
            lhs_raw, rhs_raw = [x.strip() for x in op.split(",", 1)]
            if lhs_raw == rhs_raw:
                lhs = last_ax if lhs_raw == "ax" else lhs_raw
                last_cmp = (lhs, "0", True)
        elif mnem in ("imul", "idiv"):
            lines.append(f"  {addr:04X}: {mnem.upper()}_I2 {op}")

        # Resolve near calls (T009 thunks + intra-segment calls)
        if mnem == "call" and op.startswith("0x"):
            toff = int(op, 16)
            sname = NEAR_THUNKS.get((seg, toff)) or syms.get((seg, toff))
            if sname:
                lines.append(f"  {addr:04X}: CALL {sname}")
            else:
                lines.append(f"  {addr:04X}: CALL NEAR {seg:04X}:{toff:04X}")
            arg_stack.clear()
            continue

        # Resolve far calls (FPU, I2/I4, strings, I/O, GOSUB/ON ERROR, user SUBs)
        m_far = re.match(r"0x([0-9a-fA-F]+),\s*0x([0-9a-fA-F]+)", op)
        if mnem == "lcall" and m_far:
            tseg = int(m_far.group(1), 16)
            toff = int(m_far.group(2), 16)
            sname = syms.get((tseg, toff), f"{tseg:04X}:{toff:04X}")

            # --- FPU stack operations ---
            if sname in ("__flds", "__elds", "__slds"):
                stack.append(fmt_operand(img, last_bx, False, param_map))
            elif sname in ("__fldd", "__eldd", "__sldd"):
                stack.append(fmt_operand(img, last_bx, True, param_map))
            elif sname == "__fldz":
                stack.append("0")
            elif sname == "__fdup":
                stack.append(stack[-1] if stack else "ST?")
            elif sname in ("B$FIL2", "__fldw", "__eldw", "__sldw"):
                stack.append(f"float({fmt_operand(img, last_ax, False, param_map)})")
            elif sname in ("B$FILD", "__fldl", "__eldl", "__sldl"):
                stack.append(f"float_i32({fmt_operand(img, last_bx, False, param_map)})")
            elif sname in ("__fadds", "__eadds", "__sadds"):
                a = pop1(); b = fmt_operand(img, last_bx, False, param_map)
                stack.append(f"({a} + {b})")
            elif sname in ("__faddd", "__eaddd"):
                a = pop1(); b = fmt_operand(img, last_bx, True, param_map)
                stack.append(f"({a} + {b})")
            elif sname == "__fadd":
                b = pop1(); a = pop1()
                stack.append(f"({a} + {b})")
            elif sname in ("__fsubs", "__esubs", "__ssubs"):
                a = pop1(); b = fmt_operand(img, last_bx, False, param_map)
                stack.append(f"({a} - {b})")
            elif sname in ("__fsubsr", "__esubsr", "__ssubsr"):
                a = pop1(); b = fmt_operand(img, last_bx, False, param_map)
                stack.append(f"({b} - {a})")
            elif sname in ("__fsubd", "__esubd"):
                a = pop1(); b = fmt_operand(img, last_bx, True, param_map)
                stack.append(f"({a} - {b})")
            elif sname in ("__fsubdr", "__esubdr"):
                a = pop1(); b = fmt_operand(img, last_bx, True, param_map)
                stack.append(f"({b} - {a})")
            elif sname == "__fsub":
                b = pop1(); a = pop1()
                stack.append(f"({a} - {b})")
            elif sname == "__fsubr":
                b = pop1(); a = pop1()
                stack.append(f"({b} - {a})")
            elif sname in ("__fmuls", "__emuls", "__smuls"):
                a = pop1(); b = fmt_operand(img, last_bx, False, param_map)
                stack.append(f"({a} * {b})")
            elif sname in ("__fmuld", "__emuld"):
                a = pop1(); b = fmt_operand(img, last_bx, True, param_map)
                stack.append(f"({a} * {b})")
            elif sname == "__fmul":
                b = pop1(); a = pop1()
                stack.append(f"({a} * {b})")
            elif sname in ("__fdivs", "__edivs", "__sdivs"):
                a = pop1(); b = fmt_operand(img, last_bx, False, param_map)
                stack.append(f"({a} / {b})")
            elif sname in ("__fdivsr", "__edivsr", "__sdivsr"):
                a = pop1(); b = fmt_operand(img, last_bx, False, param_map)
                stack.append(f"({b} / {a})")
            elif sname in ("__fdivd", "__edivd"):
                a = pop1(); b = fmt_operand(img, last_bx, True, param_map)
                stack.append(f"({a} / {b})")
            elif sname == "__fdiv":
                b = pop1(); a = pop1()
                stack.append(f"({a} / {b})")
            elif sname == "__fdivr":
                b = pop1(); a = pop1()
                stack.append(f"({b} / {a})")
            elif sname == "__fchs":
                stack.append(f"(-{pop1()})")
            elif sname == "__fabs":
                stack.append(f"abs({pop1()})")
            elif sname == "B$EXP4":
                stack.append(f"exp({pop1()})")
            elif sname == "B$LOG4":
                stack.append(f"ln({pop1()})")
            elif sname == "B$SQR4":
                stack.append(f"sqrt({pop1()})")
            elif sname == "B$POW4":
                a = pop1(); b = pop1()
                stack.append(f"({a} ** {b})")
            elif sname == "B$SIN4":
                stack.append(f"sin({pop1()})")
            elif sname == "B$COS4":
                stack.append(f"cos({pop1()})")
            elif sname == "B$TAN4":
                stack.append(f"tan({pop1()})")
            elif sname == "B$ATN4":
                stack.append(f"atan({pop1()})")
            elif sname in ("B$INT4", "B$INT8"):
                stack.append(f"int({pop1()})")
            elif sname in ("__fstsp", "__fstdp", "__estsp", "__estdp", "__sstsp", "__sstdp"):
                val = pop1()
                dst = fmt_operand(img, last_bx, sname in ("__fstdp", "__estdp", "__sstdp"), param_map)
                lines.append(f"  {addr:04X}: {dst} = {val}")
            elif sname in ("__fsts", "__fstd", "__ests", "__estd", "__ssts", "__sstd"):
                val = stack[-1] if stack else "ST?"
                dst = fmt_operand(img, last_bx, sname in ("__fstd", "__estd", "__sstd"), param_map)
                lines.append(f"  {addr:04X}: {dst} = {val}  (peek)")
            elif sname in ("B$FCMP", "__fcmp", "__fcompp"):
                b = pop1(); a = pop1()
                last_cmp = (a, b, False)
                lines.append(f"  {addr:04X}: CMP_F({a}, {b})")
            elif sname == "__ftst":
                a = pop1()
                last_cmp = (a, "0", False)
                lines.append(f"  {addr:04X}: TST_F({a})")
            elif sname in ("__ftol", "B$FIST", "B$FIS2"):
                a = pop1()
                lines.append(f"  {addr:04X}: AX = CINT({a})")
                last_ax = f"CINT({a})"
                last_ax_imm = None
            elif sname in ("B$MULI", "B$MUL32", "B$DIVI", "B$IDIVBX"):
                lines.append(f"  {addr:04X}: {sname}({', '.join(arg_stack[-2:])})")
            elif sname in ("B$N1I2", "B$N2I2", "B$N1R4", "B$N2R4"):
                lines.append(f"  {addr:04X}: NEXT {sname}({', '.join(arg_stack[-3:])})")
                arg_stack.clear()

            # --- GOSUB / RETURN / ON ERROR / lifecycle (T011) ---
            elif sname == "B$GOSA":
                tgt = f"L_{last_ax_imm:04X}" if last_ax_imm is not None else last_ax
                lines.append(f"  {addr:04X}: GOSUB {tgt}")
                arg_stack.clear()
            elif sname == "B$RETA":
                lines.append(f"  {addr:04X}: RETURN")
                arg_stack.clear()
            elif sname == "B$OEGA":
                tgt = f"L_{last_ax_imm:04X}" if last_ax_imm is not None else last_ax
                lines.append(f"  {addr:04X}: ON ERROR GOTO {tgt}")
                arg_stack.clear()
            elif sname == "B$RESA":
                tgt = f"L_{last_ax_imm:04X}" if last_ax_imm is not None else last_ax
                lines.append(f"  {addr:04X}: RESUME {tgt}")
                arg_stack.clear()
            elif sname == "B$FERR":
                lines.append(f"  {addr:04X}: AX = ERR")
                last_ax = "ERR"
            elif sname == "B$FERL":
                lines.append(f"  {addr:04X}: AX = ERL")
                last_ax = "ERL"
            elif sname == "B$ENRA":
                lines.append(f"  {addr:04X}: SUB_ENTER")
                arg_stack.clear()
            elif sname == "B$EXSA":
                lines.append(f"  {addr:04X}: SUB_EXIT")
                arg_stack.clear()
            elif sname in ("B$CEND", "B$STOP"):
                lines.append(f"  {addr:04X}: {'END' if sname == 'B$CEND' else 'STOP'}")

            # --- String operations (T009) ---
            elif sname == "B$SASS":
                lines.append(f"  {addr:04X}: STR_ASSIGN({', '.join(arg_stack[-2:])})")
                arg_stack.clear()
            elif sname == "B$SCAT":
                lines.append(f"  {addr:04X}: STR_CONCAT({', '.join(arg_stack[-2:])})")
                arg_stack.clear()
            elif sname == "B$SCMP":
                a, b = (arg_stack[-2], arg_stack[-1]) if len(arg_stack) >= 2 else ("?", "?")
                last_cmp = (a, b, True)
                lines.append(f"  {addr:04X}: CMP_STR({a}, {b})")
                arg_stack.clear()
            elif sname in ("B$LEFT", "B$RGHT", "B$FMID", "B$STR4", "B$STR8", "B$STRI", "B$FVAL", "B$FLEN", "B$FCHR", "B$FASC", "B$SPAC", "B$STDL", "B$FCMD", "B$FRSD"):
                lines.append(f"  {addr:04X}: {sname}({', '.join(arg_stack[-3:])})")
                arg_stack.clear()

            # --- File & Console I/O (T010) ---
            elif sname in ("B$OPEN", "B$OOPN", "B$CLOS", "B$DSKI", "B$RDR4", "B$RDI2", "B$RDSD", "B$RELA", "B$RSTB", "B$USNG", "B$PSSD", "B$PESD", "B$PSR4", "B$PER4", "B$PSI2", "B$PEI2", "B$PEOS", "B$PSTC", "B$WRIT", "B$KILL", "B$NAME", "B$GET2", "B$PUT2"):
                lines.append(f"  {addr:04X}: IO {sname}({', '.join(arg_stack[-4:])})")
                arg_stack.clear()
            elif sname in ("B$LOCT", "B$COLR", "B$INKY", "B$CHOU", "B$LINE", "B$PSET", "B$SCLS", "B$CSCN", "B$BEEP", "B$SOND"):
                if verbose or sname in ("B$INKY", "B$PSSD", "B$PESD"):
                    lines.append(f"  {addr:04X}: UI {sname}({', '.join(arg_stack[-3:])})")
                arg_stack.clear()
            elif not sname.startswith(("1C33:", "24A9:")):
                # User subroutine calls
                lines.append(f"  {addr:04X}: CALL {sname}({', '.join(arg_stack[-4:])})")
                arg_stack.clear()
            elif verbose:
                lines.append(f"  {addr:04X}: CALL {sname}")
        elif mnem.startswith("j") and mnem != "jmp":
            # T013: recover readable branch condition
            tgt_lbl = f"L_{int(op, 16):04X}" if op.startswith("0x") else op
            if last_cmp is not None:
                lhs, rhs, is_signed = last_cmp
                cmap = SIGNED_COND if is_signed else UNSIGNED_COND
                cond_op = cmap.get(mnem)
                if cond_op:
                    lines.append(f"  {addr:04X}: IF ({lhs} {cond_op} {rhs}) GOTO {tgt_lbl}  [{mnem} {op}]")
                else:
                    lines.append(f"  {addr:04X}: {mnem} {tgt_lbl}")
            else:
                lines.append(f"  {addr:04X}: {mnem} {tgt_lbl}")
        elif mnem == "jmp":
            tgt_lbl = f"L_{int(op, 16):04X}" if op.startswith("0x") else op
            lines.append(f"  {addr:04X}: GOTO {tgt_lbl}")
        elif mnem.startswith("ret"):
            lines.append(f"  {addr:04X}: {mnem} {op}".rstrip())
        elif verbose:
            lines.append(f"  {addr:04X}:   {mnem:7s} {op}")

    return "\n".join(lines) + "\n"


def decompile_range(seg: int, start_off: int, end_off: int, title: str = "", verbose: bool = False) -> None:
    """Print annotated pseudo-BASIC disassembly (backward-compatible helper)."""
    print(decompile_range_text(seg, start_off, end_off, title=title, verbose=verbose), end="")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Disassemble an AC3.EXE code range")
    parser.add_argument("seg", type=lambda s: int(s, 0))
    parser.add_argument("start", type=lambda s: int(s, 0))
    parser.add_argument("end", type=lambda s: int(s, 0))
    parser.add_argument("--title", default="")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    decompile_range(args.seg, args.start, args.end, title=args.title, verbose=args.verbose)
