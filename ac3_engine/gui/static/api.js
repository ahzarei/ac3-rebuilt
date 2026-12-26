/* MMI AC3 v1.2 — Dual-Mode API Transport (Local FastAPI OR GitHub Pages Pyodide WASM) */
(function () {
  "use strict";

  const isStatic = Boolean(window.AC3_STATIC_MODE);
  let worker = null;
  let seq = 1;
  const pending = new Map();
  let initPromise = null;
  let progressCb = null;

  function ensureWorker() {
    if (initPromise) return initPromise;
    initPromise = new Promise((resolve, reject) => {
      const workerUrl = window.AC3_WORKER_URL || "./pyodide-worker.js";
      const bundleUrl = window.AC3_BUNDLE_URL || "./ac3_bundle.zip";
      worker = new Worker(workerUrl);
      worker.onmessage = (ev) => {
        const msg = ev.data || {};
        if (msg.type === "progress") {
          if (progressCb) progressCb(msg.stage);
          return;
        }
        const entry = pending.get(msg.id);
        if (!entry) return;
        pending.delete(msg.id);
        if (msg.ok) entry.resolve(msg.data);
        else entry.reject(new Error(msg.error || "Pyodide error"));
      };
      worker.onerror = (err) => {
        reject(new Error(err.message || "Pyodide worker failed"));
      };
      const id = seq++;
      pending.set(id, { resolve, reject });
      worker.postMessage({ id, type: "init", bundleUrl });
    });
    return initPromise;
  }

  async function rpc(method, payload) {
    await ensureWorker();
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
      if (isStatic) return rpc("meta");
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
