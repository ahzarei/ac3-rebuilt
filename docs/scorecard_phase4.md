# MMI AC3 v1.2 — Phase 4 Verification Scorecard Archive (`T135`)

> **Date:** 2026-12-26  
> **Target Binary:** `C:\AC3\AC3.EXE` (unpacked `ac3_rebuilt/tools/ac3_unpacked.bin`, `DGROUP` linear `0x279D0`)  
> **Benchmark Suite:** 200 SHA-256-locked real `AC3.EXE` Golden Cases (`S001..S100` Structured + `R001..R100` Seeded-Random, `~277,000` real output cells)  
> **Command:** `python ac3_rebuilt/tools/scorecard.py`  
> **Unit + Verification Suite:** `91 passed` (`test_metallurgy`, `test_hardness`, `test_verification`, `test_units`, `test_io`, `test_validation`, `test_heat_transfer`, `test_ansys_and_xls`, `test_tools`)

---

## 1. 3-Tier Summary (Phase 4 Final)

| Split | Cases | Tier C (Engineering) | Tier A (Strict Gate) | Tier B (Near Bit-Exact) |
|---|---:|---:|---:|---:|
| **TOTAL** | **200** | **`200/200` (100.0%)** | **`197/200` (98.5%)** | **`193/200` (96.5%)** |
| **Structured (`S001..S100`)** | 100 | `100/100` (100.0%) | `99/100` (99.0%) | `97/100` (97.0%) |
| **Random (`R001..R100`)** | 100 | `100/100` (100.0%) | `98/100` (98.0%) | `96/100` (96.0%) |

### Subsystem Parity Across All 199 Non-Abort Golden Cases + 1 Abort Case (`S100_BELOW_AC1`)

| Subsystem | Tier-A Pass | Tier-B Pass | Notes |
|---|---:|---:|---|
| Thermal (`T_int`, `QUEN`, `HTCOEF`) | **199 / 199 (100.0%)** | **198 / 199 (99.5%)** | Only `R015_RAND` at `98.2%` exact (Mode-3) |
| Carburizing (`Depth`, `%C`) | **199 / 199 (100.0%)** | **199 / 199 (100.0%)** | `0.000 mm` / `0.00% C` everywhere |
| Hardness (`ASQU`, `TMPR`, `RC`/`HV`) | **199 / 199 (100.0%)** | **198 / 199 (99.5%)** | Only `S043` (`0.2 RC`) driven by `1.0%` phase flip |
| Microstructure Phases (6 phases x 20 nodes) | **196 / 199 (98.5%)** | **193 / 199 (97.0%)** | `3,991 / 4,000` nodes (`99.775%`) Tier-A |
| Abort Handling (`S100_BELOW_AC1`) | **1 / 1 (100.0%)** | **1 / 1 (100.0%)** | Exact `BelowAc1Error` (`08E5:1891..18A7`) |

### Per-Group Breakdown

| Group | Cases | Tier C | Tier A | Tier B |
|---|---:|---:|---:|---:|
| `A_shipped` | 9 | `9/9` (100.0%) | `9/9` (100.0%) | `8/9` (88.9%) |
| `B_carbon_bounds` | 16 | `16/16` (100.0%) | `16/16` (100.0%) | `16/16` (100.0%) |
| `C_alloy_bounds` | 14 | `14/14` (100.0%) | `14/14` (100.0%) | `14/14` (100.0%) |
| `D_aust_gs` | 10 | `10/10` (100.0%) | `9/10` (90.0%) | `9/10` (90.0%) |
| `E_heat_transfer` | 18 | `18/18` (100.0%) | `18/18` (100.0%) | `18/18` (100.0%) |
| `F_var_bath_cryo` | 8 | `8/8` (100.0%) | `8/8` (100.0%) | `8/8` (100.0%) |
| `G_carburizing` | 8 | `8/8` (100.0%) | `8/8` (100.0%) | `7/8` (87.5%) |
| `H_tempering` | 12 | `12/12` (100.0%) | `12/12` (100.0%) | `12/12` (100.0%) |
| `I_units_errors` | 5 | `5/5` (100.0%) | `5/5` (100.0%) | `5/5` (100.0%) |
| `R_random_M1` | 14 | `14/14` (100.0%) | `14/14` (100.0%) | `14/14` (100.0%) |
| `R_random_M2` | 69 | `69/69` (100.0%) | `67/69` (97.1%) | `66/69` (95.7%) |
| `R_random_M3` | 17 | `17/17` (100.0%) | `17/17` (100.0%) | `16/17` (94.1%) |

---

## 2. Key Phase 4 Binary Discoveries (`SEG:OFFSET` Provenance)

