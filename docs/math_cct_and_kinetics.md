# CCT Diagrams & Transformation Kinetics Reference (`T186`)

Transcribed directly from `32A.OBJ` (`CCTCTRL`, `JHISI`, `SBJPEAR`, `JBAIN`, `JBAIN1`, `CCTSCREE`) and `33A.OBJ` (`JAREA3`).

## 1. Critical Temperatures & Austenitizing (`CCTCTRL`, `08E5:036F..1C09`)
- **ASTM Grain Size Shift (`08E5:0B05..128E`):** Matches Grossmann $D_I(C, \text{GS})$ cubic polynomials (`GS = 4.0..10.0` in 0.5 steps) to $D_I(C_{\text{eff}}, 7.0)$ in $0.01\%$ C steps within $|\Delta C| \le 0.09\%$ for $C \le 0.80\%$, then clamps $C_c = \min(0.80, C_{\text{eff}})$ (`08E5:08B2..08D7`).
- **Carbon Solubility Cap (`08E5:1324..14F8`):** Limits dissolved austenite carbon at $T_{\text{aus}}$ for hypereutectoid steels.
- **Incomplete Austenitizing (`08E5:063B..0885`):** When $A_{c1} < T_{\text{aus}} < A_{c3}/A_{cm}$, computes undissolved ferrite (hypoeutectoid) or undissolved $\text{Fe}_3\text{C}$ with alloy partitioning (hypereutectoid). Aborts with `BelowAc1Error` if $T_{\text{aus}} \le A_{c1}$ (`08E5:1891..18A7`).
- **High-Silicon Branch (`JHISI`, `08E5:86D1..90C0`):** Triggered strictly when $\text{Si} > 0.45$ and $0.25 \le C \le 0.55$, with austenitizing time clamped at `min(100, 1 if t<=0 else t)` (`08E5:0388, 2948`).
- **Standard Critical Temperatures (`08E5:15FC..1C09`):**
  - $A_{c1} = 735 - 13\,\text{Mn} + 7\,\text{Cr} - 10\,\text{Mo} - 8\,\text{Ni} - 1.7\,\text{Ni}^2$
  - $A_{c3}/A_{cm}$: piecewise quadratic/linear across $C \le C_{\text{eut}}$ and hypereutectoid $C > C_{\text{eut}}$.
  - $M_s$: Andrews-type composition model; $M_f = M_s - 215^\circ\text{C}$.

## 2. C-Curve Parameterization (`SBJPEAR`, `JBAIN`, `JBAIN1`, `3FB4`)
- **`CCTCTRL:3FB4` (`08E5:419C..5AE9`):** Populates all 35 `CCT` rows, computing $r_{17}, r_{21}, r_{35}$ from $C_c$-derived $A_{c3,cc}$ and $M_{s,cc}$ (`08E5:4FF4, 543B, 591C`).
- **`SBJPEAR` (`08E5:A9BC..AD52`):** Computes $(t_p(\%), T_p(\%))$ for proeutectoid F/$\text{Fe}_3\text{C}$ + Pearlite.
- **`JBAIN` (`08E5:78BB..7F26`):** Computes $(t_b(\%), T_b(\%))$ in IEEE-754 `float32` using the tangent time shift $\tan((\%-40)/63.662) + 0.7265$.
- **`JBAIN1` (`08E5:7F26..86D1`):** Decade-step intersection finder (`step = 50 -> -5 -> +0.5 -> ...`) bounded by `ACCURACY_MODE [0x4DFE]` (`1/2/3`).

## 3. Cooling-Curve Integrator (`JAREA3`, `13BB:0052..4953`)
- Steps over cooling steps $k = 1 \dots 53$ while $T_k > T_{\text{amb}} + 0.2778^\circ\text{C}$ (`PRGST7HD:4B95..4BB1`).
- Tracks region state `[0x4DB6]` across Ferrite/Carbide/Pearlite (`T >= Bs`), Bainite (`Bs > T > Ms` and bainite-below-$M_s$ curve), Pearlite/Bainite overlap (`3020`, `324D`, `373C`, `3CAB`, `42E7`), Martensite/Bainite overlap (`443F`), and Koistinen-Marburger martensite (`0CAE`):
  $$f_M = 1 - \exp\!\left(-0.016\,(M_s - T)\right)$$
- Nose-crossing 10-step log walk (`13BB:1352..137D`, `2E4C..2F44`) steps $X_t \leftarrow X_t \cdot (t_{\text{eff},2}/X_t)^{0.1}$ up to 10 iterations.
- Cumulative phase bookkeeping (`13BB:229C..25AD`) enforces mass conservation to $100.0\%$ with $0.1\%$ retained-austenite floor whenever martensite is present.
