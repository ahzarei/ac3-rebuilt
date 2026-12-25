"""
Native Headless Batch Oracle for MMI AC3 v1.2 (AC3.EXE via DOSBox).

Discovered from AC3.EXE (3A.OBJ 0000:005E..0263 & 5D5E..624F):
  When invoked as `AC3.EXE <STEM>` (without extension, DOS 8.3 <= 8 chars):
    - Sets BATCH_MODE ([0x4E56] = 0xFFFF) and skips CGA/EGA video checks.
    - Loads `<STEM>.AC3` from the current directory.
    - Executes SINGLINIT -> setup -> CCTCTRL -> JPRAT2 -> PRGST7HD automatically.
    - Writes the full native `<STEM>.PRN` report (20 nodes of phases + ASQU/TMPR
      hardnesses + 54 steps x 20 nodes of cooling temperatures, QUEN, HTCOEF).
    - Exits cleanly to DOS (`B$CEND`), or aborts without writing `.PRN` if an
      internal error flag ([0x4DF6]) is raised (e.g. T_aus < Ac1 or divergence).

This module runs batches of `.AC3` cases inside an isolated temporary sandbox
directory (never modifying C:\\AC3) and returns exact raw `.PRN` outputs.
"""
from __future__ import annotations

import argparse
import difflib
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


from tools.paths import get_ac3_data_dir, get_dosbox_exe

DEFAULT_AC3_DIR = get_ac3_data_dir()
DEFAULT_DOSBOX_EXE = get_dosbox_exe()

RUNTIME_ASSETS = ("AC3.EXE", "MATLDATA.LIB", "QUDATA.LIB", "AC3.SYS", "Default.ac3")


@dataclass
class OracleCaseResult:
    case_name: str
    source_ac3: Path
    dos_stem: str
    succeeded: bool
    prn_bytes: bytes | None
    output_prn: Path | None = None

    @property
    def prn_text(self) -> str | None:
        if self.prn_bytes is None:
            return None
        return self.prn_bytes.decode("ascii", errors="replace")


def _build_dosbox_conf(sandbox_dir: Path, dos_stems: list[str]) -> str:
    lines = [
        "[sdl]",
        "fullscreen=false",
        "fulldouble=false",
        "autolock=false",
        "waitonerror=false",
        "usescancodes=true",
        "",
        "[dosbox]",
        "machine=svga_s3",
        "memsize=16",
        "",
        "[render]",
        "frameskip=0",
        "scaler=none",
        "",
        "[cpu]",
        "core=auto",
        "cputype=auto",
        "cycles=max",
        "",
        "[mixer]",
        "nosound=true",
        "",
        "[sblaster]",
        "sbtype=none",
        "",
        "[gus]",
        "gus=false",
        "",
        "[speaker]",
        "pcspeaker=false",
        "tandy=off",
        "disney=false",
        "",
        "[autoexec]",
        "@echo off",
        f'mount c "{sandbox_dir}"',
        "c:",
    ]
    for stem in dos_stems:
        lines.append(f"AC3.EXE {stem}")
    lines.append("exit")
    return "\r\n".join(lines) + "\r\n"


