# AC3.EXE 3-Tier Golden Benchmark Scorecard

## Summary Across All 3 Precision Tiers

| Split | Cases | Tier C (Engineering) | Tier A (Strict Gate) | Tier B (Near Bit-Exact) |
|---|---:|---:|---:|---:|
| **TOTAL** | 200 | `40/200` (20.0%) | `18/200` (9.0%) | `8/200` (4.0%) |
| **Structured (S001..S100)** | 100 | `37/100` (37.0%) | `16/100` (16.0%) | `7/100` (7.0%) |
| **Random (R001..R100)** | 100 | `3/100` (3.0%) | `2/100` (2.0%) | `1/100` (1.0%) |

### Tier Thresholds
- **Tier C (Engineering):** `%C<=0.01`, `Depth<=0.005`, `HT<=0.0005`, `T_int Max<=2° (MAE<=0.20°)`, `Phase Max<=1.0% (MAE<=0.20%)`, `RC Max<=0.4 (MAE<=0.15)` / `HV Max<=4.0 (MAE<=1.5)`
- **Tier A (Strict Gate — mandatory pytest gate):** `%C=0.00`, `Depth<=0.001`, `HT<=0.0001`, `T_int Max<=1° (Exact>=97%, MAE<=0.045°)`, `Phase Max<=0.3% (MAE<=0.05%, zero-guard)`, `RC Max<=0.2 (MAE<=0.05)` / `HV Max<=1.5 (MAE<=0.5)`
- **Tier B (Near Bit-Exact):** `%C=0.00`, `Depth<=0.001`, `HT<=0.0001`, `T_int Max<=1° (Exact>=99%, MAE<=0.015°)`, `Phase Max<=0.1% (MAE<=0.02%, zero-guard)`, `RC Max<=0.1 (MAE<=0.02)` / `HV Max<=0.8 (MAE<=0.2)`

## Per-Group Breakdown

| Group | Cases | Tier C | Tier A | Tier B |
|---|---:|---:|---:|---:|
| **`A_shipped`** | 9 | `4/9` (44.4%) | `0/9` (0.0%) | `0/9` (0.0%) |
| **`B_carbon_bounds`** | 16 | `8/16` (50.0%) | `6/16` (37.5%) | `1/16` (6.2%) |
| **`C_alloy_bounds`** | 14 | `4/14` (28.6%) | `0/14` (0.0%) | `0/14` (0.0%) |
| **`D_aust_gs`** | 10 | `5/10` (50.0%) | `2/10` (20.0%) | `1/10` (10.0%) |
| **`E_heat_transfer`** | 18 | `9/18` (50.0%) | `6/18` (33.3%) | `5/18` (27.8%) |
| **`F_var_bath_cryo`** | 8 | `0/8` (0.0%) | `0/8` (0.0%) | `0/8` (0.0%) |
| **`G_carburizing`** | 8 | `0/8` (0.0%) | `0/8` (0.0%) | `0/8` (0.0%) |
| **`H_tempering`** | 12 | `6/12` (50.0%) | `1/12` (8.3%) | `0/12` (0.0%) |
| **`I_units_errors`** | 5 | `1/5` (20.0%) | `1/5` (20.0%) | `0/5` (0.0%) |
| **`R_random_M1`** | 14 | `0/14` (0.0%) | `0/14` (0.0%) | `0/14` (0.0%) |
| **`R_random_M2`** | 69 | `3/69` (4.3%) | `2/69` (2.9%) | `1/69` (1.4%) |
| **`R_random_M3`** | 17 | `0/17` (0.0%) | `0/17` (0.0%) | `0/17` (0.0%) |

## Detailed Per-Case Results

