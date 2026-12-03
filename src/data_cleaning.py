"""Regex validation and Pandas data-cleaning pipeline for cold-chain logs."""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOM_ID_REGEX = re.compile(r"^(FRIDGE|COLD_ROOM|FREEZER)_(?:\d{2}|[A-Z])$")
TIMESTAMP_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?$")
COMPRESSOR_REGEX = re.compile(r"^(ON|OFF)$", re.IGNORECASE)

CORE_COLUMNS = {"timestamp", "room_id", "internal_temp_c"}
EXPECTED_COLUMNS = [
    "timestamp",
    "room_id",
    "internal_temp_c",
    "compressor_status",
    "door_open_event",
    "humidity_pct",
]

TEMP_MIN_VALID = -80.0
TEMP_MAX_VALID = 60.0
HUMIDITY_MIN_VALID = 0.0
HUMIDITY_MAX_VALID = 100.0


def _empty_audit(error: str = "") -> dict[str, Any]:
    """Return a zeroed cleaning audit summary dictionary."""
    return {
        "total_rows": 0,
        "clean_rows": 0,
        "regex_rejected": 0,
        "duplicates_removed": 0,
        "spikes_filtered": 0,
        "missing_fixed": 0,
        "dropped_unrecoverable": 0,
        "error": error,
    }


