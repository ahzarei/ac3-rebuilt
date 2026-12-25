# Changelog

## [1.0.0] - 2026-12-26
### Added
- Complete binary-verified Python rebuild of MMI AC3 v1.2 (`3A.OBJ`, `32A.OBJ`, `33A.OBJ`, all 34 public NB00 subroutines).
- Verbatim heat-transfer solvers (`JPRAT2` Modes 1/2 analytical & Mode 3 explicit N=8 FDM, `JPROT2`, `CURRENT.AMB`, `JTCOOL`, `CALC.*`).
- Verbatim CCT & kinetics engine (`CCTCTRL`, `JHISI`, `SBJPEAR`, `JBAIN`, `JBAIN1`, `JAREA3`) + 54-step `PhaseHistory`.
- Verbatim hardness & tempering engine (`PRGST7HD`, `RCREG`) with `TEMPER_FACTOR`, `dRA`, unrounded `PH`, and `[0x4DBC]` parity.
- QuickBASIC 4.5 `/FPa` single-precision math module (`qb_math.py`) and optional `strict_f32` mode.
- `CCTSCREE` diagram extractor (`cct_diagram.py`), `*.AXIS` tick generators (`axes.py`), parallel 1D/2D sweeps (`sweep.py`), `.PRN`/`.TMP`/JSON/CSV/XLSX/PDF exporters (`exporters.py`), dual-theme Matplotlib plotting & GIF animation (`plotting.py`), and full `ac3` CLI (`cli.py`).
- Bundled `ac3_engine/data/{MATLDATA.LIB, QUDATA.LIB, Default.ac3}`, `pyproject.toml`, 5 runnable examples, and complete binary-referenced documentation.
- Verified at `200/200 Tier-C (100.0%)`, `197/200 Tier-A (98.5%)`, `193/200 Tier-B (96.5%)` on the immutable Golden suite, `Tier-B` on `E15_UQH0.AC3` Mode-3, and `49/50 Tier-C / 46/50 Tier-B` on the unseen 50-case Holdout Audit.
