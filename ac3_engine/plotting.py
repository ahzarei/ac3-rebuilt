"""
Scientific Plotting Library (`T167`–`T172`) for MMI AC3 v1.2.

Supports two visual themes:
  - `"publication"` (crisp white high-DPI scientific figures)
  - `"classic_dos"` (black-background MMI AC3 DOS-inspired palette)

Provides all required heat-treatment plots:
  - `plot_cct_diagram()` (uniform & dual Surface/Core carburized CCT + cooling overlay)
  - `plot_hardness_profile()` (As-Quenched, Tempered, dual-axis %C, effective case depth)
  - `plot_microstructure_profile()` (20-node stacked phase chart)
  - `plot_structure_snapshot()` & `export_structure_animation()` (54-step GIF evolution)
  - `plot_cooling_curves()`, `plot_cooling_rate_profile()`, `plot_quenchant_ht()`
  - `plot_tempering_curves()`, `plot_sweep_1d()`, `plot_sweep_2d()`
  - `plot_prn_validation_overlay()`, `plot_dashboard_4panel()`
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Sequence

import matplotlib
matplotlib.use("Agg", force=False)
import matplotlib.pyplot as plt
import numpy as np

from .axes import carbon_axis_ticks, depth_axis_ticks, hardness_axis_ticks
from .cct_diagram import CCTDiagramData, build_cct_diagram
from .units import ddepth, dtemp, dunit, rcreg, tunit

if TYPE_CHECKING:
    from .simulator import SimulationResult
    from .sweep import Sweep1DResult, Sweep2DResult

THEMES = {
    "publication": {
        "bg": "#ffffff",
        "axes_bg": "#fafafa",
        "fg": "#1a1a1a",
        "grid": "#d8dee9",
        "phases": {
            "Fe3C": "#8c564b",
            "Martensite": "#d62728",
            "Bainite": "#ff7f0e",
            "Pearlite": "#2ca02c",
            "Ferrite": "#1f77b4",
            "Austenite": "#9467bd",
        },
        "surf": "#1f77b4",
        "core": "#d62728",
        "asqu": "#1f77b4",
        "tmpr": "#d62728",
        "carb": "#2ca02c",
    },
    "classic_dos": {
        "bg": "#000000",
        "axes_bg": "#080810",
        "fg": "#f0f0f0",
        "grid": "#333344",
        "phases": {
            "Fe3C": "#ff55ff",
            "Martensite": "#ff5555",
            "Bainite": "#ffff55",
            "Pearlite": "#55ff55",
            "Ferrite": "#55ffff",
            "Austenite": "#aaaaaa",
        },
        "surf": "#55ffff",
        "core": "#ff5555",
        "asqu": "#55ffff",
        "tmpr": "#ffff55",
        "carb": "#55ff55",
    },
}


def _apply_theme(fig: plt.Figure, ax: plt.Axes, theme: str = "publication") -> dict:
    pal = THEMES.get(theme, THEMES["publication"])
    fig.patch.set_facecolor(pal["bg"])
    ax.set_facecolor(pal["axes_bg"])
    ax.tick_params(colors=pal["fg"])
    ax.xaxis.label.set_color(pal["fg"])
    ax.yaxis.label.set_color(pal["fg"])
    ax.title.set_color(pal["fg"])
    for spine in ax.spines.values():
        spine.set_color(pal["fg"])
    ax.grid(True, which="both", color=pal["grid"], alpha=0.55, linewidth=0.6)
    return pal


def plot_cct_diagram(
    sim_or_cct: SimulationResult | CCTDiagramData,
    theme: str = "publication",
    is_celsius: bool = True,
    show_cooling: bool = True,
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot single or dual Surface/Core CCT diagram with optional cooling-curve overlay."""
    data = sim_or_cct if isinstance(sim_or_cct, CCTDiagramData) else build_cct_diagram(sim_or_cct)
    fig = ax.figure if ax is not None else plt.figure(figsize=(8.0, 5.5), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    conv_T = lambda arr: np.asarray(dtemp(arr, is_celsius), dtype=float)
    t_lo, t_hi = data.time_min_s, data.time_max_s

    def _draw_set(cset, ls: str, alpha: float, tag: str) -> None:
        # Critical temperature horizontal lines
        for name, Tv, col in [
            ("Ac3", cset.ac3_c, "#e377c2"),
            ("Ac1", cset.ac1_c, "#7f7f7f"),
            ("Bs", cset.bs_c, pal["phases"]["Bainite"]),
        ]:
            ax.axhline(float(dtemp(Tv, is_celsius)), color=col, linestyle="--", linewidth=0.9, alpha=alpha * 0.8)
        ax.plot([t_lo, cset.ms_end_time_s], [float(dtemp(cset.ms_c, is_celsius))] * 2,
                color=pal["phases"]["Martensite"], linestyle=ls, linewidth=1.3, alpha=alpha, label=f"{tag} Ms={cset.ms_c:.0f}C")
        if cset.mf_c > 0.0:
            ax.plot([t_lo, cset.ms_end_time_s], [float(dtemp(cset.mf_c, is_celsius))] * 2,
                    color=pal["phases"]["Martensite"], linestyle=":", linewidth=1.1, alpha=alpha)

        for cname, curve, col in [
            ("Carbide", cset.carbide_curve, pal["phases"]["Fe3C"]),
            ("Ferrite", cset.ferrite_curve, pal["phases"]["Ferrite"]),
            ("Pearlite", cset.pearlite_curve, pal["phases"]["Pearlite"]),
            ("Bainite", cset.bainite_curve, pal["phases"]["Bainite"]),
        ]:
            if curve is not None:
                ax.plot(curve[0], conv_T(curve[1]), color=col, linestyle=ls, linewidth=1.8, alpha=alpha, label=f"{tag} {cname}")
        if cset.pearlite_bs_shelf is not None:
            ax.plot(cset.pearlite_bs_shelf[0], conv_T(cset.pearlite_bs_shelf[1]),
                    color=pal["phases"]["Pearlite"], linestyle=ls, linewidth=1.4, alpha=alpha)

    _draw_set(data.surface, "-", 1.0, "Surf" if data.core else "")
    if data.core is not None:
        _draw_set(data.core, "--", 0.78, "Core")

    if show_cooling and data.cooling_curves:
        cc_colors = [pal["surf"], "#17becf", pal["core"]]
        for idx, (lbl, (ts, Ts)) in enumerate(data.cooling_curves.items()):
            if len(ts) >= 2:
                ax.plot(ts, conv_T(Ts), color=cc_colors[idx % len(cc_colors)], linewidth=1.6, linestyle="-.", label=lbl)

    ax.set_xscale("log")
    ax.set_xlim(t_lo, t_hi)
    ax.set_ylim(float(dtemp(0.0, is_celsius)), float(dtemp(1000.0, is_celsius)))
    ax.set_xlabel("Time (s)")
    ax.set_ylabel(f"Temperature (deg{tunit(is_celsius)})")
    ax.set_title(f"CCT Diagram — {data.title}")
    ax.legend(fontsize=7.5, loc="upper right", ncol=2, framealpha=0.8)
    fig.tight_layout()
    return fig


def plot_hardness_profile(
    sim: SimulationResult,
    theme: str = "publication",
    show_carbon: bool = True,
    case_depth_rc: float | None = 50.0,
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot As-Quenched & Tempered hardness + optional dual-axis %C profile."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(8.0, 4.8), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    depths = sim.display_depths
    hs = (sim.hardness_scale or "RC").strip().upper()
    asqu = np.array([rcreg(n.asqu_hv, hs) for n in sim.nodes], dtype=float)
    tmpr = np.array([rcreg(n.tmpr_hv, hs) for n in sim.nodes], dtype=float)
    has_tmpr = bool(np.any(np.array([n.tmpr_hv for n in sim.nodes]) > 0.0))

    d_spec = depth_axis_ticks(float(sim.nodes[-1].depth_mm), sim.is_metric_length)
    h_spec = hardness_axis_ticks(max(983.0, float(max(n.asqu_hv for n in sim.nodes))), hs)

    ax.plot(depths, asqu, "o-", color=pal["asqu"], linewidth=2.0, markersize=4, label=f"As-Quenched ({hs})")
    if has_tmpr:
        ax.plot(depths, tmpr, "s--", color=pal["tmpr"], linewidth=2.0, markersize=4, label=f"Tempered ({hs})")

    if case_depth_rc is not None and hs == "RC" and float(asqu[0]) > case_depth_rc > float(asqu[-1]):
        # Linear interpolation of effective case depth at threshold RC
        for k in range(len(asqu) - 1):
            if asqu[k] >= case_depth_rc >= asqu[k + 1]:
                frac = (asqu[k] - case_depth_rc) / max(1e-9, asqu[k] - asqu[k + 1])
                ecd = depths[k] + frac * (depths[k + 1] - depths[k])
                ax.axvline(ecd, color="#888888", linestyle=":", linewidth=1.2, label=f"ECD ({case_depth_rc:.0f} RC) = {ecd:.2f}")
                break

    ax.set_xlim(0.0, max(float(depths[-1]), 1e-3))
    ax.set_ylim(0.0, h_spec.vmax)
    ax.set_xlabel(d_spec.label)
    ax.set_ylabel(h_spec.label)
    ax.set_title(f"Hardness & Carbon Profile — {sim.title}")

    if show_carbon:
        carbons = np.array([n.carbon for n in sim.nodes], dtype=float)
        c_spec = carbon_axis_ticks(max(1.5, float(carbons.max()) + 0.1))
        ax2 = ax.twinx()
        ax2.plot(depths, carbons, "^:", color=pal["carb"], linewidth=1.6, markersize=3.5, label="%C")
        ax2.set_ylim(0.0, c_spec.vmax)
        ax2.set_ylabel(c_spec.label, color=pal["carb"])
        ax2.tick_params(axis="y", colors=pal["carb"])
        h1, l1 = ax.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax.legend(h1 + h2, l1 + l2, loc="best", fontsize=8.0)
    else:
        ax.legend(loc="best", fontsize=8.0)

    fig.tight_layout()
    return fig


def plot_microstructure_profile(
    sim: SimulationResult,
    theme: str = "publication",
    style: str = "bar",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot 20-node stacked microstructure distribution (bar or area)."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(8.0, 4.8), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    depths = sim.display_depths
    order = [
        ("Martensite", [n.phases.martensite for n in sim.nodes]),
        ("Bainite", [n.phases.bainite for n in sim.nodes]),
        ("Pearlite", [n.phases.pearlite for n in sim.nodes]),
        ("Ferrite", [n.phases.ferrite for n in sim.nodes]),
        ("Fe3C", [n.phases.fe3c for n in sim.nodes]),
        ("Austenite", [n.phases.austenite for n in sim.nodes]),
    ]
    if style == "area":
        ys = [np.asarray(vals, dtype=float) for _, vals in order]
        ax.stackplot(depths, ys, labels=[k for k, _ in order], colors=[pal["phases"][k] for k, _ in order], alpha=0.88)
        ax.set_xlabel(f"Depth{dunit(sim.is_metric_length)}")
    else:
        x = np.arange(1, len(sim.nodes) + 1)
        bottom = np.zeros(len(sim.nodes), dtype=float)
        for name, vals in order:
            v = np.asarray(vals, dtype=float)
            ax.bar(x, v, bottom=bottom, color=pal["phases"][name], width=0.82, label=name)
            bottom += v
        ax.set_xlabel("Node (1 = Surface .. 20 = Core)")
        ax.set_xticks(x)

    ax.set_ylim(0.0, 100.0)
    ax.set_ylabel("Phase Volume Fraction (%)")
    ax.set_title(f"Microstructure Profile — {sim.title}")
    ax.legend(loc="upper right", ncol=3, fontsize=7.5)
    fig.tight_layout()
    return fig


def plot_structure_snapshot(
    phase_history: np.ndarray,
    times_s: np.ndarray,
    step: int,
    title: str = "STRUC Snapshot",
    theme: str = "publication",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot a single cooling-step snapshot from 54-step `phase_history` (`shape (54, 20, 6)`)."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(8.0, 4.5), dpi=120)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    s = max(0, min(len(phase_history) - 1, int(step)))
    frame = phase_history[s]  # (20, 6): [Fe3C, M, B, P, F, RA]
    x = np.arange(1, frame.shape[0] + 1)
    col_order = [("Martensite", 1), ("Bainite", 2), ("Pearlite", 3), ("Ferrite", 4), ("Fe3C", 0), ("Austenite", 5)]
    bottom = np.zeros(frame.shape[0], dtype=float)
    for name, ci in col_order:
        v = frame[:, ci]
        ax.bar(x, v, bottom=bottom, color=pal["phases"][name], width=0.85, label=name)
        bottom += v
    ax.set_ylim(0.0, 100.0)
    ax.set_xlabel("Node (1 = Surface .. 20 = Core)")
    ax.set_ylabel("Phase (%)")
    ax.set_title(f"{title} — Step {s} (t = {times_s[s]:.1f} s)")
    ax.legend(loc="upper right", ncol=3, fontsize=7.5)
    fig.tight_layout()
    return fig


def export_structure_animation(
    phase_history: np.ndarray,
    times_s: np.ndarray,
    out_gif: Path | str,
    title: str = "Microstructure Evolution",
    theme: str = "publication",
    fps: int = 8,
    stride: int = 1,
) -> Path:
    """Render 54-step `phase_history` into an animated GIF via Pillow (headless `Agg`)."""
    from PIL import Image

    out_path = Path(out_gif)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frames = []
    for s in range(0, len(phase_history), max(1, stride)):
        fig = plot_structure_snapshot(phase_history, times_s, s, title=title, theme=theme)
        fig.canvas.draw()
        buf = np.asarray(fig.canvas.buffer_rgba())
        frames.append(Image.fromarray(buf).convert("P", palette=Image.Palette.ADAPTIVE))
        plt.close(fig)
    duration_ms = max(40, int(1000 / max(1, fps)))
    frames[0].save(out_path, save_all=True, append_images=frames[1:], duration=duration_ms, loop=0)
    return out_path


def plot_cooling_curves(
    sim: SimulationResult,
    nodes: Sequence[int] = (1, 5, 10, 15, 20),
    theme: str = "publication",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot nodal temperature-time cooling curves + quench bath temperature."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(8.0, 4.8), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    times = np.maximum(0.1, sim.heat.times_s)
    temps = sim.display_temps
    for n1 in nodes:
        idx = max(0, min(19, n1 - 1))
        ax.plot(times[1:], temps[1:, idx], linewidth=1.6, label=f"Node {n1} ({sim.display_depths[idx]:.2f})")
    ax.plot(times[1:], sim.display_quen_temps[1:], "--", color="#888888", linewidth=1.2, label="Quenchant")
    ax.set_xscale("log")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel(f"Temperature (deg{tunit(sim.is_celsius)})")
    ax.set_title(f"Cooling Curves — {sim.title}")
    ax.legend(fontsize=7.5, loc="upper right")
    fig.tight_layout()
    return fig


def plot_cooling_rate_profile(sim: SimulationResult, theme: str = "publication", ax: plt.Axes | None = None) -> plt.Figure:
    """Plot 700 C cooling rate (`vr_700`, C/hr) and `t8/5` across depth."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(8.0, 4.5), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    depths = sim.display_depths
    ax.plot(depths, sim.heat.cooling_rate_700, "o-", color=pal["surf"], linewidth=2.0, label="Cooling Rate @ 700 C (C/hr)")
    ax.set_yscale("log")
    ax.set_xlabel(f"Depth{dunit(sim.is_metric_length)}")
    ax.set_ylabel("Cooling Rate at 700 C (C/hr)")
    ax.set_title(f"Cooling Rate Profile — {sim.title}")
    ax.legend(loc="best", fontsize=8.0)
    fig.tight_layout()
    return fig


def plot_quenchant_ht(
    h_values_10: Sequence[float],
    name: str = "Quenchant",
    theme: str = "publication",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot 10-point quenchant heat-transfer coefficient `h(T)` curve (0..900 C)."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(7.5, 4.2), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    T_grid = np.arange(0, 1000, 100, dtype=float)
    ax.plot(T_grid, list(h_values_10), "o-", color=pal["surf"], linewidth=2.0)
    ax.set_xlabel("Surface Temperature (C)")
    ax.set_ylabel("Heat Transfer Coefficient (cal/cm^2/s/C)")
    ax.set_title(f"Quenchant h(T) — {name}")
    fig.tight_layout()
    return fig


def plot_tempering_curves(
    temper_temps_c: Sequence[float],
    series: dict[str, Sequence[float]],
    title: str = "Tempering Curves",
    theme: str = "publication",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot tempered hardness vs tempering temperature across multiple hold times or steels."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(7.5, 4.5), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    _apply_theme(fig, ax, theme)

    for lbl, vals in series.items():
        ax.plot(list(temper_temps_c), list(vals), "o-", linewidth=1.8, label=lbl)
    ax.set_xlabel("Tempering Temperature (C)")
    ax.set_ylabel("Hardness (RC)")
    ax.set_title(title)
    ax.legend(loc="best", fontsize=8.0)
    fig.tight_layout()
    return fig


def plot_sweep_1d(
    res: Sweep1DResult,
    metric: str = "core_asqu_rc",
    theme: str = "publication",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot 1D parametric sweep curve."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(7.5, 4.5), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    pal = _apply_theme(fig, ax, theme)

    y = res.extract_metric(metric)
    ax.plot(res.param_values, y, "o-", color=pal["surf"], linewidth=2.0)
    ax.set_xlabel(res.param_name)
    ax.set_ylabel(metric)
    ax.set_title(f"1D Sweep: {metric} vs {res.param_name}")
    fig.tight_layout()
    return fig


def plot_sweep_2d(
    res: Sweep2DResult,
    metric: str = "core_asqu_rc",
    theme: str = "publication",
    ax: plt.Axes | None = None,
) -> plt.Figure:
    """Plot 2D parametric sweep contour heatmap."""
    fig = ax.figure if ax is not None else plt.figure(figsize=(7.5, 5.2), dpi=150)
    if ax is None:
        ax = fig.add_subplot(111)
    _apply_theme(fig, ax, theme)

    Z = res.extract_grid(metric)
    X, Y = np.meshgrid(res.values_x, res.values_y)
    cf = ax.contourf(X, Y, Z, levels=15, cmap="viridis")
    fig.colorbar(cf, ax=ax, label=metric)
    ax.set_xlabel(res.param_x)
    ax.set_ylabel(res.param_y)
    ax.set_title(f"2D Sweep: {metric} ({res.param_x} vs {res.param_y})")
    fig.tight_layout()
    return fig


def plot_prn_validation_overlay(
    sim: SimulationResult,
    gt_prn,
    theme: str = "publication",
) -> plt.Figure:
    """Plot simulated vs real `AC3.EXE` `.PRN` overlay and residual subplot."""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.0, 6.2), dpi=150, sharex=True)
    pal = _apply_theme(fig, ax1, theme)
    _apply_theme(fig, ax2, theme)

    nodes = np.arange(1, 21)
    hs = (sim.hardness_scale or "RC").strip().upper()
    s_asq = np.array([rcreg(n.asqu_hv, hs) for n in sim.nodes])
    g_asq = np.array([n.asqu_rc for n in gt_prn.nodes])
    ax1.plot(nodes, g_asq, "o", color=pal["core"], markersize=6, label="AC3.EXE Oracle")
    ax1.plot(nodes, s_asq, "-", color=pal["surf"], linewidth=1.8, label="Python Rebuilt")
    ax1.set_ylabel(f"As-Quenched ({hs})")
    ax1.set_title(f"AC3.EXE Validation Overlay — {sim.title}")
    ax1.legend(loc="best", fontsize=8.0)

    res_h = s_asq - g_asq
    ax2.bar(nodes, res_h, color=pal["surf"], alpha=0.8)
    ax2.axhline(0.0, color=pal["fg"], linewidth=0.8)
    ax2.set_xlabel("Node")
    ax2.set_ylabel(f"Residual ({hs})")
    fig.tight_layout()
    return fig


def plot_dashboard_4panel(sim: SimulationResult, theme: str = "publication") -> plt.Figure:
    """Create a 2x2 executive dashboard: CCT, Hardness/%C, Microstructure, Cooling Curves."""
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 9.2), dpi=150)
    plot_cct_diagram(sim, theme=theme, is_celsius=sim.is_celsius, ax=axes[0, 0])
    plot_hardness_profile(sim, theme=theme, ax=axes[0, 1])
    plot_microstructure_profile(sim, theme=theme, ax=axes[1, 0])
    plot_cooling_curves(sim, theme=theme, ax=axes[1, 1])
    fig.suptitle(f"MMI AC3 v1.2 Engineering Dashboard — {sim.title}", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    return fig
