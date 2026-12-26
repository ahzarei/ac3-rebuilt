# MMI AC3 v1.2 — Exact Decompiled Python Engine & Web GUI (`ac3-rebuilt v1.0.0`)

A verbatim, binary-verified Python rebuild of **MMI AC3 v1.2** (1989 MS-DOS QuickBASIC 4.5 steel heat-treatment simulator, `AC3.EXE`), verified against **200 immutable SHA-256-locked real `AC3.EXE` Golden cases**, **50 unseen Holdout cases**, **199 independent adversarial holdout cases**, and **`E15_UQH0.AC3` Mode-3**.

> **Live Web App (runs 100% in your browser via Pyodide WebAssembly):**
> **[https://ahzarei.github.io/ac3-rebuilt/](https://ahzarei.github.io/ac3-rebuilt/)**

## Interactive Web GUI

Use the **live web version directly on GitHub Pages** (zero install — runs the exact `ac3_engine` Python code + NumPy inside a Pyodide Web Worker), or run locally with FastAPI for instant native Python execution and full PDF/XLSX export:

```bash
pip install -e ".[gui]"
python -m ac3_engine.gui
```

## Verification Highlights

| Benchmark | Tier C (Engineering) | Tier A (Strict Gate) | Tier B (Near Bit-Exact) |
|---|---:|---:|---:|
| **200 Immutable Golden Cases** (`S001..S100` + `R001..R100`) | **`200/200` (100.0%)** | **`197/200` (98.5%)** | **`193/200` (96.5%)** |
| **Thermal (`T_int`, `QUEN`, `HTCOEF`)** | `199/199` (100.0%) | `199/199` (100.0%) | `198/199` (99.5%) |
| **Hardness (`ASQU`, `TMPR`, `RC`/`HV`)** | `199/199` (100.0%) | `199/199` (100.0%) | `198/199` (99.5%) |
| **Carburizing (`Depth`, `%C`)** | `199/199` (100.0%) | `199/199` (100.0%) | `199/199` (100.0%) |
| **`E15_UQH0.AC3` Mode-3 (Unique Ho)** | PASS | PASS | **PASS (`0°C`, `0.0 RC`, `0.1%`)** |
| **50 Unseen Holdout Cases (`seed=999999`)** | `49/50` (98.0%) | `46/50` (92.0%) | `46/50` (92.0%) |
| **199 Independent Adversarial Holdout Cases (`HS001..HS100` + `HR001..HR100`)** | **`194/199` (97.5%)** | **`180/199` (90.5%)** | **`175/199` (87.9%)** |
| — Holdout Hardness Accuracy (`6,760` RC + `840` HV unseen cells) | `Overall MAE = 0.0024 RC` | `Max = 0.3 RC` | `HV MAE = 0.13 HV` (`Max = 2.1 HV`) |
| — Holdout Thermal Accuracy (`213,840` unseen cells) | `198/198` (100.0%) | `198/198` (100.0%) | `197/198` `0°C` exact (`Max = 1°C`) |
| **Coursework Sweeps (`1070`, `5015`, Carburizing)** | `MAE = 0.006 RC` | `1070 = 0.000 RC` | `5015 Tmpr = 0.010 RC` |

## Architecture

```mermaid
flowchart LR
    A[".AC3 / CLI / Python API"] --> B["data_loader + validation"]
    B --> C["heat_transfer (JPRAT2 Modes 1/2/3 + CURRENT.AMB)"]
    B --> D["metallurgy (CCTCTRL + JHISI + SBJPEAR/JBAIN/JBAIN1)"]
    C --> E["JAREA3 Cooling Integrator + 54-step PhaseHistory"]
    D --> E
    E --> F["hardness (PRGST7HD + RCREG)"]
    F --> G["exporters (.PRN/.TMP/JSON/CSV/XLSX/PDF)"]
    F --> H["plotting (CCT, Hardness, Microstructure, GIF, Dashboard)"]
```

## Quick Start

```python
from ac3_engine import DATA_DIR, load_matldata, load_qudata, run_simulation

steels = load_matldata(DATA_DIR / "MATLDATA.LIB")
qu = load_qudata(DATA_DIR / "QUDATA.LIB")
sim = run_simulation(steels["4140"], qu["OIL"].h_values, diameter_mm=25.0, temper_temp_c=400.0, temper_time_min=60.0)
print(sim.nodes[0].asqu_rc, sim.nodes[0].tmpr_rc)
```

### CLI Examples

```bash
python -m ac3_engine.cli run ac3_engine/data/Default.ac3 --prn out.prn --pdf report.pdf --plots-dir plots/
python -m ac3_engine.cli sim --steel 4140 --quenchant OIL --diameter 25 --temper-temp 400 --temper-time 60
python -m ac3_engine.cli sweep --steel 1070 --param diameter_mm --values 5,10,20,50 --metric core_asqu_rc
python -m ac3_engine.cli diff-prn tests/golden/cases/S006_A508.AC3 tests/golden/outputs/S006_A508.PRN
```

## Documentation
- [Binary Architecture & DGROUP Map](docs/binary_architecture.md)
- [File Formats (`.AC3`, `.PRN`, `.TMP`, `.LIB`)](docs/file_formats.md)
- [Heat Transfer Math (`JPRAT2`, `CURRENT.AMB`, `JTCOOL`)](docs/math_heat_transfer.md)
- [CCT & Kinetics Math (`CCTCTRL`, `JHISI`, `JAREA3`)](docs/math_cct_and_kinetics.md)
- [Hardness & Tempering Math (`PRGST7HD`, `RCREG`)](docs/math_hardness_and_tempering.md)
- [Literature Comparison](docs/literature_comparison.md)
- [34-Subroutine Traceability](docs/subroutine_traceability.md)
- [Verification Scorecard](docs/verification_scorecard.md)
- [راهنمای فارسی (Persian Guide)](docs/GUIDE_FA.md)

## License & Attribution Notice

- The Python source code, tests, tools, and documentation in this repository are released under the **MIT License** (see [LICENSE](LICENSE)).
- This is an independent educational and scientific reimplementation of the mathematical and metallurgical models of **MMI AC3 v1.2** (originally © David Brown Gear Ltd. / Marathon Monitors, 1989).
- **No proprietary executables, unpacked binaries (`AC3.EXE` / `ac3_unpacked.bin`), or raw disassembly dumps are distributed in this repository.** Users who legally own `AC3.EXE` can reproduce the binary analysis and DOSBox oracle verification locally by setting `AC3_DATA_DIR` and `DOSBOX_EXE`.
