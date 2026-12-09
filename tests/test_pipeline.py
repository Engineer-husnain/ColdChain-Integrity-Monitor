"""Unit, edge-case, and Streamlit helper checks for ColdChain Integrity Monitor."""

from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

import app as st_app

from src.analytics import analyze_cooling_logs, simulate_thermal_holdover
from src.data_cleaning import load_and_clean_csv
from src.plotting import plot_holdover_simulation, plot_risk_and_ambient, plot_telemetry_timeline
from src.reporting import build_clean_csv_string, build_text_report
from src.weather_client import fetch_city_weather

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT_DIR / "data" / "cooling_logs.csv"


def _render_png_bytes(fig: Figure) -> bytes:
    buf = io.BytesIO()
    FigureCanvasAgg(fig).print_png(buf)
    return buf.getvalue()


class TestColdChainPipeline(unittest.TestCase):
    def test_default_dataset_cleaning_and_audit(self):
        df, audit = load_and_clean_csv(DEFAULT_CSV)
        self.assertEqual(audit["error"], "")
        self.assertGreaterEqual(audit["total_rows"], 300)
        self.assertGreater(audit["regex_rejected"], 0)
        self.assertGreater(audit["duplicates_removed"], 0)
        self.assertGreater(audit["spikes_filtered"], 0)
        self.assertGreater(audit["missing_fixed"], 0)
        self.assertFalse(df.empty)
        self.assertEqual(sorted(df["room_id"].unique().tolist()), ["COLD_ROOM_A", "FREEZER_01", "FRIDGE_01", "FRIDGE_02"])

    def test_corrupt_and_missing_schema_csv_never_crashes(self):
        bad_csv = b"wrong_col_a,wrong_col_b\n1,2\n"
        df, audit = load_and_clean_csv(bad_csv)
        self.assertTrue(df.empty)
        self.assertIn("Missing required column", audit["error"])

        empty_csv = b""
        df_empty, audit_empty = load_and_clean_csv(empty_csv)
        self.assertTrue(df_empty.empty)
        self.assertNotEqual(audit_empty["error"], "")

    def test_offline_weather_fallback_and_cache_recovery(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = Path(tmpdir) / "weather_cache.json"
            offline = fetch_city_weather("Lahore", force_offline=True, cache_path=cache_file)
            self.assertFalse(offline["is_live"])
            self.assertEqual(offline["source"], "Offline Cache")
            self.assertEqual(offline["city"], "Lahore")
            self.assertTrue(cache_file.exists())

            with patch("src.weather_client.requests.get", side_effect=requests.ConnectionError("No Wi-Fi")):
                fallback = fetch_city_weather("Bahawalpur", force_offline=False, cache_path=cache_file)
                self.assertFalse(fallback["is_live"])
                self.assertEqual(fallback["source"], "Offline Cache")
                self.assertIn("ConnectionError", fallback["note"])

    def test_custom_city_geocoding_and_offline_cache(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_file = Path(tmpdir) / "weather_cache.json"
            geocoding_response = Mock()
            geocoding_response.json.return_value = {
                "results": [{"name": "London", "country_code": "GB", "latitude": 51.5, "longitude": -0.12}]
            }
            forecast_response = Mock()
            forecast_response.json.return_value = {
                "current": {"temperature_2m": 12.3, "relative_humidity_2m": 70},
                "hourly": {
                    "temperature_2m": [12.0] * 24,
                    "relative_humidity_2m": [70.0] * 24,
                    "time": [f"2026-12-01T{hour:02d}:00" for hour in range(24)],
                },
            }
            with patch(
                "src.weather_client.requests.get",
                side_effect=[geocoding_response, forecast_response],
            ) as get:
                live = fetch_city_weather("London", cache_path=cache_file)

            self.assertTrue(live["is_live"])
            self.assertEqual(live["city"], "London, GB")
            self.assertEqual(get.call_count, 2)

            offline = fetch_city_weather("London", force_offline=True, cache_path=cache_file)
            self.assertFalse(offline["is_live"])
            self.assertEqual(offline["city"], "London, GB")
            self.assertEqual(offline["current_temp_c"], 12.3)

    def test_synthetic_appliance_scaling_appends_24_hour_units(self):
        df, _, _ = st_app._load_active_dataset(None)
        original_count = len(df)
        scaled = st_app._generate_demo_appliance_data(
            df,
            extra_fridges=1,
            extra_cold_rooms=1,
            extra_freezers=1,
        )

        self.assertEqual(len(scaled), original_count + 3 * 96)
        self.assertEqual(
            sorted(set(scaled["room_id"]) - set(df["room_id"])),
            ["COLD_ROOM_B", "FREEZER_02", "FRIDGE_03"],
        )
        generated = scaled[~scaled["room_id"].isin(df["room_id"])]
        self.assertEqual(
            generated.groupby("room_id").size().to_dict(),
            {"COLD_ROOM_B": 96, "FREEZER_02": 96, "FRIDGE_03": 96},
        )
        analysis = analyze_cooling_logs(scaled)
        self.assertTrue(
            {"COLD_ROOM_B", "FREEZER_02", "FRIDGE_03"}.issubset(
                set(analysis["room_summary"]["room_id"])
            )
        )
        self.assertIn("FRIDGE_03", build_clean_csv_string(scaled))
        self.assertEqual(len(df), original_count)

    def test_analytics_risk_scoring_and_holdover_bounds(self):
        df, _ = load_and_clean_csv(DEFAULT_CSV)
        fridge_df = df[df["room_id"].isin(["FRIDGE_01", "FRIDGE_02"])]
        analysis = analyze_cooling_logs(fridge_df, min_temp=2.0, max_temp=8.0)

        overall = analysis["overall"]
        self.assertGreater(overall["overall_risk_score"], 0.0)
        self.assertLessEqual(overall["overall_risk_score"], 100.0)
        self.assertGreater(overall["total_excursion_minutes"], 0.0)

        sim = simulate_thermal_holdover(
            initial_temp_c=4.5,
            ambient_temp_c=40.0,
            max_safe_temp_c=8.0,
            outage_hours=10.0,
            insulation_multiplier=2.0,
            backup_holdover_hours=4.0,
            doors_per_hour=0.25,
        )
        self.assertGreater(sim["holdover_gain_hr"], 0.0)
        self.assertLess(sim["end_temp_upgraded"], sim["end_temp_baseline"])

        winter_sim = simulate_thermal_holdover(
            initial_temp_c=4.0,
            ambient_temp_c=6.0,
            max_safe_temp_c=8.0,
            outage_hours=12.0,
        )
        self.assertIsNone(winter_sim["baseline_breach_hr"])

    def test_matplotlib_charts_and_reports_render_light_and_dark(self):
        df, audit = load_and_clean_csv(DEFAULT_CSV)
        analysis = analyze_cooling_logs(df, min_temp=2.0, max_temp=8.0)
        weather = fetch_city_weather("Bahawalpur", force_offline=True)
        sim = simulate_thermal_holdover(4.5, 36.0, 8.0)

        for dark_mode in (False, True):
            fig1 = plot_telemetry_timeline(analysis["enriched_df"], 2.0, 8.0, dark_mode=dark_mode)
            fig2 = plot_risk_and_ambient(analysis["room_summary"], weather, dark_mode=dark_mode)
            fig3 = plot_holdover_simulation(sim, dark_mode=dark_mode)

            for fig in (fig1, fig2, fig3):
                self.assertIsInstance(fig, Figure)
                png = _render_png_bytes(fig)
                self.assertTrue(png.startswith(b"\x89PNG"))
                self.assertGreater(len(png), 1000)

        csv_out = build_clean_csv_string(df)
        txt_out = build_text_report(audit, analysis, weather, sim, "Vaccines (2–8 °C)", 2.0, 8.0)
        self.assertIn("FRIDGE_01", csv_out)
        self.assertIn("COLDCHAIN INTEGRITY MONITOR", txt_out)

    def test_streamlit_app_module_and_helpers(self):
        guide_md = st_app._read_user_guide_markdown()
        self.assertIn("ColdChain Integrity Monitor", guide_md)
        self.assertIn("☀️ / 🌙", guide_md)

        df, audit, source_name = st_app._load_active_dataset(None)
        self.assertEqual(audit["error"], "")
        self.assertFalse(df.empty)
        self.assertIn("cooling_logs.csv", source_name)

        analysis = analyze_cooling_logs(df, min_temp=2.0, max_temp=8.0)
        table_html = st_app._render_room_table_html(analysis["room_summary"])
        self.assertIn("<table class='cc-table'>", table_html)
        self.assertIn("FRIDGE_01", table_html)
        self.assertEqual(st_app._badge_color_hex("danger"), "#a76060")

    def test_project_files_cleaned_up_for_streamlit(self):
        self.assertTrue((ROOT_DIR / "USER_GUIDE.md").exists())
        self.assertTrue((ROOT_DIR / "USER_GUIDE.ipynb").exists())
        self.assertTrue((ROOT_DIR / ".streamlit" / "config.toml").exists())
        self.assertFalse((ROOT_DIR / "Dockerfile").exists())
        self.assertFalse((ROOT_DIR / "assets").exists())


if __name__ == "__main__":
    unittest.main()
