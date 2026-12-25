# Literature Comparison & Physical Validity Limits (`T188`)

| AC3 v1.2 Model | Literature Heritage | AC3-Specific Modifications | Physical Validity Domain |
|---|---|---|---|
| `Ac1`, `Ac3/Acm`, `Ms` (`CCTCTRL`) | Andrews (1965) empirical regression | Separate `JHISI` branch for $\text{Si} > 0.45,\; 0.25 \le C \le 0.55$; $M_f = M_s - 215^\circ\text{C}$ | Low/medium alloy steels: $0.05 \le C \le 1.30\%$, $\text{Mn} \le 2.5\%$, $\text{Cr} \le 2.5\%$, $\text{Ni} \le 4\%$, $\text{Mo} \le 1.2\%$ |
| Grain Size Shift (`08E5:0B05`) | Grossmann $D_I(C, \text{GS})$ | Cubic polynomial lookup `GS 4.0..10.0` (0.5 steps), $|\Delta C| \le 0.09\%$, $C_c \le 0.80\%$ | ASTM GS 4–10; hypereutectoid $C > 0.80\%$ bypasses shift |
| CCT C-curves (`CCTCTRL` + `JAREA3`) | Kirkaldy & Venugopalan (1983) / Maynier | Empirical parabolic F/P & cubic-tangent Bainite curves (`SBJPEAR`, `JBAIN`, `JBAIN1`) | Continuous cooling; does not model isothermal salt-bath holding |
| Martensite Fraction (`JAREA3:0CAE`) | Koistinen–Marburger (1959) | $\alpha = 0.016\,\text{K}^{-1}$ (classic KM uses $0.011\,\text{K}^{-1}$), $0.1\%$ RA floor | Cryogenic quenching down to $-120^\circ\text{C}$ supported |
| As-Quenched & Tempered HV (`PRGST7HD`) | Maynier / Blondeau (1973) + Hollomon–Jaffe (1945) | Carbon knees at $0.40/0.45/0.50/0.80/0.90\%$; Mo threshold at $0.04\%$; RA decomposition $\Delta\text{RA}$ | Temper temps $30\text{–}680^\circ\text{C}$; `TEMPER_FACTOR` scales $P$ linearly |
| `HV -> HRC` (`RCREG`) | ASTM E140 cubic fit | Double-precision cubic polynomial (`DGROUP+0x6C96..0x6CAE`) | Valid for $200 \lesssim HV \lesssim 980$ (returns `-28.1` at `HV = 0`) |