def clean_cooling_dataframe(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate, clean, and normalize a raw cooling log DataFrame.

    Uses Regex (``re``) to enforce room ID and timestamp formatting, removes
    duplicates, flags physical sensor spikes, and interpolates short missing gaps.

    Args:
        raw_df: Raw DataFrame loaded from CSV.

    Returns:
        Tuple of ``(cleaned_df, audit_stats)``.
    """
    if raw_df is None or raw_df.empty:
        return pd.DataFrame(columns=EXPECTED_COLUMNS), _empty_audit("Uploaded CSV contains no rows.")

    df = raw_df.copy()
    df.columns = [str(col).strip().lower() for col in df.columns]

    missing_core = CORE_COLUMNS - set(df.columns)
    if missing_core:
        return (
            pd.DataFrame(columns=EXPECTED_COLUMNS),
            _empty_audit(f"Missing required column(s): {', '.join(sorted(missing_core))}"),
        )

    # Backfill optional columns safely when testing smaller custom CSVs
    if "compressor_status" not in df.columns:
        df["compressor_status"] = "ON"
    if "door_open_event" not in df.columns:
        df["door_open_event"] = 0
    if "humidity_pct" not in df.columns:
        df["humidity_pct"] = np.nan

    total_rows = int(len(df))

    # 1. Regex validation on room_id and timestamp strings
    room_str = df["room_id"].fillna("").astype(str).str.strip()
    ts_str = df["timestamp"].fillna("").astype(str).str.strip()

    valid_room_mask = room_str.apply(lambda val: bool(ROOM_ID_REGEX.match(val)))
    valid_ts_format_mask = ts_str.apply(lambda val: bool(TIMESTAMP_REGEX.match(val)))

    parsed_ts = pd.to_datetime(ts_str.where(valid_ts_format_mask), errors="coerce")
    valid_regex_mask = valid_room_mask & valid_ts_format_mask & parsed_ts.notna()

    regex_rejected = int((~valid_regex_mask).sum())
    df = df.loc[valid_regex_mask].copy()
    df["room_id"] = room_str.loc[valid_regex_mask]
    df["timestamp"] = parsed_ts.loc[valid_regex_mask]

    if df.empty:
        audit = _empty_audit("All rows failed Regex ID or timestamp validation.")
        audit["total_rows"] = total_rows
        audit["regex_rejected"] = regex_rejected
        return pd.DataFrame(columns=EXPECTED_COLUMNS), audit

    # 2. Sort & remove duplicate (timestamp, room_id) readings
    df = df.sort_values(["room_id", "timestamp"]).reset_index(drop=True)
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["timestamp", "room_id"], keep="first").reset_index(drop=True)
    duplicates_removed = int(before_dedup - len(df))

    # 3. Numeric coercion & physical spike detection
    df["internal_temp_c"] = pd.to_numeric(df["internal_temp_c"], errors="coerce")
    df["humidity_pct"] = pd.to_numeric(df["humidity_pct"], errors="coerce")
    df["door_open_event"] = pd.to_numeric(df["door_open_event"], errors="coerce").fillna(0).clip(0, 1).astype(int)

    temp_spike_mask = (df["internal_temp_c"] < TEMP_MIN_VALID) | (df["internal_temp_c"] > TEMP_MAX_VALID)
    hum_spike_mask = (df["humidity_pct"] < HUMIDITY_MIN_VALID) | (df["humidity_pct"] > HUMIDITY_MAX_VALID)
    spikes_filtered = int(temp_spike_mask.sum() + hum_spike_mask.sum())

    df.loc[temp_spike_mask, "internal_temp_c"] = np.nan
    df.loc[hum_spike_mask, "humidity_pct"] = np.nan

    # Normalize compressor status via Regex
    comp_raw = df["compressor_status"].fillna("").astype(str).str.strip().str.upper()
    comp_valid = comp_raw.apply(lambda v: bool(COMPRESSOR_REGEX.match(v)))
    missing_comp = int((~comp_valid).sum())
    df["compressor_status"] = comp_raw.where(comp_valid, np.nan)

    # Count missing values prior to repair
    missing_temp_before = int(df["internal_temp_c"].isna().sum())
    missing_hum_before = int(df["humidity_pct"].isna().sum())

    # 4. Per-room interpolation for short gaps (up to 2 consecutive steps)
    repaired_frames = []
    for _, group in df.groupby("room_id", sort=False):
        g = group.sort_values("timestamp").copy()
        g["internal_temp_c"] = g["internal_temp_c"].interpolate(method="linear", limit=2, limit_direction="both")
        g["humidity_pct"] = g["humidity_pct"].interpolate(method="linear", limit=2, limit_direction="both")
        g["compressor_status"] = g["compressor_status"].ffill().bfill().fillna("ON")
        repaired_frames.append(g)

    df = pd.concat(repaired_frames, ignore_index=True)

    # Fill any remaining missing humidity with room median or safe default 50%
    if df["humidity_pct"].isna().any():
        room_medians = df.groupby("room_id")["humidity_pct"].transform("median")
        df["humidity_pct"] = df["humidity_pct"].fillna(room_medians).fillna(50.0)

    # Drop any row whose temperature is still missing after short-gap interpolation
    before_drop_na = len(df)
    df = df.dropna(subset=["internal_temp_c"]).reset_index(drop=True)
    dropped_unrecoverable = int(before_drop_na - len(df))

    missing_temp_fixed = max(0, missing_temp_before - dropped_unrecoverable)
    missing_hum_fixed = missing_hum_before
    missing_fixed = int(missing_temp_fixed + missing_hum_fixed + missing_comp)

    df["internal_temp_c"] = df["internal_temp_c"].round(2)
    df["humidity_pct"] = df["humidity_pct"].round(1)
    df = df[EXPECTED_COLUMNS].sort_values(["room_id", "timestamp"]).reset_index(drop=True)

    audit = {
        "total_rows": total_rows,
        "clean_rows": int(len(df)),
        "regex_rejected": regex_rejected,
        "duplicates_removed": duplicates_removed,
        "spikes_filtered": spikes_filtered,
        "missing_fixed": missing_fixed,
        "dropped_unrecoverable": dropped_unrecoverable,
        "error": "",
    }
    return df, audit


def load_and_clean_csv(source: str | Path | bytes | io.BytesIO) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Safely load a CSV file path or raw bytes and run the cleaning pipeline."""
    try:
        if isinstance(source, (str, Path)):
            raw_df = pd.read_csv(source, dtype=str, keep_default_na=True)
        elif isinstance(source, bytes):
            raw_df = pd.read_csv(io.BytesIO(source), dtype=str, keep_default_na=True)
        else:
            raw_df = pd.read_csv(source, dtype=str, keep_default_na=True)
    except (OSError, UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        return pd.DataFrame(columns=EXPECTED_COLUMNS), _empty_audit(f"Failed to read CSV: {exc}")

    return clean_cooling_dataframe(raw_df)