| Case ID | Split | Group | Best | C / A / B | T_int Max (Exact%) | QUEN | HT | D/%C | Phase Max (MAE/Z) | ASQU Max (MAE) | TMPR Max (MAE) | Notes |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `S001_EN15` | S | `A_shipped` | **C** | Y/./. | 1 (96.8%) | 0 | 0.0001 | 0.000/0.00 | 1.0% (0.197/0) | 0.2 (0.140) | 0.2 (0.125) | Official EN15 Mode-3 OIL tempered 176.67C/60m |
| `S002_E15_1000` | S | `A_shipped` | **C** | Y/./. | 1 (95.9%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.150/0) | 0.2 (0.110) | 0.0 (0.000) | Official E15_1000 Mode-3 h=0.0239 untempered |
| `S003_CONV1000` | S | `A_shipped` | **C** | Y/./. | 1 (96.7%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.149/0) | 0.2 (0.115) | 0.2 (0.090) | Official CONV1000 Mode-3 h=0.023884 tempered |
| `S004_DEFAULT` | S | `A_shipped` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.07 | 12.3% (3.992/16) | 6.7 (6.565) | 0.0 (0.000) | Official Default Mode-2 4130 OIL 20mm |
| `S005_DEFBAK` | S | `A_shipped` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.7% (0.156/0) | 0.1 (0.065) | 0.0 (0.000) | Official Defaultbak Mode-2 EN15 h=0.0239 |
| `S006_A508` | S | `A_shipped` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.12 | 0.5% (0.167/0) | 6.9 (6.900) | 0.0 (0.000) | Official A508 Mode-2 FLAT 6mm Aus=905C/15m |
| `S007_E15_SEGR` | S | `A_shipped` | **FAIL** | ././. | 4 (66.2%) | 0 | 0.0008 | 0.000/0.00 | 0.9% (0.178/1) | 0.1 (0.045) | 0.0 (0.000) | Official EN15 Mode-2 Segerberg h(T) curve |
| `S008_XC80H333` | S | `A_shipped` | **FAIL** | ././. | 15 (47.7%) | 0 | 0.0004 | 0.000/0.00 | 0.0% (0.000/0) | 0.1 (0.095) | 0.0 (0.000) | Official XC80 Mode-2 hypereutectoid C=0.82 |
| `S009_UQH0_M2` | S | `A_shipped` | **FAIL** | ././. | 3 (68.0%) | 0 | 0.0003 | 0.000/0.00 | 0.5% (0.127/0) | 0.1 (0.045) | 0.0 (0.000) | EN15 with Unique Ho non-monotonic h(T) curve (Mode-2) |
| `S010_C010` | S | `B_carbon_bounds` | **A** | Y/Y/. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.3% (0.023/0) | 0.1 (0.050) | 0.0 (0.000) | Carbon boundary C=0.10% (WATER, Aus=920C) |
| `S011_C020` | S | `B_carbon_bounds` | **A** | Y/Y/. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.3% (0.040/0) | 0.1 (0.035) | 0.0 (0.000) | Carbon boundary C=0.20% (WATER, Aus=920C) |
| `S012_C025` | S | `B_carbon_bounds` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.3% (0.042/0) | 0.1 (0.065) | 0.0 (0.000) | Carbon boundary C=0.25% (WATER, Aus=860C) |
| `S013_C028` | S | `B_carbon_bounds` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 22.2% (1.418/4) | 3.3 (0.630) | 0.0 (0.000) | Carbon boundary C=0.28% (WATER, Aus=860C) |
| `S014_C035` | S | `B_carbon_bounds` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.106/0) | 0.1 (0.080) | 0.0 (0.000) | Carbon boundary C=0.35% (WATER, Aus=860C) |
| `S015_C040` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.137/0) | 0.3 (0.245) | 0.0 (0.000) | Carbon boundary C=0.40% (OIL, Aus=860C) |
| `S016_C045` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 3.0% (0.473/0) | 1.1 (0.530) | 0.9 (0.395) | Carbon boundary C=0.45% (OIL, Aus=860C) |
| `S017_C050` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 3.6% (0.376/0) | 1.2 (0.465) | 0.0 (0.000) | Carbon boundary C=0.50% (OIL, Aus=860C) |
| `S018_C055` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 4.6% (0.733/0) | 1.4 (0.785) | 0.0 (0.000) | Carbon boundary C=0.55% (OIL, Aus=860C) |
| `S019_C060` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 3.5% (0.365/0) | 0.7 (0.240) | 0.0 (0.000) | Carbon boundary C=0.60% (OIL, Aus=860C) |
| `S020_C065` | S | `B_carbon_bounds` | **B** | Y/Y/Y | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.008/0) | 0.1 (0.020) | 0.0 (0.000) | Carbon boundary C=0.65% (OIL, Aus=860C) |
| `S021_C070` | S | `B_carbon_bounds` | **A** | Y/Y/. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.033/0) | 0.1 (0.015) | 0.1 (0.015) | Carbon boundary C=0.70% (OIL, Aus=860C) |
| `S022_C075` | S | `B_carbon_bounds` | **A** | Y/Y/. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.042/0) | 0.1 (0.015) | 0.0 (0.000) | Carbon boundary C=0.75% (OIL, Aus=860C) |
| `S023_C080` | S | `B_carbon_bounds` | **A** | Y/Y/. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.041/0) | 0.1 (0.035) | 0.0 (0.000) | Carbon boundary C=0.80% (OIL, Aus=860C) |
| `S024_C090` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 29.2% (8.272/6) | 12.6 (11.015) | 6.4 (5.570) | Carbon boundary C=0.90% (OIL, Aus=860C) |
| `S025_C115` | S | `B_carbon_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 46.8% (13.798/40) | 7.0 (4.845) | 4.8 (3.775) | Carbon boundary C=1.15% (OIL, Aus=900C) |
| `S026_SI044` | S | `C_alloy_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.4% (0.131/0) | 0.3 (0.210) | 0.0 (0.000) | Just below JHISI trigger Si=0.44% at C=0.40% |
| `S027_SI046` | S | `C_alloy_bounds` | **C** | Y/./. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.3% (0.009/1) | 0.1 (0.015) | 0.0 (0.000) | Just above JHISI trigger Si=0.46% at C=0.40% |
| `S028_HISI_C25` | S | `C_alloy_bounds` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 5.0% (0.544/0) | 1.5 (0.260) | 0.0 (0.000) | JHISI lower C boundary C=0.25%, Si=1.60% |
| `S029_HISI_C45` | S | `C_alloy_bounds` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 3.2% (0.712/0) | 0.6 (0.410) | 0.5 (0.320) | JHISI mid-range C=0.45%, Si=1.80% tempered 400C |
| `S030_HISI_C55` | S | `C_alloy_bounds` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 2.6% (0.695/0) | 0.5 (0.405) | 0.0 (0.000) | JHISI upper C boundary C=0.55%, Si=1.90% |
| `S031_9260_OIL` | S | `C_alloy_bounds` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 1.0% (0.097/6) | 0.2 (0.070) | 0.2 (0.045) | AISI 9260 (C=0.60, Si=2.00) just above JHISI C=0.55 |
| `S032_CR_HI` | S | `C_alloy_bounds` | **FAIL** | ././. | 1 (98.9%) | 0 | 0.0000 | 0.000/0.00 | 0.7% (0.209/0) | 0.3 (0.190) | 0.0 (0.000) | Cr > 1.0 alloy threshold (Cr=1.40, C=0.42) |
| `S033_MO_HI` | S | `C_alloy_bounds` | **C** | Y/./. | 1 (99.1%) | 0 | 0.0000 | 0.000/0.00 | 0.9% (0.146/0) | 0.2 (0.100) | 0.1 (0.025) | Mo > 1.0 alloy threshold (Mo=1.15, C=0.35) |
| `S034_NI_HI` | S | `C_alloy_bounds` | **C** | Y/./. | 2 (98.7%) | 0 | 0.0001 | 0.000/0.00 | 0.6% (0.200/0) | 0.2 (0.105) | 0.0 (0.000) | Ni > 1.0 & Ni^2 terms (Ni=3.20, C=0.30) |
| `S035_1340_MN` | S | `C_alloy_bounds` | **FAIL** | ././. | 1 (99.6%) | 0 | 0.0001 | 0.000/0.00 | 4.0% (0.324/0) | 0.8 (0.230) | 0.0 (0.000) | High-Mn AISI 1340 OIL 25mm |
| `S036_4340_50` | S | `C_alloy_bounds` | **FAIL** | ././. | 2 (98.7%) | 0 | 0.0001 | 0.000/0.00 | 0.9% (0.278/0) | 0.3 (0.210) | 0.2 (0.080) | Ni-Cr-Mo 4340 OIL 50mm tempered 450C/120m |
| `S037_52100_O` | S | `C_alloy_bounds` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 27.9% (8.928/20) | 4.3 (4.060) | 3.9 (3.745) | Hypereutectoid 52100 OIL 20mm tempered 200C/60m |
| `S038_6150_V` | S | `C_alloy_bounds` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 1.0% (0.303/0) | 0.3 (0.285) | 0.0 (0.000) | Cr-V AISI 6150 OIL 25mm |
| `S039_4140_PV` | S | `C_alloy_bounds` | **FAIL** | ././. | 1 (99.4%) | 0 | 0.0000 | 0.000/0.00 | 1.7% (0.243/0) | 0.4 (0.220) | 0.3 (0.115) | 4140 with V=0.25, Cu=0.40, Al=0.10, P=0.08 |
| `S040_AUS_DT30` | S | `D_aust_gs` | **FAIL** | ././. | 1 (99.9%) | 0 | 0.0000 | 0.000/0.00 | 37.5% (4.219/15) | 13.3 (3.460) | 0.0 (0.000) | Low superheat dT = T_aus - Ac3 < 50C (1095 at 830C) |
| `S041_AUS_DT75` | S | `D_aust_gs` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 38.7% (5.607/19) | 10.7 (3.430) | 0.0 (0.000) | Mid superheat 50 < dT < 100C (1095 at 880C) |
| `S042_AUS_1050` | S | `D_aust_gs` | **C** | Y/./. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.3% (0.100/0) | 0.0 (0.000) | 0.0 (0.000) | High austenitizing 1050C (solubility cap & dT > 100C, 52100) |
| `S043_INC_HYPO` | S | `D_aust_gs` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.7% (0.072/0) | 0.2 (0.065) | 0.0 (0.000) | Incomplete austenitizing hypoeutectoid 4130 at 770C |
| `S044_INC_HYP2` | S | `D_aust_gs` | **FAIL** | ././. | 1 (99.9%) | 0 | 0.0000 | 0.000/0.00 | 1.3% (0.417/0) | 0.3 (0.300) | 0.0 (0.000) | Incomplete austenitizing hypereutectoid 52100 at 800C |
| `S045_ATIME_10` | S | `D_aust_gs` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 4.1% (1.210/0) | 0.6 (0.485) | 0.0 (0.000) | Short austenitizing time 10 min (clamped at 15 min?) |
| `S046_ATIME150` | S | `D_aust_gs` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 27.9% (8.928/20) | 4.2 (4.025) | 0.0 (0.000) | Long austenitizing time 150 min (clamped at 100 min?) |
| `S047_GS4_5015` | S | `D_aust_gs` | **B** | Y/Y/Y | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | Coarse grain ASTM GS=4 (5015 OIL) |
| `S048_GS55_414` | S | `D_aust_gs` | **C** | Y/./. | 1 (99.4%) | 0 | 0.0000 | 0.000/0.00 | 0.7% (0.179/0) | 0.2 (0.130) | 0.0 (0.000) | Half-step grain ASTM GS=5.5 (4140 OIL 30mm) |
| `S049_GS10_107` | S | `D_aust_gs` | **A** | Y/Y/. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.012/0) | 0.1 (0.025) | 0.0 (0.000) | Fine grain ASTM GS=10 (1070 OIL) |
| `S050_Q_BRINE` | S | `E_heat_transfer` | **B** | Y/Y/Y | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | QUDATA.LIB quenchant BRINE on 4140 25mm |
| `S051_Q_WATER` | S | `E_heat_transfer` | **C** | Y/./. | 1 (99.9%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.167/0) | 0.2 (0.115) | 0.0 (0.000) | QUDATA.LIB quenchant WATER on 4140 25mm |
| `S052_Q_OIL` | S | `E_heat_transfer` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 1.8% (0.220/0) | 0.3 (0.175) | 0.0 (0.000) | QUDATA.LIB quenchant OIL on 4140 25mm |
| `S053_Q_AIR` | S | `E_heat_transfer` | **B** | Y/Y/Y | 1 (99.6%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | QUDATA.LIB quenchant AIR on 4140 25mm |
| `S054_Q_CNV10` | S | `E_heat_transfer` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 1.7% (0.214/0) | 0.3 (0.150) | 0.0 (0.000) | QUDATA.LIB quenchant CNV1000 on 4140 25mm |
| `S055_Q_UNIQU` | S | `E_heat_transfer` | **FAIL** | ././. | 1 (99.8%) | 0 | 0.0000 | 0.000/0.00 | 1.2% (0.218/0) | 0.2 (0.110) | 0.0 (0.000) | QUDATA.LIB quenchant UNIQUEH on 4140 25mm |
| `S056_Q_SEGER` | S | `E_heat_transfer` | **C** | Y/./. | 1 (99.8%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.170/0) | 0.1 (0.100) | 0.0 (0.000) | QUDATA.LIB quenchant SEGERBE on 4140 25mm |
| `S057_Q_CNV33` | S | `E_heat_transfer` | **FAIL** | ././. | 1 (99.8%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.167/0) | 0.3 (0.195) | 0.0 (0.000) | QUDATA.LIB quenchant CNV333 on 4140 25mm |
| `S058_Q_A508` | S | `E_heat_transfer` | **FAIL** | ././. | 1 (99.8%) | 0 | 0.0000 | 0.000/0.00 | 1.3% (0.195/0) | 0.4 (0.205) | 0.0 (0.000) | QUDATA.LIB quenchant A508 on 4140 25mm |
| `S059_ACC1_107` | S | `E_heat_transfer` | **B** | Y/Y/Y | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | 1070 OIL 20mm accuracy_mode=1 (LOWEST) |
| `S060_ACC2_107` | S | `E_heat_transfer` | **B** | Y/Y/Y | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | 1070 OIL 20mm accuracy_mode=2 (STANDARD) |
| `S061_ACC3_107` | S | `E_heat_transfer` | **C** | Y/./. | 2 (87.1%) | 0 | 0.0001 | 0.000/0.00 | 0.0% (0.000/0) | 0.1 (0.005) | 0.0 (0.000) | 1070 OIL 20mm accuracy_mode=3 (EXTENDED FDM) |
| `S062_ACC3_414` | S | `E_heat_transfer` | **FAIL** | ././. | 1 (95.2%) | 0 | 0.0001 | 0.000/0.00 | 0.6% (0.179/0) | 0.2 (0.165) | 0.1 (0.065) | 4140 OIL 30mm accuracy_mode=3 (EXTENDED FDM) |
| `S063_FLAT_3W` | S | `E_heat_transfer` | **B** | Y/Y/Y | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.012/0) | 0.0 (0.000) | 0.0 (0.000) | 1070 OIL FLAT 3mm thin plate |
| `S064_FLAT_10W` | S | `E_heat_transfer` | **A** | Y/Y/. | 1 (99.6%) | 0 | 0.0000 | 0.000/0.00 | 0.2% (0.013/0) | 0.1 (0.015) | 0.0 (0.000) | 5015 WATER FLAT 10mm plate |
| `S065_RND_120O` | S | `E_heat_transfer` | **FAIL** | ././. | 4 (94.4%) | 0 | 0.0000 | 0.000/0.00 | 2.0% (0.294/0) | 0.5 (0.290) | 0.0 (0.000) | 4340 OIL ROUND 120mm heavy bar |
| `S066_AGIT300M2` | S | `E_heat_transfer` | **FAIL** | ././. | 592 (50.0%) | 0 | 0.0000 | 0.000/0.00 | 100.0% (31.491/47) | 31.1 (29.950) | 0.0 (0.000) | 1070 OIL Agitation=300 cm/s (Mode-2) |
| `S067_AGIT200M3` | S | `E_heat_transfer` | **FAIL** | ././. | 705 (38.9%) | 0 | 0.0180 | 0.000/0.00 | 40.4% (13.107/20) | 5.9 (5.855) | 0.0 (0.000) | 4140 OIL Agitation=200 cm/s (Mode-3 FDM) |
| `S068_VBATH_M2` | S | `F_var_bath_cryo` | **FAIL** | ././. | 60 (4.1%) | 60 | 0.0000 | 0.000/0.00 | 5.7% (1.703/0) | 1.2 (1.100) | 0.0 (0.000) | Variable bath Start=25C End=85C Amb=25C (Mode-2) |
| `S069_VBATH_M3` | S | `F_var_bath_cryo` | **FAIL** | ././. | 65 (10.6%) | 65 | 0.0035 | 0.000/0.00 | 5.6% (1.778/0) | 1.4 (1.240) | 0.0 (0.000) | Variable bath Start=25C End=90C Amb=25C (Mode-3 FDM) |
| `S070_MARTEMP` | S | `F_var_bath_cryo` | **FAIL** | ././. | 155 (53.6%) | 0 | 0.0000 | 0.000/0.00 | 10.9% (3.633/0) | 0.9 (0.900) | 0.0 (0.000) | Martempering hot bath Start=180C End=180C FinalAmb=25C |
| `S071_HOT_END` | S | `F_var_bath_cryo` | **FAIL** | ././. | 15 (56.8%) | 30 | 0.0000 | 0.000/0.00 | 7.4% (2.204/0) | 1.4 (1.215) | 0.0 (0.000) | Hot bath staying hot Start=120C End=150C FinalAmb=150C |
| `S072_CRYO_M40` | S | `F_var_bath_cryo` | **FAIL** | ././. | 65 (53.4%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | Cryogenic Final Ambient = -40C (1095 OIL) |
| `S073_CRYO_M70` | S | `F_var_bath_cryo` | **FAIL** | ././. | 95 (53.4%) | 0 | 0.0000 | 0.000/0.00 | 32.1% (10.312/20) | 5.3 (5.120) | 0.0 (0.000) | Cryogenic Final Ambient = -70C (52100 OIL) |
| `S074_CRYO_M120` | S | `F_var_bath_cryo` | **FAIL** | ././. | 145 (40.7%) | 0 | 0.0000 | 0.000/0.00 | 4.8% (1.600/0) | 1.3 (1.215) | 0.0 (0.000) | Deep cryogenic Final Ambient = -120C (52100 WATER) |
| `S075_CRYO_M3` | S | `F_var_bath_cryo` | **FAIL** | ././. | 85 (48.6%) | 0 | 0.0002 | 0.000/0.00 | 28.0% (8.983/20) | 4.5 (4.355) | 0.0 (0.000) | Cryogenic Final Ambient = -60C in Mode-3 FDM (52100 OIL) |
| `S076_CARB_050` | S | `G_carburizing` | **FAIL** | ././. | 42 (50.6%) | 0 | 0.0024 | 6.298/0.00 | 8.5% (0.671/2) | 2.7 (0.735) | 0.0 (0.000) | 5015 OIL carburized C_surf=0.50% case=3.0mm |
| `S077_CARB_100` | S | `G_carburizing` | **FAIL** | ././. | 42 (50.6%) | 0 | 0.0024 | 6.298/0.00 | 15.1% (0.333/0) | 8.7 (0.645) | 0.0 (0.000) | 5015 OIL carburized C_surf=1.00% case=3.0mm |
| `S078_CARB_150` | S | `G_carburizing` | **FAIL** | ././. | 42 (50.6%) | 0 | 0.0024 | 6.298/0.00 | 13.1% (0.304/2) | 7.2 (0.565) | 6.4 (0.530) | 5015 OIL carburized C_surf=1.50% case=3.0mm + TMPR 200C |
| `S079_CARB_862` | S | `G_carburizing` | **FAIL** | ././. | 32 (51.1%) | 0 | 0.0012 | 7.886/0.00 | 6.3% (0.685/1) | 0.5 (0.185) | 0.5 (0.170) | 8620 OIL 20mm carburized C_surf=0.90% case=1.5mm |
| `S080_CARB_M3` | S | `G_carburizing` | **FAIL** | ././. | 46 (42.1%) | 0 | 0.0037 | 7.356/0.00 | 5.2% (0.829/1) | 1.3 (0.605) | 0.0 (0.000) | 8620 OIL 20mm carburized C_surf=0.95% case=2.0mm Mode-3 FDM |
| `S081_CARB_FLT` | S | `G_carburizing` | **FAIL** | ././. | 29 (50.7%) | 0 | 0.0016 | 3.566/0.00 | 14.1% (1.356/5) | 2.2 (0.660) | 0.0 (0.000) | 8620 OIL FLAT 12mm carburized C_surf=1.05% case=2.0mm |
| `S082_DECARB` | S | `G_carburizing` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.50 | 68.7% (4.364/12) | 28.0 (4.460) | 0.0 (0.000) | Decarburized 1070 custom profile (0.20% surf -> 0.70% core) |
| `S083_STEP_C` | S | `G_carburizing` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.70 | 75.6% (12.553/6) | 31.5 (12.375) | 0.0 (0.000) | Custom step carbon profile (0.85% outer -> 0.25% inner) |
| `S084_5015T200` | S | `H_tempering` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 2.0% (0.638/0) | 1.5 (1.330) | 1.4 (1.200) | AISI 5015 C=0.60% OIL tempered 200C/100m |
| `S085_5015T400` | S | `H_tempering` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 2.0% (0.638/0) | 1.5 (1.330) | 0.6 (0.570) | AISI 5015 C=0.60% OIL tempered 400C/100m |
| `S086_5015T600` | S | `H_tempering` | **FAIL** | ././. | 1 (99.7%) | 0 | 0.0000 | 0.000/0.00 | 2.0% (0.638/0) | 1.5 (1.330) | 0.2 (0.160) | AISI 5015 C=0.60% OIL tempered 600C/100m |
| `S087_MO_03` | S | `H_tempering` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.6% (0.200/0) | 0.2 (0.105) | 0.1 (0.100) | Tempering k_tmpr Mo boundary Mo=0.03% at 500C/100m |
| `S088_MO_04` | S | `H_tempering` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.6% (0.200/0) | 0.2 (0.105) | 4.4 (4.400) | Tempering k_tmpr Mo boundary Mo=0.04% at 500C/100m |
| `S089_MO_05` | S | `H_tempering` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.6% (0.200/0) | 0.2 (0.105) | 0.1 (0.100) | Tempering k_tmpr Mo boundary Mo=0.05% at 500C/100m |
| `S090_TTHR_29` | S | `H_tempering` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.150/0) | 0.1 (0.090) | 0.0 (0.000) | Tempering activation threshold T=29C |
| `S091_TTHR_30` | S | `H_tempering` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.150/0) | 0.1 (0.085) | 0.0 (0.000) | Tempering activation threshold T=30C |
| `S092_TTHR_31` | S | `H_tempering` | **C** | Y/./. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.5% (0.150/0) | 0.2 (0.095) | 0.1 (0.090) | Tempering activation threshold T=31C |
| `S093_TFAC70` | S | `H_tempering` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.7' |
| `S094_TFAC125` | S | `H_tempering` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.25' |
| `S095_DRA_HIGH` | S | `H_tempering` | **A** | Y/Y/. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.030/0) | 0.0 (0.000) | 0.0 (0.000) | Retained austenite decomposition dRA on 52100 at 320C/180m |
| `S096_IMP_RC` | S | `I_units_errors` | **FAIL** | ././. | 720 (0.0%) | 52 | 0.0000 | 12.200/0.00 | 1.6% (0.208/0) | 0.4 (0.185) | 0.2 (0.075) | Imperial length (in) + Fahrenheit (F) + RC |
| `S097_IMP_HV` | S | `I_units_errors` | **FAIL** | ././. | 720 (0.0%) | 52 | 0.0000 | 12.200/0.00 | 1.6% (0.208/0) | 4.7 (2.385) | 2.3 (0.840) | Imperial length (in) + Fahrenheit (F) + Vickers (HV) |
| `S098_MET_HV` | S | `I_units_errors` | **A** | Y/Y/. | 0 (100.0%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.009/0) | 1.0 (0.295) | 0.7 (0.195) | Metric (mm, C) + Vickers (HV) |
| `S099_MIX_IN_C` | S | `I_units_errors` | **FAIL** | ././. | 2 (98.4%) | 0 | 0.0000 | 24.400/0.00 | 1.1% (0.296/0) | 0.3 (0.205) | 0.0 (0.000) | Mixed units: inches (in) + Celsius (C) + RC |
| `S100_BELOW_AC1` | S | `I_units_errors` | **FAIL** | ././. | — | — | — | — | — | — | — | Did not abort when AC3.EXE aborted |
| `R001_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R002_RAND` | R | `R_random_M2` | **FAIL** | ././. | 527 (64.8%) | 0 | 0.0012 | 0.000/0.00 | 0.6% (0.180/0) | 0.3 (0.250) | 0.0 (0.000) | Rand RND002(C=1.08,Si=0.66) CNV1000 round 6mm M2 Aus=980.3C GS=6.0 |
| `R003_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R004_RAND` | R | `R_random_M2` | **FAIL** | ././. | 62 (59.7%) | 0 | 0.0006 | 0.000/0.00 | 30.1% (7.484/3) | 12.7 (7.635) | 0.0 (0.000) | Rand 1090(C=0.90,Si=0.03) BRINE round 35mm M2 Aus=865.1C GS=9.0 |
| `R005_RAND` | R | `R_random_M2` | **FAIL** | ././. | 792 (37.0%) | 0 | 0.0001 | 0.000/0.00 | 85.1% (33.331/100) | 46.1 (45.730) | 0.0 (0.000) | Rand RND005(C=0.46,Si=1.48) AIR flat 6mm M2 Aus=1006.4C GS=10.0 |
| `R006_RAND` | R | `R_random_M2` | **FAIL** | ././. | 96 (61.1%) | 0 | 0.0005 | 0.000/0.00 | 0.4% (0.133/0) | 0.3 (0.030) | 0.0 (0.000) | Rand RND006(C=0.63,Si=1.44) WATER flat 15mm M2 Aus=1011.5C GS=9.0 |
| `R007_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R008_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R009_RAND` | R | `R_random_M2` | **FAIL** | ././. | 725 (1.9%) | 48 | 0.0000 | 0.000/0.00 | 6.2% (2.067/0) | 1.5 (1.500) | 0.0 (0.000) | Rand RND009(C=0.76,Si=0.24) CNV1000 round 4mm M2 Aus=866.3C GS=7.0 [FRC] |
| `R010_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R011_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R012_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R013_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R014_RAND` | R | `R_random_M2` | **FAIL** | ././. | 1 (99.3%) | 0 | 0.0000 | 0.000/0.00 | 1.4% (0.388/0) | 0.4 (0.360) | 0.2 (0.190) | Rand 5145(C=0.45,Si=0.30) OIL round 35mm M2 Aus=979.3C GS=4.0 Tmpr=404.5C*1.0 |
| `R015_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R016_RAND` | R | `R_random_M2` | **FAIL** | ././. | 2 (93.3%) | 0 | 0.0000 | 36.024/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | Rand 1330(C=0.30,Si=0.30) AIR round 75mm M2 Aus=932.4C GS=6.0 [inRC] |
| `R017_RAND` | R | `R_random_M3` | **FAIL** | ././. | 686 (36.2%) | 0 | 0.0000 | 0.000/0.00 | 99.9% (29.436/62) | 34.5 (27.900) | 27.0 (21.505) | Rand RND017(C=0.30,Si=0.58) CNV333 flat 75mm M3 Aus=904.7C GS=6.0 Tmpr=330.9C*1.0 |
| `R018_RAND` | R | `R_random_M3` | **FAIL** | ././. | 25 (60.0%) | 0 | 0.0001 | 0.000/0.00 | 0.8% (0.267/0) | 0.2 (0.200) | 0.0 (0.000) | Rand 4340(C=0.40,Si=0.30) OIL round 20.0mm M3 Aus=917.4C GS=10.0 |
| `R019_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R020_RAND` | R | `R_random_M2` | **FAIL** | ././. | 280 (63.0%) | 0 | 0.0005 | 0.000/0.00 | 86.1% (7.482/22) | 28.0 (6.760) | 0.0 (0.000) | Rand 1013(C=0.13,Si=0.03) BRINE round 25.2mm M2 Aus=995.1C GS=10.0 |
| `R021_RAND` | R | `R_random_M1` | **FAIL** | ././. | 641 (1.9%) | 0 | 0.0000 | 0.000/0.00 | 93.6% (2.707/11) | 24.9 (3.815) | 0.0 (0.000) | Rand 1109(C=0.09,Si=0.11) CNV333 round 20mm M1 Aus=906.2C GS=8.0 |
| `R022_RAND` | R | `R_random_M1` | **FAIL** | ././. | 553 (74.1%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.002/0) | 0.2 (0.165) | 0.0 (0.000) | Rand RND022(C=0.69,Si=0.83) SEGERBE round 4mm M1 Aus=912.4C GS=6.0 |
| `R023_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R024_RAND` | R | `R_random_M1` | **FAIL** | ././. | 369 (63.0%) | 0 | 0.0008 | 0.000/0.00 | 35.2% (10.458/19) | 7.0 (6.145) | 2.7 (2.070) | Rand 1085(C=0.85,Si=0.03) SEGERBE flat 10mm M1 Aus=838.9C GS=4.0 Tmpr=618.4C*1.0 |
| `R025_RAND` | R | `R_random_M2` | **FAIL** | ././. | 725 (51.9%) | 0 | 0.0001 | 0.000/0.00 | 86.2% (28.714/38) | 16.8 (16.410) | 16.0 (15.645) | Rand 8620(C=0.20,Si=0.30) OIL round 15mm M2 Aus=989.0C GS=7.0 Tmpr=267.7C*1.0 |
| `R026_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R027_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R028_RAND` | R | `R_random_M2` | **FAIL** | ././. | 569 (48.1%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.023/0) | 0.6 (0.385) | 0.0 (0.000) | Rand RND028(C=0.66,Si=0.55) OIL round 25mm M2 Aus=825.5C GS=9.0 |
| `R029_RAND` | R | `R_random_M1` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R030_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R031_RAND` | R | `R_random_M2` | **FAIL** | ././. | 203 (35.1%) | 0 | 0.0013 | 4.803/0.00 | 35.0% (0.583/1) | 1.9 (0.735) | 0.0 (0.000) | Rand 1117(C=0.17,Si=0.11) AIR flat 10mm M2 Aus=989.8C GS=10.0 Carb=1.1/1.67mm [inRC] |
| `R032_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R033_RAND` | R | `R_random_M2` | **FAIL** | ././. | 530 (41.2%) | 0 | 0.0002 | 0.000/0.00 | 0.1% (0.005/0) | 0.9 (0.395) | 0.8 (0.340) | Rand RND033(C=0.70,Si=0.84) OIL round 80.8mm M2 Aus=862.8C GS=8.0 Tmpr=162.8C*1.0 |
| `R034_RAND` | R | `R_random_M1` | **FAIL** | ././. | 0 (100.0%) | 0 | 0.0000 | 12.008/0.00 | 0.9% (0.192/0) | 0.2 (0.120) | 0.0 (0.000) | Rand 4047(C=0.47,Si=0.30) BRINE round 25mm M1 Aus=896.9C GS=8.0 [inRC] |
| `R035_RAND` | R | `R_random_M1` | **FAIL** | ././. | 17 (45.9%) | 0 | 0.0004 | 0.000/0.00 | 0.0% (0.000/0) | 0.1 (0.010) | 0.0 (0.000) | Rand RND035(C=0.12,Si=1.44) CNV333 round 30.0mm M1 Aus=998.9C GS=10.0 |
| `R036_RAND` | R | `R_random_M3` | **FAIL** | ././. | 931 (31.5%) | 0 | 0.0159 | 0.000/0.00 | 100.0% (33.333/60) | 48.6 (48.365) | 46.6 (46.395) | Rand RND036(C=0.41,Si=2.00) A508 round 20mm M3 Aus=954.9C GS=6.0 Tmpr=222.9C*1.0 |
| `R037_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R038_RAND` | R | `R_random_M3` | **FAIL** | ././. | 5 (91.0%) | 0 | 0.0001 | 0.000/0.00 | 42.5% (11.869/22) | 8.5 (6.405) | 0.0 (0.000) | Rand 51100(C=1.00,Si=0.30) WATER round 50mm M3 Aus=843.8C GS=6.0 |
| `R039_RAND` | R | `R_random_M2` | **FAIL** | ././. | 529 (47.9%) | 0 | 0.0001 | 0.000/0.00 | 34.2% (9.636/20) | 5.4 (4.785) | 0.0 (0.000) | Rand 8645(C=0.45,Si=0.30) UNIQUEH flat 35mm M2 Aus=883.9C GS=4.0 |
| `R040_RAND` | R | `R_random_M2` | **FAIL** | ././. | 122 (7.4%) | 64 | 0.0011 | 0.000/0.00 | 40.2% (3.513/9) | 126.7 (25.140) | 69.1 (14.045) | Rand 1029(C=0.29,Si=0.03) SEGERBE flat 50mm M2 Aus=815.4C GS=4.0 Tmpr=380.0C*1.0 [HV] |
| `R041_RAND` | R | `R_random_M1` | **FAIL** | ././. | 4 (63.0%) | 0 | 0.0001 | 0.000/0.00 | 14.7% (4.507/20) | 1.7 (1.575) | 0.6 (0.570) | Rand RND041(C=1.14,Si=1.18) OIL flat 10mm M1 Aus=847.6C GS=9.0 Tmpr=438.0C*1.0 |
| `R042_RAND` | R | `R_random_M2` | **FAIL** | ././. | 600 (1.9%) | 16 | 0.0000 | 0.000/0.00 | 0.4% (0.133/0) | 1.0 (0.870) | 0.0 (0.000) | Rand RND042(C=0.45,Si=0.37) UNIQUEH round 10mm M2 Aus=914.1C GS=4.0 |
| `R043_RAND` | R | `R_random_M2` | **FAIL** | ././. | 592 (41.9%) | 0 | 0.0000 | 0.000/0.00 | 14.4% (4.183/20) | 2.4 (1.835) | 0.2 (0.150) | Rand RND043(C=0.46,Si=1.83) A508 round 50mm M2 Aus=883.2C GS=7.0 Tmpr=559.9C*1.0 |
| `R044_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R045_RAND` | R | `R_random_M3` | **FAIL** | ././. | 517 (2.8%) | 0 | 0.0021 | 44.647/0.00 | 90.1% (17.562/16) | 18.4 (12.600) | 0.0 (0.000) | Rand A508(C=0.25,Si=0.22) CNV333 round 100mm M3 Aus=876.7C GS=8.0 Carb=0.98/2.57mm |
| `R046_RAND` | R | `R_random_M2` | **FAIL** | ././. | 20 (56.3%) | 0 | 0.0008 | 3.646/0.00 | 12.6% (1.310/7) | 5.3 (1.300) | 0.0 (0.000) | Rand 1132(C=0.32,Si=0.11) A508 round 10mm M2 Aus=959.4C GS=6.0 Carb=1.17/1.03mm |
| `R047_RAND` | R | `R_random_M2` | **FAIL** | ././. | 1 (99.3%) | 0 | 0.0000 | 0.000/0.00 | 4.0% (1.253/0) | 0.8 (0.760) | 0.0 (0.000) | Rand 8655(C=0.55,Si=0.30) CNV333 round 15mm M2 Aus=867.3C GS=7.0 |
| `R048_RAND` | R | `R_random_M2` | **FAIL** | ././. | 5 (95.9%) | 0 | 0.0000 | 42.364/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | Rand 1074(C=0.74,Si=0.03) CNV333 round 88.2mm M2 Aus=812.3C GS=5.0 Tmpr=330.7C*1.0 [inRC] |
| `R049_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R050_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R051_RAND` | R | `R_random_M2` | **A** | Y/Y/. | 1 (99.6%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.033/0) | 0.0 (0.000) | 0.0 (0.000) | Rand 8115(C=0.15,Si=0.30) CNV333 flat 20mm M2 Aus=835.0C GS=9.0 |
| `R052_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R053_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R054_RAND` | R | `R_random_M2` | **FAIL** | ././. | 678 (0.0%) | 64 | 0.0018 | 21.302/0.00 | 100.0% (19.913/27) | 280.6 (193.615) | 218.8 (165.530) | Rand 4615(C=0.15,Si=0.30) A508 round 50mm M2 Aus=807.7C GS=4.0 Carb=1.15/2.25mm Tmpr=198.4C*1.0 [FHV] |
| `R055_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R056_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R057_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R058_RAND` | R | `R_random_M2` | **FAIL** | ././. | 26 (97.2%) | 0 | 0.0000 | 0.000/0.00 | 0.2% (0.053/0) | 0.1 (0.080) | 0.0 (0.000) | Rand RND058(C=0.84,Si=1.03) WATER round 75mm M2 Aus=1015.5C GS=7.0 |
| `R059_RAND` | R | `R_random_M2` | **FAIL** | ././. | 6 (61.6%) | 0 | 0.0013 | 0.000/0.00 | 5.4% (0.485/0) | 0.6 (0.170) | 0.0 (0.000) | Rand 1144(C=0.44,Si=0.29) SEGERBE flat 25mm M2 Aus=803.9C GS=9.0 |
| `R060_RAND` | R | `R_random_M1` | **FAIL** | ././. | 233 (66.7%) | 0 | 0.0005 | 7.205/0.00 | 0.1% (0.005/0) | 0.3 (0.145) | 0.0 (0.000) | Rand 1065(C=0.65,Si=0.03) WATER round 15mm M1 Aus=1011.3C GS=10.0 [inRC] |
| `R061_RAND` | R | `R_random_M2` | **FAIL** | ././. | 5 (61.6%) | 0 | 0.0012 | 0.000/0.00 | 3.9% (0.262/0) | 0.6 (0.135) | 0.1 (0.040) | Rand 1525(C=0.25,Si=0.03) SEGERBE round 75mm M2 Aus=807.0C GS=6.0 Tmpr=551.7C*1.0 |
| `R062_RAND` | R | `R_random_M2` | **FAIL** | ././. | 178 (66.8%) | 0 | 0.0000 | 0.000/0.00 | 19.9% (4.257/16) | 2.8 (1.945) | 2.6 (1.650) | Rand 4427(C=0.27,Si=0.30) BRINE flat 10mm M2 Aus=950.4C GS=4.0 Tmpr=477.9C*1.0 |
| `R063_RAND` | R | `R_random_M1` | **FAIL** | ././. | 678 (0.0%) | 52 | 0.0005 | 0.000/0.00 | 15.8% (2.192/11) | 5.7 (1.805) | 4.5 (1.420) | Rand XC80(C=0.82,Si=0.27) WATER round 25mm M1 Aus=807.8C GS=10.0 Tmpr=191.3C*1.0 [FRC] |
| `R064_RAND` | R | `R_random_M2` | **FAIL** | ././. | 608 (48.1%) | 0 | 0.0000 | 0.000/0.00 | 100.0% (31.674/43) | 34.5 (32.915) | 22.9 (21.890) | Rand 1065(C=0.65,Si=0.03) OIL flat 15mm M2 Aus=834.7C GS=10.0 Tmpr=385.0C*1.0 |
| `R065_RAND` | R | `R_random_M1` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R066_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R067_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R068_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R069_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R070_RAND` | R | `R_random_M3` | **FAIL** | ././. | 868 (27.9%) | 0 | 0.0463 | 0.000/0.00 | 72.5% (21.056/20) | 16.7 (15.440) | 8.2 (7.200) | Rand 5046(C=0.46,Si=0.30) UNIQUEH round 25mm M3 Aus=993.5C GS=10.0 Tmpr=588.3C*1.0 |
| `R071_RAND` | R | `R_random_M1` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R072_RAND` | R | `R_random_M2` | **FAIL** | ././. | 730 (0.0%) | 80 | 0.0000 | 0.000/0.00 | 21.2% (6.905/20) | 3.7 (3.585) | 0.0 (0.000) | Rand EN15(C=0.37,Si=0.20) OIL round 10mm M2 Aus=872.2C GS=7.0 [FRC] |
| `R073_RAND` | R | `R_random_M2` | **FAIL** | ././. | 17 (49.5%) | 0 | 0.0004 | 0.000/0.00 | 12.2% (2.828/10) | 5.9 (3.935) | 0.0 (0.000) | Rand 1561(C=0.61,Si=0.03) CNV333 round 15mm M2 Aus=962.6C GS=4.0 |
| `R074_RAND` | R | `R_random_M2` | **FAIL** | ././. | 80 (77.3%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | Rand 8822(C=0.22,Si=0.30) AIR round 35mm M2 Aus=806.9C GS=9.0 |
| `R075_RAND` | R | `R_random_M2` | **FAIL** | ././. | 2 (75.5%) | 0 | 0.0005 | 0.000/0.00 | 12.1% (3.348/2) | 2.7 (2.075) | 10.2 (3.085) | Rand RND075(C=0.94,Si=0.89) WATER flat 25mm M2 Aus=952.7C GS=9.0 Tmpr=623.2C*1.0 |
| `R076_RAND` | R | `R_random_M1` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R077_RAND` | R | `R_random_M3` | **FAIL** | ././. | 11 (68.8%) | 0 | 0.0002 | 0.000/0.00 | 1.7% (0.489/8) | 4.0 (1.840) | 0.0 (0.000) | Rand 1139(C=0.39,Si=0.17) OIL flat 15mm M3 Aus=1003.0C GS=9.0 [HV] |
| `R078_RAND` | R | `R_random_M2` | **FAIL** | ././. | 2 (81.1%) | 0 | 0.0005 | 0.000/0.00 | 0.0% (0.000/0) | 0.1 (0.025) | 0.0 (0.000) | Rand 1552(C=0.52,Si=0.03) WATER flat 4mm M2 Aus=935.1C GS=6.0 |
| `R079_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R080_RAND` | R | `R_random_M2` | **FAIL** | ././. | 755 (0.0%) | 64 | 0.0005 | 0.000/0.00 | 37.9% (4.344/2) | 5.8 (3.215) | 2.6 (0.860) | Rand RND080(C=0.51,Si=0.34) WATER flat 100mm M2 Aus=882.0C GS=9.0 Tmpr=518.5C*1.0 [FRC] |
| `R081_RAND` | R | `R_random_M2` | **FAIL** | ././. | 354 (37.0%) | 0 | 0.0004 | 0.000/0.00 | 64.0% (13.364/15) | 22.9 (9.340) | 11.9 (4.980) | Rand EN15(C=0.37,Si=0.20) CNV333 flat 75mm M2 Aus=817.6C GS=8.0 Tmpr=408.6C*1.0 |
| `R082_RAND` | R | `R_random_M1` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R083_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R084_RAND` | R | `R_random_M2` | **FAIL** | ././. | 25 (47.4%) | 0 | 0.0001 | 0.000/0.00 | 1.6% (0.533/0) | 1.8 (1.800) | 0.0 (0.000) | Rand RND084(C=0.81,Si=1.61) AIR round 4mm M2 Aus=980.8C GS=8.0 |
| `R085_RAND` | R | `R_random_M2` | **FAIL** | ././. | 3 (67.3%) | 0 | 0.0001 | 0.000/0.00 | 45.7% (6.398/18) | 6.5 (2.725) | 0.0 (0.000) | Rand 1045(C=0.45,Si=0.03) OIL round 10mm M2 Aus=995.2C GS=9.0 |
| `R086_RAND` | R | `R_random_M2` | **C** | Y/./. | 1 (99.9%) | 0 | 0.0000 | 0.000/0.00 | 0.1% (0.033/0) | 0.1 (0.090) | 0.0 (0.000) | Rand 1572(C=0.72,Si=0.03) OIL round 4mm M2 Aus=933.2C GS=8.0 Tmpr=248.2C*1.0 |
| `R087_RAND` | R | `R_random_M2` | **B** | Y/Y/Y | 1 (99.6%) | 0 | 0.0000 | 0.000/0.00 | 0.0% (0.000/0) | 0.0 (0.000) | 0.0 (0.000) | Rand RND087(C=0.18,Si=0.09) UNIQUEH flat 20mm M2 Aus=891.2C GS=9.0 |
| `R088_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.1' |
| `R089_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R090_RAND` | R | `R_random_M2` | **FAIL** | ././. | 492 (58.0%) | 0 | 0.0025 | 14.006/0.00 | 86.5% (11.677/23) | 25.3 (9.450) | 23.5 (8.635) | Rand 6118(C=0.18,Si=0.30) WATER round 35mm M2 Aus=946.3C GS=5.0 Carb=1.26/2.43mm Tmpr=243.4C*1.0 |
| `R091_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R092_RAND` | R | `R_random_M3` | **FAIL** | ././. | 548 (50.7%) | 0 | 0.0000 | 0.000/0.00 | 14.5% (3.634/20) | 2.7 (2.125) | 0.0 (0.000) | Rand 51100(C=1.00,Si=0.30) CNV1000 round 50mm M3 Aus=998.7C GS=10.0 |
| `R093_RAND` | R | `R_random_M2` | **FAIL** | ././. | 161 (8.5%) | 45 | 0.0000 | 0.000/0.00 | 36.9% (4.590/1) | 5.3 (3.220) | 0.0 (0.000) | Rand 8642(C=0.42,Si=0.30) BRINE flat 58.5mm M2 Aus=887.9C GS=7.0 |
| `R094_RAND` | R | `R_random_M2` | **FAIL** | ././. | 45 (16.8%) | 45 | 0.0001 | 0.000/0.00 | 0.0% (0.000/0) | 0.2 (0.065) | 0.0 (0.000) | Rand 1065(C=0.65,Si=0.03) OIL round 100mm M2 Aus=1012.8C GS=4.0 |
| `R095_RAND` | R | `R_random_M1` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.9' |
| `R096_RAND` | R | `R_random_M2` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '0.8' |
| `R097_RAND` | R | `R_random_M2` | **FAIL** | ././. | 212 (50.0%) | 0 | 0.0000 | 0.000/0.00 | 36.2% (9.945/2) | 5.5 (4.800) | 4.4 (3.830) | Rand 4142(C=0.42,Si=0.30) UNIQUEH round 50mm M2 Aus=962.6C GS=6.0 Tmpr=390.9C*1.0 |
| `R098_RAND` | R | `R_random_M3` | **FAIL** | ././. | 64 (4.9%) | 64 | 0.0020 | 0.000/0.00 | 1.2% (0.400/0) | 0.4 (0.310) | 0.0 (0.000) | Rand RND098(C=0.30,Si=0.09) OIL round 20mm M3 Aus=809.6C GS=4.0 |
| `R099_RAND` | R | `R_random_M3` | **FAIL** | ././. | — | — | — | — | — | — | — | ValueError: invalid literal for int() with base 10: '1.2' |
| `R100_RAND` | R | `R_random_M3` | **FAIL** | ././. | 917 (53.7%) | 0 | 0.0557 | 1.921/0.00 | 75.2% (25.043/22) | 10.5 (10.415) | 17.0 (16.915) | Rand 1018(C=0.18,Si=0.03) SEGERBE round 4mm M3 Aus=985.1C GS=5.0 Tmpr=425.2C*1.0 [inRC] |
