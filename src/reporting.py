"""Clean CSV and plain-text summary report exporters."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd


def build_clean_csv_string(cleaned_df: pd.DataFrame) -> str:
    """Serialize the cleaned cooling DataFrame to UTF-8 CSV text."""
    if cleaned_df is None or cleaned_df.empty:
        return "timestamp,room_id,internal_temp_c,compressor_status,door_open_event,humidity_pct\n"
    return cleaned_df.to_csv(index=False)


def build_text_report(
    audit: dict[str, Any],
    analysis: dict[str, Any],
    weather_data: dict[str, Any],
    sim_result: dict[str, Any],
    profile_name: str,
    min_temp: float,
    max_temp: float,
) -> str:
    """Generate a structured plain-text Cold-Chain Integrity & What-If summary report."""
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    overall = analysis.get("overall", {})
    room_summary: pd.DataFrame = analysis.get("room_summary", pd.DataFrame())

    lines = [
        "====================================================================",
        "COLDCHAIN INTEGRITY MONITOR — ENGINEERING SUMMARY REPORT (CE-303 CEP)",
        "====================================================================",
        f"Generated At      : {generated_at}",
        f"Storage Profile   : {profile_name} (Safe Band: {min_temp:.1f} °C to {max_temp:.1f} °C)",
        f"Weather Location  : {weather_data.get('city', 'N/A')} | "
        f"Ambient: {weather_data.get('current_temp_c', 'N/A')} °C, "
        f"Humidity: {weather_data.get('current_humidity_pct', 'N/A')}%",
        f"Weather Source    : {weather_data.get('source', 'Offline Cache')}",
        "",
        "1. DATA HEALTH & CLEANING AUDIT (REGEX + PANDAS)",
        "--------------------------------------------------------------------",
        f"Total Raw Rows Loaded        : {audit.get('total_rows', 0)}",
        f"Clean Valid Rows Retained    : {audit.get('clean_rows', 0)}",
        f"Regex Rejected (ID/Timestamp): {audit.get('regex_rejected', 0)}",
        f"Duplicates Removed           : {audit.get('duplicates_removed', 0)}",
        f"Sensor Spikes Filtered       : {audit.get('spikes_filtered', 0)}",
        f"Missing Values Repaired      : {audit.get('missing_fixed', 0)}",
        f"Dropped Unrecoverable NaNs   : {audit.get('dropped_unrecoverable', 0)}",
        "",
        "2. OVERALL COLD-CHAIN RISK SUMMARY",
        "--------------------------------------------------------------------",
        f"Overall Spoilage Risk Score  : {overall.get('overall_risk_score', 0.0)} / 100 "
        f"[{overall.get('risk_label', 'SAFE')}]",
        f"Mean / Min / Max Temp (°C)   : {overall.get('mean_temp_c', 0.0)} / "
        f"{overall.get('min_temp_c', 0.0)} / {overall.get('max_temp_c', 0.0)}",
        f"Total Excursion Duration     : {overall.get('total_excursion_minutes', 0.0)} min "
        f"(Heat: {overall.get('heat_excursions', 0)}, Freeze: {overall.get('freeze_excursions', 0)})",
        f"Compressor Outage Duration   : {overall.get('compressor_off_minutes', 0.0)} min",
        f"Door Open Events             : {overall.get('total_door_opens', 0)}",
        "",
        "3. STORAGE UNIT BREAKDOWN",
        "--------------------------------------------------------------------",
    ]

    if not room_summary.empty:
        for _, row in room_summary.iterrows():
            lines.append(
                f"- {row['room_id']:<12} | Risk: {row['risk_score']:>5.1f} ({row['status']:<8}) | "
                f"Avg: {row['avg_temp_c']:>6.2f} °C | Range: [{row['min_temp_c']:.1f}, {row['max_temp_c']:.1f}] °C | "
                f"Excursion: {row['excursion_minutes']:.0f} min | Doors: {int(row['door_opens'])}"
            )
    else:
        lines.append("No valid storage units analyzed.")

    base_b = sim_result.get("baseline_breach_hr")
    upg_b = sim_result.get("upgraded_breach_hr")
    lines.extend(
        [
            "",
            "4. WHAT-IF THERMAL HOLDOVER SIMULATION",
            "--------------------------------------------------------------------",
            f"Simulated Outage Duration    : {sim_result.get('outage_hours', 0.0):.1f} hours",
            f"Effective Ambient Temp       : {sim_result.get('ambient_temp_c', 0.0):.1f} °C",
            f"Baseline Breach Time         : {f'{base_b:.2f} h' if base_b is not None else 'No breach in horizon'}",
            f"Upgraded Breach Time         : {f'{upg_b:.2f} h' if upg_b is not None else 'No breach in horizon'}",
            f"Holdover Time Gained         : +{sim_result.get('holdover_gain_hr', 0.0):.2f} hours",
            f"End-of-Outage Temp (Base/Upg): {sim_result.get('end_temp_baseline', 0.0):.1f} °C / "
            f"{sim_result.get('end_temp_upgraded', 0.0):.1f} °C",
            f"Recommendation               : {sim_result.get('advice', '')}",
            "====================================================================",
        ]
    )
    return "\n".join(lines) + "\n"
