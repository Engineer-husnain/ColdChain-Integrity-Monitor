"""NumPy & Pandas cold-chain spoilage risk scoring and thermal holdover simulation."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

STORAGE_PROFILES: dict[str, dict[str, float]] = {
    "Vaccines (2–8 °C)": {"min_temp": 2.0, "max_temp": 8.0, "default_t0": 5.0},
    "Fruit Cold-Store (0–4 °C)": {"min_temp": 0.0, "max_temp": 4.0, "default_t0": 2.0},
    "Frozen (-20 °C)": {"min_temp": -23.0, "max_temp": -17.0, "default_t0": -20.0},
}


def classify_risk(score: float) -> tuple[str, str]:
    """Map numeric spoilage risk score (0-100) to label and Bootstrap badge color."""
    if score >= 60.0:
        return "CRITICAL", "danger"
    if score >= 25.0:
        return "WARNING", "warning"
    return "SAFE", "success"


def compute_moving_average(values: np.ndarray, window: int = 5) -> np.ndarray:
    """Compute a padded edge-safe NumPy moving average for 1D arrays."""
    arr = np.asarray(values, dtype=float)
    if arr.size == 0 or window <= 1:
        return arr.copy()
    eff_window = min(window, arr.size)
    kernel = np.ones(eff_window, dtype=float) / eff_window
    pad_left = eff_window // 2
    pad_right = eff_window - 1 - pad_left
    padded = np.pad(arr, (pad_left, pad_right), mode="edge")
    return np.convolve(padded, kernel, mode="valid")


def analyze_cooling_logs(
    df: pd.DataFrame,
    min_temp: float = 2.0,
    max_temp: float = 8.0,
) -> dict[str, Any]:
    """Compute per-room and overall cold-chain risk metrics using NumPy and Pandas.

    Args:
        df: Cleaned cooling log DataFrame.
        min_temp: Lower safe temperature limit (°C).
        max_temp: Upper safe temperature limit (°C).

    Returns:
        Dictionary with ``enriched_df``, ``room_summary`` DataFrame, and ``overall`` KPIs.
    """
    if min_temp >= max_temp:
        max_temp = min_temp + 0.5

    if df is None or df.empty:
        return {
            "enriched_df": pd.DataFrame(),
            "room_summary": pd.DataFrame(),
            "overall": {
                "overall_risk_score": 0.0,
                "risk_label": "SAFE",
                "risk_color": "secondary",
                "total_excursion_minutes": 0.0,
                "heat_excursions": 0,
                "freeze_excursions": 0,
                "total_door_opens": 0,
                "compressor_off_minutes": 0.0,
                "mean_temp_c": 0.0,
                "max_temp_c": 0.0,
                "min_temp_c": 0.0,
                "peak_ratio": 0.0,
            },
        }

    enriched_parts: list[pd.DataFrame] = []
    summary_rows: list[dict[str, Any]] = []
    band_width = max(1.0, max_temp - min_temp)

    for room_id, group in df.groupby("room_id", sort=True):
        g = group.sort_values("timestamp").copy()
        temps = g["internal_temp_c"].to_numpy(dtype=float)

        # Compute step durations in minutes (default 15 min for single-row logs)
        ts_sec = g["timestamp"].astype("int64").to_numpy() / 1e9
        if ts_sec.size > 1:
            diffs_min = np.diff(ts_sec) / 60.0
            diffs_min = np.clip(diffs_min, 1.0, 60.0)
            median_step = float(np.median(diffs_min))
            dt_minutes = np.append(diffs_min, median_step)
        else:
            dt_minutes = np.array([15.0], dtype=float)

        heat_excess = np.maximum(0.0, temps - max_temp)
        freeze_excess = np.maximum(0.0, min_temp - temps)
        is_heat = heat_excess > 0.0
        is_freeze = freeze_excess > 0.0
        is_excursion = is_heat | is_freeze

        excursion_minutes = float(np.sum(dt_minutes[is_excursion]))
        # Freezing damage is weighted 1.25x for cold-chain vaccines/produce
        degree_minutes = float(np.sum((heat_excess + 1.25 * freeze_excess) * dt_minutes))

        comp_off_mask = g["compressor_status"].to_numpy() == "OFF"
        comp_off_minutes = float(np.sum(dt_minutes[comp_off_mask]))
        door_opens = int(np.sum(g["door_open_event"].to_numpy(dtype=int)))

        max_deviation = float(np.max(np.maximum(heat_excess, freeze_excess)))
        peak_ratio = float(max_deviation / band_width)

        # Weighted Spoilage Risk Score (0-100)
        thermal_load_pts = min(55.0, (degree_minutes / 450.0) * 55.0)
        peak_pts = min(20.0, (max_deviation / 6.0) * 20.0)
        outage_pts = min(15.0, (comp_off_minutes / 180.0) * 15.0)
        door_pts = min(10.0, (door_opens / 8.0) * 10.0)
        risk_score = float(np.clip(thermal_load_pts + peak_pts + outage_pts + door_pts, 0.0, 100.0))
        risk_label, risk_color = classify_risk(risk_score)

        g["moving_avg_temp_c"] = np.round(compute_moving_average(temps, window=5), 2)
        g["is_excursion"] = is_excursion
        g["excursion_type"] = np.where(is_heat, "HEAT", np.where(is_freeze, "FREEZE", "SAFE"))
        enriched_parts.append(g)

        summary_rows.append(
            {
                "room_id": room_id,
                "readings": int(len(g)),
                "avg_temp_c": round(float(np.mean(temps)), 2),
                "min_temp_c": round(float(np.min(temps)), 2),
                "max_temp_c": round(float(np.max(temps)), 2),
                "excursion_minutes": round(excursion_minutes, 1),
                "heat_excursions": int(np.sum(is_heat)),
                "freeze_excursions": int(np.sum(is_freeze)),
                "degree_minutes": round(degree_minutes, 1),
                "comp_off_minutes": round(comp_off_minutes, 1),
                "door_opens": door_opens,
                "peak_ratio": round(peak_ratio, 2),
                "risk_score": round(risk_score, 1),
                "status": risk_label,
                "status_color": risk_color,
            }
        )

    enriched_df = pd.concat(enriched_parts, ignore_index=True)
    room_summary = pd.DataFrame(summary_rows).sort_values("risk_score", ascending=False).reset_index(drop=True)

    overall_score = float(np.max(room_summary["risk_score"].to_numpy(dtype=float)))
    overall_label, overall_color = classify_risk(overall_score)
    all_temps = enriched_df["internal_temp_c"].to_numpy(dtype=float)

    overall = {
        "overall_risk_score": round(overall_score, 1),
        "risk_label": overall_label,
        "risk_color": overall_color,
        "total_excursion_minutes": round(float(room_summary["excursion_minutes"].sum()), 1),
        "heat_excursions": int(room_summary["heat_excursions"].sum()),
        "freeze_excursions": int(room_summary["freeze_excursions"].sum()),
        "total_door_opens": int(room_summary["door_opens"].sum()),
        "compressor_off_minutes": round(float(room_summary["comp_off_minutes"].sum()), 1),
        "mean_temp_c": round(float(np.mean(all_temps)), 2),
        "max_temp_c": round(float(np.max(all_temps)), 2),
        "min_temp_c": round(float(np.min(all_temps)), 2),
        "peak_ratio": round(float(room_summary["peak_ratio"].max()), 2),
    }

    return {"enriched_df": enriched_df, "room_summary": room_summary, "overall": overall}


def simulate_thermal_holdover(
    initial_temp_c: float,
    ambient_temp_c: float,
    max_safe_temp_c: float,
    outage_hours: float = 6.0,
    insulation_multiplier: float = 1.5,
    backup_holdover_hours: float = 2.0,
    doors_per_hour: float = 0.5,
    base_tau_hours: float = 4.5,
) -> dict[str, Any]:
    """Simulate fridge/cold-room warming during a power outage via Newton's Law of Cooling.

    Compares a baseline standard enclosure against a "What-If" improved setup
    (better insulation R-value, battery/PCM backup holdover, and door discipline).
    """
    outage_hours = max(0.5, float(outage_hours))
    insulation_multiplier = max(1.0, float(insulation_multiplier))
    backup_holdover_hours = max(0.0, float(backup_holdover_hours))
    doors_per_hour = max(0.0, float(doors_per_hour))

    horizon = max(12.0, outage_hours * 1.4)
    t_hours = np.linspace(0.0, horizon, 241)

    # Door openings introduce warm air infiltration, reducing effective thermal time constant
    door_factor = max(0.45, 1.0 - 0.12 * doors_per_hour)
    tau_baseline = base_tau_hours * door_factor
    tau_upgraded = base_tau_hours * insulation_multiplier * max(0.75, door_factor)

    # Baseline Newton's Law of Cooling: T(t) = T_amb + (T_0 - T_amb) * exp(-t / tau)
    temp_baseline = ambient_temp_c + (initial_temp_c - ambient_temp_c) * np.exp(-t_hours / tau_baseline)

    # Upgraded curve holds near initial_temp_c while backup battery/PCM powers cooling
    elapsed_after_backup = np.maximum(0.0, t_hours - backup_holdover_hours)
    temp_upgraded = ambient_temp_c + (initial_temp_c - ambient_temp_c) * np.exp(
        -elapsed_after_backup / tau_upgraded
    )

    def _time_to_breach(curve: np.ndarray) -> float | None:
        if initial_temp_c >= max_safe_temp_c:
            return 0.0
        if ambient_temp_c <= max_safe_temp_c:
            return None  # Ambient is below limit; will never overheat
        breach_idx = np.where(curve > max_safe_temp_c)[0]
        if breach_idx.size == 0:
            return None
        return round(float(t_hours[breach_idx[0]]), 2)

    baseline_breach_hr = _time_to_breach(temp_baseline)
    upgraded_breach_hr = _time_to_breach(temp_upgraded)

    # Temperature exactly at the end of the simulated outage duration
    idx_outage = int(np.argmin(np.abs(t_hours - outage_hours)))
    end_temp_baseline = round(float(temp_baseline[idx_outage]), 2)
    end_temp_upgraded = round(float(temp_upgraded[idx_outage]), 2)

    if baseline_breach_hr is not None and upgraded_breach_hr is not None:
        holdover_gain_hr = round(upgraded_breach_hr - baseline_breach_hr, 2)
    elif baseline_breach_hr is not None and upgraded_breach_hr is None:
        holdover_gain_hr = round(horizon - baseline_breach_hr, 2)
    else:
        holdover_gain_hr = 0.0

    # Generate engineering recommendation
    if ambient_temp_c <= max_safe_temp_c:
        advice = (
            f"Ambient temperature ({ambient_temp_c:.1f} °C) is at or below the {max_safe_temp_c:.1f} °C ceiling; "
            "heat excursion risk during outage is minimal."
        )
    elif upgraded_breach_hr is None or upgraded_breach_hr >= outage_hours:
        advice = (
            f"PASS: Upgraded configuration survives the {outage_hours:.1f} h outage "
            f"(ending at {end_temp_upgraded:.1f} °C vs {end_temp_baseline:.1f} °C baseline)."
        )
    else:
        needed_extra = round(outage_hours - upgraded_breach_hr, 1)
        advice = (
            f"ALERT: Safe limit ({max_safe_temp_c:.1f} °C) breached after {upgraded_breach_hr:.1f} h "
            f"even with upgrades. Add at least +{needed_extra:.1f} h battery/PCM holdover or restrict door openings."
        )

    return {
        "t_hours": t_hours,
        "temp_baseline": temp_baseline,
        "temp_upgraded": temp_upgraded,
        "baseline_breach_hr": baseline_breach_hr,
        "upgraded_breach_hr": upgraded_breach_hr,
        "holdover_gain_hr": holdover_gain_hr,
        "end_temp_baseline": end_temp_baseline,
        "end_temp_upgraded": end_temp_upgraded,
        "outage_hours": outage_hours,
        "max_safe_temp_c": max_safe_temp_c,
        "ambient_temp_c": ambient_temp_c,
        "advice": advice,
    }
