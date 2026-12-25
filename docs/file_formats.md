# MMI AC3 v1.2 — File Formats Specification (`T184`)

All formats are verified verbatim against `3A.OBJ` (`0000:2B56..2EE0`, `0000:5D5E..624F`) and real `AC3.EXE` outputs.

## 1. `.AC3` v1.2 Case Input File (28 CRLF Lines, ASCII)
1. `"1.2"` — format version string.
2. `temper_factor, geom_flag, end_quench_temp, accuracy_mode, "quench_source"` (`geom_flag`: `0`=round, `-1`=flat; `accuracy_mode`: `1/2/3`).
3. `h[1], h[2], ..., h[9]` — 9 heat-transfer coefficients at `100..900°C` (`cal/cm^2/s/°C`).
4. `is_mm, is_c, "RC"|"HV", c_surface, case_depth_mm, aus_time, diameter_mm, "matl_source", "  NAME "` (`-1`=True, `0`=False; 7-char right-padded name).
5. `C, Mn, Ni, Cr, Mo, Si, V, Cu, Al_W, P, grain_size` — 10-element steel composition (wt%) + ASTM grain size.
6. `"UNIFORM"|"NON-UNIFORM", start_quench_temp, final_ambient_temp, aus_temp, aus_time, hrd_max_1, hrd_max_2, carb_max`.
7. `"TITLE", " QUENCH", h_min, agitation_cm_s, temper_temp, temper_time`.
8. `custom_carbon_flag, flag2, flag3` (`0,0,0` standard; `-1,0,0` custom imported profile).
9–28. 20 lines of `depth_mm, carbon_pct` (ignored when line 6 is `"UNIFORM"` per `0000:1A8E`).

## 2. `.PRN` Output Report (88 CRLF Lines, `0000:5D5E..624F`)
- Lines `1..7`: Case title, `METALLURGICAL RESULTS`, column headers (`NODE DEPTH %C FE3C MART BAIN PEARL FERR AUST ASQU TMPR`, unit row `(mm)|(in)` and `(RC)|(HV)`).
- Lines `8..27`: 20 nodal rows formatted with QuickBASIC `PRINT USING` half-away-from-zero single-precision rounding (`qb_round1`).
- Lines `28..34`: Two blank lines + `COOLING DATA` header.
- Lines `35..88`: 54 time steps (`t = 0, 1.0, 1.25, ... s`), integer `QUEN`, 4-decimal `HTCOEF`, and 20 integer nodal temperatures in active display units (`°C` or `°F`).

## 3. `.TMP` Cooling Data File (61 CRLF Lines)
- Two blank lines followed verbatim by the 59-line `COOLING DATA` block from `.PRN`.

## 4. `MATLDATA.LIB` & `QUDATA.LIB`
- **`MATLDATA.LIB`:** Header count + 173 steels, each with 7-char right-padded steel designation and 10 element percentages (`C, Mn, Ni, Cr, Mo, Si, V, Cu, Al_W, P`).
- **`QUDATA.LIB`:** Header count + quenchants (`BRINE`, `WATER`, `OIL`, `AIR`, `CNV1000`, `UNIQUEH`, `SEGERBE`, `CNV333`, `A508`), stored scaled by `10^4` (`h_real = h_stored * 1e-4`).

## 5. `CARB-CALC` Profile Import
- Pairs of `(depth, %C)` linearly interpolated onto AC3's 20-node depth grid (`ac3_engine/carburizing.py:load_carb_calc_profile`).
