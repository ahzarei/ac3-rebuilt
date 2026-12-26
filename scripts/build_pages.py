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

    # 4. Prevent Jekyll from ignoring files
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    size_kb = zip_path.stat().st_size / 1024.0
    print(f"Built GitHub Pages site at {out_dir} (ac3_bundle.zip = {size_kb:.1f} KB)")
    return out_dir


if __name__ == "__main__":
    build()