def run_ac3_batch(
    ac3_files: Iterable[Path],
    out_dir: Path | None = None,
    ac3_dir: Path = DEFAULT_AC3_DIR,
    dosbox_exe: Path = DEFAULT_DOSBOX_EXE,
    headless: bool = True,
    timeout_s: float = 120.0,
) -> tuple[list[OracleCaseResult], float]:
    """
    Execute one or more `.AC3` case files through native `AC3.EXE` batch mode
    inside a single isolated DOSBox session.

    Returns `(results, elapsed_seconds)`.
    """
    cases = [Path(p).resolve() for p in ac3_files]
    if not cases:
        return [], 0.0

    if not dosbox_exe.is_file():
        raise FileNotFoundError(f"DOSBox executable not found: {dosbox_exe}")
    if not (ac3_dir / "AC3.EXE").is_file():
        raise FileNotFoundError(f"AC3.EXE not found in: {ac3_dir}")

    if out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="ac3_oracle_") as tmp:
        sandbox = Path(tmp)

        # Copy immutable runtime assets into isolated sandbox
        for asset in RUNTIME_ASSETS:
            src = ac3_dir / asset
            if src.is_file():
                shutil.copy2(src, sandbox / asset)

        # Stage cases under safe DOS 8.3 stems (B0001..B9999)
        staged: list[tuple[Path, str]] = []
        for idx, src_ac3 in enumerate(cases, start=1):
            if not src_ac3.is_file():
                raise FileNotFoundError(f"Case .AC3 file not found: {src_ac3}")
            dos_stem = f"B{idx:04d}"
            shutil.copy2(src_ac3, sandbox / f"{dos_stem}.AC3")
            staged.append((src_ac3, dos_stem))

        conf_path = sandbox / "oracle.conf"
        conf_path.write_text(
            _build_dosbox_conf(sandbox, [s for _, s in staged]),
            encoding="ascii",
        )

        env = os.environ.copy()
        if headless:
            env["SDL_VIDEODRIVER"] = "dummy"
            env["SDL_AUDIODRIVER"] = "dummy"

        cmd = [str(dosbox_exe), "-conf", str(conf_path), "-noconsole"]
        proc = subprocess.run(
            cmd,
            cwd=str(sandbox),
            env=env,
            capture_output=True,
            timeout=timeout_s,
        )

        # Fallback if SDL_VIDEODRIVER=dummy is not supported by this SDL.dll build
        if headless and proc.returncode != 0 and not any(
            (sandbox / f"{stem}.PRN").is_file() for _, stem in staged
        ):
            env_fallback = os.environ.copy()
            env_fallback.pop("SDL_VIDEODRIVER", None)
            env_fallback["SDL_AUDIODRIVER"] = "dummy"
            proc = subprocess.run(
                cmd,
                cwd=str(sandbox),
                env=env_fallback,
                capture_output=True,
                timeout=timeout_s,
            )

        results: list[OracleCaseResult] = []
        for src_ac3, dos_stem in staged:
            prn_file = sandbox / f"{dos_stem}.PRN"
            if prn_file.is_file() and prn_file.stat().st_size > 0:
                raw = prn_file.read_bytes()
                saved_path: Path | None = None
                if out_dir is not None:
                    saved_path = out_dir / f"{src_ac3.stem}.PRN"
                    saved_path.write_bytes(raw)
                results.append(
                    OracleCaseResult(
                        case_name=src_ac3.stem,
                        source_ac3=src_ac3,
                        dos_stem=dos_stem,
                        succeeded=True,
                        prn_bytes=raw,
                        output_prn=saved_path,
                    )
                )
            else:
                results.append(
                    OracleCaseResult(
                        case_name=src_ac3.stem,
                        source_ac3=src_ac3,
                        dos_stem=dos_stem,
                        succeeded=False,
                        prn_bytes=None,
                        output_prn=None,
                    )
                )

    elapsed = time.perf_counter() - t0
    return results, elapsed


