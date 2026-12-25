# Heat Transfer Mathematical Reference (`T185`)

Every equation below is transcribed directly from `32A.OBJ` (`08E5:`) and `3A.OBJ` (`0000:7C88..8038`).

## 1. Material & Surface Properties (`08E5:0052..036F`)
- **`CALC.AGIT` (`08E5:0052..0088`):**
  $$h_{\text{eff}} = h + 0.0008 \cdot \max(0, v_{\text{agit}})$$
- **`CALC.HT` (`08E5:01BC..02DD`):** Piecewise linear interpolation over $h_0 \dots h_9$ at $0, 100, \dots, 900^\circ\text{C}$ using QuickBASIC `INT(T/100)` floor: returns $h_0$ when $\lfloor T/100 \rfloor \le 0$ or $h_1 = 0$, $h_9$ when $\lfloor T/100 \rfloor \ge 9$.
- **`CALC.K` (`08E5:02DD..036F`):**
  $$k(T) = \max\!\left(10^{-6},\; \frac{36.1 - 7.84\,C - 0.815\,\text{Ni} - 1.93\,\text{Cr} - 0.00789\,T}{242.0}\right) \;\left[\frac{\text{cal}}{\text{cm}\cdot\text{s}\cdot^\circ\text{C}}\right]$$
- **`CALC.HCP` (`08E5:0088..01BC`):** Fe–C molar heat capacity scaled by `0.9991`:
  $$c_p(T) = 0.9991\,\frac{12\,x_C + x_{\text{Fe}}(6.156 + 0.001932\,T - 4.278\times 10^{-7}\,T^2)}{0.12\,C + 0.5585(100 - C)}$$

## 2. Variable Quench Bath Ambient (`CURRENT.AMB`, `0000:7C88..8038`)
Tracks thermal energy extracted from the steel volume (linear $dr$ for flat plates, annular $r\,dr$ for cylinders) and linearly raises $T_{\text{amb}}(t)$ from $T_{\text{start}}$ to $T_{\text{end}}$ proportional to remaining enthalpy, clamped to $[T_{\text{start}}, T_{\text{end}}]$. Post-quench final ambient ramp (`08E5:92D0..93F4`) transitions cooled nodes from $T_{\text{end}}$ down to $T_{\text{final\_amb}}$ (enabling cryogenic quenching to $-120^\circ\text{C}$).

## 3. Mode 1 & Mode 2 Analytical Solver (`JPRAT2`, `08E5:919B..9792` + `JPROT2`, `08E5:A40C..A5F5`)
- Effective constant properties: $k = 0.075$, $c_p = 0.15$, $\rho = 7.82$, $L_{\text{eff}} = R_{\text{cm}}\cdot g$ ($g=1.0$ flat, $0.6$ round), $\text{Bi}^{-1} = k / (h_{\text{eff}}\,L_{\text{eff}})$.
- Effective $h_{\text{bar}}$ (`AC3A:51B3..53C4`): average of `CALC.HT` sampled in $25^\circ\text{C}$ steps from $T_{\text{end}}$ to $T_0$ in IEEE-754 `float32`.
- Eigenvalues $\lambda_n$ solve $\lambda \tan\lambda = \text{Bi}$ via `JPROT2` pair bisection; truncated when $0.995 \le \sum A_n \le 1.005$ or $n = 498$.
- Dimensionless temperature $\theta(x^*, \text{Fo}) = \sum_n A_n \exp(-\lambda_n^2 \text{Fo})$ stopped when $\lambda_n^2 \text{Fo} > 30$ (`9687`) or $|(\theta_{\text{prev}} - \theta)/\theta| \le 5\times 10^{-5}$ (`9705`), executed on the exact `float32` time grid $t_0=0, t_1=1, t_k = 1.25\,t_{k-1}$.

## 4. Mode 3 Explicit Finite-Difference Solver (`JPRAT2`, `08E5:9797..A401`)
- Uniform $N=8$ spatial grid across $R_{\text{cm}}$ ($\Delta r = R_{\text{cm}} / 7$) with temperature-dependent $k_i(T_i)$, $c_{p,i}(T_i)$, and $h(T_0)$.
- Adaptive stability step $\Delta t = \min(\Delta t_{\text{surf}}, \Delta t_{\text{int}}) / (\text{safety} \cdot g_{\Delta t})$ ($g_{\Delta t} = 1.0$ flat, $1.2$ round), restarting with $\text{safety} \leftarrow \text{safety}^2$ if any interior node increases by $> 0.001^\circ\text{C}$ (aborting with `HeatTransferDivergenceError` if $\text{safety} > 3.0$, `08E5:A0C9`).
- Early exit once all 8 nodes reach $T_{\text{amb}} + 0.2777^\circ\text{C}$ (`08E5:A36A..A3FE`).

## 5. CCT Cooling Overlay (`JTCOOL`, `08E5:A5F5..A9BC`)
Computes exact $t_{\text{zero}}$ by linear interpolation of the $A_{c3}$ crossing and outputs $(\log_{10}(t - t_{\text{zero}}), T)$ using `LN10 = 2.303`.
