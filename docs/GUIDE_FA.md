# راهنمای جامع موتور بازسازی‌شده MMI AC3 v1.2 (`ac3-rebuilt v1.0.0`)

این پروژه بازسازی دقیق و مبتنی بر مهندسی معکوس باینری برنامه **MMI AC3 v1.2** (نوشته‌شده به زبان QuickBASIC 4.5 در سال ۱۹۸۹) برای شبیه‌سازی عملیات حرارتی فولادها (آستنیته‌کردن، کوئنچ، کربن‌دهی سطحی و تمپرینگ) است.

## خلاصه دقت و اعتبارسنجی
- **۲۰۰ پرونده طلایی واقعی `AC3.EXE` (`S001..S100` و `R001..R100`)**:
  - **Tier C (مهندسی):** `200 / 200` (**۱۰۰٪**)
  - **Tier A (دقت سخت‌گیرانه):** `197 / 200` (**۹۸.۵٪**)
  - **Tier B (نزدیک به یکسان‌بیت):** `193 / 200` (**۹۶.۵٪**)
- **انتقال حرارت (`T_int`, `QUEN`, `HTCOEF`)**: `199 / 199` (**۱۰۰٪ Tier-A**)
- **سختی (`ASQU`, `TMPR`, `RC`/`HV`)**: `199 / 199` (**۱۰۰٪ Tier-A**)
- **کربن‌دهی (`Depth`, `%C`)**: `199 / 199` (**۱۰۰٪ Tier-B**، خطا `0.000 mm` و `0.00% C`)
- **داده‌های درسی `AISI 1070` و `AISI 5015`**: میانگین خطای سختی **`0.006 RC`** (`0.000 RC` در تمپرینگ ۱۰۷۰ و `0.010 RC` در تمپرینگ ۵۰۱۵).

## نحوه اجرا در پایتون

```python
from ac3_engine import DATA_DIR, load_matldata, load_qudata, run_simulation
from ac3_engine.plotting import plot_dashboard_4panel

steels = load_matldata(DATA_DIR / "MATLDATA.LIB")
qu = load_qudata(DATA_DIR / "QUDATA.LIB")

sim = run_simulation(
    steels["4140"], qu["OIL"].h_values,
    diameter_mm=25.0, aus_temp_c=860.0,
    temper_temp_c=400.0, temper_time_min=60.0,
)
print(f"Surface: {sim.nodes[0].asqu_rc} -> {sim.nodes[0].tmpr_rc} RC")
fig = plot_dashboard_4panel(sim, theme="publication")
fig.savefig("dashboard.png")
```

## نحوه استفاده از خط فرمان (`CLI`)

```powershell
python -m ac3_engine.cli sim --steel 1070 --quenchant WATER --diameter 20 --temper-temp 400 --temper-time 60
python -m ac3_engine.cli run ac3_engine/data/Default.ac3 --prn out.prn --xlsx out.xlsx --pdf report.pdf --plots-dir plots
python -m ac3_engine.cli sweep --steel 5015 --param diameter_mm --values 4,10,20,50,100 --metric core_asqu_rc
python -m ac3_engine.cli lib steels search 414
```

## مثال‌های آماده در پوشه `examples/`
1. `01_basic_quench.py` — کوئنچ و تمپرینگ استاندارد فولاد ۴۱۴۰
2. `02_tempering_curves.py` — منحنی‌های تمپرینگ فولاد ۱۰۷۰
3. `03_carburizing.py` — کربن‌دهی سطحی فولاد ۸۶۲۰
4. `04_parametric_sweep.py` — جاروب پارامتریک موازی قطر قطعه
5. `05_verify_golden_prn.py` — مقایسه خروجی موتور با فایل `.PRN` واقعی `AC3.EXE`
