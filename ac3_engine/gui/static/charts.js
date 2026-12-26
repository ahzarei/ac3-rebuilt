/* MMI AC3 v1.2 — Publication-Grade Interactive Canvas Chart Engine
 * High-DPI Retina rendering, live hover crosshairs, smooth gradients,
 * minor log-decade grids, and rich glassmorphic tooltips.
 */
(function () {
  "use strict";

  const tooltipEl = () => document.getElementById("chart-tooltip");

  function isDark() {
    const meta = document.querySelector('meta[name="color-scheme"]');
    const c = meta ? meta.content : "light dark";
    if (c === "dark") return true;
    if (c === "light") return false;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }

  function palette() {
    const d = isDark();
    return {
      dark: d,
      bg: d ? "#171b20" : "#ffffff",
      plotBg: d ? "#12161b" : "#fafcfd",
      grid: d ? "rgba(220, 232, 242, 0.08)" : "rgba(16, 24, 32, 0.07)",
      gridMinor: d ? "rgba(220, 232, 242, 0.03)" : "rgba(16, 24, 32, 0.025)",
      axis: d ? "#3b4654" : "#c5cfd8",
      crosshair: d ? "rgba(220, 232, 242, 0.35)" : "rgba(16, 24, 32, 0.28)",
      text: d ? "#96a6b5" : "#4b5a68",
      title: d ? "#eaeff4" : "#101820",
      surf: d ? "#2ec4b6" : "#0e7478",
      core: d ? "#e05a4f" : "#b9382c",
      tmpr: d ? "#e69d38" : "#c26a0a",
      carb: d ? "#48b885" : "#157a55",
      coolColors: d
        ? ["#2ec4b6", "#60a5fa", "#e69d38", "#e05a4f"]
        : ["#0e7478", "#1e6091", "#c26a0a", "#b9382c"],
      phases: {
        Martensite: d ? "#e05a4f" : "#c0392b",
        Bainite: d ? "#e69d38" : "#d97706",
        Pearlite: d ? "#38b28b" : "#1d7a5f",
        Ferrite: d ? "#4ea3d8" : "#1e6091",
        Fe3C: d ? "#b07c6b" : "#7c5244",
        Austenite: d ? "#9b8ed9" : "#635994",
      },
    };
  }

  function setupCanvas(canvas) {
    const parent = canvas.parentElement;
    let w, h;
    if (parent) {
      const cs = getComputedStyle(parent);
      const padX = (parseFloat(cs.paddingLeft) || 0) + (parseFloat(cs.paddingRight) || 0);
      const padY = (parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0);
      w = Math.max(120, Math.floor(parent.clientWidth - padX));
      h = Math.max(110, Math.floor(parent.clientHeight - padY));
    } else {
      const rect = canvas.getBoundingClientRect();
      w = Math.max(120, Math.floor(rect.width));
      h = Math.max(110, Math.floor(rect.height));
    }
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    canvas.style.width = w + "px";
    canvas.style.height = h + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, w, h, pal: palette() };
  }

  function showTooltip(ev, html) {
    const tip = tooltipEl();
    if (!tip) return;
    tip.innerHTML = html;
    tip.hidden = false;
    const x = Math.min(window.innerWidth - tip.offsetWidth - 14, ev.clientX + 16);
    const y = Math.min(window.innerHeight - tip.offsetHeight - 14, ev.clientY + 14);
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }

  function hideTooltip() {
    const tip = tooltipEl();
    if (tip) tip.hidden = true;
  }

  function tipRow(label, value, color) {
    const dot = color ? `<span class="tip-dot" style="background:${color}"></span>` : "";
    return `<div class="tip-row"><span class="tip-key">${dot}${label}</span><span class="tip-val">${value}</span></div>`;
  }

  function attachInteractive(canvas, onMove, onLeave) {
    canvas._ac3Move = onMove;
    canvas._ac3Leave = onLeave;
    if (canvas._ac3Bound) return;
    canvas._ac3Bound = true;
    canvas.addEventListener("pointermove", (ev) => {
      if (canvas._ac3Move) canvas._ac3Move(ev);
    });
    canvas.addEventListener("pointerleave", () => {
      hideTooltip();
      if (canvas._ac3Leave) canvas._ac3Leave();
    });
  }

  function niceTicks(minV, maxV, count = 5) {
    if (!isFinite(minV) || !isFinite(maxV) || minV === maxV) return [minV];
    const span = maxV - minV;
    const step0 = span / Math.max(1, count);
    const mag = Math.pow(10, Math.floor(Math.log10(step0)));
    const err = step0 / mag;
    let step = mag;
    if (err >= 7) step = 10 * mag;
    else if (err >= 3.5) step = 5 * mag;
    else if (err >= 1.5) step = 2 * mag;
    const start = Math.ceil(minV / step) * step;
    const ticks = [];
    for (let v = start; v <= maxV + step * 1e-6; v += step) {
      ticks.push(Math.round(v * 1e6) / 1e6);
    }
    return ticks;
  }

  function drawAxesFrame(ctx, m, pw, ph, pal) {
    ctx.fillStyle = pal.plotBg;
    ctx.fillRect(m.l, m.t, pw, ph);
    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1;
    ctx.strokeRect(m.l + 0.5, m.t + 0.5, pw - 1, ph - 1);
  }

  function drawLogGrid(ctx, logLo, logHi, X, m, ph, pal) {
    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let p = Math.floor(logLo); p <= Math.ceil(logHi); p++) {
      const base = Math.pow(10, p);
      // Minor decade ticks (2..9)
      for (let k = 2; k <= 9; k++) {
        const v = base * k;
        const lv = Math.log10(v);
        if (lv <= logLo || lv >= logHi) continue;
        const px = X(v);
        ctx.strokeStyle = pal.gridMinor;
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(px, m.t); ctx.lineTo(px, m.t + ph); ctx.stroke();
      }
      if (p >= Math.ceil(logLo) && p <= Math.floor(logHi)) {
        const px = X(base);
        ctx.strokeStyle = pal.grid;
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(px, m.t); ctx.lineTo(px, m.t + ph); ctx.stroke();
        ctx.fillStyle = pal.text;
        const lbl = base >= 10000 ? `10⁴` : base >= 1000 ? `${base / 1000}k` : String(base);
        const exactLbl = base === 100000 ? "10⁵" : lbl;
        ctx.fillText(exactLbl, px, m.t + ph + 6);
      }
    }
  }

  function drawPillBadge(ctx, text, xRight, yMid, color, bg) {
    ctx.font = "600 9.5px 'JetBrains Mono', Consolas, monospace";
    const tw = ctx.measureText(text).width;
    const bw = tw + 10;
    const bh = 15;
    const bx = xRight - bw;
    const by = yMid - bh / 2;
    ctx.fillStyle = bg;
    ctx.beginPath();
    ctx.roundRect(bx, by, bw, bh, 4);
    ctx.fill();
    ctx.strokeStyle = color;
    ctx.lineWidth = 0.9;
    ctx.stroke();
    ctx.fillStyle = color;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, bx + bw / 2, yMid + 0.5);
  }

  function drawEmpty(canvas, msg) {
    const { ctx, w, h, pal } = setupCanvas(canvas);
    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    ctx.fillStyle = pal.text;
    ctx.font = "500 12px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(msg || "Run simulation to view chart", w / 2, h / 2);
  }

  function toDisplayTemp(tC, isC) {
    return isC ? tC : tC * 1.8 + 32;
  }

  function drawCrosshair(ctx, m, pw, ph, px, py, pal) {
    ctx.save();
    ctx.strokeStyle = pal.crosshair;
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 3]);
    if (px != null) {
      ctx.beginPath(); ctx.moveTo(px, m.t); ctx.lineTo(px, m.t + ph); ctx.stroke();
    }
    if (py != null) {
      ctx.beginPath(); ctx.moveTo(m.l, py); ctx.lineTo(m.l + pw, py); ctx.stroke();
    }
    ctx.restore();
  }

  function drawGlowPoint(ctx, px, py, color, bg) {
    ctx.save();
    ctx.fillStyle = color + "33";
    ctx.beginPath(); ctx.arc(px, py, 7.5, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = bg;
    ctx.beginPath(); ctx.arc(px, py, 4.5, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = color;
    ctx.beginPath(); ctx.arc(px, py, 3.2, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
  }

  // ---------------------------------------------------------------------------
  // 1. CCT Diagram
  // ---------------------------------------------------------------------------
  function drawCCT(canvas, sim, opts = {}, hover = null) {
    if (!sim || !sim.cct_diagram) return drawEmpty(canvas, "No CCT data");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const d = sim.cct_diagram;
    const isC = sim.units.temperature === "C";
    const tLabel = isC ? "°C" : "°F";
    const showCooling = opts.showCooling !== false;
    const showCore = opts.showCore !== false;

    const m = { l: 52, r: 22, t: 14, b: 34 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    drawAxesFrame(ctx, m, pw, ph, pal);

    const logLo = Math.log10(d.time_min_s);
    const logHi = Math.log10(d.time_max_s);
    const yLo = toDisplayTemp(d.temp_min_c, isC);
    const yHi = toDisplayTemp(d.temp_max_c, isC);

    const X = (t) => m.l + ((Math.log10(Math.max(d.time_min_s * 0.5, t)) - logLo) / (logHi - logLo)) * pw;
    const Y = (T) => m.t + ph - ((toDisplayTemp(T, isC) - yLo) / (yHi - yLo)) * ph;

    drawLogGrid(ctx, logLo, logHi, X, m, ph, pal);

    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = pal.text;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const tv of niceTicks(yLo, yHi, 6)) {
      const py = m.t + ph - ((tv - yLo) / (yHi - yLo)) * ph;
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(m.l, py); ctx.lineTo(m.l + pw, py); ctx.stroke();
      ctx.fillText(String(Math.round(tv)), m.l - 7, py);
    }

    ctx.save();
    ctx.beginPath(); ctx.rect(m.l, m.t, pw, ph); ctx.clip();

    function drawPoly(pts, color, dash = [], lw = 2.2) {
      if (!pts || pts.length < 2) return;
      ctx.strokeStyle = color;
      ctx.lineWidth = lw;
      ctx.lineJoin = "round";
      ctx.lineCap = "round";
      ctx.setLineDash(dash);
      ctx.beginPath();
      pts.forEach((pt, i) => {
        const px = X(pt[0]), py = Y(pt[1]);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.setLineDash([]);
    }

    function drawSet(cs, dash, alpha, drawLabels) {
      ctx.save();
      ctx.globalAlpha = alpha;
      const hlines = [
        { T: cs.ac3_c, color: "#e377c2", label: "Ac3" },
        { T: cs.ac1_c, color: "#94a3b8", label: "Ac1" },
        { T: cs.bs_c, color: pal.phases.Bainite, label: "Bs" },
      ];
      hlines.forEach((hl) => {
        if (!hl.T || hl.T <= 0) return;
        const py = Y(hl.T);
        ctx.strokeStyle = hl.color;
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(m.l, py); ctx.lineTo(m.l + pw, py); ctx.stroke();
        ctx.setLineDash([]);
      });
      if (cs.ms_c > 0) {
        const py = Y(cs.ms_c);
        ctx.strokeStyle = pal.phases.Martensite;
        ctx.lineWidth = 1.5;
        ctx.setLineDash(dash);
        ctx.beginPath(); ctx.moveTo(m.l, py); ctx.lineTo(X(cs.ms_end_time_s), py); ctx.stroke();
        ctx.setLineDash([]);
      }
      if (cs.mf_c > 0) {
        const py = Y(cs.mf_c);
        ctx.strokeStyle = pal.phases.Martensite;
        ctx.lineWidth = 1.1;
        ctx.setLineDash([2, 3]);
        ctx.beginPath(); ctx.moveTo(m.l, py); ctx.lineTo(X(cs.ms_end_time_s), py); ctx.stroke();
        ctx.setLineDash([]);
      }
      drawPoly(cs.carbide, pal.phases.Fe3C, dash, 2.3);
      drawPoly(cs.ferrite, pal.phases.Ferrite, dash, 2.3);
      drawPoly(cs.pearlite, pal.phases.Pearlite, dash, 2.3);
      drawPoly(cs.pearlite_bs_shelf, pal.phases.Pearlite, dash, 1.6);
      drawPoly(cs.pearlite_finish, pal.phases.Pearlite, [3, 3], 1.3);
      drawPoly(cs.bainite, pal.phases.Bainite, dash, 2.3);
      drawPoly(cs.bainite_50, pal.phases.Bainite, [5, 3], 1.3);
      drawPoly(cs.bainite_finish, pal.phases.Bainite, [3, 3], 1.3);

      // Clean right-aligned badges with automatic vertical de-collision
      if (drawLabels) {
        const badges = [];
        hlines.forEach((hl) => {
          if (hl.T > 0) badges.push({ y: Y(hl.T), text: `${hl.label} ${Math.round(toDisplayTemp(hl.T, isC))}°`, color: hl.color });
        });
        if (cs.ms_c > 0) badges.push({ y: Y(cs.ms_c), text: `Ms ${Math.round(toDisplayTemp(cs.ms_c, isC))}°`, color: pal.phases.Martensite });
        badges.sort((a, b) => a.y - b.y);
        for (let i = 1; i < badges.length; i++) {
          if (badges[i].y - badges[i - 1].y < 17) badges[i].y = badges[i - 1].y + 17;
        }
        badges.forEach((b) => {
          const clampedY = Math.max(m.t + 10, Math.min(m.t + ph - 10, b.y));
          drawPillBadge(ctx, b.text, m.l + pw - 6, clampedY, b.color, pal.plotBg);
        });
      }
      ctx.restore();
    }

    drawSet(d.surface, [], 1.0, true);
    if (showCore && d.core) drawSet(d.core, [6, 4], 0.68, false);

    if (showCooling && d.cooling_curves) {
      Object.entries(d.cooling_curves).forEach(([_, pts], idx) => {
        drawPoly(pts, pal.coolColors[idx % pal.coolColors.length], [], 1.9);
      });
    }

    if (hover) drawCrosshair(ctx, m, pw, ph, hover.px, hover.py, pal);
    ctx.restore();

    // Axis titles
    ctx.fillStyle = pal.text;
    ctx.font = "500 11px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("Time (s, log₁₀ scale)", m.l + pw / 2, h - 2);

    ctx.save();
    ctx.translate(12, m.t + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillText(`Temperature (${tLabel})`, 0, 0);
    ctx.restore();

    if (!hover) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          const py = ev.clientY - rect.top;
          if (px < m.l || px > m.l + pw || py < m.t || py > m.t + ph) {
            hideTooltip();
            drawCCT(canvas, sim, opts, null);
            return;
          }
          drawCCT(canvas, sim, opts, { px, py });
          const t = Math.pow(10, logLo + ((px - m.l) / pw) * (logHi - logLo));
          const T = yLo + ((m.t + ph - py) / ph) * (yHi - yLo);
          showTooltip(
            ev,
            `<div class="tip-head">CCT Coordinates</div>` +
            tipRow("Time", `${t < 10 ? t.toFixed(2) : t.toFixed(1)} s`) +
            tipRow("Temperature", `${T.toFixed(1)} ${tLabel}`)
          );
        },
        () => drawCCT(canvas, sim, opts, null)
      );
    }
  }

  // ---------------------------------------------------------------------------
  // 2. Hardness & Carbon Profile
  // ---------------------------------------------------------------------------
  function drawHardness(canvas, sim, opts = {}, hoverIdx = null) {
    if (!sim || !sim.nodes) return drawEmpty(canvas, "No hardness data");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const nodes = sim.nodes;
    const hs = sim.units.hardness || "RC";
    const lenU = sim.units.length || "mm";
    const showC = opts.showCarbon !== false;

    const m = { l: 50, r: showC ? 48 : 18, t: 16, b: 34 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    drawAxesFrame(ctx, m, pw, ph, pal);

    const xs = nodes.map((n) => n.depth_display);
    const xMax = Math.max(0.01, xs[xs.length - 1]);
    const asqu = nodes.map((n) => n.asqu_display);
    const tmpr = nodes.map((n) => n.tmpr_display);
    const carbs = nodes.map((n) => n.carbon);

    const yMin = hs === "HV" ? 100 : 10;
    const yMax = hs === "HV" ? Math.max(900, ...asqu) : 70;
    const cMax = Math.max(1.2, Math.ceil(Math.max(...carbs) * 5) / 5 + 0.1);

    const X = (v) => m.l + (v / xMax) * pw;
    const Y = (v) => m.t + ph - ((v - yMin) / (yMax - yMin)) * ph;
    const YC = (v) => m.t + ph - (v / cMax) * ph;

    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = pal.text;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (const xv of niceTicks(0, xMax, 5)) {
      const px = X(xv);
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(px, m.t); ctx.lineTo(px, m.t + ph); ctx.stroke();
      ctx.fillText(xv.toFixed(xMax < 5 ? 2 : 1), px, m.t + ph + 6);
    }
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const yv of niceTicks(yMin, yMax, 6)) {
      const py = Y(yv);
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(m.l, py); ctx.lineTo(m.l + pw, py); ctx.stroke();
      ctx.fillText(String(Math.round(yv)), m.l - 7, py);
    }
    if (showC) {
      ctx.textAlign = "left";
      ctx.fillStyle = pal.carb;
      for (const cv of niceTicks(0, cMax, 5)) {
        ctx.fillText(cv.toFixed(2), m.l + pw + 6, YC(cv));
      }
    }

    ctx.save();
    ctx.beginPath(); ctx.rect(m.l, m.t, pw, ph); ctx.clip();

    // Soft area fill between As-Quenched and Tempered
    const grad = ctx.createLinearGradient(0, m.t, 0, m.t + ph);
    grad.addColorStop(0, pal.surf + (pal.dark ? "2e" : "22"));
    grad.addColorStop(1, pal.surf + "02");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(X(xs[0]), m.t + ph);
    xs.forEach((xv, i) => ctx.lineTo(X(xv), Y(asqu[i])));
    ctx.lineTo(X(xs[xs.length - 1]), m.t + ph);
    ctx.closePath();
    ctx.fill();

    // ECD 50 HRC vertical marker
    if (sim.summary && sim.summary.ecd_50hrc_mm != null && hs === "RC") {
      const ecdDisp = sim.units.length === "in" ? sim.summary.ecd_50hrc_mm / 25.4 : sim.summary.ecd_50hrc_mm;
      if (ecdDisp <= xMax) {
        const px = X(ecdDisp);
        ctx.strokeStyle = pal.tmpr;
        ctx.setLineDash([4, 3]);
        ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.moveTo(px, m.t); ctx.lineTo(px, m.t + ph); ctx.stroke();
        ctx.setLineDash([]);
        drawPillBadge(ctx, `ECD ${ecdDisp.toFixed(2)} ${lenU}`, Math.min(m.l + pw - 6, px + 88), m.t + 14, pal.tmpr, pal.plotBg);
      }
    }

    function strokeLine(vals, yFn, color, dash = [], lw = 2.3) {
      ctx.strokeStyle = color;
      ctx.lineWidth = lw;
      ctx.lineJoin = "round";
      ctx.setLineDash(dash);
      ctx.beginPath();
      xs.forEach((xv, i) => {
        const px = X(xv), py = yFn(vals[i]);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.setLineDash([]);
    }

    strokeLine(asqu, Y, pal.surf, [], 2.4);
    strokeLine(tmpr, Y, pal.core, [], 2.4);
    if (showC) strokeLine(carbs, YC, pal.carb, [5, 3], 1.8);

    // Subtle node markers
    xs.forEach((xv, i) => {
      ctx.fillStyle = pal.surf;
      ctx.beginPath(); ctx.arc(X(xv), Y(asqu[i]), 2.4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = pal.core;
      ctx.beginPath(); ctx.arc(X(xv), Y(tmpr[i]), 2.4, 0, Math.PI * 2); ctx.fill();
    });

    if (hoverIdx != null) {
      const px = X(xs[hoverIdx]);
      drawCrosshair(ctx, m, pw, ph, px, null, pal);
      drawGlowPoint(ctx, px, Y(asqu[hoverIdx]), pal.surf, pal.plotBg);
      drawGlowPoint(ctx, px, Y(tmpr[hoverIdx]), pal.core, pal.plotBg);
      if (showC) drawGlowPoint(ctx, px, YC(carbs[hoverIdx]), pal.carb, pal.plotBg);
    }
    ctx.restore();

    // Compact legend top-right
    ctx.font = "600 10.5px system-ui, sans-serif";
    let lx = m.l + pw - 8;
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    const items = [
      { label: "As-Quenched", color: pal.surf },
      { label: "Tempered", color: pal.core },
    ];
    if (showC) items.push({ label: "%C", color: pal.carb });
    items.reverse().forEach((it) => {
      ctx.fillStyle = it.color;
      ctx.fillText("● " + it.label, lx, m.t + 6);
      lx -= ctx.measureText("● " + it.label).width + 13;
    });

    ctx.fillStyle = pal.text;
    ctx.font = "500 11px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText(`Depth from Surface (${lenU})`, m.l + pw / 2, h - 2);

    ctx.save();
    ctx.translate(12, m.t + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillText(`Hardness (${hs})`, 0, 0);
    ctx.restore();

    if (showC) {
      ctx.save();
      ctx.translate(w - 6, m.t + ph / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillStyle = pal.carb;
      ctx.fillText("Carbon (%)", 0, 0);
      ctx.restore();
    }

    if (hoverIdx == null) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          if (px < m.l || px > m.l + pw) {
            hideTooltip();
            drawHardness(canvas, sim, opts, null);
            return;
          }
          const targetX = ((px - m.l) / pw) * xMax;
          let best = 0;
          for (let i = 1; i < xs.length; i++) {
            if (Math.abs(xs[i] - targetX) < Math.abs(xs[best] - targetX)) best = i;
          }
          drawHardness(canvas, sim, opts, best);
          const n = nodes[best];
          showTooltip(
            ev,
            `<div class="tip-head">Node ${n.node} · ${n.depth_display.toFixed(2)} ${lenU}</div>` +
            tipRow("As-Quenched", `${n.asqu_display.toFixed(1)} ${hs}`, pal.surf) +
            tipRow("Tempered", `${n.tmpr_display.toFixed(1)} ${hs}`, pal.core) +
            tipRow("Carbon", `${n.carbon.toFixed(3)}%`, pal.carb)
          );
        },
        () => drawHardness(canvas, sim, opts, null)
      );
    }
  }

  // ---------------------------------------------------------------------------
  // 3. Microstructure Stacked Area
  // ---------------------------------------------------------------------------
  function drawMicrostructure(canvas, sim, stepIdx = null, hoverIdx = null) {
    if (!sim || !sim.nodes) return drawEmpty(canvas, "No phase data");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const nodes = sim.nodes;
    const lenU = sim.units.length || "mm";
    const m = { l: 48, r: 16, t: 14, b: 34 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    drawAxesFrame(ctx, m, pw, ph, pal);

    const xs = nodes.map((n) => n.depth_display);
    const xMax = Math.max(0.01, xs[xs.length - 1]);
    const X = (v) => m.l + (v / xMax) * pw;
    const Y = (pct) => m.t + ph - (Math.max(0, Math.min(100, pct)) / 100) * ph;

    const order = [
      { key: "Martensite", histIdx: 1, field: "martensite" },
      { key: "Bainite", histIdx: 2, field: "bainite" },
      { key: "Pearlite", histIdx: 3, field: "pearlite" },
      { key: "Ferrite", histIdx: 4, field: "ferrite" },
      { key: "Fe3C", histIdx: 0, field: "fe3c" },
      { key: "Austenite", histIdx: 5, field: "austenite" },
    ];

    const useHist = stepIdx !== null && sim.phase_history && stepIdx < sim.phase_history.length;
    const getVal = (i, o) => {
      if (useHist) return sim.phase_history[stepIdx][i][o.histIdx] || 0;
      return nodes[i].phases[o.field] || 0;
    };

    const cum = new Array(nodes.length).fill(0);
    ctx.save();
    ctx.beginPath(); ctx.rect(m.l, m.t, pw, ph); ctx.clip();
    order.forEach((o) => {
      const top = cum.map((c, i) => Math.min(100, c + getVal(i, o)));
      ctx.fillStyle = pal.phases[o.key];
      ctx.globalAlpha = 0.88;
      ctx.beginPath();
      ctx.moveTo(X(xs[0]), Y(cum[0]));
      for (let i = 1; i < xs.length; i++) ctx.lineTo(X(xs[i]), Y(cum[i]));
      for (let i = xs.length - 1; i >= 0; i--) ctx.lineTo(X(xs[i]), Y(top[i]));
      ctx.closePath();
      ctx.fill();
      ctx.globalAlpha = 1.0;
      // Subtle top boundary stroke
      ctx.strokeStyle = pal.dark ? "rgba(0,0,0,0.28)" : "rgba(255,255,255,0.45)";
      ctx.lineWidth = 0.8;
      ctx.beginPath();
      for (let i = 0; i < xs.length; i++) {
        if (i === 0) ctx.moveTo(X(xs[i]), Y(top[i]));
        else ctx.lineTo(X(xs[i]), Y(top[i]));
      }
      ctx.stroke();
      for (let i = 0; i < xs.length; i++) cum[i] = top[i];
    });

    if (hoverIdx != null) {
      drawCrosshair(ctx, m, pw, ph, X(xs[hoverIdx]), null, pal);
    }
    ctx.restore();

    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = pal.text;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (const xv of niceTicks(0, xMax, 5)) {
      ctx.fillText(xv.toFixed(xMax < 5 ? 2 : 1), X(xv), m.t + ph + 6);
    }
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const yv of [0, 20, 40, 60, 80, 100]) {
      ctx.fillText(yv + "%", m.l - 7, Y(yv));
    }

    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.font = "500 11px system-ui, sans-serif";
    ctx.fillText(`Depth from Surface (${lenU})`, m.l + pw / 2, h - 2);

    if (hoverIdx == null) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          if (px < m.l || px > m.l + pw) {
            hideTooltip();
            drawMicrostructure(canvas, sim, stepIdx, null);
            return;
          }
          const targetX = ((px - m.l) / pw) * xMax;
          let best = 0;
          for (let i = 1; i < xs.length; i++) {
            if (Math.abs(xs[i] - targetX) < Math.abs(xs[best] - targetX)) best = i;
          }
          drawMicrostructure(canvas, sim, stepIdx, best);
          let html = `<div class="tip-head">Node ${nodes[best].node} · ${nodes[best].depth_display.toFixed(2)} ${lenU}</div>`;
          order.forEach((o) => {
            const v = getVal(best, o);
            if (v > 0.05) html += tipRow(o.key, `${v.toFixed(1)}%`, pal.phases[o.key]);
          });
          showTooltip(ev, html);
        },
        () => drawMicrostructure(canvas, sim, stepIdx, null)
      );
    }
  }

  // ---------------------------------------------------------------------------
  // 4. Cooling Curves
  // ---------------------------------------------------------------------------
  function drawCooling(canvas, sim, hoverStep = null) {
    if (!sim || !sim.cooling) return drawEmpty(canvas, "No cooling data");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const { times_s, temps_c, quen_temps_c } = sim.cooling;
    const isC = sim.units.temperature === "C";
    const tLabel = isC ? "°C" : "°F";

    const m = { l: 52, r: 22, t: 14, b: 34 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    drawAxesFrame(ctx, m, pw, ph, pal);

    const tMin = Math.max(0.1, times_s[0] > 0 ? times_s[0] : 0.1);
    const tMax = Math.max(tMin * 10, times_s[times_s.length - 1]);
    const logLo = Math.log10(tMin);
    const logHi = Math.log10(tMax);

    const allT = [];
    [0, 4, 9, 19].forEach((ni) => temps_c.forEach((row) => allT.push(toDisplayTemp(row[ni], isC))));
    const yLo = Math.floor(Math.min(0, ...allT) / 100) * 100;
    const yHi = Math.ceil(Math.max(850, ...allT) / 100) * 100;

    const X = (t) => m.l + ((Math.log10(Math.max(tMin, t)) - logLo) / (logHi - logLo)) * pw;
    const Y = (T) => m.t + ph - ((T - yLo) / (yHi - yLo)) * ph;

    drawLogGrid(ctx, logLo, logHi, X, m, ph, pal);

    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = pal.text;
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const yv of niceTicks(yLo, yHi, 6)) {
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(m.l, Y(yv)); ctx.lineTo(m.l + pw, Y(yv)); ctx.stroke();
      ctx.fillText(String(Math.round(yv)), m.l - 7, Y(yv));
    }

    const curves = [
      { idx: 0, label: "Surface", color: pal.coolColors[0] },
      { idx: 4, label: "1/4 R", color: pal.coolColors[1] },
      { idx: 9, label: "Mid", color: pal.coolColors[2] },
      { idx: 19, label: "Core", color: pal.coolColors[3] },
    ];

    ctx.save();
    ctx.beginPath(); ctx.rect(m.l, m.t, pw, ph); ctx.clip();
    curves.forEach((c) => {
      ctx.strokeStyle = c.color;
      ctx.lineWidth = 2.2;
      ctx.lineJoin = "round";
      ctx.beginPath();
      times_s.forEach((t, s) => {
        const px = X(Math.max(tMin, t));
        const py = Y(toDisplayTemp(temps_c[s][c.idx], isC));
        if (s === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
    });

    ctx.strokeStyle = pal.axis;
    ctx.setLineDash([4, 4]);
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    times_s.forEach((t, s) => {
      const px = X(Math.max(tMin, t));
      const py = Y(toDisplayTemp(quen_temps_c[s], isC));
      if (s === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
    });
    ctx.stroke();
    ctx.setLineDash([]);

    if (hoverStep != null) {
      const px = X(Math.max(tMin, times_s[hoverStep]));
      drawCrosshair(ctx, m, pw, ph, px, null, pal);
      curves.forEach((c) => {
        drawGlowPoint(ctx, px, Y(toDisplayTemp(temps_c[hoverStep][c.idx], isC)), c.color, pal.plotBg);
      });
    }
    ctx.restore();

    ctx.font = "600 10.5px system-ui, sans-serif";
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    let lx = m.l + pw - 8;
    [...curves].reverse().forEach((c) => {
      ctx.fillStyle = c.color;
      ctx.fillText("● " + c.label, lx, m.t + 6);
      lx -= ctx.measureText("● " + c.label).width + 11;
    });

    ctx.fillStyle = pal.text;
    ctx.font = "500 11px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("Time (s, log₁₀ scale)", m.l + pw / 2, h - 2);
    ctx.save();
    ctx.translate(12, m.t + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillText(`Temperature (${tLabel})`, 0, 0);
    ctx.restore();

    if (hoverStep == null) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          if (px < m.l || px > m.l + pw) {
            hideTooltip();
            drawCooling(canvas, sim, null);
            return;
          }
          const tTarget = Math.pow(10, logLo + ((px - m.l) / pw) * (logHi - logLo));
          let best = 0;
          for (let s = 1; s < times_s.length; s++) {
            if (Math.abs(times_s[s] - tTarget) < Math.abs(times_s[best] - tTarget)) best = s;
          }
          drawCooling(canvas, sim, best);
          const tVal = times_s[best];
          let html = `<div class="tip-head">t = ${tVal < 10 ? tVal.toFixed(2) : tVal.toFixed(1)} s</div>`;
          curves.forEach((c) => {
            html += tipRow(c.label, `${Math.round(toDisplayTemp(temps_c[best][c.idx], isC))} ${tLabel}`, c.color);
          });
          showTooltip(ev, html);
        },
        () => drawCooling(canvas, sim, null)
      );
    }
  }

  // ---------------------------------------------------------------------------
  // 5. Quenchant h(T) Curve
  // ---------------------------------------------------------------------------
  function drawHT(canvas, hValues, hoverIdx = null) {
    if (!hValues || hValues.length === 0) return drawEmpty(canvas, "No h(T) data");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const m = { l: 72, r: 18, t: 16, b: 34 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    drawAxesFrame(ctx, m, pw, ph, pal);

    const temps = [0, 100, 200, 300, 400, 500, 600, 700, 800, 900];
    const yMax = Math.max(0.005, Math.max(...hValues) * 1.18);
    const X = (T) => m.l + (T / 900) * pw;
    const Y = (v) => m.t + ph - (v / yMax) * ph;

    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = pal.text;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (let T = 0; T <= 900; T += 100) {
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(X(T), m.t); ctx.lineTo(X(T), m.t + ph); ctx.stroke();
      ctx.fillText(String(T), X(T), m.t + ph + 6);
    }
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const yv of niceTicks(0, yMax, 5)) {
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(m.l, Y(yv)); ctx.lineTo(m.l + pw, Y(yv)); ctx.stroke();
      ctx.fillText(yv.toFixed(4), m.l - 6, Y(yv));
    }

    const grad = ctx.createLinearGradient(0, m.t, 0, m.t + ph);
    grad.addColorStop(0, pal.surf + "44");
    grad.addColorStop(1, pal.surf + "04");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(X(0), Y(0));
    hValues.forEach((v, i) => ctx.lineTo(X(temps[i]), Y(v)));
    ctx.lineTo(X(900), Y(0));
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = pal.surf;
    ctx.lineWidth = 2.4;
    ctx.lineJoin = "round";
    ctx.beginPath();
    hValues.forEach((v, i) => {
      if (i === 0) ctx.moveTo(X(temps[i]), Y(v)); else ctx.lineTo(X(temps[i]), Y(v));
    });
    ctx.stroke();

    hValues.forEach((v, i) => {
      ctx.fillStyle = pal.plotBg;
      ctx.beginPath(); ctx.arc(X(temps[i]), Y(v), 4, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = pal.surf;
      ctx.beginPath(); ctx.arc(X(temps[i]), Y(v), 2.8, 0, Math.PI * 2); ctx.fill();
    });

    if (hoverIdx != null) {
      const px = X(temps[hoverIdx]), py = Y(hValues[hoverIdx]);
      drawCrosshair(ctx, m, pw, ph, px, py, pal);
      drawGlowPoint(ctx, px, py, pal.surf, pal.plotBg);
    }

    ctx.fillStyle = pal.text;
    ctx.font = "500 11px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("Surface Temperature (°C)", m.l + pw / 2, h - 2);
    ctx.save();
    ctx.translate(12, m.t + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillText("h (cal/cm²·s·°C)", 0, 0);
    ctx.restore();

    if (hoverIdx == null) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          if (px < m.l || px > m.l + pw) {
            hideTooltip();
            drawHT(canvas, hValues, null);
            return;
          }
          const idx = Math.max(0, Math.min(9, Math.round(((px - m.l) / pw) * 9)));
          drawHT(canvas, hValues, idx);
          const v = hValues[idx];
          const wmk = Math.round(v * 41840);
          const inlineReadout = canvas.id === "cv-ht-modal" ? document.getElementById("ht-modal-readout") : null;
          if (inlineReadout) {
            inlineReadout.textContent = `${temps[idx]} °C · h = ${v.toFixed(4)} (${wmk.toLocaleString()} W/m²·K)`;
          } else {
            showTooltip(
              ev,
              `<div class="tip-head">Surface T = ${temps[idx]} °C</div>` +
              tipRow("h (AC3)", `${v.toFixed(4)}`, pal.surf) +
              tipRow("h (SI)", `${wmk.toLocaleString()} W/m²·K`)
            );
          }
        },
        () => {
          const inlineReadout = canvas.id === "cv-ht-modal" ? document.getElementById("ht-modal-readout") : null;
          if (inlineReadout) inlineReadout.textContent = "";
          drawHT(canvas, hValues, null);
        }
      );
    }
  }

  // ---------------------------------------------------------------------------
  // 6. Mini Setup Previews (Carburizing & h(T))
  // ---------------------------------------------------------------------------
  function drawHTPreview(canvas, hValues) {
    if (!canvas || !hValues || hValues.length === 0) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(140, Math.floor(rect.width - 8));
    const h = 92;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = w + "px";
    canvas.style.height = h + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const pal = palette();
    ctx.fillStyle = pal.plotBg;
    ctx.fillRect(0, 0, w, h);

    const m = { l: 40, r: 8, t: 8, b: 18 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;
    const yMax = Math.max(0.005, Math.max(...hValues) * 1.15);
    const X = (i) => m.l + (i / 9) * pw;
    const Y = (v) => m.t + ph - (v / yMax) * ph;

    ctx.strokeStyle = pal.axis;
    ctx.strokeRect(m.l, m.t, pw, ph);

    const grad = ctx.createLinearGradient(0, m.t, 0, m.t + ph);
    grad.addColorStop(0, pal.surf + "38");
    grad.addColorStop(1, pal.surf + "04");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(X(0), m.t + ph);
    hValues.forEach((v, i) => ctx.lineTo(X(i), Y(v)));
    ctx.lineTo(X(9), m.t + ph);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = pal.surf;
    ctx.lineWidth = 1.9;
    ctx.lineJoin = "round";
    ctx.beginPath();
    hValues.forEach((v, i) => {
      if (i === 0) ctx.moveTo(X(i), Y(v)); else ctx.lineTo(X(i), Y(v));
    });
    ctx.stroke();

    ctx.fillStyle = pal.text;
    ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
    ctx.textAlign = "right";
    ctx.fillText(yMax.toFixed(3), m.l - 4, m.t + 8);
    ctx.fillText("0", m.l - 4, m.t + ph);
    ctx.textAlign = "center";
    ctx.fillText("0 → 900 °C", m.l + pw / 2, h - 3);
  }

  function drawCarbPreview(canvas, depths, carbons) {
    if (!canvas || !depths || !carbons || depths.length < 2) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.parentElement.getBoundingClientRect();
    const w = Math.max(140, Math.floor(rect.width - 8));
    const h = 92;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = w + "px";
    canvas.style.height = h + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const pal = palette();
    ctx.fillStyle = pal.plotBg;
    ctx.fillRect(0, 0, w, h);

    const m = { l: 34, r: 8, t: 8, b: 19 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;
    const xMax = Math.max(0.1, depths[depths.length - 1]);
    const cMax = Math.max(0.5, Math.max(...carbons) * 1.15);
    const X = (v) => m.l + (v / xMax) * pw;
    const Y = (v) => m.t + ph - (v / cMax) * ph;

    ctx.strokeStyle = pal.axis;
    ctx.strokeRect(m.l, m.t, pw, ph);

    const grad = ctx.createLinearGradient(0, m.t, 0, m.t + ph);
    grad.addColorStop(0, pal.carb + "40");
    grad.addColorStop(1, pal.carb + "04");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(X(depths[0]), m.t + ph);
    depths.forEach((d, i) => ctx.lineTo(X(d), Y(carbons[i])));
    ctx.lineTo(X(depths[depths.length - 1]), m.t + ph);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = pal.carb;
    ctx.lineWidth = 2;
    ctx.beginPath();
    depths.forEach((d, i) => {
      if (i === 0) ctx.moveTo(X(d), Y(carbons[i])); else ctx.lineTo(X(d), Y(carbons[i]));
    });
    ctx.stroke();

    ctx.fillStyle = pal.text;
    ctx.font = "9.5px 'JetBrains Mono', Consolas, monospace";
    ctx.textAlign = "right";
    ctx.fillText(cMax.toFixed(2), m.l - 4, m.t + 8);
    ctx.fillText("0.0", m.l - 4, m.t + ph);
    ctx.textAlign = "center";
    ctx.fillText(`0 → ${xMax.toFixed(1)} mm`, m.l + pw / 2, h - 4);
  }

  // ---------------------------------------------------------------------------
  // 7. Parametric Sweep (1D & 2D)
  // ---------------------------------------------------------------------------
  function drawSweep1D(canvas, data, hoverIdx = null) {
    if (!data || !data.values) return drawEmpty(canvas, "Configure parameters and click Run Sweep");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const xs = data.values;
    const ys = data.series[data.primary_metric] || [];
    const m = { l: 58, r: 22, t: 18, b: 40 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);
    drawAxesFrame(ctx, m, pw, ph, pal);

    const xMin = Math.min(...xs), xMax = Math.max(...xs);
    const yMinRaw = Math.min(...ys), yMaxRaw = Math.max(...ys);
    const pad = Math.max(0.8, (yMaxRaw - yMinRaw) * 0.14);
    const yMin = yMinRaw - pad, yMax = yMaxRaw + pad;

    const X = (v) => m.l + ((v - xMin) / Math.max(1e-9, xMax - xMin)) * pw;
    const Y = (v) => m.t + ph - ((v - yMin) / Math.max(1e-9, yMax - yMin)) * ph;

    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.fillStyle = pal.text;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    for (const xv of niceTicks(xMin, xMax, 7)) {
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(X(xv), m.t); ctx.lineTo(X(xv), m.t + ph); ctx.stroke();
      ctx.fillText(String(xv), X(xv), m.t + ph + 6);
    }
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    for (const yv of niceTicks(yMin, yMax, 6)) {
      ctx.strokeStyle = pal.grid;
      ctx.beginPath(); ctx.moveTo(m.l, Y(yv)); ctx.lineTo(m.l + pw, Y(yv)); ctx.stroke();
      ctx.fillText(yv.toFixed(1), m.l - 7, Y(yv));
    }

    const grad = ctx.createLinearGradient(0, m.t, 0, m.t + ph);
    grad.addColorStop(0, pal.surf + (pal.dark ? "44" : "2c"));
    grad.addColorStop(1, pal.surf + "02");
    ctx.fillStyle = grad;
    ctx.beginPath();
    ctx.moveTo(X(xs[0]), m.t + ph);
    xs.forEach((xv, i) => ctx.lineTo(X(xv), Y(ys[i])));
    ctx.lineTo(X(xs[xs.length - 1]), m.t + ph);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = pal.surf;
    ctx.lineWidth = 2.6;
    ctx.lineJoin = "round";
    ctx.beginPath();
    xs.forEach((xv, i) => {
      if (i === 0) ctx.moveTo(X(xv), Y(ys[i])); else ctx.lineTo(X(xv), Y(ys[i]));
    });
    ctx.stroke();

    xs.forEach((xv, i) => {
      ctx.fillStyle = pal.plotBg;
      ctx.beginPath(); ctx.arc(X(xv), Y(ys[i]), 4.5, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = pal.surf;
      ctx.beginPath(); ctx.arc(X(xv), Y(ys[i]), 3.2, 0, Math.PI * 2); ctx.fill();
    });

    if (hoverIdx != null) {
      const px = X(xs[hoverIdx]), py = Y(ys[hoverIdx]);
      drawCrosshair(ctx, m, pw, ph, px, py, pal);
      drawGlowPoint(ctx, px, py, pal.surf, pal.plotBg);
    }

    ctx.fillStyle = pal.text;
    ctx.font = "500 11.5px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText(data.param_label || data.param_name, m.l + pw / 2, h - 4);

    ctx.save();
    ctx.translate(14, m.t + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillText(data.metric_label || data.primary_metric, 0, 0);
    ctx.restore();

    if (hoverIdx == null) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          if (px < m.l || px > m.l + pw) {
            hideTooltip();
            drawSweep1D(canvas, data, null);
            return;
          }
          const targetX = xMin + ((px - m.l) / pw) * (xMax - xMin);
          let best = 0;
          for (let i = 1; i < xs.length; i++) {
            if (Math.abs(xs[i] - targetX) < Math.abs(xs[best] - targetX)) best = i;
          }
          drawSweep1D(canvas, data, best);
          showTooltip(
            ev,
            `<div class="tip-head">${data.param_label || data.param_name} = ${xs[best]}</div>` +
            tipRow(data.metric_label || data.primary_metric, ys[best].toFixed(2), pal.surf)
          );
        },
        () => drawSweep1D(canvas, data, null)
      );
    }
  }

  function viridisColor(t) {
    const stops = [
      [68, 1, 84],
      [59, 82, 139],
      [33, 145, 140],
      [94, 201, 98],
      [253, 231, 37],
    ];
    const x = Math.max(0, Math.min(1, t)) * (stops.length - 1);
    const i = Math.min(stops.length - 2, Math.floor(x));
    const f = x - i;
    const c = stops[i].map((v, k) => Math.round(v + (stops[i + 1][k] - v) * f));
    return `rgb(${c[0]},${c[1]},${c[2]})`;
  }

  function drawSweep2D(canvas, data, hoverCell = null) {
    if (!data || !data.grid) return drawEmpty(canvas, "Configure parameters and click Run Sweep");
    const { ctx, w, h, pal } = setupCanvas(canvas);
    const nx = data.values_x.length;
    const ny = data.values_y.length;
    const m = { l: 66, r: 66, t: 18, b: 42 };
    const pw = w - m.l - m.r;
    const ph = h - m.t - m.b;

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    const flat = data.grid.flat();
    const vMin = Math.min(...flat);
    const vMax = Math.max(...flat);
    const cw = pw / nx;
    const ch = ph / ny;

    ctx.font = "600 10.5px 'JetBrains Mono', Consolas, monospace";
    for (let r = 0; r < ny; r++) {
      for (let c = 0; c < nx; c++) {
        const v = data.grid[r][c];
        const t = (v - vMin) / Math.max(1e-9, vMax - vMin);
        const px = m.l + c * cw;
        const py = m.t + (ny - 1 - r) * ch;
        ctx.fillStyle = viridisColor(t);
        ctx.fillRect(px, py, cw + 0.5, ch + 0.5);
        ctx.fillStyle = t > 0.58 ? "#0f172a" : "#f8fafc";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        if (cw >= 38 && ch >= 22) ctx.fillText(v.toFixed(1), px + cw / 2, py + ch / 2);
      }
    }

    if (hoverCell) {
      const px = m.l + hoverCell.c * cw;
      const py = m.t + (ny - 1 - hoverCell.r) * ch;
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2.2;
      ctx.strokeRect(px + 1, py + 1, cw - 2, ch - 2);
    }

    ctx.strokeStyle = pal.axis;
    ctx.lineWidth = 1;
    ctx.strokeRect(m.l, m.t, pw, ph);

    ctx.fillStyle = pal.text;
    ctx.font = "10.5px 'JetBrains Mono', Consolas, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    data.values_x.forEach((xv, c) => {
      ctx.fillText(String(xv), m.l + (c + 0.5) * cw, m.t + ph + 6);
    });
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    data.values_y.forEach((yv, r) => {
      ctx.fillText(String(yv), m.l - 7, m.t + (ny - 0.5 - r) * ch);
    });

    const bx = m.l + pw + 14;
    const bw = 14;
    for (let i = 0; i < ph; i++) {
      ctx.fillStyle = viridisColor(1 - i / ph);
      ctx.fillRect(bx, m.t + i, bw, 1.5);
    }
    ctx.strokeStyle = pal.axis;
    ctx.strokeRect(bx, m.t, bw, ph);
    ctx.fillStyle = pal.text;
    ctx.textAlign = "left";
    ctx.fillText(vMax.toFixed(1), bx + bw + 6, m.t + 6);
    ctx.fillText(((vMax + vMin) / 2).toFixed(1), bx + bw + 6, m.t + ph / 2);
    ctx.fillText(vMin.toFixed(1), bx + bw + 6, m.t + ph - 6);

    ctx.font = "500 11.5px system-ui, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText(data.param_x_label || data.param_x, m.l + pw / 2, h - 4);
    ctx.save();
    ctx.translate(14, m.t + ph / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.fillText(data.param_y_label || data.param_y, 0, 0);
    ctx.restore();

    if (!hoverCell) {
      attachInteractive(
        canvas,
        (ev) => {
          const rect = canvas.getBoundingClientRect();
          const px = ev.clientX - rect.left;
          const py = ev.clientY - rect.top;
          if (px < m.l || px > m.l + pw || py < m.t || py > m.t + ph) {
            hideTooltip();
            drawSweep2D(canvas, data, null);
            return;
          }
          const c = Math.max(0, Math.min(nx - 1, Math.floor((px - m.l) / cw)));
          const r = Math.max(0, Math.min(ny - 1, ny - 1 - Math.floor((py - m.t) / ch)));
          drawSweep2D(canvas, data, { r, c });
          showTooltip(
            ev,
            `<div class="tip-head">${data.metric_label || data.metric}</div>` +
            tipRow(data.param_x_label || data.param_x, data.values_x[c]) +
            tipRow(data.param_y_label || data.param_y, data.values_y[r]) +
            tipRow("Value", data.grid[r][c].toFixed(2), pal.surf)
          );
        },
        () => drawSweep2D(canvas, data, null)
      );
    }
  }

  window.AC3Charts = {
    palette,
    drawCCT,
    drawHardness,
    drawMicrostructure,
    drawCooling,
    drawHT,
    drawHTPreview,
    drawCarbPreview,
    drawSweep1D,
    drawSweep2D,
    drawEmpty,
  };
})();
