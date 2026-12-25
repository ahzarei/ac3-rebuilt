# Hardness & Tempering Mathematical Reference (`T187`)

Transcribed directly from `PRGST7HD` (`13BB:4953..8780`) and `RCREG` (`0000:899C..8A46`).

## 1. As-Quenched Microconstituent Hardness (`13BB:50F7..589B`)
Let $v_r = \max(1.0, \text{cooling rate at } 700^\circ\text{C in }^\circ\text{C/hr})$ and $L = \ln(v_r) / 2.303$:
- **Retained Austenite (`50F7`):**
  $$HV_{\text{RA}} = 132 - 4.2\,\text{Ni} + (4.3\,\text{Mo} + 10.3)\,L$$
- **Martensite + Austenite (`510C..52BE`):** Linear in $C$ for $C \le 0.45$, quadratic transition to $HV_{\text{RA}} + 742$ over $0.45 < C \le 0.90$, constant $742(1 - f_{\text{RA}}) + HV_{\text{RA}}$ for $C > 0.90$.
- **Bainite (`5403..552D`):** Piecewise linear/quadratic across $C \le 0.40$, $0.40 < C \le 0.80$, $C > 0.80$, floored at $HV_{\text{FP}}$ whenever $F + P > 0.1\%$.
- **Ferrite + Pearlite (`55C5..5750`):** Piecewise across $C < 0.50$, $0.50 \le C \le 0.90$, $C > 0.90$.
- **Rule of Mixtures (`589B`):** Operates on **unrounded** `PH` floats:
  $$HV_{\text{asqu}} = \frac{(F+P)\,HV_{\text{FP}} + 900\,\text{Fe}_3\text{C} + B\,HV_B + (M+A)\,HV_{\text{MA}}}{100}$$

## 2. Hollomon–Jaffe Tempering Model (`13BB:59C8..6FDE`)
- **Parameter $P$ (`59E9..5A60`):** With $k = 4.6\times 10^{-5}$ if $\text{Mo} > 0.04$ else $8.0\times 10^{-5}$ and `TEMPER_FACTOR` ($f_T$, `0x4D82`):
  $$P = \frac{f_T}{\dfrac{1}{T_{\text{tmpr}} + 273} - k\,\dfrac{\ln t_{\text{min}}}{2.303}}$$
- **Tempered Martensite (`5AF0..65BE`):** Evaluated at $C \in \{0.0, 0.45, 0.90\}$ and interpolated quadratically. At $C=0.90$, `P_knee` reads `CCT([0x4DBC], 2)` (`13BB:6134, 6182`) — note that `[0x4DBC]` persists from the `JAREA3` loop (`4B16..4B33`), so carburized runs read core $A_{c3}$!
- **Tempered Bainite (`670E..6B52`):** Interpolated across $C \in \{0.0, 0.40\}$ with quadratic roll-off to $C = 0.80$.
- **Retained Austenite Decomposition $\Delta\text{RA}$ (`6B5E..6CF8`):** Transforms retained austenite to tempered bainite over $[T_{\text{start}}, T_{\text{start}} + \text{RA}/0.125]$ where $T_{\text{start}} = \max(M_{s,\text{global}}, B_{n,\text{global}} - 200) + 273$ (`6BA7`, `6BB9`).
- **Tempered Ferrite + Pearlite (`6D05..6E21`):** Linear 10% softening when $P - 273 > T_{p,\text{global}}$ using `CCT([0x4DBC], 1)` (`6D59`).
- **Untempered Gate (`6F88..6FDE`):** When $T_{\text{tmpr}} \le 30^\circ\text{C}$, `PRGST7HD` writes the computed `hv_tmpr` into `ASQU_HV` and leaves `TMPR_HV = 0` (`RC = -28.1`).

## 3. Exact HV $\to$ HRC Regression (`RCREG`, `0000:899C..8A46`, `DGROUP+0x6C96..0x6CAE`)
Stored as IEEE-754 double-precision constants in `AC3.EXE`:
$$\text{HRC}(H) = -28.079556126 + 0.26368752595\,H - 0.00027121847\,H^2 + 1.0629\times 10^{-7}\,H^3$$

## 4. `PRGST7HD` Tail (`13BB:7040..8780`)
Audited completely: 100% DOS text/bar-chart TUI rendering (`B$LOCT`, `B$COLR`, `B$USNG`, `B$CSCN`, `B$SCLS`), zero post-`7040` calculation math.
