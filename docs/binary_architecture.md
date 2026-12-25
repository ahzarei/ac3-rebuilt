# MMI AC3 v1.2 — Binary Architecture & DGROUP Memory Map (`T183`)

## 1. Executable Structure (`C:\AC3\AC3.EXE`)
- **Compiler / Linker:** Microsoft QuickBASIC 4.5 (1989) with `/FPa` Alternate Math software IEEE-754 floating-point library (zero x87 8087 FPU opcodes).
- **Packing & Debug Info:** Microsoft EXEPACK (`tools/unpack_ac3.py` -> `tools/ac3_unpacked.bin`) with intact CodeView NB00 public symbol table (`tools/nb00_symbols.json`).
- **Memory Layout (`ac3_unpacked.bin`):**
  - `3A.OBJ` (`seg 0x0000`, `36,422 B`): `MAIN` (`0000:0000..7061`) + 19 public subroutines (`0000:7061..8E46`)
  - `32A.OBJ` (`seg 0x08E5`, `44,370 B`): 13 public subroutines (`CALC.AGIT`..`SBJPEAR`)
  - `33A.OBJ` (`seg 0x13BB`, `34,688 B`): `JAREA3` (`13BB:0052..4953`) + `PRGST7HD` (`13BB:4953..8780`)
  - QuickBASIC Runtime (`seg 0x1C33`): File/Console/String I/O (`B$OPEN`, `B$PRTU`, `B$GOSA`, etc.)
  - Alternate Math Runtime (`seg 0x24A9`): IEEE-754 `float32` arithmetic (`0F3A..0F7E`), 8+24-bit split (`10C0..1104`), Cody-Waite `B$LOG4` (`182C`), `B$EXP4` (`18DA`), `B$POW4` (`1944`), `B$COS4`/`B$SIN4` (`1AF8`/`1B11`), `B$TAN4` (`1AB2`).
  - `DGROUP` (`seg 0x279D`, linear `0x279D0`): `COMMON SHARED` arrays (`0x0000..0x4BFF`), scalar globals (`0x4C00..0x519E`), string literals & `DATA` tables (`0x51A0..0x86F0`).

## 2. Key `DGROUP` Globals & Arrays (`tools/dgroup_map.json`)

| DGROUP Offset | Symbol | Type | Role |
|---:|---|---|---|
| `0x113C` | `ARR_113C` | `f32[21]` | Per-node `log10(vr_700)` cooling rate |
| `0x2778` | `t_curr` | `f32[21]` | Current cooling-step times |
| `0x27CC` | `T_curr` | `f32[21]` | Current cooling-step nodal temperatures |
| `0x2820` | `CCT` | `f32[35,21]` | Per-node CCT table (rows `1..35`: `Ac1`, `Ac3`, `Ms`, `Mf`, noses, slopes) |
| `0x33F0` | `ASQU_HV` | `f32[21]` | As-quenched Vickers hardness per node |
| `0x361A` | `PH` | `f32[6,21]` | Unrounded 6-phase fractions (`Fe3C`, `F`, `P`, `B`, `M`, `RA`) |
| `0x3982` | `ARR_3982` | `f32[54,21]` | 54-step x 20-node cooling temperature matrix |
| `0x4B8E` | `ARR_4B8E` | `f32[54]` | 54-step time grid (`0, 1, 1.25, 1.25^2, ...`) |
| `0x4C96..0x4C9E` | `QUEN_TEMP / END_QUENCH / AMB_TEMP` | `f32` | Quench bath & final ambient temperatures (°C) |
| `0x4CB6` | `AUS_TEMP` | `f32` | Austenitizing temperature (°C) |
| `0x4CD2..0x4D3C` | `C_cur, Cr, Mn, Mo, Ni, Si` | `f32` | Active composition & CCT global scalars (`Ms=0x4D28`, `Bn=0x4CBA`, `Tp=0x4D34`) |
| `0x4D54` | `LN10` | `f32` | QuickBASIC constant `2.303` (`DGROUP+0x646A`) |
| `0x4D82` | `TEMPER_FACTOR` | `f32` | Hollomon-Jaffe tempering factor |
| `0x4DBC` | `G_4DBC_CCTCTR` | `i16` | Active CCT column index (`1..20`; stays `20` or `1` in hardness loop!) |
| `0x4DC6 / 0x4DCA` | `C_SURF / CASE_DEPTH` | `f32` | Carburizing surface carbon (%) and case depth (mm) |
| `0x4DD8 / 0x4DDA` | `IS_MM / IS_C` | `i16` | Unit flags (`-1` = metric/Celsius, `0` = inch/Fahrenheit) |
| `0x4DE2 / 0x4DE6` | `TMPR_TEMP / TMPR_TIME` | `f32` | Tempering temperature (°C) and time (min) |
| `0x4DF6` | `ERROR_ABORT_FLAG` | `i16` | Non-zero on `T_aus <= Ac1` or FDM divergence |
| `0x4DFE` | `ACCURACY_MODE` | `i16` | `1` (Lowest), `2` (Standard analytical), `3` (Extended N=8 FDM) |
| `0x4E16` | `AGITATION` | `f32` | Quenchant agitation velocity (cm/s) |
| `0x4E1E` | `HARDNESS_SCALE` | `str` | `"RC"` or `"HV"` |
| `0x4E4A` | `GEOM_FLAG` | `i16` | `0` = Round bar, `-1` = Flat plate |
| `0x4E56` | `BATCH_MODE` | `i16` | `-1` when invoked as `AC3.EXE <STEM>` |
| `0x6C96..0x6CAE` | `RCREG` doubles | `f64[4]` | Exact cubic HV -> RC conversion coefficients |
| `0x7A72` | `CARB_WEIGHTS` | `f32[18]` | Exact 18-node carburizing weight table (`DATA`) |
| `0x7F19..0x806C` | `/FPa` constants | `f32/f64` | Cody-Waite `LOG4`/`EXP4`/`POW4`/`SIN4` coefficients |
