/* MMI AC3 v1.2 — Dual-Mode API Transport (Local FastAPI OR GitHub Pages Pyodide WASM)
 * Includes instant static meta.json loading + automatic main-thread fallback if
 * a mobile browser (e.g. iOS Safari / in-app WebView) stalls or kills the Web Worker.
 */
(function () {
  "use strict";

  const PYODIDE_BASE = "https://cdn.jsdelivr.net/pyodide/v0.27.5/full/";
  const isStatic = Boolean(window.AC3_STATIC_MODE);
  let worker = null;
  let mainPyodide = null;
  let useMainThread = false;
  let seq = 1;
  const pending = new Map();
  let initPromise = null;
  let progressCb = null;

  function emitProgress(msg) {
    if (progressCb) progressCb(msg);
  }

  function loadScriptOnce(src) {
    return new Promise((resolve, reject) => {
      if (typeof window.loadPyodide === "function") return resolve();
      const s = document.createElement("script");
      s.src = src;
      s.async = true;
      s.onload = () => resolve();
      s.onerror = () => reject(new Error("Could not load Pyodide script from CDN"));
      document.head.appendChild(s);
    });
  }

  async function initMainThread(bundleUrl) {
    useMainThread = true;
    emitProgress("Mobile mode: Python…");
    await loadScriptOnce(PYODIDE_BASE + "pyodide.js");
    mainPyodide = await window.loadPyodide({ indexURL: PYODIDE_BASE });
    emitProgress("Mobile mode: NumPy…");
    await mainPyodide.loadPackage("numpy");
    emitProgress("Loading AC3…");
    const resp = await fetch(bundleUrl);
    if (!resp.ok) throw new Error(`Failed to fetch AC3 bundle (${resp.status})`);
    const buf = await resp.arrayBuffer();
    mainPyodide.unpackArchive(buf, "zip", { extractDir: "/ac3_root" });
    await mainPyodide.runPythonAsync(`
import sys
if "/ac3_root" not in sys.path:
    sys.path.insert(0, "/ac3_root")
from ac3_engine.gui import wasm_bridge
`);
    emitProgress("Ready");
  }

  function initWorkerWithWatchdog(workerUrl, bundleUrl) {
    return new Promise((resolve, reject) => {
      let settled = false;
      let stallTimer = null;

      function resetWatchdog() {
        clearTimeout(stallTimer);
        stallTimer = setTimeout(() => {
          if (settled) return;
          settled = true;
          try { if (worker) worker.terminate(); } catch (_) {}
          worker = null;
          pending.clear();
          reject(new Error("Worker stalled during load"));
        }, 22000);
      }

      try {
        worker = new Worker(workerUrl);
      } catch (err) {
        return reject(err);
      }

      resetWatchdog();

      worker.onmessage = (ev) => {
        const msg = ev.data || {};
        if (msg.type === "progress") {
          resetWatchdog();
          emitProgress(msg.stage);
          return;
        }
        const entry = pending.get(msg.id);
        if (!entry) return;
        pending.delete(msg.id);
        if (!settled && msg.id === initId) {
          settled = true;
          clearTimeout(stallTimer);
        }
        if (msg.ok) entry.resolve(msg.data);
        else entry.reject(new Error(msg.error || "Pyodide error"));
      };

      worker.onerror = (err) => {
        if (settled) return;
        settled = true;
        clearTimeout(stallTimer);
        try { if (worker) worker.terminate(); } catch (_) {}
        worker = null;
        reject(new Error(err.message || "Pyodide worker failed"));
      };

      const initId = seq++;
      pending.set(initId, { resolve, reject });
      worker.postMessage({ id: initId, type: "init", bundleUrl });
    });
  }

  function ensureRuntime() {
    if (initPromise) return initPromise;
    const workerUrl = window.AC3_WORKER_URL || "./pyodide-worker.js";
    const bundleUrl = window.AC3_BUNDLE_URL || "./ac3_bundle.zip";

    // On iOS Safari / mobile WebKit, Web Worker dynamic linking for NumPy can stall or hit low worker RAM caps;
    // try worker first, and if it errors or stalls >22s, seamlessly fall back to main thread.
    const isIOS = /iP(hone|ad|od)/i.test(navigator.userAgent || "") || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
    initPromise = (async () => {
      if (isIOS || typeof Worker === "undefined") {
        await initMainThread(bundleUrl);
        return;
      }
      try {
        await initWorkerWithWatchdog(workerUrl, bundleUrl);
      } catch (_) {
        await initMainThread(bundleUrl);
      }
    })().catch((err) => {
      initPromise = null;
      throw err;
    });
    return initPromise;
  }

  async function rpc(method, payload) {
    await ensureRuntime();
    if (useMainThread && mainPyodide) {
      mainPyodide.globals.set("_ac3_method", method);
      mainPyodide.globals.set("_ac3_payload", JSON.stringify(payload || {}));
      const raw = mainPyodide.runPython("wasm_bridge.handle_rpc(_ac3_method, _ac3_payload)");
      const parsed = JSON.parse(raw);
      if (!parsed.ok) throw new Error(parsed.error || "Pyodide error");
      return parsed.data;
    }
    return new Promise((resolve, reject) => {
      const id = seq++;
      pending.set(id, { resolve, reject });
      worker.postMessage({ id, type: "rpc", method, payload });
    });
  }

  async function postJSON(url, body) {
    const resp = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || `Request failed (${resp.status})`);
    return data;
  }

  window.AC3Api = {
    isStatic,
    onProgress(cb) {
      progressCb = cb;
    },
    async getMeta() {
      if (isStatic) {
        // Load prebuilt static meta.json immediately so controls render in <50ms even on slow mobile networks!
        try {
          const r = await fetch("./meta.json");
          if (r.ok) {
            // Kick off Pyodide runtime boot in parallel
            ensureRuntime().catch(() => {});
            return await r.json();
          }
        } catch (_) {}
        return rpc("meta");
      }
      const resp = await fetch("/api/meta");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      return resp.json();
    },
    async simulate(payload) {
      if (isStatic) return rpc("simulate", payload);
      return postJSON("/api/simulate", payload);
    },
    async carburizePreview(body) {
      if (isStatic) return rpc("carburize_preview", body);
      return postJSON("/api/carburize/preview", body);
    },
    async sweep1D(body) {
      if (isStatic) return rpc("sweep_1d", body);
      return postJSON("/api/sweep/1d", body);
    },
    async sweep2D(body) {
      if (isStatic) return rpc("sweep_2d", body);
      return postJSON("/api/sweep/2d", body);
    },
    async parseCase(file) {
      if (isStatic) {
        const text = await file.text();
        return rpc("parse_case", { text });
      }
      const fd = new FormData();
      fd.append("file", file);
      const resp = await fetch("/api/case/parse", { method: "POST", body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || "Could not parse .AC3 file");
      return data;
    },
    async saveCase(payload) {
      if (isStatic) {
        const res = await rpc("save_case", payload);
        return { blob: new Blob([res.content], { type: res.mime }), filename: res.filename };
      }
      const resp = await fetch("/api/case/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) throw new Error("Failed to save .AC3 file");
      const disp = resp.headers.get("Content-Disposition") || "";
      const m = disp.match(/filename="([^"]+)"/);
      return { blob: await resp.blob(), filename: m ? m[1] : "case.AC3" };
    },
    async exportFile(fmt, payload) {
      if (isStatic) {
        if (fmt === "pdf") {
          window.print();
          return null;
        }
        if (fmt.startsWith("png_")) {
          const map = {
            png_dashboard: "cv-ov-cct",
            png_cct: "cv-cct",
            png_hardness: "cv-hardness",
            png_microstructure: "cv-micro",
            png_cooling: "cv-cooling",
          };
          const cv = document.getElementById(map[fmt]) || document.getElementById("cv-ov-cct");
          if (cv) {
            const blob = await new Promise((r) => cv.toBlob(r, "image/png"));
            return { blob, filename: `ac3_${fmt}.png` };
          }
        }
        const res = await rpc("export", { fmt, case: payload });
        return { blob: new Blob([res.content], { type: res.mime }), filename: res.filename };
      }
      const resp = await fetch(`/api/export/${fmt}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ error: "Export failed" }));
        throw new Error(err.error || "Export failed");
      }
      const disp = resp.headers.get("Content-Disposition") || "";
      const m = disp.match(/filename="([^"]+)"/);
      return { blob: await resp.blob(), filename: m ? m[1] : `ac3_export.${fmt}` };
    },
  };
})();
