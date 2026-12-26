/* MMI AC3 v1.2 — Workbench Frontend Controller
 * Author: Amirhossein Zarei (ahzarei) — https://github.com/ahzarei/ac3-rebuilt
 */
(function () {
  "use strict";

  const AC3_PROVENANCE = Object.freeze({
    author: "Amirhossein Zarei",
    handle: "ahzarei",
    repo: "https://github.com/ahzarei/ac3-rebuilt",
    sig: "eyJhdXRob3IiOiJBbWlyaG9zc2VpbiBaYXJlaSIsImhhbmRsZSI6ImFoemFyZWkiLCJyZXBvIjoiaHR0cHM6Ly9naXRodWIuY29tL2FoemFyZWkvYWMzLXJlYnVpbHQiLCJwcm9qZWN0IjoiYWMzLXJlYnVpbHQiLCJ5ZWFyIjoyMDI2fQ==",
  });
  window.AC3_PROVENANCE = AC3_PROVENANCE;

  const ELS = ["C", "Mn", "Ni", "Cr", "Mo", "Si", "V", "Cu", "Al_W", "P"];
  const state = {
    meta: null,
    steelsMap: {},
    quenchantsMap: {},
    sim: null,
    sweep: null,
    hValues: [0.0002, 0.0002, 0.002, 0.005, 0.008, 0.008, 0.006, 0.004, 0.003, 0.002],
    customCarbonFlag: 0,
    depthsMm: [],
    carbonProfile: [],
    runTimer: null,
    playTimer: null,
    activePanel: "panel-overview",
    showingPrn: false,
  };

  const $ = (id) => document.getElementById(id);

  function setStatus(text, kind = "") {
    const pill = $("status-pill");
    const txt = $("status-text");
    if (txt) txt.textContent = text;
    if (pill) pill.className = "status-pill" + (kind ? " " + kind : "");
    const mPill = $("mobile-status");
    const mTxt = $("mobile-status-text");
    if (mTxt) mTxt.textContent = text;
    if (mPill) mPill.className = "status-pill" + (kind ? " " + kind : "");
  }

  function showAlert(msg) {
    const el = $("alert-banner");
    if (!el) return;
    if (!msg) {
      el.hidden = true;
      el.textContent = "";
    } else {
      el.textContent = msg;
      el.hidden = false;
    }
  }

  // ---------------------------------------------------------------------------
  // Live Inspector Badges, Non-Zero Highlights & Thermal Cycle SVG
  // ---------------------------------------------------------------------------
  function refreshElementHighlights() {
    let sum = 0;
    const vals = {};
    ELS.forEach((el) => {
      const inp = $("el-" + el);
      if (!inp) return;
      const v = parseFloat(inp.value) || 0;
      vals[el] = v;
      sum += v;
      const cell = inp.closest(".el-cell");
      if (cell) cell.classList.toggle("nonzero", v > 0);
    });
    const ce = (vals.C || 0) + (vals.Mn || 0) / 6 + ((vals.Cr || 0) + (vals.Mo || 0) + (vals.V || 0)) / 5 + ((vals.Ni || 0) + (vals.Cu || 0)) / 15;
    if ($("metric-ce")) $("metric-ce").textContent = ce.toFixed(2);
    if ($("metric-total-alloy")) $("metric-total-alloy").textContent = `${sum.toFixed(2)}%`;
    if ($("metric-fe")) $("metric-fe").textContent = `${Math.max(0, 100 - sum).toFixed(2)}%`;
  }

  function isSteelModified() {
    const s = state.steelsMap[$("steel-select").value];
    if (!s) return false;
    return ELS.some((el) => Math.abs((parseFloat($("el-" + el).value) || 0) - Number(s[el])) > 1e-5);
  }

  function isHTModified() {
    const q = state.quenchantsMap[$("quenchant-select").value];
    if (!q) return false;
    return q.h_values.some((v, i) => Math.abs((Number(state.hValues[i]) || 0) - Number(v)) > 1e-7);
  }

  function refreshModifiedStates() {
    const steelMod = isSteelModified();
    if ($("btn-reset-steel")) $("btn-reset-steel").hidden = !steelMod;

    const htMod = isHTModified();
    if ($("btn-reset-ht")) $("btn-reset-ht").hidden = !htMod;
    if ($("ht-mod-badge")) $("ht-mod-badge").hidden = !htMod;

    const qName = $("quenchant-select").value || "Preset";
    if ($("btn-modal-reset-ht")) {
      $("btn-modal-reset-ht").textContent = `↺ Reset to ${qName} Defaults`;
      $("btn-modal-reset-ht").disabled = !htMod;
    }
    if ($("dlg-ht-sub")) {
      $("dlg-ht-sub").textContent = `Base medium: ${qName} · Units: cal/(cm²·s·°C)${htMod ? " · Modified" : ""}`;
    }
  }

  function refreshInspectorBadges() {
    const steelName = $("steel-select").value || "CUSTOM";
    if ($("badge-steel")) $("badge-steel").textContent = steelName;
    document.querySelectorAll("#steel-quick-chips .chip").forEach((c) => {
      c.classList.toggle("active", c.dataset.steel === steelName);
    });

    const geom = $("geometry").value;
    const diam = parseFloat($("diameter-mm").value) || 0;
    const qName = $("quenchant-select").value || "CUSTOM";
    if ($("badge-quench")) {
      $("badge-quench").textContent = `${geom === "flat" ? "Flat " : "Ø"}${diam} · ${qName}`;
    }
    if ($("lbl-diameter")) {
      $("lbl-diameter").textContent = geom === "flat" ? "Thickness" : "Diameter";
    }

    const tAus = Math.round(parseFloat($("aus-temp").value) || 860);
    const tTmp = Math.round(parseFloat($("temper-temp").value) || 400);
    if ($("badge-cycle")) $("badge-cycle").textContent = `${tAus}° → ${tTmp}°`;

    const carbOn = $("carb-enabled").checked;
    const cb = $("badge-carb");
    if (cb) {
      if (carbOn) {
        cb.textContent = `${parseFloat($("carb-csurf").value || 0).toFixed(2)}% · ${parseFloat($("carb-depth").value || 0).toFixed(1)}mm`;
        cb.classList.remove("muted");
      } else {
        cb.textContent = "Off";
        cb.classList.add("muted");
      }
    }

    if ($("badge-units")) {
      $("badge-units").textContent = `${$("unit-length").value} · °${$("unit-temp").value} · ${$("unit-hardness").value}`;
    }

    const summaryStr = `${steelName} · ${geom === "flat" ? "Flat " : "Ø"}${diam} mm · ${qName} Quench · ${tAus}°C → ${tTmp}°C${carbOn ? " · Carburized" : ""}`;
    if ($("setup-summary-line")) $("setup-summary-line").textContent = summaryStr;
    if ($("results-subtitle")) $("results-subtitle").textContent = summaryStr;

    refreshModifiedStates();
    renderThermalCycleSVG();
  }

  function renderThermalCycleSVG() {
    const svg = $("svg-cycle");
    if (!svg) return;
    const tAus = Math.max(700, Math.min(1100, parseFloat($("aus-temp").value) || 860));
    const tQ = Math.max(-50, Math.min(250, parseFloat($("start-qt").value) || 25));
    const tTmp = Math.max(20, Math.min(700, parseFloat($("temper-temp").value) || 400));

    const yMap = (T) => Math.round(56 - ((T - 0) / 1100) * 44);
    const y0 = yMap(25);
    const yAus = yMap(tAus);
    const yQ = yMap(Math.max(0, tQ));
    const yTmp = yMap(tTmp);

    const path = `M 8 ${y0} L 42 ${yAus} L 106 ${yAus} Q 124 ${yAus} 136 ${yQ} L 154 ${yQ} L 176 ${yTmp} L 228 ${yTmp} L 252 ${y0}`;
    const fill = `${path} L 252 60 L 8 60 Z`;

    svg.innerHTML = `
      <metadata>MMI AC3 v1.2 | ${AC3_PROVENANCE.author} (${AC3_PROVENANCE.handle}) | ${AC3_PROVENANCE.repo}</metadata>
      <path d="${fill}" fill="var(--accent)" fill-opacity="0.07"/>
      <path d="${path}" fill="none" stroke="var(--text)" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="74" cy="${yAus}" r="2.5" fill="var(--accent)"/>
      <circle cx="144" cy="${yQ}" r="2.5" fill="var(--text-muted)"/>
      <circle cx="202" cy="${yTmp}" r="2.5" fill="var(--accent)"/>
      <text x="74" y="${Math.max(10, yAus - 5)}" text-anchor="middle" font-size="9" font-family="monospace" font-weight="600" fill="var(--text-2)">${Math.round(tAus)}°C</text>
      <text x="144" y="${Math.min(62, yQ - 5)}" text-anchor="middle" font-size="8.5" font-family="monospace" fill="var(--text-muted)">${Math.round(tQ)}°</text>
      <text x="202" y="${Math.max(10, yTmp - 5)}" text-anchor="middle" font-size="9" font-family="monospace" font-weight="600" fill="var(--text-2)">${Math.round(tTmp)}°C</text>
    `;
  }

  function buildPhaseBarHTML(p) {
    const segs = [
      { v: p.martensite, c: "var(--ph-m)", name: "Martensite" },
      { v: p.bainite, c: "var(--ph-b)", name: "Bainite" },
      { v: p.pearlite, c: "var(--ph-p)", name: "Pearlite" },
      { v: p.ferrite, c: "var(--ph-f)", name: "Ferrite" },
      { v: p.fe3c, c: "var(--ph-c)", name: "Fe3C" },
      { v: p.austenite, c: "var(--ph-a)", name: "Austenite" },
    ];
    return segs
      .filter((s) => s.v > 0.1)
      .map((s) => `<span style="width:${s.v.toFixed(1)}%;background:${s.c}" title="${s.name}: ${s.v.toFixed(1)}%"></span>`)
      .join("");
  }

  // ---------------------------------------------------------------------------
  // Theme Toggle
  // ---------------------------------------------------------------------------
  function initThemeToggle() {
    const btn = $("btn-theme-toggle");
    const meta = document.querySelector('meta[name="color-scheme"]');
    btn.addEventListener("click", () => {
      const sysDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
      const cur = meta.content === "light dark" ? (sysDark ? "dark" : "light") : meta.content;
      const target = cur === "dark" ? "light" : "dark";
      if ((target === "dark") === sysDark) {
        try { localStorage.removeItem("ac3-color-scheme"); } catch (_) {}
        meta.content = "light dark";
      } else {
        try { localStorage.setItem("ac3-color-scheme", target); } catch (_) {}
        meta.content = target;
      }
      redrawAll();
    });
  }

  // ---------------------------------------------------------------------------
  // Tabs with keyboard nav + hidden="until-found"
  // ---------------------------------------------------------------------------
  function initTabs() {
    const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
    const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

    function activate(tab, focusTab = false) {
      const targetId = tab.dataset.panel;
      state.activePanel = targetId;
      tabs.forEach((t) => {
        const sel = t === tab;
        t.setAttribute("aria-selected", sel ? "true" : "false");
        t.tabIndex = sel ? 0 : -1;
      });
      panels.forEach((p) => {
        if (p.id === targetId) {
          p.hidden = false;
          p.removeAttribute("hidden");
        } else {
          p.hidden = "until-found";
        }
      });
      if (focusTab) tab.focus();
      requestAnimationFrame(redrawAll);
    }

    tabs.forEach((tab, idx) => {
      tab.tabIndex = idx === 0 ? 0 : -1;
      tab.addEventListener("click", () => activate(tab));
      tab.addEventListener("keydown", (ev) => {
        let next = null;
        if (ev.key === "ArrowRight") next = tabs[(idx + 1) % tabs.length];
        else if (ev.key === "ArrowLeft") next = tabs[(idx - 1 + tabs.length) % tabs.length];
        else if (ev.key === "Home") next = tabs[0];
        else if (ev.key === "End") next = tabs[tabs.length - 1];
        if (next) {
          ev.preventDefault();
          activate(next, true);
        }
      });
    });

    panels.forEach((p) => {
      p.addEventListener("beforematch", () => {
        const t = tabs.find((x) => x.dataset.panel === p.id);
        if (t) activate(t);
      });
    });

    document.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const t = $(btn.dataset.jump);
        if (t) activate(t, true);
      });
    });
  }

  // ---------------------------------------------------------------------------
  // Libraries & Inputs
  // ---------------------------------------------------------------------------
  function buildHTableInputs() {
    const wrap = $("h-table-inputs");
    wrap.innerHTML = "";
    for (let i = 0; i < 10; i++) {
      const div = document.createElement("div");
      div.className = "field compact";
      div.innerHTML = `<label for="h-val-${i}">${i * 100} °C</label><input id="h-val-${i}" type="number" step="0.0001" min="0" max="0.9999" value="${state.hValues[i]}" />`;
      wrap.appendChild(div);
      div.querySelector("input").addEventListener("input", (ev) => {
        state.hValues[i] = parseFloat(ev.target.value) || 0;
        refreshModifiedStates();
        AC3Charts.drawHTPreview($("canvas-ht-preview"), state.hValues);
        if (state.activePanel === "panel-cooling") AC3Charts.drawHT($("cv-ht"), state.hValues);
        const dlg = $("dlg-ht");
        if (dlg && dlg.open) AC3Charts.drawHT($("cv-ht-modal"), state.hValues);
        scheduleAutoRun();
      });
    }
  }

  function setHValues(vals) {
    state.hValues = vals.slice(0, 10).map((v) => Number(v));
    while (state.hValues.length < 10) state.hValues.push(0);
    for (let i = 0; i < 10; i++) {
      const el = $("h-val-" + i);
      if (el) el.value = state.hValues[i];
    }
    AC3Charts.drawHTPreview($("canvas-ht-preview"), state.hValues);
  }

  let comboFiltered = [];
  let comboHiIdx = -1;

  function formatSteelDisplay(name) {
    const s = state.steelsMap[name];
    if (!s) return name || "";
    return `${s.name}  —  C ${s.C.toFixed(2)} · Mn ${s.Mn.toFixed(2)} · Cr ${s.Cr.toFixed(2)}`;
  }

  function populateSteels(filter = "") {
    const sel = $("steel-select");
    if (sel.options.length === 0 && state.meta) {
      state.meta.steels.forEach((s) => {
        const opt = document.createElement("option");
        opt.value = s.name;
        opt.textContent = s.name;
        sel.appendChild(opt);
      });
    }
    const q = filter.trim().toLowerCase();
    const curVal = sel.value;
    comboFiltered = state.meta.steels.filter((s) => !q || s.name.toLowerCase().includes(q));
    comboHiIdx = comboFiltered.length > 0 ? Math.max(0, comboFiltered.findIndex((s) => s.name === curVal)) : -1;

    const list = $("steel-listbox");
    if (!list) return;
    list.innerHTML = "";
    if (comboFiltered.length === 0) {
      const li = document.createElement("li");
      li.className = "combo-empty";
      li.textContent = "No matching steel grades";
      list.appendChild(li);
      return;
    }
    comboFiltered.forEach((s, idx) => {
      const li = document.createElement("li");
      li.className = "combo-item" + (s.name === curVal ? " selected" : "") + (idx === comboHiIdx ? " highlighted" : "");
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", s.name === curVal ? "true" : "false");
      li.dataset.steel = s.name;
      const alloys = [`C ${s.C.toFixed(2)}`, `Mn ${s.Mn.toFixed(2)}`];
      if (s.Cr > 0) alloys.push(`Cr ${s.Cr.toFixed(2)}`);
      if (s.Mo > 0) alloys.push(`Mo ${s.Mo.toFixed(2)}`);
      if (s.Ni > 0) alloys.push(`Ni ${s.Ni.toFixed(2)}`);
      li.innerHTML = `<span class="combo-name">${s.name}</span><span class="combo-meta">${alloys.join(" · ")}</span>`;
      li.addEventListener("click", () => {
        closeSteelCombo();
        applySteelPreset(s.name);
      });
      list.appendChild(li);
    });
  }

  function openSteelCombo(showAll = false) {
    const inp = $("steel-search");
    const list = $("steel-listbox");
    if (!inp || !list) return;
    populateSteels(showAll ? "" : inp.value);
    list.hidden = false;
    inp.setAttribute("aria-expanded", "true");
    const selEl = list.querySelector(".combo-item.selected") || list.querySelector(".combo-item.highlighted");
    if (selEl) selEl.scrollIntoView({ block: "nearest" });
  }

  function closeSteelCombo() {
    const inp = $("steel-search");
    const list = $("steel-listbox");
    if (!inp || !list) return;
    list.hidden = true;
    inp.setAttribute("aria-expanded", "false");
    inp.value = formatSteelDisplay($("steel-select").value);
  }

  function applySteelPreset(name) {
    const s = state.steelsMap[name];
    if (!s) return;
    $("steel-select").value = name;
    if ($("steel-search")) $("steel-search").value = formatSteelDisplay(name);
    ELS.forEach((el) => {
      const inp = $("el-" + el);
      if (inp) inp.value = s[el];
    });
    $("case-title").value = `${s.name} ${$("quenchant-select").value || "Quench"}`;
    state.customCarbonFlag = 0;
    refreshElementHighlights();
    refreshInspectorBadges();
    updateCarbPreview();
    scheduleAutoRun();
  }

  function applyQuenchantPreset(name) {
    const q = state.quenchantsMap[name];
    if (!q) return;
    setHValues(q.h_values);
    const steelName = $("steel-select").value;
    if (steelName) $("case-title").value = `${steelName} ${name}`;
    refreshInspectorBadges();
    if (state.activePanel === "panel-cooling") AC3Charts.drawHT($("cv-ht"), state.hValues);
    scheduleAutoRun();
  }

  function syncCarbUI(on) {
    const carbEl = $("carb-controls");
    if (carbEl) carbEl.classList.toggle("is-disabled", !on);
    if ($("carb-csurf")) $("carb-csurf").disabled = !on;
    if ($("carb-depth")) $("carb-depth").disabled = !on;
  }

  function syncSegmentedButtons() {
    const geom = $("geometry").value;
    document.querySelectorAll(".seg-btn[data-geom]").forEach((b) => {
      b.classList.toggle("active", b.dataset.geom === geom);
    });
    document.querySelectorAll(".seg-mini[data-select]").forEach((grp) => {
      const sel = $(grp.dataset.select);
      if (!sel) return;
      grp.querySelectorAll("button").forEach((b) => {
        b.classList.toggle("active", b.dataset.val === sel.value);
      });
    });
  }

  function populateSweepSelectors() {
    const mSel = $("sw-metric");
    const pxSel = $("sw-px");
    const pySel = $("sw-py");
    mSel.innerHTML = "";
    pxSel.innerHTML = "";
    pySel.innerHTML = "";

    state.meta.sweep_metrics.forEach((m) => {
      const opt = document.createElement("option");
      opt.value = m.id;
      opt.textContent = m.label;
      mSel.appendChild(opt);
    });
    mSel.value = "core_asqu_rc";

    const groups = {};
    state.meta.sweep_params.forEach((p) => {
      (groups[p.group] = groups[p.group] || []).push(p);
    });
    [pxSel, pySel].forEach((sel) => {
      Object.entries(groups).forEach(([g, items]) => {
        const og = document.createElement("optgroup");
        og.label = g;
        items.forEach((p) => {
          const opt = document.createElement("option");
          opt.value = p.id;
          opt.textContent = p.label;
          og.appendChild(opt);
        });
        sel.appendChild(og);
      });
    });
    pxSel.value = "diameter_mm";
    pySel.value = "temper_temp_c";
  }

  // ---------------------------------------------------------------------------
  // Payload Read / Write
  // ---------------------------------------------------------------------------
  function readPayload() {
    const comp = { name: $("steel-select").value || "CUSTOM" };
    ELS.forEach((el) => {
      comp[el] = parseFloat($("el-" + el).value) || 0;
    });
    return {
      title: $("case-title").value.trim() || "AC3 Simulation",
      composition: comp,
      grain_size: parseFloat($("grain-size").value) || 7.0,
      geometry: $("geometry").value,
      diameter_mm: parseFloat($("diameter-mm").value) || 25.0,
      quenchant_name: $("quenchant-select").value || "CUSTOM",
      h_values: state.hValues.slice(0, 10),
      agitation_cm_s: parseFloat($("agitation").value) || 0.0,
      start_quench_temp_c: parseFloat($("start-qt").value) || 25.0,
      end_quench_temp_c: parseFloat($("end-qt").value) || 25.0,
      final_ambient_temp_c: parseFloat($("final-amb").value) || 25.0,
      aus_temp_c: parseFloat($("aus-temp").value) || 860.0,
      aus_time_min: parseFloat($("aus-time").value) || 60.0,
      temper_temp_c: parseFloat($("temper-temp").value) || 400.0,
      temper_time_min: parseFloat($("temper-time").value) || 60.0,
      temper_factor: parseFloat($("temper-factor").value) || 1.0,
      accuracy_mode: parseInt($("accuracy-mode").value, 10) || 2,
      carburizing_enabled: $("carb-enabled").checked,
      c_surface: parseFloat($("carb-csurf").value) || 0.90,
      case_depth_mm: $("carb-enabled").checked ? (parseFloat($("carb-depth").value) || 0) : 0,
      custom_carbon_flag: state.customCarbonFlag,
      depths_mm: state.depthsMm,
      carbon_profile: state.carbonProfile,
      is_metric_length: $("unit-length").value === "mm",
      is_celsius: $("unit-temp").value === "C",
      hardness_scale: $("unit-hardness").value,
      record_history: true,
    };
  }

  function applyPayload(p) {
    $("case-title").value = p.title || "";
    if (p.composition) {
      populateSteels("");
      if (state.steelsMap[p.composition.name]) {
        $("steel-select").value = p.composition.name;
        if ($("steel-search")) $("steel-search").value = formatSteelDisplay(p.composition.name);
      } else if ($("steel-search")) {
        $("steel-search").value = p.composition.name || "CUSTOM";
      }
      ELS.forEach((el) => {
        if (p.composition[el] != null) $("el-" + el).value = p.composition[el];
      });
    }
    const gs = p.grain_size ?? 7.0;
    $("grain-size").value = gs;
    $("grain-size-range").value = gs;
    $("geometry").value = p.geometry || "round";
    $("diameter-mm").value = p.diameter_mm ?? 25.0;
    if (p.quenchant_name && state.quenchantsMap[p.quenchant_name]) {
      $("quenchant-select").value = p.quenchant_name;
    }
    if (Array.isArray(p.h_values)) setHValues(p.h_values);
    $("agitation").value = p.agitation_cm_s ?? 0;
    $("start-qt").value = p.start_quench_temp_c ?? 25;
    $("end-qt").value = p.end_quench_temp_c ?? 25;
    $("final-amb").value = p.final_ambient_temp_c ?? 25;
    $("aus-temp").value = p.aus_temp_c ?? 860;
    $("aus-time").value = p.aus_time_min ?? 60;
    $("temper-temp").value = p.temper_temp_c ?? 400;
    $("temper-time").value = p.temper_time_min ?? 60;
    $("temper-factor").value = p.temper_factor ?? 1.0;
    $("accuracy-mode").value = String(p.accuracy_mode ?? 2);
    const carbOn = !!p.carburizing_enabled;
    $("carb-enabled").checked = carbOn;
    syncCarbUI(carbOn);
    $("carb-csurf").value = p.c_surface ?? 0.90;
    $("carb-depth").value = p.case_depth_mm ?? 0;
    state.customCarbonFlag = p.custom_carbon_flag || 0;
    state.depthsMm = p.depths_mm || [];
    state.carbonProfile = p.carbon_profile || [];
    $("unit-length").value = p.is_metric_length === false ? "in" : "mm";
    $("unit-temp").value = p.is_celsius === false ? "F" : "C";
    $("unit-hardness").value = p.hardness_scale === "HV" ? "HV" : "RC";

    syncSegmentedButtons();
    refreshElementHighlights();
    refreshInspectorBadges();
    updateCarbPreview();
  }

  // ---------------------------------------------------------------------------
  // Simulation Execution & Rendering
  // ---------------------------------------------------------------------------
  function scheduleAutoRun() {
    if (!$("auto-run").checked) return;
    clearTimeout(state.runTimer);
    state.runTimer = setTimeout(runSimulation, 340);
  }

  async function runSimulation() {
    const btn = $("btn-run");
    btn.classList.add("loading");
    btn.disabled = true;
    setStatus("Simulating...", "busy");
    showAlert("");

    const t0 = performance.now();
    try {
      const data = await AC3Api.simulate(readPayload());
      state.sim = data;
      const ms = Math.round(performance.now() - t0);
      setStatus(`${ms} ms`, "ok");
      if (data.summary && data.summary.warnings && data.summary.warnings.length > 0) {
        showAlert("Bounds warning: " + data.summary.warnings.slice(0, 3).join("; "));
      }
      updateKPIs(data);
      updateTable(data);
      updateLegends();
      const maxStep = data.cooling ? data.cooling.times_s.length - 1 : 53;
      const slider = $("phase-step-slider");
      slider.max = String(maxStep);
      slider.value = String(maxStep);
      updatePhaseReadout(maxStep);
      redrawAll();
    } catch (err) {
      showAlert(err.message || "Simulation failed.");
      setStatus("Error", "err");
    } finally {
      btn.classList.remove("loading");
      btn.disabled = false;
    }
  }

  function updateKPIs(sim) {
    const hs = sim.units.hardness || "RC";
    const isC = sim.units.temperature === "C";
    const tU = isC ? "°C" : "°F";
    const lenU = sim.units.length || "mm";
    const convT = (v) => Math.round(isC ? v : v * 1.8 + 32);

    const surf = sim.nodes[0];
    const core = sim.nodes[sim.nodes.length - 1];
    $("kpi-surf-h").innerHTML = `${surf.asqu_display.toFixed(1)}<span class="val-arrow">→</span>${surf.tmpr_display.toFixed(1)}<span class="val-unit">${hs}</span>`;
    $("kpi-surf-m").textContent = `M ${surf.phases.martensite.toFixed(1)}%`;
    $("bar-surf").innerHTML = buildPhaseBarHTML(surf.phases);

    $("kpi-core-h").innerHTML = `${core.asqu_display.toFixed(1)}<span class="val-arrow">→</span>${core.tmpr_display.toFixed(1)}<span class="val-unit">${hs}</span>`;
    $("kpi-core-m").textContent = `M ${core.phases.martensite.toFixed(1)}%`;
    $("bar-core").innerHTML = buildPhaseBarHTML(core.phases);

    const c = sim.cct_surface;
    $("kpi-ac").innerHTML = `${convT(c.ac1)}<span class="val-arrow">/</span>${convT(c.ac3)}<span class="val-unit">${tU}</span>`;
    $("kpi-bs").textContent = `Bs ${convT(c.bs)}${tU}`;
    $("kpi-ms").innerHTML = `${convT(c.ms)}<span class="val-arrow">/</span>${c.mf > 0 ? convT(c.mf) : "—"}<span class="val-unit">${tU}</span>`;

    if (sim.summary && sim.summary.ecd_50hrc_mm != null) {
      const ecd = lenU === "in" ? sim.summary.ecd_50hrc_mm / 25.4 : sim.summary.ecd_50hrc_mm;
      $("kpi-ecd").textContent = `ECD ${ecd.toFixed(2)} ${lenU}`;
    } else {
      $("kpi-ecd").textContent = `ECD N/A`;
    }

    const cr = sim.summary && sim.summary.cooling_rate_700 ? sim.summary.cooling_rate_700[0] : null;
    if ($("kpi-cr")) {
      $("kpi-cr").textContent = cr != null ? `Surface CR₇₀₀: ${Math.round(cr).toLocaleString()} °C/h` : "Surface CR₇₀₀: —";
    }
  }

  function updateTable(sim) {
    const hs = sim.units.hardness || "RC";
    const lenU = sim.units.length || "mm";
    $("th-depth").textContent = `Depth (${lenU})`;
    $("th-asqu").textContent = `ASQU (${hs})`;
    $("th-tmpr").textContent = `TMPR (${hs})`;

    const tbody = $("nodes-tbody");
    tbody.innerHTML = "";
    const cr700 = (sim.summary && sim.summary.cooling_rate_700) || [];
    sim.nodes.forEach((n, idx) => {
      const p = n.phases;
      const tag = idx === 0 ? `<span class="node-tag">SURF</span>` : idx === sim.nodes.length - 1 ? `<span class="node-tag">CORE</span>` : "";
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <th>${n.node}${tag}</th>
        <td>${n.depth_display.toFixed(3)}</td>
        <td>${n.carbon.toFixed(2)}</td>
        <td><div class="row-phase-bar">${buildPhaseBarHTML(p)}</div></td>
        <td>${p.fe3c.toFixed(1)}</td>
        <td>${p.martensite.toFixed(1)}</td>
        <td>${p.bainite.toFixed(1)}</td>
        <td>${p.pearlite.toFixed(1)}</td>
        <td>${p.ferrite.toFixed(1)}</td>
        <td>${p.austenite.toFixed(1)}</td>
        <td><b>${n.asqu_display.toFixed(1)}</b></td>
        <td><b>${n.tmpr_display.toFixed(1)}</b></td>
        <td>${cr700[idx] != null ? Math.round(cr700[idx]).toLocaleString() : "—"}</td>`;
      tbody.appendChild(tr);
    });
    $("prn-preview").textContent = sim.prn_preview || "";
  }

  function updateLegends() {
    const pal = AC3Charts.palette();
    const phaseHtml = Object.entries(pal.phases)
      .map(([k, col]) => `<span class="legend-item"><span class="legend-swatch box" style="background:${col}"></span>${k}</span>`)
      .join("");
    $("legend-micro").innerHTML = phaseHtml;
    if ($("legend-ov-micro")) $("legend-ov-micro").innerHTML = phaseHtml;

    $("legend-cct").innerHTML =
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.phases.Fe3C}"></span>Carbide</span>` +
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.phases.Ferrite}"></span>Ferrite</span>` +
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.phases.Pearlite}"></span>Pearlite</span>` +
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.phases.Bainite}"></span>Bainite</span>` +
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.phases.Martensite}"></span>Ms / Mf</span>` +
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.coolColors[0]}"></span>Surface</span>` +
      `<span class="legend-item"><span class="legend-swatch" style="background:${pal.coolColors[3]}"></span>Core</span>`;
  }

  function updatePhaseReadout(step) {
    const el = $("phase-step-readout");
    if (!state.sim || !state.sim.cooling) {
      el.textContent = `Step ${step}`;
      return;
    }
    const maxS = state.sim.cooling.times_s.length - 1;
    const t = state.sim.cooling.times_s[step];
    const tSurf = Math.round(state.sim.cooling.temps_c[step][0]);
    el.textContent = step >= maxS ? `Final · ${t.toFixed(1)} s` : `t = ${t.toFixed(2)} s · Surf ${tSurf}°C`;
  }

  function redrawAll() {
    const sim = state.sim;
    const showCooling = $("cct-show-cooling").checked;
    const showCore = $("cct-show-core").checked;
    const showC = $("hrd-show-carbon").checked;
    const step = parseInt($("phase-step-slider").value, 10);

    if (state.activePanel === "panel-overview") {
      AC3Charts.drawCCT($("cv-ov-cct"), sim, { showCooling, showCore });
      AC3Charts.drawHardness($("cv-ov-hardness"), sim, { showCarbon: showC });
      AC3Charts.drawMicrostructure($("cv-ov-micro"), sim, null);
      AC3Charts.drawCooling($("cv-ov-cooling"), sim);
    } else if (state.activePanel === "panel-cct") {
      AC3Charts.drawCCT($("cv-cct"), sim, { showCooling, showCore });
    } else if (state.activePanel === "panel-hardness") {
      AC3Charts.drawHardness($("cv-hardness"), sim, { showCarbon: showC });
    } else if (state.activePanel === "panel-micro") {
      AC3Charts.drawMicrostructure($("cv-micro"), sim, sim && sim.phase_history ? step : null);
    } else if (state.activePanel === "panel-cooling") {
      AC3Charts.drawCooling($("cv-cooling"), sim);
      AC3Charts.drawHT($("cv-ht"), state.hValues);
    } else if (state.activePanel === "panel-sweep") {
      if (state.sweep) {
        if (state.sweep.grid) AC3Charts.drawSweep2D($("cv-sweep"), state.sweep);
        else AC3Charts.drawSweep1D($("cv-sweep"), state.sweep);
      } else {
        AC3Charts.drawEmpty($("cv-sweep"), "Configure parameters and click Run Sweep");
      }
    }
    AC3Charts.drawHTPreview($("canvas-ht-preview"), state.hValues);
    updateCarbPreview();
    updateLegends();
  }

  // ---------------------------------------------------------------------------
  // Carburizing Preview & Sweeps
  // ---------------------------------------------------------------------------
  async function updateCarbPreview() {
    const cCore = parseFloat($("el-C").value) || 0.2;
    const diam = parseFloat($("diameter-mm").value) || 25.0;
    if (!$("carb-enabled").checked) {
      AC3Charts.drawCarbPreview($("canvas-carb-preview"), [0, diam / 2], [cCore, cCore]);
      return;
    }
    try {
      const d = await AC3Api.carburizePreview({
        c_core: cCore,
        c_surface: parseFloat($("carb-csurf").value) || 0.9,
        case_depth_mm: parseFloat($("carb-depth").value) || 1.0,
        diameter_mm: diam,
      });
      AC3Charts.drawCarbPreview($("canvas-carb-preview"), d.depths_mm, d.carbon_profile);
    } catch (_) {}
  }

  async function runSweep() {
    const mode = document.querySelector('input[name="sweep-mode"]:checked').value;
    const btn = $("btn-run-sweep");
    btn.disabled = true;
    btn.textContent = "Sweeping...";
    setStatus("Sweeping...", "busy");
    showAlert("");

    try {
      const data =
        mode === "1d"
          ? await AC3Api.sweep1D({
              case: readPayload(),
              param_name: $("sw-px").value,
              start: parseFloat($("sw-x-start").value),
              end: parseFloat($("sw-x-end").value),
              steps: parseInt($("sw-x-steps").value, 10),
              metric: $("sw-metric").value,
            })
          : await AC3Api.sweep2D({
              case: readPayload(),
              param_x: $("sw-px").value,
              x_start: parseFloat($("sw-x-start").value),
              x_end: parseFloat($("sw-x-end").value),
              x_steps: parseInt($("sw-x-steps").value, 10),
              param_y: $("sw-py").value,
              y_start: parseFloat($("sw-y-start").value),
              y_end: parseFloat($("sw-y-end").value),
              y_steps: parseInt($("sw-y-steps").value, 10),
              metric: $("sw-metric").value,
            });
      state.sweep = data;
      const pMap = Object.fromEntries((state.meta.sweep_params || []).map((p) => [p.id, p.label]));
      const mMap = Object.fromEntries((state.meta.sweep_metrics || []).map((m) => [m.id, m.label]));
      if (mode === "1d") {
        data.param_label = pMap[data.param_name] || data.param_name;
        data.metric_label = mMap[data.primary_metric] || data.primary_metric;
      } else {
        data.param_x_label = pMap[data.param_x] || data.param_x;
        data.param_y_label = pMap[data.param_y] || data.param_y;
        data.metric_label = mMap[data.metric] || data.metric;
      }
      $("btn-export-sweep").disabled = false;
      $("sweep-chart-title").textContent =
        mode === "1d"
          ? `1D Sweep — ${data.metric_label} vs. ${data.param_label}`
          : `2D Heatmap — ${data.metric_label} (${data.param_x_label} × ${data.param_y_label})`;
      setStatus("Sweep done", "ok");
      redrawAll();
    } catch (err) {
      showAlert("Sweep error: " + err.message);
      setStatus("Error", "err");
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Sweep";
    }
  }

  function exportSweepCSV() {
    if (!state.sweep) return;
    let csv = "";
    if (state.sweep.grid) {
      csv = `${state.sweep.param_y}\\${state.sweep.param_x},` + state.sweep.values_x.join(",") + "\n";
      state.sweep.values_y.forEach((yv, r) => {
        csv += yv + "," + state.sweep.grid[r].join(",") + "\n";
      });
    } else {
      const keys = Object.keys(state.sweep.series);
      csv = [state.sweep.param_name, ...keys].join(",") + "\n";
      state.sweep.values.forEach((xv, i) => {
        csv += [xv, ...keys.map((k) => state.sweep.series[k][i])].join(",") + "\n";
      });
    }
    triggerDownload(new Blob([csv], { type: "text/csv" }), "ac3_sweep.csv");
  }

  // ---------------------------------------------------------------------------
  // File Open / Save / Export
  // ---------------------------------------------------------------------------
  function triggerDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function downloadExport(fmt) {
    setStatus("Exporting...", "busy");
    try {
      const res = await AC3Api.exportFile(fmt, readPayload());
      if (res && res.blob) triggerDownload(res.blob, res.filename);
      setStatus("Exported", "ok");
    } catch (err) {
      showAlert("Export error: " + err.message);
      setStatus("Error", "err");
    }
  }

  async function saveAC3() {
    try {
      const res = await AC3Api.saveCase(readPayload());
      triggerDownload(res.blob, res.filename);
    } catch (err) {
      showAlert(err.message || "Failed to save .AC3 file");
    }
  }

  async function openAC3(file) {
    if (!file) return;
    try {
      const data = await AC3Api.parseCase(file);
      applyPayload(data);
      runSimulation();
    } catch (err) {
      showAlert(err.message || "Could not parse .AC3 file");
    }
  }

  // ---------------------------------------------------------------------------
  // Init & Event Wiring
  // ---------------------------------------------------------------------------
  async function init() {
    initThemeToggle();
    initTabs();

    if (AC3Api.isStatic) {
      setStatus("Loading Python…", "busy");
      AC3Api.onProgress((stage) => setStatus(stage, "busy"));
      // Hide server-only Excel export in static browser mode
      const xlsxBtn = document.querySelector('[data-export="xlsx"]');
      if (xlsxBtn) xlsxBtn.hidden = true;
    }

    try {
      state.meta = await AC3Api.getMeta();
    } catch (err) {
      showAlert("Cannot initialize AC3 engine: " + err.message);
      setStatus("Error", "err");
      return;
    }

    state.meta.steels.forEach((s) => (state.steelsMap[s.name] = s));
    state.meta.quenchants.forEach((q) => (state.quenchantsMap[q.name] = q));

    populateSteels("");
    const qSel = $("quenchant-select");
    state.meta.quenchants.forEach((q) => {
      const opt = document.createElement("option");
      opt.value = q.name;
      opt.textContent = q.name;
      qSel.appendChild(opt);
    });
    buildHTableInputs();
    populateSweepSelectors();

    if (state.steelsMap["4140"] && state.quenchantsMap["OIL"]) {
      $("steel-select").value = "4140";
      if ($("steel-search")) $("steel-search").value = formatSteelDisplay("4140");
      ELS.forEach((el) => ($("el-" + el).value = state.steelsMap["4140"][el]));
      qSel.value = "OIL";
      setHValues(state.quenchantsMap["OIL"].h_values);
      $("case-title").value = "4140 Oil Quench";
    } else if (state.meta.default_case) {
      applyPayload(state.meta.default_case);
    }

    syncSegmentedButtons();
    refreshElementHighlights();
    refreshInspectorBadges();

    // Scrollspy for 1. Setup / 2. Results header nav (desktop + mobile)
    const navSetup = $("nav-setup");
    const navResults = $("nav-results");
    const mNavSetup = $("m-nav-setup");
    const mNavResults = $("m-nav-results");
    const secResults = $("section-results");
    if (secResults && "IntersectionObserver" in window) {
      const obs = new IntersectionObserver(
        (entries) => {
          const inResults = entries[0].isIntersecting;
          if (navSetup) navSetup.classList.toggle("active", !inResults);
          if (navResults) navResults.classList.toggle("active", inResults);
          if (mNavSetup) mNavSetup.classList.toggle("active", !inResults);
          if (mNavResults) mNavResults.classList.toggle("active", inResults);
        },
        { rootMargin: "-35% 0px -55% 0px" }
      );
      obs.observe(secResults);
    }

    // Run & Scroll CTA button
    if ($("btn-run-scroll")) {
      $("btn-run-scroll").addEventListener("click", async () => {
        await runSimulation();
        if (secResults) secResults.scrollIntoView({ behavior: "smooth", block: "start" });
      });
    }

    // Quick steel chips
    document.querySelectorAll("#steel-quick-chips .chip").forEach((c) => {
      c.addEventListener("click", () => {
        closeSteelCombo();
        applySteelPreset(c.dataset.steel);
      });
    });

    // Segmented geometry buttons
    document.querySelectorAll(".seg-btn[data-geom]").forEach((b) => {
      b.addEventListener("click", () => {
        $("geometry").value = b.dataset.geom;
        syncSegmentedButtons();
        refreshInspectorBadges();
        scheduleAutoRun();
      });
    });

    // Segmented unit buttons
    document.querySelectorAll(".seg-mini[data-select]").forEach((grp) => {
      const sel = $(grp.dataset.select);
      grp.querySelectorAll("button").forEach((b) => {
        b.addEventListener("click", () => {
          sel.value = b.dataset.val;
          syncSegmentedButtons();
          refreshInspectorBadges();
          scheduleAutoRun();
        });
      });
    });

    // Grain size slider sync
    $("grain-size-range").addEventListener("input", (e) => {
      $("grain-size").value = e.target.value;
      scheduleAutoRun();
    });
    $("grain-size").addEventListener("input", (e) => {
      $("grain-size-range").value = e.target.value;
    });

    // Unified Searchable Steel Combobox
    const steelBox = $("steel-combobox");
    const steelInp = $("steel-search");
    const steelList = $("steel-listbox");
    const steelToggle = $("steel-combo-toggle");
    if (steelInp && steelList) {
      steelInp.addEventListener("focus", () => {
        steelInp.select();
        openSteelCombo(true);
      });
      steelInp.addEventListener("click", () => {
        if (steelList.hidden) openSteelCombo(true);
      });
      steelInp.addEventListener("input", () => {
        populateSteels(steelInp.value);
        steelList.hidden = false;
        steelInp.setAttribute("aria-expanded", "true");
      });
      steelInp.addEventListener("keydown", (ev) => {
        const items = steelList.querySelectorAll(".combo-item");
        if (ev.key === "ArrowDown") {
          ev.preventDefault();
          if (steelList.hidden) return openSteelCombo(true);
          comboHiIdx = Math.min(items.length - 1, comboHiIdx + 1);
          items.forEach((it, i) => it.classList.toggle("highlighted", i === comboHiIdx));
          if (items[comboHiIdx]) items[comboHiIdx].scrollIntoView({ block: "nearest" });
        } else if (ev.key === "ArrowUp") {
          ev.preventDefault();
          comboHiIdx = Math.max(0, comboHiIdx - 1);
          items.forEach((it, i) => it.classList.toggle("highlighted", i === comboHiIdx));
          if (items[comboHiIdx]) items[comboHiIdx].scrollIntoView({ block: "nearest" });
        } else if (ev.key === "Enter") {
          if (!steelList.hidden && comboFiltered[comboHiIdx]) {
            ev.preventDefault();
            const chosen = comboFiltered[comboHiIdx].name;
            closeSteelCombo();
            applySteelPreset(chosen);
          }
        } else if (ev.key === "Escape") {
          ev.preventDefault();
          closeSteelCombo();
          steelInp.blur();
        } else if (ev.key === "Tab") {
          closeSteelCombo();
        }
      });
      // Close ONLY on clicks outside the combobox so scrollbar drag & touch scroll never dismiss the list
      document.addEventListener("pointerdown", (ev) => {
        if (!steelList.hidden && steelBox && !steelBox.contains(ev.target)) {
          closeSteelCombo();
        }
      });
      if (steelToggle) {
        steelToggle.addEventListener("click", (ev) => {
          ev.stopPropagation();
          if (steelList.hidden) {
            steelInp.focus();
            openSteelCombo(true);
          } else {
            closeSteelCombo();
            steelInp.blur();
          }
        });
      }
    }
    qSel.addEventListener("change", (e) => applyQuenchantPreset(e.target.value));

    $("btn-run").addEventListener("click", runSimulation);
    document.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        runSimulation();
      }
    });

    // Input listeners
    [
      ...ELS.map((e) => "el-" + e),
      "grain-size", "diameter-mm", "agitation", "accuracy-mode",
      "start-qt", "end-qt", "final-amb", "aus-temp", "aus-time",
      "temper-temp", "temper-time", "temper-factor",
      "carb-csurf", "carb-depth",
    ].forEach((id) => {
      const el = $(id);
      if (!el) return;
      el.addEventListener("input", () => {
        refreshElementHighlights();
        refreshInspectorBadges();
      });
      el.addEventListener("change", () => {
        if (["carb-csurf", "carb-depth", "el-C", "diameter-mm"].includes(id)) updateCarbPreview();
        if (ELS.map((x) => "el-" + x).includes(id)) state.customCarbonFlag = 0;
        refreshElementHighlights();
        refreshInspectorBadges();
        scheduleAutoRun();
      });
    });

    $("carb-enabled").addEventListener("change", (e) => {
      const on = e.target.checked;
      syncCarbUI(on);
      state.customCarbonFlag = 0;
      refreshInspectorBadges();
      updateCarbPreview();
      scheduleAutoRun();
    });

    // Reset steel composition to library preset
    if ($("btn-reset-steel")) {
      $("btn-reset-steel").addEventListener("click", () => {
        const name = $("steel-select").value;
        if (name && state.steelsMap[name]) applySteelPreset(name);
      });
    }

    // Reset h(T) to selected quenchant library preset
    function resetHTToPreset() {
      const qName = $("quenchant-select").value;
      const q = state.quenchantsMap[qName];
      if (!q) return;
      setHValues(q.h_values);
      refreshModifiedStates();
      if (state.activePanel === "panel-cooling") AC3Charts.drawHT($("cv-ht"), state.hValues);
      const dlg = $("dlg-ht");
      if (dlg && dlg.open) AC3Charts.drawHT($("cv-ht-modal"), state.hValues);
      scheduleAutoRun();
    }
    if ($("btn-reset-ht")) $("btn-reset-ht").addEventListener("click", resetHTToPreset);
    if ($("btn-modal-reset-ht")) $("btn-modal-reset-ht").addEventListener("click", resetHTToPreset);

    // Native <dialog> modal for h(T) editing
    const dlgHt = $("dlg-ht");
    if ($("btn-open-ht-modal") && dlgHt) {
      $("btn-open-ht-modal").addEventListener("click", () => {
        refreshModifiedStates();
        dlgHt.showModal();
        requestAnimationFrame(() => AC3Charts.drawHT($("cv-ht-modal"), state.hValues));
      });
      // Fallback light-dismiss for browsers without native closedby="any"
      if (!("closedBy" in HTMLDialogElement.prototype)) {
        const outside = (ev) => {
          const r = dlgHt.getBoundingClientRect();
          return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
        };
        let pressedOutside = false;
        dlgHt.addEventListener("pointerdown", (ev) => { pressedOutside = outside(ev); });
        dlgHt.addEventListener("pointerup", (ev) => { if (pressedOutside && outside(ev)) dlgHt.close(); });
      }
    }

    // Export dropdown
    const expBtn = $("btn-export-menu");
    const expMenu = $("export-menu");
    expBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const open = expMenu.hidden;
      expMenu.hidden = !open;
      expBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("click", () => {
      expMenu.hidden = true;
      expBtn.setAttribute("aria-expanded", "false");
    });
    expMenu.querySelectorAll("[data-export]").forEach((b) => {
      b.addEventListener("click", () => {
        expMenu.hidden = true;
        downloadExport(b.dataset.export);
      });
    });

    // Open / Save .AC3 (desktop buttons + mobile menu items)
    $("btn-open-ac3").addEventListener("click", () => $("file-open-ac3").click());
    $("file-open-ac3").addEventListener("change", (e) => openAC3(e.target.files[0]));
    $("btn-save-ac3").addEventListener("click", saveAC3);
    if ($("m-btn-open")) $("m-btn-open").addEventListener("click", () => { expMenu.hidden = true; $("file-open-ac3").click(); });
    if ($("m-btn-save")) $("m-btn-save").addEventListener("click", () => { expMenu.hidden = true; saveAC3(); });

    ["cct-show-cooling", "cct-show-core", "hrd-show-carbon"].forEach((id) => {
      $(id).addEventListener("change", redrawAll);
    });

    // Microstructure scrubber & play
    $("phase-step-slider").addEventListener("input", (e) => {
      const s = parseInt(e.target.value, 10);
      updatePhaseReadout(s);
      AC3Charts.drawMicrostructure($("cv-micro"), state.sim, state.sim && state.sim.phase_history ? s : null);
    });
    $("btn-phase-play").addEventListener("click", () => {
      const btn = $("btn-phase-play");
      if (state.playTimer) {
        clearInterval(state.playTimer);
        state.playTimer = null;
        btn.textContent = "▶ Play Quench";
        return;
      }
      const slider = $("phase-step-slider");
      const maxS = parseInt(slider.max, 10);
      let s = 0;
      btn.textContent = "■ Stop";
      state.playTimer = setInterval(() => {
        slider.value = String(s);
        updatePhaseReadout(s);
        AC3Charts.drawMicrostructure($("cv-micro"), state.sim, state.sim && state.sim.phase_history ? s : null);
        s++;
        if (s > maxS) {
          clearInterval(state.playTimer);
          state.playTimer = null;
          btn.textContent = "▶ Play Quench";
        }
      }, 90);
    });

    // Table / PRN toggle & Copy TSV
    $("btn-toggle-prn").addEventListener("click", () => {
      state.showingPrn = !state.showingPrn;
      $("nodes-table-view").hidden = state.showingPrn;
      $("prn-preview").hidden = !state.showingPrn;
      $("btn-toggle-prn").textContent = state.showingPrn ? "Show Table" : "Raw .PRN";
    });
    $("btn-copy-table").addEventListener("click", () => {
      if (!state.sim) return;
      const lines = ["Node\tDepth\tC%\tFe3C\tMart\tBain\tPearl\tFerr\tAust\tASQU\tTMPR"];
      state.sim.nodes.forEach((n) => {
        const p = n.phases;
        lines.push([n.node, n.depth_display.toFixed(3), n.carbon.toFixed(2), p.fe3c, p.martensite, p.bainite, p.pearlite, p.ferrite, p.austenite, n.asqu_display.toFixed(1), n.tmpr_display.toFixed(1)].join("\t"));
      });
      navigator.clipboard.writeText(lines.join("\n")).then(() => setStatus("Copied TSV", "ok"));
    });

    document.querySelectorAll("[data-dl-canvas]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const cv = $(btn.dataset.dlCanvas);
        if (!cv) return;
        // Stamp subtle provenance footer onto exported PNG copy without touching live canvas
        const out = document.createElement("canvas");
        out.width = cv.width;
        out.height = cv.height;
        const octx = out.getContext("2d");
        octx.drawImage(cv, 0, 0);
        const dpr = Math.min(window.devicePixelRatio || 1, 2);
        octx.save();
        octx.font = `${Math.round(9 * dpr)}px 'JetBrains Mono', Consolas, monospace`;
        octx.fillStyle = "rgba(120, 130, 142, 0.55)";
        octx.textAlign = "right";
        octx.textBaseline = "bottom";
        octx.fillText(`AC3 v1.2 · ${AC3_PROVENANCE.author} (${AC3_PROVENANCE.handle})`, out.width - 8 * dpr, out.height - 4 * dpr);
        octx.restore();
        out.toBlob((blob) => {
          if (blob) triggerDownload(blob, btn.dataset.dlName || "chart.png");
        });
      });
    });

    document.querySelectorAll('input[name="sweep-mode"]').forEach((r) => {
      r.addEventListener("change", () => {
        const is2d = r.value === "2d" && r.checked;
        document.querySelectorAll(".sweep-y-only").forEach((el) => (el.hidden = !is2d));
      });
    });
    $("btn-run-sweep").addEventListener("click", runSweep);
    $("btn-export-sweep").addEventListener("click", exportSweepCSV);

    window.addEventListener("resize", () => {
      clearTimeout(window._ac3ResizeT);
      window._ac3ResizeT = setTimeout(redrawAll, 100);
    });
    if ("ResizeObserver" in window) {
      const panelsHost = document.querySelector(".panels-host");
      if (panelsHost) {
        let roTimer = null;
        new ResizeObserver(() => {
          clearTimeout(roTimer);
          roTimer = setTimeout(redrawAll, 80);
        }).observe(panelsHost);
      }
    }

    runSimulation();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
