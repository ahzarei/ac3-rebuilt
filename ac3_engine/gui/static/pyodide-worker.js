/* MMI AC3 v1.2 — Pyodide WebAssembly Worker for GitHub Pages */
"use strict";

const PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/";
let pyodide = null;
let readyPromise = null;

function postProgress(stage) {
  self.postMessage({ type: "progress", stage });
}

async function loadNumpyWithRetry(py, attempts = 2) {
  let lastErr = null;
  for (let i = 1; i <= attempts; i++) {
    try {
      postProgress(i === 1 ? "Loading NumPy…" : `Retrying NumPy (${i}/${attempts})…`);
      await py.loadPackage("numpy", {
        messageCallback: (msg) => {
          if (msg && /Loading|Loaded/i.test(msg)) {
            postProgress(msg.length > 26 ? msg.slice(0, 26) + "…" : msg);
          }
        },
        errorCallback: (err) => {
          postProgress("NumPy warning: " + String(err).slice(0, 32));
        },
      });
      return;
    } catch (err) {
      lastErr = err;
      if (i < attempts) await new Promise((r) => setTimeout(r, 1200));
    }
  }
  throw lastErr || new Error("Failed to load NumPy");
}

async function boot(bundleUrl) {
  postProgress("Loading Python…");
  importScripts(PYODIDE_BASE + "pyodide.js");
  pyodide = await loadPyodide({ indexURL: PYODIDE_BASE });

  await loadNumpyWithRetry(pyodide, 2);

  postProgress("Loading AC3…");
  const resp = await fetch(bundleUrl);
  if (!resp.ok) throw new Error(`Failed to fetch AC3 bundle (${resp.status})`);
  const buf = await resp.arrayBuffer();
  pyodide.unpackArchive(buf, "zip", { extractDir: "/ac3_root" });

  await pyodide.runPythonAsync(`
import sys
if "/ac3_root" not in sys.path:
    sys.path.insert(0, "/ac3_root")
from ac3_engine.gui import wasm_bridge
`);
  postProgress("Ready");
}

self.onmessage = async (ev) => {
  const { id, type, method, payload, bundleUrl } = ev.data || {};
  if (type === "init") {
    try {
      if (!readyPromise) readyPromise = boot(bundleUrl || "./ac3_bundle.zip");
      await readyPromise;
      self.postMessage({ id, ok: true });
    } catch (err) {
      readyPromise = null;
      self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err) });
    }
    return;
  }

  if (type === "rpc") {
    try {
      if (!readyPromise) throw new Error("Pyodide worker not initialized");
      await readyPromise;
      pyodide.globals.set("_ac3_method", method);
      pyodide.globals.set("_ac3_payload", JSON.stringify(payload || {}));
      const raw = pyodide.runPython("wasm_bridge.handle_rpc(_ac3_method, _ac3_payload)");
      const parsed = JSON.parse(raw);
      self.postMessage({ id, ...parsed });
    } catch (err) {
      self.postMessage({ id, ok: false, error: String(err && err.message ? err.message : err) });
    }
  }
};
