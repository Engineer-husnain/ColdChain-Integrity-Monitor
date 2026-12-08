"""Open-Meteo weather & geocoding client with automatic local JSON cache fallback."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

PAKISTANI_CITIES: dict[str, dict[str, float]] = {
    "Bahawalpur": {"lat": 29.3956, "lon": 71.6836},
    "Lahore": {"lat": 31.5204, "lon": 74.3587},
    "Karachi": {"lat": 24.8607, "lon": 67.0011},
    "Islamabad": {"lat": 33.6844, "lon": 73.0479},
    "Multan": {"lat": 30.1575, "lon": 71.5249},
    "Faisalabad": {"lat": 31.4504, "lon": 73.1350},
    "Rawalpindi": {"lat": 33.5651, "lon": 73.0169},
    "Peshawar": {"lat": 34.0151, "lon": 71.5249},
    "Quetta": {"lat": 30.1798, "lon": 66.9750},
    "Sialkot": {"lat": 32.4945, "lon": 74.5229},
    "Hyderabad": {"lat": 25.3960, "lon": 68.3578},
    "Gujranwala": {"lat": 32.1877, "lon": 74.1945},
    "Sukkur": {"lat": 27.7052, "lon": 68.8574},
    "Abbottabad": {"lat": 34.1688, "lon": 73.2215},
    "Rahim Yar Khan": {"lat": 28.4212, "lon": 70.2989},
}

DEFAULT_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "weather_cache.json"

# Pre-seeded realistic fallback profiles so offline mode never fails even on first launch.
DEFAULT_OFFLINE_SEED: dict[str, dict[str, Any]] = {
    "Bahawalpur": {"current_temp_c": 34.5, "current_humidity_pct": 38.0},
    "Lahore": {"current_temp_c": 31.2, "current_humidity_pct": 52.0},
    "Karachi": {"current_temp_c": 32.8, "current_humidity_pct": 68.0},
    "Islamabad": {"current_temp_c": 26.4, "current_humidity_pct": 46.0},
    "Multan": {"current_temp_c": 35.1, "current_humidity_pct": 40.0},
    "Faisalabad": {"current_temp_c": 32.0, "current_humidity_pct": 45.0},
    "Rawalpindi": {"current_temp_c": 27.1, "current_humidity_pct": 48.0},
    "Peshawar": {"current_temp_c": 29.8, "current_humidity_pct": 44.0},
    "Quetta": {"current_temp_c": 22.5, "current_humidity_pct": 32.0},
    "Sialkot": {"current_temp_c": 30.4, "current_humidity_pct": 55.0},
    "Hyderabad": {"current_temp_c": 34.0, "current_humidity_pct": 54.0},
    "Gujranwala": {"current_temp_c": 31.0, "current_humidity_pct": 53.0},
    "Sukkur": {"current_temp_c": 36.2, "current_humidity_pct": 36.0},
    "Abbottabad": {"current_temp_c": 21.8, "current_humidity_pct": 50.0},
    "Rahim Yar Khan": {"current_temp_c": 35.6, "current_humidity_pct": 37.0},
}


def _build_seed_payload(city: str) -> dict[str, Any]:
    """Create a deterministic fallback payload for a city when no cache exists."""
    seed = DEFAULT_OFFLINE_SEED.get(city, {"current_temp_c": 32.0, "current_humidity_pct": 45.0})
    base_t = float(seed["current_temp_c"])
    base_h = float(seed["current_humidity_pct"])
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


def _resolve_city_coordinates(
    city_name: str,
    cache_data: dict[str, Any],
    timeout_seconds: int = 5,
) -> tuple[str, dict[str, float], str]:
    """Resolve coordinates from built-in cities, cache, or Open-Meteo Geocoding API."""
    cleaned = city_name.strip()
    if not cleaned:
        return "Bahawalpur", PAKISTANI_CITIES["Bahawalpur"], ""

    for known_city, coords in PAKISTANI_CITIES.items():
        if known_city.lower() == cleaned.lower():
            return known_city, coords, ""

    # Check if this custom city was previously geocoded and cached
    for cached_key, cached_val in cache_data.items():
        if cached_key.lower() == cleaned.lower() and isinstance(cached_val, dict):
            if "lat" in cached_val and "lon" in cached_val:
                return str(cached_val.get("city", cached_key)), {
                    "lat": float(cached_val["lat"]),
                    "lon": float(cached_val["lon"]),
                }, ""

    response = requests.get(
        OPEN_METEO_GEOCODE_URL,
        params={"name": cleaned, "count": 1, "language": "en", "format": "json"},
        timeout=timeout_seconds,
    )
    response.raise_for_status()
    geo_json = response.json()
    results = geo_json.get("results") or []
    if not results:
        raise ValueError(f"City '{cleaned}' not found in Open-Meteo Geocoding.")

    top = results[0]
    display_name = str(top.get("name", cleaned))
    country = str(top.get("country_code", "")).strip()
    label = f"{display_name}, {country}" if country else display_name
    coords = {"lat": float(top["latitude"]), "lon": float(top["longitude"])}
    return label, coords, ""


def fetch_city_weather(
    city: str = "Bahawalpur",
    force_offline: bool = False,
    cache_path: Path = DEFAULT_CACHE_PATH,
    timeout_seconds: int = 5,
) -> dict[str, Any]:
    """Fetch live ambient temperature and humidity from Open-Meteo with offline fallback.

    Supports any built-in Pakistani city or custom city name via Open-Meteo's
    free Geocoding API, caching results locally for offline resilience.
    """
    requested_city = city.strip() if city and city.strip() else "Bahawalpur"
    cache_data = _read_cache(cache_path)

    if not force_offline:
        try:
            target_city, coords, _ = _resolve_city_coordinates(
                requested_city,
                cache_data=cache_data,
                timeout_seconds=timeout_seconds,
            )
            params = {
                "latitude": coords["lat"],
                "longitude": coords["lon"],
                "current": "temperature_2m,relative_humidity_2m",
                "hourly": "temperature_2m,relative_humidity_2m",
                "forecast_days": 1,
                "timezone": "auto",
            }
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
                "lat": coords["lat"],
                "lon": coords["lon"],
                "current_temp_c": round(float(current["temperature_2m"]), 1),
                "current_humidity_pct": round(float(current["relative_humidity_2m"]), 1),
                "peak_temp_c": round(max(hourly_temps), 1) if hourly_temps else round(float(current["temperature_2m"]), 1),
                "hourly_times": hourly_times,
                "hourly_temps": hourly_temps,
                "hourly_humidity": hourly_humidity,
                "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            }
            cache_data[target_city] = record
            if requested_city.lower() != target_city.lower():
                cache_data[requested_city] = record
            _write_cache(cache_path, cache_data)

            return {**record, "source": "Live Open-Meteo API", "is_live": True, "note": ""}
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            fallback_note = f"API unavailable ({type(exc).__name__}); loaded offline backup."
    else:
        fallback_note = "Offline simulation mode enabled; loaded local cache."

    # Match exact or case-insensitive cached city
    for cached_key, cached_val in cache_data.items():
        if cached_key.lower() == requested_city.lower() and isinstance(cached_val, dict) and "current_temp_c" in cached_val:
            return {**cached_val, "source": "Offline Cache", "is_live": False, "note": fallback_note}

    # Match built-in city name case-insensitively before creating seed
    matched_builtin = next((c for c in PAKISTANI_CITIES if c.lower() == requested_city.lower()), None)
    seed_city = matched_builtin or requested_city
    seed_record = _build_seed_payload(seed_city)
    cache_data[seed_city] = seed_record
    _write_cache(cache_path, cache_data)
    return {**seed_record, "source": "Offline Cache", "is_live": False, "note": fallback_note}
