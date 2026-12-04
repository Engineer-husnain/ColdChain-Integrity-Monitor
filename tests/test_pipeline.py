"""Unit and edge-case tests for ColdChain Integrity Monitor."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests

from app import app, toggle_theme, update_dashboard
from src.analytics import analyze_cooling_logs, simulate_thermal_holdover
from src.data_cleaning import load_and_clean_csv
from src.plotting import plot_holdover_simulation, plot_risk_and_ambient, plot_telemetry_timeline
from src.reporting import build_clean_csv_string, build_text_report
from src.weather_client import fetch_city_weather

DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "cooling_logs.csv"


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
            # Simulated offline mode
            offline = fetch_city_weather("Lahore", force_offline=True, cache_path=cache_file)
            self.assertFalse(offline["is_live"])
            self.assertEqual(offline["source"], "Offline Cache")
            self.assertEqual(offline["city"], "Lahore")
            self.assertTrue(cache_file.exists())

            # Network error automatic fallback via try/except
            with patch("src.weather_client.requests.get", side_effect=requests.ConnectionError("No Wi-Fi")):
                fallback = fetch_city_weather("Bahawalpur", force_offline=False, cache_path=cache_file)
                self.assertFalse(fallback["is_live"])
                self.assertEqual(fallback["source"], "Offline Cache")
                self.assertIn("ConnectionError", fallback["note"])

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

        # Extreme slider test: ambient below max limit -> no heat breach
        winter_sim = simulate_thermal_holdover(
            initial_temp_c=4.0,
            ambient_temp_c=6.0,
            max_safe_temp_c=8.0,
            outage_hours=12.0,
        )
        self.assertIsNone(winter_sim["baseline_breach_hr"])

    def test_matplotlib_charts_and_reports_render(self):
        df, audit = load_and_clean_csv(DEFAULT_CSV)
        analysis = analyze_cooling_logs(df, min_temp=2.0, max_temp=8.0)
        weather = fetch_city_weather("Bahawalpur", force_offline=True)
        sim = simulate_thermal_holdover(4.5, 36.0, 8.0)

        png1 = plot_telemetry_timeline(analysis["enriched_df"], 2.0, 8.0)
        png2 = plot_risk_and_ambient(analysis["room_summary"], weather)
        png3 = plot_holdover_simulation(sim)

        for uri in (png1, png2, png3):
            self.assertTrue(uri.startswith("data:image/png;base64,"))
            self.assertGreater(len(uri), 1000)

        csv_out = build_clean_csv_string(df)
        txt_out = build_text_report(audit, analysis, weather, sim, "Vaccines (2–8 °C)", 2.0, 8.0)
        self.assertIn("FRIDGE_01", csv_out)
        self.assertIn("COLDCHAIN INTEGRITY MONITOR", txt_out)

    def test_dash_server_and_callback_execution(self):
        # Verify Flask/Dash index serves HTTP 200 and main callback executes cleanly
        client = app.server.test_client()
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)

        outputs = update_dashboard(
            raw_store=None,
            profile_name="Vaccines (2–8 °C)",
            min_temp=2.0,
            max_temp=8.0,
            selected_rooms=["FRIDGE_01", "FRIDGE_02"],
            city="Bahawalpur",
            force_offline=True,
            use_live_ambient=True,
            manual_ambient=38,
            outage_hours=8.0,
            insulation_mult=1.6,
            backup_hours=3.0,
            doors_rate=0.5,
            theme_mode="dark",
        )
        self.assertEqual(len(outputs), 15)
        self.assertTrue(outputs[11].startswith("data:image/png;base64,"))
        self.assertTrue(outputs[12].startswith("data:image/png;base64,"))
        self.assertTrue(outputs[13].startswith("data:image/png;base64,"))

    def test_theme_toggle_and_user_guide_files(self):
        new_theme, label, color = toggle_theme(None, "light")
        self.assertEqual(new_theme, "light")
        self.assertIn("☀️", label)
        self.assertIn("🌙", label)
        self.assertEqual(color, "light")

        dark_theme, dark_label, dark_color = toggle_theme(1, "light")
        self.assertEqual(dark_theme, "dark")
        self.assertIn("☀️", dark_label)
        self.assertIn("🌙", dark_label)
        self.assertEqual(dark_color, "dark")

        root = Path(__file__).resolve().parent.parent
        self.assertTrue((root / "USER_GUIDE.md").exists())
        self.assertTrue((root / "USER_GUIDE.ipynb").exists())
        self.assertTrue((root / "assets" / "theme.css").exists())


if __name__ == "__main__":
    unittest.main()
