"""
Centralized path configuration for AC3 reverse-engineering tools and test suites.

Supports environment-variable overrides:
  - AC3_DATA_DIR : directory containing AC3.EXE, MATLDATA.LIB, QUDATA.LIB, etc.
  - DOSBOX_EXE   : path to dosbox.exe for native oracle runs
"""
from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT: Path = Path(__file__).resolve().parents[1]
TOOLS_DIR: Path = REPO_ROOT / "tools"
DECOMPILED_DIR: Path = TOOLS_DIR / "decompiled"
TESTS_DIR: Path = REPO_ROOT / "tests"
FIXTURES_DIR: Path = TESTS_DIR / "fixtures"
GOLDEN_DIR: Path = TESTS_DIR / "golden"

UNPACKED_BIN: Path = TOOLS_DIR / "ac3_unpacked.bin"
NB00_SYMBOLS_JSON: Path = TOOLS_DIR / "nb00_symbols.json"
DGROUP_STRINGS_JSON: Path = TOOLS_DIR / "dgroup_strings.json"
DGROUP_CONSTANTS_JSON: Path = TOOLS_DIR / "dgroup_constants.json"
DGROUP_ARRAYS_JSON: Path = TOOLS_DIR / "dgroup_arrays.json"
DGROUP_DATA_TABLES_JSON: Path = TOOLS_DIR / "dgroup_data_tables.json"
DGROUP_MAP_JSON: Path = TOOLS_DIR / "dgroup_map.json"
XREFS_JSON: Path = TOOLS_DIR / "xrefs.json"
CMP_1DHT_JSON: Path = FIXTURES_DIR / "cmp_1dht.json"

DEFAULT_AC3_DIR = Path(r"C:\AC3")
DEFAULT_DOSBOX_EXE = Path(r"C:\DOSBox-0.73\dosbox.exe")


def get_ac3_data_dir(override: Path | str | None = None) -> Path:
    """Resolve directory containing library files (bundled ac3_engine/data/ by default; AC3_DATA_DIR overrides)."""
    if override is not None:
        return Path(override)
    env = os.environ.get("AC3_DATA_DIR")
    if env:
        return Path(env)
    bundled = REPO_ROOT / "ac3_engine" / "data"
    if bundled.is_dir():
        return bundled
    return DEFAULT_AC3_DIR


def get_ac3_exe(ac3_dir: Path | str | None = None) -> Path:
    """Resolve path to AC3.EXE (uses AC3_DATA_DIR or C:\\AC3 when available)."""
    if ac3_dir is not None:
        return Path(ac3_dir) / "AC3.EXE"
    env = os.environ.get("AC3_DATA_DIR")
    if env:
        return Path(env) / "AC3.EXE"
    return DEFAULT_AC3_DIR / "AC3.EXE"


def get_dosbox_exe(override: Path | str | None = None) -> Path:
    """Resolve path to dosbox.exe."""
    if override is not None:
        return Path(override)
    env = os.environ.get("DOSBOX_EXE")
    if env:
        return Path(env)
    return DEFAULT_DOSBOX_EXE


def get_unpacked_bin(override: Path | str | None = None) -> Path:
    """Resolve path to unpacked AC3 binary image."""
    if override is not None:
        return Path(override)
    return UNPACKED_BIN
