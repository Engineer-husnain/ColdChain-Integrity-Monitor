"""Open-Meteo weather client with automatic local JSON cache fallback."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

PAKISTANI_CITIES: dict[str, dict[str, float]] = {
    "Bahawalpur": {"lat": 29.3956, "lon": 71.6836},
    "Lahore": {"lat": 31.5204, "lon": 74.3587},
    "Karachi": {"lat": 24.8607, "lon": 67.0011},
    "Islamabad": {"lat": 33.6844, "lon": 73.0479},
    "Multan": {"lat": 30.1575, "lon": 71.5249},
}

DEFAULT_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "weather_cache.json"

# Pre-seeded realistic fallback profiles so offline mode never fails even on first launch.
DEFAULT_OFFLINE_SEED: dict[str, dict[str, Any]] = {
    "Bahawalpur": {"current_temp_c": 34.5, "current_humidity_pct": 38.0},
    "Lahore": {"current_temp_c": 31.2, "current_humidity_pct": 52.0},
    "Karachi": {"current_temp_c": 32.8, "current_humidity_pct": 68.0},
    "Islamabad": {"current_temp_c": 26.4, "current_humidity_pct": 46.0},
    "Multan": {"current_temp_c": 35.1, "current_humidity_pct": 40.0},
}


def _build_seed_payload(city: str) -> dict[str, Any]:
    """Create a deterministic fallback payload for a city when no cache exists."""
    seed = DEFAULT_OFFLINE_SEED.get(city, {"current_temp_c": 32.0, "current_humidity_pct": 45.0})
    base_t = float(seed["current_temp_c"])
    base_h = float(seed["current_humidity_pct"])
    # Simple diurnal wave across 24 hours
    hourly_times = [f"2026-12-01T{h:02d}:00" for h in range(24)]
    hourly_temps = [round(base_t - 5.0 + 6.0 * max(0.0, 1.0 - abs(h - 14) / 10.0), 1) for h in range(24)]
    hourly_humidity = [round(min(95.0, max(15.0, base_h + (14 - h) * 0.8)), 1) for h in range(24)]
    return {
        "city": city,
        "current_temp_c": base_t,
        "current_humidity_pct": base_h,
        "peak_temp_c": max(hourly_temps),
        "hourly_times": hourly_times,
        "hourly_temps": hourly_temps,
        "hourly_humidity": hourly_humidity,
        "fetched_at": "Offline Seed Cache",
    }


def _read_cache(cache_path: Path) -> dict[str, Any]:
    """Safely read JSON cache from disk, returning empty dict on error."""
    try:
        if cache_path.exists():
            with cache_path.open("r", encoding="utf-8") as fh:
                data = json.load(fh)
                if isinstance(data, dict):
                    return data
    except (OSError, json.JSONDecodeError, TypeError):
        pass
    return {}


def _write_cache(cache_path: Path, cache_data: dict[str, Any]) -> None:
    """Safely persist JSON cache to disk without crashing on read-only storage."""
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        with cache_path.open("w", encoding="utf-8") as fh:
            json.dump(cache_data, fh, indent=2)
    except OSError:
        pass


def fetch_city_weather(
    city: str = "Bahawalpur",
    force_offline: bool = False,
    cache_path: Path = DEFAULT_CACHE_PATH,
    timeout_seconds: int = 5,
) -> dict[str, Any]:
    """Fetch live ambient temperature and humidity from Open-Meteo with offline fallback.

    Args:
        city: Pakistani city name present in ``PAKISTANI_CITIES``.
        force_offline: When True, bypass network call and read directly from local cache.
        cache_path: Path to the local JSON weather cache file.
        timeout_seconds: HTTP request timeout in seconds.

    Returns:
        Dictionary containing current/hourly weather metrics and ``source`` status.
    """
    target_city = city if city in PAKISTANI_CITIES else "Bahawalpur"
    coords = PAKISTANI_CITIES[target_city]
    cache_data = _read_cache(cache_path)

    if not force_offline:
        params = {
            "latitude": coords["lat"],
            "longitude": coords["lon"],
            "current": "temperature_2m,relative_humidity_2m",
            "hourly": "temperature_2m,relative_humidity_2m",
            "forecast_days": 1,
            "timezone": "Asia/Karachi",
        }
        try:
            response = requests.get(OPEN_METEO_URL, params=params, timeout=timeout_seconds)
            response.raise_for_status()
            payload = response.json()

            current = payload["current"]
            hourly = payload["hourly"]
            hourly_temps = [float(x) for x in hourly["temperature_2m"]]
            hourly_humidity = [float(x) for x in hourly["relative_humidity_2m"]]
            hourly_times = [str(x) for x in hourly["time"]]

            record = {
                "city": target_city,
                "current_temp_c": round(float(current["temperature_2m"]), 1),
                "current_humidity_pct": round(float(current["relative_humidity_2m"]), 1),
                "peak_temp_c": round(max(hourly_temps), 1) if hourly_temps else round(float(current["temperature_2m"]), 1),
                "hourly_times": hourly_times,
                "hourly_temps": hourly_temps,
                "hourly_humidity": hourly_humidity,
                "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            }
            cache_data[target_city] = record
            _write_cache(cache_path, cache_data)

            return {**record, "source": "Live Open-Meteo API", "is_live": True, "note": ""}
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            fallback_note = f"API unavailable ({type(exc).__name__}); loaded offline backup."
    else:
        fallback_note = "Offline simulation mode enabled; loaded local cache."

    cached_city = cache_data.get(target_city)
    if isinstance(cached_city, dict) and "current_temp_c" in cached_city:
        return {**cached_city, "source": "Offline Cache", "is_live": False, "note": fallback_note}

    seed_record = _build_seed_payload(target_city)
    cache_data[target_city] = seed_record
    _write_cache(cache_path, cache_data)
    return {**seed_record, "source": "Offline Cache", "is_live": False, "note": fallback_note}