def sanity_check(ac3_dir: Path = DEFAULT_AC3_DIR, dosbox_exe: Path = DEFAULT_DOSBOX_EXE, headless: bool = True) -> bool:
    """
    Verify the oracle against shipped 1995/1996 ground-truth .PRN files:
      1. EN15.AC3 reproduces EN15.PRN 100% byte-for-byte (8,682 bytes).
      2. E15_1000.AC3 reproduces the entire 54x20 COOLING DATA section of
         CNV1000.PRN 100% line-for-line (note: 1996 CNV1000.PRN has a
         slightly different metallurgical section / older title).
    """
    en15_ac3 = ac3_dir / "EN15.AC3"
    en15_ref = ac3_dir / "EN15.PRN"
    e15_ac3 = ac3_dir / "E15_1000.AC3"
    cnv_ref = ac3_dir / "CNV1000.PRN"

    results, elapsed = run_ac3_batch(
        [en15_ac3, e15_ac3],
        ac3_dir=ac3_dir,
        dosbox_exe=dosbox_exe,
        headless=headless,
    )
    print(f"Oracle batch finished 2 sanity cases in {elapsed:.2f}s (headless={headless})")
    all_ok = True

    # 1. EN15.AC3 -> EN15.PRN full byte-exact check
    res_en15 = results[0]
    if not res_en15.succeeded or res_en15.prn_bytes is None:
        print("  [FAIL] EN15.AC3: AC3.EXE produced no .PRN output!")
        return False
    ref_bytes = en15_ref.read_bytes()
    exact_bytes = res_en15.prn_bytes == ref_bytes
    print(
        f"  [{'PASS' if exact_bytes else 'FAIL'}] EN15.AC3 vs EN15.PRN: "
        f"bytes={len(res_en15.prn_bytes)}/{len(ref_bytes)}, byte_exact={exact_bytes}"
    )
    if not exact_bytes:
        all_ok = False

    # 2. E15_1000.AC3 -> CNV1000.PRN full COOLING DATA line-exact check
    res_e15 = results[1]
    if not res_e15.succeeded or res_e15.prn_text is None:
        print("  [FAIL] E15_1000.AC3: AC3.EXE produced no .PRN output!")
        return False
    ref_cool = cnv_ref.read_text(encoding="ascii", errors="replace").split("COOLING DATA", 1)[1].splitlines()
    gen_cool = res_e15.prn_text.split("COOLING DATA", 1)[1].splitlines()
    cool_exact = ref_cool == gen_cool
    print(
        f"  [{'PASS' if cool_exact else 'FAIL'}] E15_1000.AC3 vs CNV1000.PRN (COOLING DATA 54x20): "
        f"lines={len(gen_cool)}/{len(ref_cool)}, line_exact={cool_exact}"
    )
    if not cool_exact:
        all_ok = False
        for line in list(difflib.unified_diff(ref_cool, gen_cool, n=1))[:20]:
            print("    " + line)

    return all_ok


def main() -> int:
    parser = argparse.ArgumentParser(description="Headless DOSBox batch oracle for AC3.EXE")
    parser.add_argument("--ac3-dir", type=Path, default=DEFAULT_AC3_DIR, help="Directory with AC3.EXE & .LIB files")
    parser.add_argument("--dosbox", type=Path, default=DEFAULT_DOSBOX_EXE, help="Path to dosbox.exe")
    parser.add_argument("--out-dir", type=Path, default=None, help="Directory to write generated .PRN files")
    parser.add_argument("--visible", action="store_true", help="Show DOSBox window instead of headless dummy driver")
    parser.add_argument("--sanity-check", action="store_true", help="Verify against original EN15.PRN & CNV1000.PRN")
    parser.add_argument("cases", nargs="*", type=Path, help=".AC3 case files to execute")
    args = parser.parse_args()

    if args.sanity_check:
        ok = sanity_check(ac3_dir=args.ac3_dir, dosbox_exe=args.dosbox, headless=not args.visible)
        return 0 if ok else 1

    if not args.cases:
        parser.error("Provide one or more .AC3 files or use --sanity-check")

    results, elapsed = run_ac3_batch(
        args.cases,
        out_dir=args.out_dir,
        ac3_dir=args.ac3_dir,
        dosbox_exe=args.dosbox,
        headless=not args.visible,
    )
    print(f"Ran {len(results)} case(s) in {elapsed:.2f}s:")
    for r in results:
        status = f"OK ({len(r.prn_bytes)} B)" if r.succeeded and r.prn_bytes else "ABORTED/NO_PRN"
        dest = f" -> {r.output_prn}" if r.output_prn else ""
        print(f"  {r.case_name:20s} [{r.dos_stem}]: {status}{dest}")
    return 0 if all(r.succeeded for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