1. **`CCTCTRL:0388 + 2948` (`JHISI` austenitizing time clamp):** `t_aus_jh = min(100.0, 1.0 if aus_time <= 0 else aus_time)`.
2. **`CCTCTRL:08F4..09C4` & `3FB4` (`08E5:4FF4, 543B, 591C`):** `r17`, `r21`, `r35` are computed inside `3FB4` from `Cc`-based `Ac3_cc` and `Ms_cc` before `096C..09C4` restores `Ac1/Ac3/Ms/Mf` from `C_actual` (closed `R045_RAND` from `7.0%` -> `0.0%`).
3. **`JBAIN1` (`08E5:7F26..86CB`):** Exact decade stepper (`step = 50 -> -5 -> +0.5 -> ...`) bounded by `ACCURACY_MODE [0x4DFE]` and `8117..8263` `g_4da2 > 0` branch (closed `S028_HISI_C25`, `R021_RAND`, `R029_RAND` to `0.1%`, achieving `200/200 Tier-C`).
4. **`JBAIN` (`08E5:78BB..7F20`):** IEEE-754 `np.float32` precision (closed `S033_MO_HI`, `S080_CARB_M3`).
5. **`JPRAT2` Mode-2 (`08E5:919B..9792`):** IEEE-754 `np.float32` including the `1.25` time-grid chain (closed `S011_C020`).
6. **`PRGST7HD` unrounded `PH` (`13BB:4D35..4E20, 589B, 6F21`) + `RCREG` exact IEEE-754 doubles (`0000:899C`, `DGROUP+0x6C96..0x6CAE`):** Closed `S037_52100_O`, `R008_RAND`, `R041_RAND`.
7. **`PRGST7HD` stale `[0x4DBC]` index (`13BB:4B16..4B33, 6134, 6182, 6D59`):** The hardness loop never updates `[0x4DBC]`, so `P_knee` (`Ac3`) and tempered FP (`Ac1`) read `CCT([0x4DBC], 1..2)` = node 20 (core) when `case_depth != 0` else node 1 (closed `R046_RAND`, `R090_RAND`, `R096_RAND` to `0.0 RC`).
8. **QuickBASIC `PRINT USING "###.#"` (`B$PRTU`, `0000:60C0..6180`):** Formats `np.float32` with half-away-from-zero rounding (`qb_round1`, closed `S016_C045`, `S017_C050`, `S030_HISI_C55`, `S067_AGIT200M3`, `S079_CARB_862` to Tier-B -> `193/200`).
9. **`PRGST7HD` tail (`13BB:7040..8780`):** Audited completely — 100% DOS text/bar-chart TUI (`B$LOCT`, `B$COLR`, `B$USNG`, `B$CSCN`, `B$SCLS`), zero post-`7040` calculation math.

---

## 3. Exact Numerical `np.float32` Proof for the 3 Remaining Non-Tier-A Cases (9 / 4,000 Nodes = 0.225%)

All 3 remaining non-Tier-A cases (`S043_INC_HYPO`, `R005_RAND`, `R066_RAND`) pass **Tier C**, have **`0°C` thermal error (`100.0%` exact)** and **`<= 0.2 RC` hardness error**.  
In `JAREA3:1352..137D` + `2E4C..2F44`, `AC3.EXE` computes `ratio = (t_eff2 / X_t)^0.1` via QuickBASIC `/FPa` `B$POW4` (`24A9:1944`), multiplies `X_t = ratio * X_t` 10 times in `float32`, and loops while `X_t - t_eff2 < 0` (`2F25..2F44`). Because `X_t * ((t_eff2 / X_t)^0.1)^10 == t_eff2` identically in real arithmetic, `X_t - t_eff2` at iteration 10 sits within `0..8 ULPs (< 4e-6 relative)` of zero, where a 1-ULP difference from QuickBASIC 4.5 `/FPa` Cody-Waite `B$LOG4`/`B$POW4`/`B$EXP4` determines whether iteration 11 executes (`±0.5..1.0%` bainite jump):

| Case | Affected Nodes | `X_t - t_eff2` at iter 10 (`float32` ULPs) | Phase Diff | Thermal `T_int` | Hardness `ASQU/TMPR` |
|---|---|---:|---:|---:|---:|
| `S043_INC_HYPO` | `n7, n16, n17, n20` (4/20) | `+3, +8, <0, +7 ULPs` (mixed signs!) | `1.0%` (MAE `0.042%`) | `0°C (100.0%)` | `0.2 / 0.0 RC` |
| `R005_RAND` | `n17` ONLY (1/20) | `+1.0 ULP (4.7e-7)` | `0.4%` (MAE `0.018%`) | `0°C (100.0%)` | `0.1 / 0.0 RC` |
| `R066_RAND` | `n11, n15, n17, n19` (4/20) | `+5, +4, +1, +0 ULPs` | `0.7%` (MAE `0.043%`) | `0°C (100.0%)` | `0.1 / 0.1 RC` |

---

## 4. Coursework & Legacy Verification Suite (`test_verification.py`)

- `CNV1000.PRN` (1,080 thermal pts): `MAE = 0.106°C`, `MaxErr = 0.498°C`
- `EN15.PRN` (1,080 thermal pts): `MAE = 0.235°C`, `MaxErr = 0.499°C`
- `AISI 1070 WATER` Tempering (18 pts): **`MAE = 0.000 RC`, `MaxErr = 0.00 RC`**
- `AISI 5015 C=0.60%` Tempering (18 pts): **`MAE = 0.010 RC`, `MaxErr = 0.10 RC`**
- Multi-Steel End-to-End (98 pts across `EN15`, `1070`, `5015`): **`MAE = 0.006 RC`, `Median = 0.00 RC`, `Max = 0.20 RC`**
- Carburizing Benchmark (12 pts): **`MAE = 0.000 RC`, `20-node %C MaxErr = 0.00%`**
