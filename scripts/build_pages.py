"""
Build the static GitHub Pages bundle (`_site/`) for MMI AC3 v1.2 Web GUI (Pyodide WASM).

Produces:
  _site/
    .nojekyll
    index.html          (with AC3_STATIC_MODE = true & relative asset URLs)
    styles.css
    api.js
    charts.js
    app.js
    pyodide-worker.js
    ac3_bundle.zip      (pure-Python ac3_engine + data/*.LIB + Default.ac3)
"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC_SRC = ROOT / "ac3_engine" / "gui" / "static"
OUT_DIR = ROOT / "_site"


def _find_data_dir() -> Path:
    for candidate in (ROOT / "ac3_engine" / "data", ROOT / "data"):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError(f"Could not find AC3 data directory under {ROOT}")


def build(out_dir: Path = OUT_DIR) -> Path:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Copy static assets
    for name in ("styles.css", "api.js", "charts.js", "app.js", "pyodide-worker.js"):
        shutil.copy2(STATIC_SRC / name, out_dir / name)

    # 2. Rewrite index.html for static GitHub Pages hosting
    html = (STATIC_SRC / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/static/styles.css"', 'href="./styles.css"')
    html = html.replace('src="/static/api.js"', 'src="./api.js"')
    html = html.replace('src="/static/charts.js"', 'src="./charts.js"')
    html = html.replace('src="/static/app.js"', 'src="./app.js"')
    static_boot = (
        '  <script>\n'
        '    window.AC3_STATIC_MODE = true;\n'
        '    window.AC3_WORKER_URL = "./pyodide-worker.js";\n'
        '    window.AC3_BUNDLE_URL = "./ac3_bundle.zip";\n'
        '  </script>\n'
        '  <script src="./api.js"></script>'
    )
    html = html.replace('  <script src="./api.js"></script>', static_boot, 1)
    (out_dir / "index.html").write_text(html, encoding="utf-8")

    # 3. Bundle ac3_engine (Python sources) + data/*.LIB + Default.ac3 into ac3_bundle.zip
    data_dir = _find_data_dir()
    zip_path = out_dir / "ac3_bundle.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for py in sorted((ROOT / "ac3_engine").glob("*.py")):
            if py.name in ("plotting.py", "cli.py"):
                continue  # Not needed in browser WASM
            zf.write(py, f"ac3_engine/{py.name}")
        for py_name in ("__init__.py", "wasm_bridge.py"):
            p = ROOT / "ac3_engine" / "gui" / py_name
            zf.write(p, f"ac3_engine/gui/{py_name}")
        for df in sorted(data_dir.iterdir()):
            if df.is_file():
                zf.write(df, f"ac3_engine/data/{df.name}")
                zf.write(df, f"data/{df.name}")

    # 4. Pre-export static meta.json (~18 KB, pure stdlib) so mobile UI renders in <50ms while Pyodide boots
    import json
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from ac3_engine.data_loader import load_ac3_case, load_matldata, load_qudata
    from ac3_engine.validation import VALIDATION_BOUNDS

    steels = load_matldata(data_dir / "MATLDATA.LIB")
    quenchants = load_qudata(data_dir / "QUDATA.LIB")
    default_case = None
    dp = data_dir / "Default.ac3"
    if dp.exists():
        try:
            c_obj = load_ac3_case(dp)
            comp = c_obj.composition
            default_case = {
                "title": c_obj.title,
                "composition": {
                    "name": comp.name, "C": comp.C, "Mn": comp.Mn, "Ni": comp.Ni, "Cr": comp.Cr,
                    "Mo": comp.Mo, "Si": comp.Si, "V": comp.V, "Cu": comp.Cu, "Al_W": comp.Al_W, "P": comp.P,
                },
                "grain_size": c_obj.grain_size,
                "geometry": "flat" if c_obj.geom_flag == -1 else "round",
                "diameter_mm": c_obj.diameter,
                "quenchant_name": c_obj.quenchant_name,
                "h_values": [c_obj.h_min] + list(c_obj.h_table[:9]),
                "agitation_cm_s": c_obj.agitation,
                "start_quench_temp_c": c_obj.start_quench_temp,
                "end_quench_temp_c": c_obj.end_quench_temp,
                "final_ambient_temp_c": c_obj.final_ambient_temp,
                "aus_temp_c": c_obj.aus_temp,
                "aus_time_min": c_obj.aus_time,
                "temper_temp_c": c_obj.temper_temp,
                "temper_time_min": c_obj.temper_time,
                "temper_factor": c_obj.temper_factor,
                "accuracy_mode": c_obj.accuracy_mode,
                "carburizing_enabled": c_obj.case_depth_mm > 0.0 or c_obj.custom_carbon_flag != 0,
                "c_surface": c_obj.c_surface,
                "case_depth_mm": c_obj.case_depth_mm,
                "custom_carbon_flag": c_obj.custom_carbon_flag,
                "depths_mm": list(c_obj.depths_mm),
                "carbon_profile": list(c_obj.carbon_profile),
                "is_metric_length": c_obj.is_metric_length,
                "is_celsius": c_obj.is_celsius,
                "hardness_scale": c_obj.hardness_scale,
            }
        except Exception:
            default_case = None

    meta_data = {
        "version": "1.0.0",
        "runtime": "pyodide",
        "steels": [
            {
                "name": s.name, "C": s.C, "Mn": s.Mn, "Ni": s.Ni, "Cr": s.Cr,
                "Mo": s.Mo, "Si": s.Si, "V": s.V, "Cu": s.Cu, "Al_W": s.Al_W, "P": s.P,
            }
            for s in sorted(steels.values(), key=lambda x: x.name)
        ],
        "quenchants": [
            {"name": q.name, "h_values": list(q.h_values)}
            for q in sorted(quenchants.values(), key=lambda x: x.name)
        ],
        "bounds": VALIDATION_BOUNDS,
        "sweep_params": [
            {"id": "diameter_mm", "label": "Diameter / Thickness (mm)", "group": "Process"},
            {"id": "agitation_cm_s", "label": "Agitation (cm/s)", "group": "Process"},
            {"id": "aus_temp_c", "label": "Austenitizing Temp (°C)", "group": "Process"},
            {"id": "aus_time_min", "label": "Austenitizing Time (min)", "group": "Process"},
            {"id": "grain_size", "label": "ASTM Grain Size", "group": "Process"},
            {"id": "quench_temp_c", "label": "Quench Bath Temp (°C)", "group": "Process"},
            {"id": "temper_temp_c", "label": "Tempering Temp (°C)", "group": "Process"},
            {"id": "temper_time_min", "label": "Tempering Time (min)", "group": "Process"},
            {"id": "temper_factor", "label": "Tempering Factor", "group": "Process"},
            {"id": "c_surface", "label": "Surface Carbon (%)", "group": "Carburizing"},
            {"id": "case_depth_mm", "label": "Case Depth (mm)", "group": "Carburizing"},
            {"id": "C", "label": "Carbon C (%)", "group": "Composition"},
            {"id": "Mn", "label": "Manganese Mn (%)", "group": "Composition"},
            {"id": "Ni", "label": "Nickel Ni (%)", "group": "Composition"},
            {"id": "Cr", "label": "Chromium Cr (%)", "group": "Composition"},
            {"id": "Mo", "label": "Molybdenum Mo (%)", "group": "Composition"},
            {"id": "Si", "label": "Silicon Si (%)", "group": "Composition"},
            {"id": "V", "label": "Vanadium V (%)", "group": "Composition"},
            {"id": "Cu", "label": "Copper Cu (%)", "group": "Composition"},
        ],
        "sweep_metrics": [
            {"id": "surf_asqu_rc", "label": "Surface As-Quenched (HRC)"},
            {"id": "core_asqu_rc", "label": "Core As-Quenched (HRC)"},
            {"id": "surf_tmpr_rc", "label": "Surface Tempered (HRC)"},
            {"id": "core_tmpr_rc", "label": "Core Tempered (HRC)"},
            {"id": "surf_asqu_hv", "label": "Surface As-Quenched (HV)"},
            {"id": "core_asqu_hv", "label": "Core As-Quenched (HV)"},
            {"id": "surf_martensite", "label": "Surface Martensite (%)"},
            {"id": "core_martensite", "label": "Core Martensite (%)"},
            {"id": "surf_bainite", "label": "Surface Bainite (%)"},
            {"id": "core_bainite", "label": "Core Bainite (%)"},
            {"id": "surf_pearlite", "label": "Surface Pearlite (%)"},
            {"id": "core_pearlite", "label": "Core Pearlite (%)"},
            {"id": "surf_ferrite", "label": "Surface Ferrite (%)"},
            {"id": "core_ferrite", "label": "Core Ferrite (%)"},
            {"id": "surf_austenite", "label": "Surface Retained Austenite (%)"},
            {"id": "core_austenite", "label": "Core Retained Austenite (%)"},
        ],
        "default_case": default_case,
    }
    (out_dir / "meta.json").write_text(json.dumps(meta_data, separators=(",", ":")), encoding="utf-8")

    # 5. Prevent Jekyll from ignoring files
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    size_kb = zip_path.stat().st_size / 1024.0
    print(f"Built GitHub Pages site at {out_dir} (ac3_bundle.zip = {size_kb:.1f} KB, meta.json = {(out_dir / 'meta.json').stat().st_size / 1024.0:.1f} KB)")
    return out_dir


if __name__ == "__main__":
    build()
