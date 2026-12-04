"""Thread-safe Matplotlib engineering chart builders rendered to base64 PNGs for Dash."""

from __future__ import annotations

import base64
import io
from typing import Any

import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

PALETTE = ["#0d6efd", "#6f42c1", "#0dcaf0", "#fd7e14", "#20c997", "#d63384"]


def _fig_to_base64(fig: Figure) -> str:
    """Render a Matplotlib Figure to a base64-encoded PNG data URI."""
    buf = io.BytesIO()
    FigureCanvasAgg(fig).print_png(buf)
    encoded = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def _apply_chart_theme(fig: Figure, axes: list[Any], dark_mode: bool) -> None:
    """Apply consistent Light or Dark theme styling to a Matplotlib Figure and its axes."""
    fig_bg = "#1b2230" if dark_mode else "#ffffff"
    ax_bg = "#141a24" if dark_mode else "#ffffff"
    fg = "#e9ecef" if dark_mode else "#212529"
    spine_color = "#3b465b" if dark_mode else "#adb5bd"
    grid_color = "#4b5563" if dark_mode else "#c8ced4"
    legend_bg = "#222b3c" if dark_mode else "#ffffff"

    fig.patch.set_facecolor(fig_bg)
    for ax in axes:
        ax.set_facecolor(ax_bg)
        ax.title.set_color(fg)
        ax.xaxis.label.set_color(fg)
        ax.yaxis.label.set_color(fg)
        ax.tick_params(colors=fg)
        for spine in ax.spines.values():
            spine.set_color(spine_color)
        ax.grid(True, linestyle="--", alpha=0.4, color=grid_color)
        legend = ax.get_legend()
        if legend is not None:
            legend.get_frame().set_facecolor(legend_bg)
            legend.get_frame().set_edgecolor(spine_color)
            for text in legend.get_texts():
                text.set_color(fg)


def _empty_chart(title: str, message: str, dark_mode: bool = False) -> str:
    """Return a clean placeholder Matplotlib PNG when no data is available."""
    fig = Figure(figsize=(10, 4), dpi=130)
    ax = fig.add_subplot(111)
    msg_color = "#adb5bd" if dark_mode else "#6c757d"
    ax.text(0.5, 0.5, message, ha="center", va="center", fontsize=11, color=msg_color)
    ax.set_title(title, fontsize=12, fontweight="bold")
    ax.axis("off")
    _apply_chart_theme(fig, [ax], dark_mode)
    fig.tight_layout()
    return _fig_to_base64(fig)


