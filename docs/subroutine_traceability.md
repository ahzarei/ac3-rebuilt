# Complete 34-Subroutine Traceability Matrix (`T189`)

Maps 100% of the 34 public subroutines discovered via CodeView NB00 (`tools/nb00_symbols.json`) in `AC3.EXE` (`19` in `3A.OBJ`, `13` in `32A.OBJ`, `2` in `33A.OBJ`) to their verified Python implementations and test suites.

| # | Module | Subroutine | Address (`SEG:OFF`) | Size | Python Implementation | Tests |
|---:|---|---|---|---:|---|---|
| 1 | `3A.OBJ` | `MAIN` (I/O, batch, grid) | `0000:0000..7061` | 28,769 B | `data_loader.py`, `exporters.py`, `simulator.py`, `validation.py`, `libraries.py`, `carburizing.py` | `test_io.py`, `test_validation.py`, `test_golden_suite.py` |
| 2 | `3A.OBJ` | `BOX` | `0000:7061..70D4` | 115 B | DOS CGA/EGA UI (out of scope per protocol) | N/A (legacy DOS UI) |
| 3 | `3A.OBJ` | `BOXDRAW` | `0000:70D4..79D6` | 2,306 B | Replaced by `plotting.py` | `test_plotting.py` |
| 4 | `3A.OBJ` | `C.COLOR` | `0000:79D6..7A0B` | 53 B | Replaced by `plotting.py` (`classic_dos` theme) | `test_plotting.py` |
| 5 | `3A.OBJ` | `CARBON.AXIS` | `0000:7A0B..7C88` | 637 B | `axes.py:carbon_axis_ticks` | `test_cct_diagram.py` |
| 6 | `3A.OBJ` | `CURRENT.AMB` | `0000:7C88..8038` | 944 B | `heat_transfer.py:current_ambient_exact` | `test_heat_transfer.py`, `S068..S075` |
| 7 | `3A.OBJ` | `DDEPTH` | `0000:8038..8083` | 75 B | `units.py:ddepth` | `test_units.py`, `S096..S099` |
| 8 | `3A.OBJ` | `DEPTH.AXIS` | `0000:8083..84E0` | 1,117 B | `axes.py:depth_axis_ticks` | `test_cct_diagram.py` |
| 9 | `3A.OBJ` | `DTEMP` | `0000:84E0..8533` | 83 B | `units.py:dtemp` | `test_units.py`, `S096..S099` |
| 10 | `3A.OBJ` | `DUNIT` | `0000:8533..856E` | 59 B | `units.py:dunit` | `test_units.py` |
| 11 | `3A.OBJ` | `FILESPACE` | `0000:856E..85D2` | 100 B | `units.py:filespace` | `test_units.py` |
| 12 | `3A.OBJ` | `FTOC` | `0000:85D2..862D` | 91 B | `units.py:ftoc` | `test_units.py` |
| 13 | `3A.OBJ` | `HARDNESS.AXIS` | `0000:862D..8951` | 804 B | `axes.py:hardness_axis_ticks` | `test_cct_diagram.py` |
| 14 | `3A.OBJ` | `INTOMM` | `0000:8951..899C` | 75 B | `units.py:intomm` | `test_units.py` |
| 15 | `3A.OBJ` | `RCREG` | `0000:899C..8A46` | 170 B | `units.py:rcreg` (`DGROUP+0x6C96..0x6CAE`) | `test_units.py`, `test_hardness.py` |
| 16 | `3A.OBJ` | `SINGLINIT` | `0000:8A46..8AA2` | 92 B | `simulator.py:_prepare_carbon_and_depth_grid` | `test_io.py`, `S001..S100` |
| 17 | `3A.OBJ` | `TENTOTHE` | `0000:8AA2..8B29` | 135 B | `units.py:tentothe`, `qb_math.py:fpa_tentothe` | `test_units.py` |
| 18 | `3A.OBJ` | `TITLE` | `0000:8B29..8DAB` | 642 B | DOS splash screen (out of scope) | N/A |
| 19 | `3A.OBJ` | `TUNIT` | `0000:8DAB..8DE6` | 59 B | `units.py:tunit` | `test_units.py` |
| 20 | `3A.OBJ` | `ZEROCLOSE` | `0000:8DE6..8E46` | 96 B | `units.py:zeroclose` | `test_units.py` |
| 21 | `32A.OBJ` | `CALC.AGIT` | `08E5:0052..0088` | 54 B | `heat_transfer.py:calc_agit_exact` | `test_heat_transfer.py`, `S066..S067` |
| 22 | `32A.OBJ` | `CALC.HCP` | `08E5:0088..01BC` | 308 B | `heat_transfer.py:calc_hcp_exact` | `test_heat_transfer.py` |
| 23 | `32A.OBJ` | `CALC.HT` | `08E5:01BC..02DD` | 289 B | `heat_transfer.py:calc_ht_exact` | `test_heat_transfer.py`, `S050..S058` |
| 24 | `32A.OBJ` | `CALC.K` | `08E5:02DD..036F` | 146 B | `heat_transfer.py:calc_k_exact` | `test_heat_transfer.py` |
| 25 | `32A.OBJ` | `CCTCTRL` | `08E5:036F..5AFE` | 22,415 B | `metallurgy.py:compute_cct_parameters` (+ helpers) | `test_metallurgy.py`, `S010..S049` |
| 26 | `32A.OBJ` | `CCTSCREE` | `08E5:5AFE..78BB` | 7,613 B | `cct_diagram.py:extract_cct_curves` / `build_cct_diagram` | `test_cct_diagram.py`, `test_plotting.py` |
| 27 | `32A.OBJ` | `JBAIN` | `08E5:78BB..7F26` | 1,643 B | `metallurgy.py:_sb_jbain` | `test_metallurgy.py` |
| 28 | `32A.OBJ` | `JBAIN1` | `08E5:7F26..86D1` | 1,963 B | `metallurgy.py:_sb_jbain1` | `test_metallurgy.py`, `S028/R021/R029` |
| 29 | `32A.OBJ` | `JHISI` | `08E5:86D1..90C0` | 2,543 B | `metallurgy.py:compute_cct_parameters` (`jhisi_*`) | `test_metallurgy.py`, `S026..S031` |
| 30 | `32A.OBJ` | `JPRAT2` | `08E5:90C0..A40C` | 4,940 B | `heat_transfer.py:solve_jprat2_analytical`, `solve_jprat2_fdm` | `test_heat_transfer.py`, `199/199` Golden |
| 31 | `32A.OBJ` | `JPROT2` | `08E5:A40C..A5F5` | 489 B | `heat_transfer.py:_jprot2_pair` | `test_heat_transfer.py` |
| 32 | `32A.OBJ` | `JTCOOL` | `08E5:A5F5..A9BC` | 967 B | `heat_transfer.py:compute_jtcool_curve` | `test_heat_transfer.py`, `test_cct_diagram.py` |
| 33 | `32A.OBJ` | `SBJPEAR` | `08E5:A9BC..AD52` | 918 B | `metallurgy.py:_sb_pear` | `test_metallurgy.py` |
| 34 | `33A.OBJ` | `JAREA3` | `13BB:0052..4953` | 18,689 B | `metallurgy.py:compute_node_phases` | `test_metallurgy.py`, `200` Golden |
| 35 | `33A.OBJ` | `PRGST7HD` | `13BB:4953..8780` | 15,917 B | `hardness.py:compute_hardness_exact` + `simulator.py` | `test_hardness.py`, `199/199` Golden |

*(Row 1 is `MAIN` + rows 2–35 cover all 34 public NB00 subroutines.)*