def plot_telemetry_timeline(
    enriched_df: pd.DataFrame,
    min_temp: float,
    max_temp: float,
    selected_rooms: list[str] | None = None,
    dark_mode: bool = False,
) -> str:
    """Plot multi-room temperature & humidity telemetry with safe threshold bands."""
    if enriched_df is None or enriched_df.empty:
        return _empty_chart("Cooling Telemetry Timeline", "No valid cooling records to display.", dark_mode=dark_mode)

    df = enriched_df.copy()
    if selected_rooms:
        df = df[df["room_id"].isin(selected_rooms)]
    if df.empty:
        return _empty_chart("Cooling Telemetry Timeline", "No records match the selected room filter.", dark_mode=dark_mode)

    fig = Figure(figsize=(11, 5.8), dpi=130)
    ax_temp = fig.add_subplot(211)
    ax_hum = fig.add_subplot(212, sharex=ax_temp)

    # Safe operating band & limit lines
    ax_temp.axhspan(min_temp, max_temp, color="#198754", alpha=0.12, label=f"Safe Zone ({min_temp:.1f}–{max_temp:.1f} °C)")
    ax_temp.axhline(max_temp, color="#dc3545", linestyle="--", linewidth=1.3, label=f"Upper Limit ({max_temp:.1f} °C)")
    ax_temp.axhline(min_temp, color="#0d6efd", linestyle="--", linewidth=1.3, label=f"Lower Limit ({min_temp:.1f} °C)")

    rooms = sorted(df["room_id"].unique())
    single_room = len(rooms) == 1

    for idx, room in enumerate(rooms):
        color = PALETTE[idx % len(PALETTE)]
        r_df = df[df["room_id"] == room].sort_values("timestamp")
        ax_temp.plot(
            r_df["timestamp"],
            r_df["internal_temp_c"],
            color=color,
            linewidth=1.7,
            label=f"{room} Temp",
        )
        if single_room:
            ax_temp.plot(
                r_df["timestamp"],
                r_df["moving_avg_temp_c"],
                color="#e9ecef" if dark_mode else "#212529",
                linestyle=":",
                linewidth=1.5,
                label="Moving Avg (5-pt)",
            )

        exc = r_df[r_df["is_excursion"]]
        if not exc.empty:
            ax_temp.scatter(
                exc["timestamp"],
                exc["internal_temp_c"],
                color="#dc3545",
                s=26,
                zorder=5,
                label="Excursion" if idx == 0 else None,
            )

        doors = r_df[r_df["door_open_event"] == 1]
        if not doors.empty:
            ax_temp.scatter(
                doors["timestamp"],
                doors["internal_temp_c"],
                marker="^",
                color="#fd7e14",
                s=36,
                zorder=6,
                label="Door Open" if idx == 0 else None,
            )

        ax_hum.plot(r_df["timestamp"], r_df["humidity_pct"], color=color, linewidth=1.3, alpha=0.85, label=room)

    # Highlight compressor OFF timestamps on humidity/status subplot
    comp_off = df[df["compressor_status"] == "OFF"]
    if not comp_off.empty:
        for ts in comp_off["timestamp"].unique():
            ax_hum.axvline(ts, color="#dc3545", alpha=0.14, linewidth=2.5)
        ax_hum.plot([], [], color="#dc3545", alpha=0.4, linewidth=4, label="Compressor OFF")

    ax_temp.set_title("Multi-Room Internal Temperature & Excursion Timeline", fontsize=12, fontweight="bold")
    ax_temp.set_ylabel("Temp (°C)", fontsize=10)
    ax_temp.grid(True, linestyle="--", alpha=0.35)
    ax_temp.legend(loc="upper left", fontsize=8, ncol=3, framealpha=0.9)

    ax_hum.set_title("Relative Humidity & Compressor Outage Windows", fontsize=11, fontweight="bold")
    ax_hum.set_ylabel("Humidity (%)", fontsize=10)
    ax_hum.set_xlabel("Timestamp", fontsize=10)
    ax_hum.set_ylim(0, 105)
    ax_hum.grid(True, linestyle="--", alpha=0.35)
    ax_hum.legend(loc="upper left", fontsize=8, ncol=3, framealpha=0.9)
    ax_hum.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    fig.autofmt_xdate(rotation=25)
    _apply_chart_theme(fig, [ax_temp, ax_hum], dark_mode)
    fig.tight_layout()
    return _fig_to_base64(fig)


def plot_risk_and_ambient(
    room_summary: pd.DataFrame,
    weather_data: dict[str, Any],
    dark_mode: bool = False,
) -> str:
    """Plot room spoilage risk breakdown alongside Open-Meteo city ambient forecast."""
    if room_summary is None or room_summary.empty:
        return _empty_chart("Spoilage Risk & Ambient Weather", "No room analytics available.", dark_mode=dark_mode)

    fig = Figure(figsize=(11, 4.3), dpi=130)
    ax_risk = fig.add_subplot(121)
    ax_amb = fig.add_subplot(122)

    # Left: Spoilage Risk Score horizontal bar chart
    ordered = room_summary.sort_values("risk_score", ascending=True)
    scores = ordered["risk_score"].to_numpy(dtype=float)
    rooms = ordered["room_id"].tolist()
    bar_colors = ["#dc3545" if s >= 60 else "#ffc107" if s >= 25 else "#198754" for s in scores]
    fg_text = "#e9ecef" if dark_mode else "#212529"
    edge_col = "#6c757d" if dark_mode else "#343a40"

    bars = ax_risk.barh(rooms, scores, color=bar_colors, edgecolor=edge_col, height=0.55)
    ax_risk.axvline(25, color="#ffc107", linestyle="--", linewidth=1.3, label="Warning (25)")
    ax_risk.axvline(60, color="#dc3545", linestyle="--", linewidth=1.3, label="Critical (60)")
    ax_risk.set_xlim(0, 112)
    ax_risk.set_xlabel("Spoilage Risk Score (0–100)", fontsize=10)
    ax_risk.set_title("Batch Spoilage Risk by Storage Unit", fontsize=11, fontweight="bold")
    ax_risk.legend(loc="lower right", fontsize=8)

    for bar, score in zip(bars, scores):
        ax_risk.text(
            min(score + 2.0, 102.0),
            bar.get_y() + bar.get_height() / 2.0,
            f"{score:.1f}",
            va="center",
            fontsize=9,
            fontweight="bold",
            color=fg_text,
        )

    # Right: Open-Meteo 24h ambient temperature curve
    hourly_temps = weather_data.get("hourly_temps", [])
    city = weather_data.get("city", "Bahawalpur")
    source = weather_data.get("source", "Offline Cache")

    if hourly_temps:
        hours = np.arange(len(hourly_temps))
        temps_arr = np.asarray(hourly_temps, dtype=float)
        ax_amb.plot(hours, temps_arr, color="#fd7e14", linewidth=2.2, marker="o", markersize=3, label="Ambient Temp")
        ax_amb.fill_between(hours, temps_arr, float(np.min(temps_arr)) - 1.5, color="#fd7e14", alpha=0.12)
        peak_idx = int(np.argmax(temps_arr))
        ax_amb.scatter([peak_idx], [temps_arr[peak_idx]], color="#dc3545", zorder=5, s=45)
        ax_amb.annotate(
            f"Peak {temps_arr[peak_idx]:.1f} °C",
            xy=(peak_idx, temps_arr[peak_idx]),
            xytext=(peak_idx, temps_arr[peak_idx] + 0.9),
            ha="center",
            fontsize=8.5,
            fontweight="bold",
            color="#dc3545",
        )
        ax_amb.set_xlabel("Forecast Hour (0–23h)", fontsize=10)
        ax_amb.set_ylabel("Ambient Temp (°C)", fontsize=10)
    else:
        ax_amb.text(0.5, 0.5, "No ambient curve available", ha="center", va="center")

    ax_amb.set_title(f"{city} Ambient Profile ({source})", fontsize=11, fontweight="bold")
    ax_amb.legend(loc="lower right", fontsize=8)

    _apply_chart_theme(fig, [ax_risk, ax_amb], dark_mode)
    ax_risk.grid(True, axis="x", linestyle="--", alpha=0.35)
    fig.tight_layout()
    return _fig_to_base64(fig)


def plot_holdover_simulation(sim: dict[str, Any], dark_mode: bool = False) -> str:
    """Plot baseline vs upgraded What-If thermal holdover curves during power outage."""
    t_hours = sim["t_hours"]
    temp_base = sim["temp_baseline"]
    temp_upg = sim["temp_upgraded"]
    max_safe = sim["max_safe_temp_c"]
    outage_hours = sim["outage_hours"]

    fig = Figure(figsize=(11, 4.2), dpi=130)
    ax = fig.add_subplot(111)

    upg_color = "#4dabf7" if dark_mode else "#0d6efd"
    outage_color = "#adb5bd" if dark_mode else "#6c757d"
    ax.plot(t_hours, temp_base, color="#dc3545", linestyle="--", linewidth=2.0, label="Baseline Standard Fridge")
    ax.plot(t_hours, temp_upg, color=upg_color, linewidth=2.4, label="What-If Upgraded (Insulation + Backup)")
    ax.axhline(max_safe, color="#198754", linestyle="-.", linewidth=1.5, label=f"Safe Ceiling ({max_safe:.1f} °C)")
    ax.axvline(outage_hours, color=outage_color, linestyle=":", linewidth=1.6, label=f"Simulated Outage ({outage_hours:.1f} h)")

    # Shade safe margin below ceiling
    y_min = float(min(np.min(temp_base), np.min(temp_upg), max_safe - 3.0)) - 1.0
    ax.axhspan(y_min, max_safe, color="#198754", alpha=0.08)

    base_breach = sim.get("baseline_breach_hr")
    upg_breach = sim.get("upgraded_breach_hr")
    if base_breach is not None:
        ax.scatter([base_breach], [max_safe], color="#dc3545", s=50, zorder=6)
        ax.annotate(
            f"Base Breach: {base_breach:.1f} h",
            xy=(base_breach, max_safe),
            xytext=(base_breach + 0.3, max_safe + 1.6),
            fontsize=8.5,
            color="#dc3545",
            fontweight="bold",
        )
    if upg_breach is not None:
        ax.scatter([upg_breach], [max_safe], color=upg_color, s=50, zorder=6)
        ax.annotate(
            f"Upgraded Breach: {upg_breach:.1f} h",
            xy=(upg_breach, max_safe),
            xytext=(upg_breach + 0.3, max_safe - 2.2),
            fontsize=8.5,
            color=upg_color,
            fontweight="bold",
        )

    ax.set_title("What-If Thermal Holdover Simulation During Grid Outage (Newton's Law of Cooling)", fontsize=11.5, fontweight="bold")
    ax.set_xlabel("Outage Elapsed Time (Hours)", fontsize=10)
    ax.set_ylabel("Internal Chamber Temp (°C)", fontsize=10)
    ax.legend(loc="best", fontsize=8.5, framealpha=0.92)
    _apply_chart_theme(fig, [ax], dark_mode)
    fig.tight_layout()
    return _fig_to_base64(fig)
