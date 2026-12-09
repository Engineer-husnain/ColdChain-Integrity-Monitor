"""ColdChain Integrity Monitor — Streamlit Application (CE-303 CEP)."""

from __future__ import annotations

import html
import math
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.analytics import STORAGE_PROFILES, analyze_cooling_logs, simulate_thermal_holdover
from src.data_cleaning import load_and_clean_csv
from src.plotting import plot_holdover_simulation, plot_risk_and_ambient, plot_telemetry_timeline
from src.reporting import build_clean_csv_string, build_text_report
from src.weather_client import PAKISTANI_CITIES, fetch_city_weather

DEFAULT_CSV_PATH = Path(__file__).resolve().parent / "data" / "cooling_logs.csv"
USER_GUIDE_PATH = Path(__file__).resolve().parent / "USER_GUIDE.md"

st.set_page_config(
    page_title="ColdChain Integrity Monitor",
    page_icon="❄️",
    layout="wide",
)


def _read_user_guide_markdown() -> str:
    """Load the simple-English user manual from USER_GUIDE.md."""
    try:
        if USER_GUIDE_PATH.exists():
            return USER_GUIDE_PATH.read_text(encoding="utf-8")
    except OSError:
        pass
    return "User guide file (`USER_GUIDE.md`) not found."


def _init_session_state() -> None:
    """Initialize persistent Streamlit session state defaults."""
    defaults: dict[str, Any] = {
        "theme_mode": "light",
        "uploader_key": 0,
        "profile_select": "Vaccines (2–8 °C)",
        "min_temp_slider": 2.0,
        "max_temp_slider": 8.0,
        "city_select": "Bahawalpur",
        "offline_toggle": False,
        "use_live_ambient": True,
        "manual_ambient": 38,
        "outage_hours": 8.0,
        "insulation_mult": 1.6,
        "backup_hours": 3.0,
        "doors_rate": 0.5,
        "extra_fridges": 0,
        "extra_cold_rooms": 0,
        "extra_freezers": 0,
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


def _sync_profile_limits() -> None:
    """Update min/max temperature sliders when storage preset changes."""
    profile = st.session_state.get("profile_select", "Vaccines (2–8 °C)")
    preset = STORAGE_PROFILES.get(profile, STORAGE_PROFILES["Vaccines (2–8 °C)"])
    st.session_state["min_temp_slider"] = float(preset["min_temp"])
    st.session_state["max_temp_slider"] = float(preset["max_temp"])


def _inject_theme_css(dark_mode: bool) -> None:
    """Inject a restrained Light or Dark theme across the Streamlit interface."""
    if dark_mode:
        page_bg = "#151b22"
        card_bg = "#1f2933"
        sub_bg = "#27333d"
        border = "#394754"
        text = "#e5ebef"
        muted = "#a3afb8"
        input_bg = "#27333d"
        accent = "#91b0c0"
        shadow = "rgba(0,0,0,0.18)"
    else:
        page_bg = "#f2f5f7"
        card_bg = "#ffffff"
        sub_bg = "#f7f9fa"
        border = "#d7e0e6"
        text = "#293a46"
        muted = "#667782"
        input_bg = "#ffffff"
        accent = "#3e657a"
        shadow = "rgba(24,43,56,0.07)"

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {page_bg};
            color: {text};
        }}
        .block-container {{
            padding-top: 4.2rem;
            padding-bottom: 2rem;
            max-width: 1480px;
        }}
        [data-testid="stHeader"] {{
            background-color: {page_bg};
        }}
        [data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: {card_bg};
            border: 1px solid {border} !important;
            border-radius: 8px !important;
            box-shadow: 0 1px 4px {shadow};
        }}
        h1, h2, h3, h4, h5, p, label, span, div {{
            color: inherit;
        }}
        .stSelectbox label, .stMultiSelect label, .stSlider label, .stToggle label, .stFileUploader label {{
            color: {text} !important;
            font-weight: 600;
            font-size: 0.9rem;
        }}
        [data-baseweb="select"] > div,
        [data-testid="stFileUploaderDropzone"] {{
            background-color: {input_bg} !important;
            border-color: {border} !important;
            color: {text} !important;
        }}
        [data-testid="stFileUploaderDropzone"] button {{
            background-color: {card_bg} !important;
            border: 1px solid {border} !important;
            color: {text} !important;
        }}
        [data-testid="stFileUploaderDropzone"] button:hover {{
            border-color: {accent} !important;
            color: {accent} !important;
        }}
        [data-testid="stFileUploaderDropzone"] small {{
            color: {muted} !important;
        }}
        [data-testid="stFileUploaderDropzone"] span {{
            color: {muted} !important;
        }}
        [data-testid="stFileUploaderDropzone"] button span {{
            color: {text} !important;
        }}
        [data-testid="stSelectbox"] [role="group"],
        [data-testid="stMultiSelect"] [role="group"],
        [data-testid="stTextInput"] [role="group"],
        [data-testid="stNumberInput"] [role="group"] {{
            background-color: {input_bg} !important;
            border-color: {border} !important;
            color: {text} !important;
        }}
        [data-testid="stSelectbox"] input,
        [data-testid="stMultiSelect"] input,
        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input {{
            background-color: transparent !important;
            color: {text} !important;
        }}
        [data-testid="stTextInput"] input::placeholder,
        [data-testid="stMultiSelect"] input::placeholder,
        [data-testid="stNumberInput"] input::placeholder {{
            color: {muted} !important;
            opacity: 1;
        }}
        .stButton > button, .stDownloadButton > button,
        button[data-testid^="stBaseButton-"] {{
            border-radius: 6px;
            border-color: {border} !important;
            background-color: {card_bg} !important;
            color: {text} !important;
            font-weight: 600;
            transition: border-color 120ms ease, color 120ms ease, background-color 120ms ease;
        }}
        .stButton > button:hover, .stDownloadButton > button:hover,
        button[data-testid^="stBaseButton-"]:hover {{
            border-color: {accent} !important;
            color: {accent} !important;
            background-color: {sub_bg} !important;
        }}
        .cc-header-banner {{
            position: relative;
            display: flex;
            align-items: center;
            gap: 1rem;
            min-height: 104px;
            overflow: hidden;
            background: #263f4d;
            color: #ffffff;
            padding: 1.1rem 1.35rem;
            border: 1px solid #344f5d;
            border-radius: 9px;
            margin-bottom: 1rem;
            box-shadow: 0 2px 8px rgba(24,43,56,0.12);
        }}
        .cc-brand-mark {{
            display: grid;
            place-items: center;
            flex: 0 0 48px;
            width: 48px;
            height: 48px;
            border: 1px solid rgba(255,255,255,0.2);
            border-radius: 10px;
            background: rgba(255,255,255,0.08);
            color: #c1d0d5;
            font-size: 1.65rem;
        }}
        .cc-brand-copy {{
            min-width: 0;
        }}
        .cc-brand-kicker {{
            color: #c1d0d5;
            font-size: 0.66rem;
            font-weight: 700;
            letter-spacing: 0.12em;
            text-transform: uppercase;
        }}
        .cc-brand-title {{
            margin-top: 0.14rem;
            color: #ffffff;
            font-size: clamp(1.25rem, 2vw, 1.75rem);
            font-weight: 700;
            letter-spacing: -0.02em;
            line-height: 1.08;
        }}
        .cc-brand-subtitle {{
            margin-top: 0.35rem;
            color: rgba(255,255,255,0.76);
            font-size: 0.79rem;
            line-height: 1.35;
        }}
        .cc-header-weather {{
            box-sizing: border-box;
            display: block;
            width: 100%;
            min-height: 3.2rem;
            padding: 0.5rem 0.65rem;
            border-radius: 7px;
            font-size: 0.76rem;
            line-height: 1.4;
            text-align: left;
            white-space: normal;
        }}
        .cc-weather-source {{
            font-size: 0.65rem;
            font-weight: 600;
            opacity: 0.9;
        }}
        @media (max-width: 700px) {{
            .cc-header-banner {{
                min-height: 90px;
                gap: 0.75rem;
                padding: 0.9rem;
            }}
            .cc-brand-mark {{
                flex-basis: 42px;
                width: 42px;
                height: 42px;
                border-radius: 12px;
            }}
            .cc-brand-subtitle {{
                font-size: 0.72rem;
            }}
        }}
        .cc-card-title {{
            font-weight: 650;
            font-size: 1rem;
            color: {text};
            border-bottom: 1px solid {border};
            padding-bottom: 0.55rem;
            margin-bottom: 0.75rem;
        }}
        .cc-kpi-box {{
            background-color: {card_bg};
            border: 1px solid {border};
            border-top: 3px solid {accent};
            border-radius: 8px;
            padding: 0.9rem 1.05rem;
            height: 100%;
            box-shadow: 0 1px 4px {shadow};
        }}
        .cc-kpi-label {{
            font-size: 0.76rem;
            font-weight: 700;
            text-transform: uppercase;
            color: {muted};
            letter-spacing: 0.03em;
        }}
        .cc-kpi-value {{
            font-size: 1.75rem;
            font-weight: 700;
            margin: 0.25rem 0;
        }}
        .cc-kpi-sub {{
            font-size: 0.82rem;
            color: {muted};
        }}
        .cc-pill {{
            display: inline-block;
            padding: 0.28rem 0.65rem;
            border-radius: 5px;
            font-size: 0.8rem;
            font-weight: 700;
            color: #ffffff;
            text-align: center;
        }}
        .cc-pill-grid {{
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 0.45rem;
            margin-top: 0.65rem;
        }}
        @media (max-width: 900px) {{
            .cc-pill-grid {{
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }}
        }}
        .cc-whatif-grid {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 0.5rem;
            background-color: {sub_bg};
            border: 1px solid {border};
            border-radius: 7px;
            padding: 0.6rem;
            text-align: center;
            margin: 0.65rem 0;
        }}
        .cc-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.88rem;
        }}
        .cc-table th, .cc-table td {{
            border: 1px solid {border};
            padding: 0.5rem 0.65rem;
            text-align: left;
            color: {text};
        }}
        .cc-table th {{
            background-color: {sub_bg};
            font-weight: 700;
        }}
        .cc-table tbody tr:nth-child(even) {{
            background-color: {sub_bg};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


@st.dialog("📘 ColdChain Monitor — Simple User Guide", width="large")
def _show_user_guide_dialog() -> None:
    """Display the editable simple-English USER_GUIDE.md inside a popup modal."""
    st.markdown(_read_user_guide_markdown())


def _badge_color_hex(color_name: str) -> str:
    """Map status colors to a restrained, high-contrast palette."""
    return {
        "primary": "#456a80",
        "secondary": "#667782",
        "success": "#63806c",
        "danger": "#a76060",
        "warning": "#b18b4a",
        "info": "#5a7f8e",
        "dark": "#3e4d58",
    }.get(color_name, "#667782")


def _load_active_dataset(uploaded_file: Any) -> tuple[pd.DataFrame, dict[str, Any], str]:
    """Load and clean either a user-uploaded CSV or the default repository dataset."""
    if uploaded_file is not None:
        raw_bytes = uploaded_file.getvalue()
        df, audit = load_and_clean_csv(raw_bytes)
        return df, audit, uploaded_file.name
    df, audit = load_and_clean_csv(DEFAULT_CSV_PATH)
    return df, audit, "data/cooling_logs.csv (Default)"


def _generate_demo_appliance_data(
    df: pd.DataFrame,
    extra_fridges: int = 0,
    extra_cold_rooms: int = 0,
    extra_freezers: int = 0,
) -> pd.DataFrame:
    """Append deterministic 24-hour sample telemetry for requested extra units."""
    appliance_counts = {
        "FRIDGE": extra_fridges,
        "COLD_ROOM": extra_cold_rooms,
        "FREEZER": extra_freezers,
    }
    if any(count < 0 for count in appliance_counts.values()):
        raise ValueError("Additional appliance counts cannot be negative.")
    if not any(appliance_counts.values()):
        return df

    existing_ids = set(df["room_id"].astype(str)) if "room_id" in df else set()
    room_ids: list[tuple[str, str]] = []
    for appliance, count in appliance_counts.items():
        if appliance == "COLD_ROOM":
            candidates = [f"COLD_ROOM_{chr(letter)}" for letter in range(ord("A"), ord("Z") + 1)]
            candidates.extend(f"COLD_ROOM_{number:02d}" for number in range(1, 100))
        else:
            candidates = [f"{appliance}_{number:02d}" for number in range(1, 100)]
        available_ids = [room_id for room_id in candidates if room_id not in existing_ids]
        if count > len(available_ids):
            raise ValueError(f"No available {appliance.lower()} IDs remain for {count} additional unit(s).")
        for room_id in available_ids[:count]:
            existing_ids.add(room_id)
            room_ids.append((appliance, room_id))

    if not df.empty and "timestamp" in df:
        first_timestamp = pd.to_datetime(df["timestamp"], errors="coerce").min()
    else:
        first_timestamp = pd.NaT
    start = (
        first_timestamp.normalize()
        if pd.notna(first_timestamp)
        else pd.Timestamp.now().normalize()
    )
    timestamps = pd.date_range(start=start, periods=96, freq="15min")
    appliance_profiles = {
        "FRIDGE": (4.5, 0.35, 48.0),
        "COLD_ROOM": (3.5, 0.45, 55.0),
        "FREEZER": (-19.5, 0.7, 35.0),
    }

    generated_rows: list[dict[str, Any]] = []
    for unit_index, (appliance, room_id) in enumerate(room_ids):
        baseline, amplitude, humidity_base = appliance_profiles[appliance]
        phase = unit_index * 0.7
        for reading_index, timestamp in enumerate(timestamps):
            daily_cycle = math.sin((2.0 * math.pi * reading_index / 96.0) + phase)
            generated_rows.append(
                {
                    "timestamp": timestamp,
                    "room_id": room_id,
                    "internal_temp_c": round(baseline + amplitude * daily_cycle, 2),
                    "compressor_status": "OFF" if reading_index % 48 == 24 else "ON",
                    "door_open_event": int(reading_index % 32 == (unit_index % 32)),
                    "humidity_pct": round(humidity_base + 2.0 * daily_cycle, 1),
                }
            )

    generated_df = pd.DataFrame(generated_rows)
    if df.empty:
        return generated_df
    return pd.concat([df, generated_df], ignore_index=True)


def _render_room_table_html(room_summary: pd.DataFrame) -> str:
    """Build an HTML summary table with colored status badges."""
    rows_html = []
    for _, row in room_summary.iterrows():
        bg = _badge_color_hex(str(row["status_color"]))
        txt_col = "#212529" if row["status_color"] == "warning" else "#ffffff"
        badge = f"<span class='cc-pill' style='background:{bg};color:{txt_col};font-size:0.74rem;'>{html.escape(str(row['status']))}</span>"
        rows_html.append(
            "<tr>"
            f"<td><strong>{html.escape(str(row['room_id']))}</strong></td>"
            f"<td>{int(row['readings'])}</td>"
            f"<td>{row['avg_temp_c']:.2f}</td>"
            f"<td>{row['min_temp_c']:.1f} / {row['max_temp_c']:.1f}</td>"
            f"<td>{row['excursion_minutes']:.0f}</td>"
            f"<td>{int(row['door_opens'])}</td>"
            f"<td>{row['risk_score']:.1f}</td>"
            f"<td>{badge}</td>"
            "</tr>"
        )
    return (
        "<table class='cc-table'>"
        "<thead><tr>"
        "<th>Unit</th><th>Readings</th><th>Avg (°C)</th><th>Min / Max (°C)</th>"
        "<th>Excursion (min)</th><th>Doors</th><th>Risk Score</th><th>Status</th>"
        "</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody>"
        "</table>"
    )


def main() -> None:
    _init_session_state()
    dark_mode = st.session_state["theme_mode"] == "dark"
    _inject_theme_css(dark_mode)

    # Top Action Bar + Header Banner
    head_left, head_right = st.columns([7, 5], vertical_alignment="center")
    with head_left:
        st.markdown(
            """
            <div class="cc-header-banner">
                <div class="cc-brand-mark" aria-hidden="true">❄</div>
                <div class="cc-brand-copy">
                    <div class="cc-brand-title">ColdChain Integrity Monitor</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with head_right:
        btn_col1, btn_col2, badge_col = st.columns([1.2, 1.2, 2.2], vertical_alignment="center")
        with btn_col1:
            toggle_label = "☀️ / 🌙 Light" if dark_mode else "☀️ / 🌙 Dark"
            if st.button(toggle_label, key="btn_theme_toggle", width="content", help="Switch between Light Mode (Sun) and Dark Mode (Moon)"):
                st.session_state["theme_mode"] = "light" if dark_mode else "dark"
                st.rerun()
        with btn_col2:
            if st.button("❓ User Guide", key="btn_user_guide", width="content"):
                _show_user_guide_dialog()
        header_badge_slot = badge_col.empty()

    # Top Row: (a) Data Health Box & (c) Custom CSV Upload / Report Export
    top_left, top_right = st.columns([7, 5], gap="medium")
    with top_left:
        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>🩺 Data Health Box (Regex + Pandas + API Status)</div>", unsafe_allow_html=True)
            data_health_slot = st.empty()

    with top_right:
        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>📂 Custom CSV Test Upload & Report Export</div>", unsafe_allow_html=True)
            uploaded_file = st.file_uploader(
                "Drag & drop a test CSV file or click Browse",
                type=["csv"],
                key=f"csv_uploader_{st.session_state['uploader_key']}",
            )
            dl_col1, dl_col2, reset_col = st.columns(3)
            download_csv_slot = dl_col1.empty()
            download_txt_slot = dl_col2.empty()
            with reset_col:
                if st.button("Reset Default CSV", width="stretch"):
                    st.session_state["uploader_key"] += 1
                    st.rerun()

    # KPI Row Placeholders
    kpi_cols = st.columns(4, gap="medium")
    kpi_slots = [col.empty() for col in kpi_cols]

    # Load & Clean CSV Data
    df, audit, source_name = _load_active_dataset(uploaded_file)

    # Main 2-Column Layout: Left Controls (4/12) & Right Charts (8/12)
    left_col, right_col = st.columns([4, 8], gap="medium")

    with left_col:
        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>⚙️ Cold-Storage Profile & Live Weather</div>", unsafe_allow_html=True)
            profile_name = st.selectbox(
                "Storage Preset",
                options=list(STORAGE_PROFILES.keys()),
                key="profile_select",
                on_change=_sync_profile_limits,
            )
            min_temp = st.slider(
                "Min Safe Temp (°C)",
                min_value=-30.0,
                max_value=15.0,
                step=0.5,
                key="min_temp_slider",
            )
            max_temp = st.slider(
                "Max Safe Temp (°C)",
                min_value=-25.0,
                max_value=25.0,
                step=0.5,
                key="max_temp_slider",
            )
            with st.expander("Add synthetic appliances", expanded=False):
                st.caption("Adds realistic 24-hour sample readings to the charts, metrics, and Clean CSV.")
                extra_fridges = st.number_input(
                    "Extra fridges",
                    min_value=0,
                    max_value=20,
                    step=1,
                    key="extra_fridges",
                )
                extra_cold_rooms = st.number_input(
                    "Extra cold rooms",
                    min_value=0,
                    max_value=20,
                    step=1,
                    key="extra_cold_rooms",
                )
                extra_freezers = st.number_input(
                    "Extra freezers",
                    min_value=0,
                    max_value=20,
                    step=1,
                    key="extra_freezers",
                )
            try:
                base_df = df
                df = _generate_demo_appliance_data(
                    base_df,
                    extra_fridges=int(extra_fridges),
                    extra_cold_rooms=int(extra_cold_rooms),
                    extra_freezers=int(extra_freezers),
                )
                generated_rows = len(df) - len(base_df)
                if generated_rows:
                    audit["total_rows"] += generated_rows
                    audit["clean_rows"] += generated_rows
                    source_name += " + synthetic appliances"
            except ValueError as exc:
                st.error(f"Could not add synthetic appliances: {exc}")
            available_rooms = sorted(df["room_id"].unique().tolist()) if not df.empty else []
            selected_rooms = st.multiselect(
                "Filter Storage Units",
                options=available_rooms,
                default=available_rooms,
                placeholder="All valid units",
            )
            city = st.selectbox(
                "City (Open-Meteo API)",
                options=list(PAKISTANI_CITIES.keys()),
                key="city_select",
            )
            custom_city = st.text_input(
                "Or enter any city",
                placeholder="e.g. Muzaffargarh or London",
                help="A custom city is looked up with Open-Meteo Geocoding and saved in the weather cache.",
            )
            force_offline = st.toggle(
                "Simulate Offline Mode (Use Local Cache)",
                key="offline_toggle",
            )

        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>🧮 What-If Thermal Holdover Calculator</div>", unsafe_allow_html=True)
            use_live_ambient = st.toggle(
                "Use Live/Cached City Ambient Temp",
                key="use_live_ambient",
            )
            manual_ambient = st.slider(
                "Manual Ambient Override (°C)",
                min_value=10,
                max_value=50,
                step=1,
                key="manual_ambient",
            )
            outage_hours = st.slider(
                "Power Outage Duration (Hours)",
                min_value=1.0,
                max_value=24.0,
                step=0.5,
                key="outage_hours",
            )
            insulation_mult = st.slider(
                "Insulation R-Value Upgrade (Multiplier)",
                min_value=1.0,
                max_value=3.0,
                step=0.1,
                key="insulation_mult",
            )
            backup_hours = st.slider(
                "Battery / PCM Backup Holdover (Hours)",
                min_value=0.0,
                max_value=12.0,
                step=0.5,
                key="backup_hours",
            )
            doors_rate = st.slider(
                "Door Openings / Hour During Outage",
                min_value=0.0,
                max_value=4.0,
                step=0.25,
                key="doors_rate",
            )
            whatif_result_slot = st.empty()

    # Core Analytics & Weather Fetch
    min_t = float(min_temp)
    max_t = float(max_temp)
    if min_t >= max_t:
        max_t = min_t + 0.5

    selected_city = custom_city.strip() or city
    weather = fetch_city_weather(city=selected_city, force_offline=bool(force_offline))

    active_df = df.copy()
    if selected_rooms and not active_df.empty:
        filtered = active_df[active_df["room_id"].isin(selected_rooms)]
        if not filtered.empty:
            active_df = filtered

    analysis = analyze_cooling_logs(active_df, min_temp=min_t, max_temp=max_t)
    overall = analysis["overall"]
    room_summary = analysis["room_summary"]
    enriched_df = analysis["enriched_df"]

    preset_t0 = STORAGE_PROFILES.get(profile_name, {}).get("default_t0", (min_t + max_t) / 2.0)
    initial_temp = (
        float(overall["mean_temp_c"])
        if not active_df.empty and min_t <= overall["mean_temp_c"] <= max_t
        else float(preset_t0)
    )
    ambient_temp = float(weather["current_temp_c"]) if use_live_ambient else float(manual_ambient)

    sim = simulate_thermal_holdover(
        initial_temp_c=initial_temp,
        ambient_temp_c=ambient_temp,
        max_safe_temp_c=max_t,
        outage_hours=float(outage_hours),
        insulation_multiplier=float(insulation_mult),
        backup_holdover_hours=float(backup_hours),
        doors_per_hour=float(doors_rate),
    )

    # Populate Header Weather Badge
    badge_bg = (
        ("#6f927c" if dark_mode else "#63806c")
        if weather.get("is_live")
        else ("#b39760" if dark_mode else "#b18b4a")
    )
    badge_fg = "#ffffff" if weather.get("is_live") else ("#1f2933" if dark_mode else "#293a46")
    header_badge_slot.markdown(
        f"<div class='cc-pill cc-header-weather' style='background:{badge_bg};color:{badge_fg};'>"
        f"<span class='cc-weather-source'>{html.escape(str(weather['source']))}</span><br>"
        f"<strong>{html.escape(str(weather['city']))}</strong> · "
        f"{weather['current_temp_c']} °C · {weather['current_humidity_pct']}% RH"
        "</div>",
        unsafe_allow_html=True,
    )

    # Populate Data Health Box
    note_html = f" <span style='opacity:0.75;font-size:0.82rem;'>{html.escape(str(weather.get('note', '')))}</span>" if weather.get("note") else ""
    error_bg = "#402d30" if dark_mode else "#f3e9e8"
    error_fg = "#d6b2b0" if dark_mode else "#854f4b"
    error_html = (
        f"<div style='margin-top:0.65rem;padding:0.55rem 0.75rem;border-radius:6px;background:{error_bg};color:{error_fg};font-weight:600;'>"
        f"CSV Warning: {html.escape(str(audit['error']))}</div>"
        if audit.get("error")
        else ""
    )
    data_health_slot.markdown(
        f"""
        <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:0.5rem;font-size:0.9rem;">
            <div><span style="opacity:0.75;">Active File:</span> <strong>{html.escape(source_name)}</strong></div>
            <div><span style="opacity:0.75;">Weather Feed:</span>
                <span class="cc-pill" style="background:{badge_bg};color:{badge_fg};padding:0.15rem 0.5rem;">{html.escape(str(weather['source']))}</span>
                {note_html}
            </div>
        </div>
        {error_html}
        """,
        unsafe_allow_html=True,
    )

    # Populate Download Buttons (Clean CSV & TXT Summary Report)
    clean_csv_text = build_clean_csv_string(df)
    report_txt = build_text_report(
        audit=audit,
        analysis=analysis,
        weather_data=weather,
        sim_result=sim,
        profile_name=profile_name,
        min_temp=min_t,
        max_temp=max_t,
    )
    download_csv_slot.download_button(
        "Download Clean CSV",
        data=clean_csv_text,
        file_name="cleaned_cooling_logs.csv",
        mime="text/csv",
        width="stretch",
    )
    download_txt_slot.download_button(
        "Download Summary (.txt)",
        data=report_txt,
        file_name="coldchain_integrity_report.txt",
        mime="text/plain",
        width="stretch",
    )

    # Populate 4 KPI Summary Cards
    risk_color_hex = _badge_color_hex(str(overall["risk_color"]))
    risk_txt_col = "#1f2933" if overall["risk_color"] == "warning" else "#ffffff"
    kpi_accent = "#91b0c0" if dark_mode else "#3e657a"
    kpi_cards = [
        (
            "Overall Spoilage Risk",
            f"{overall['overall_risk_score']:.1f} / 100",
            risk_color_hex,
            f"<span class='cc-pill' style='background:{risk_color_hex};color:{risk_txt_col};padding:0.15rem 0.55rem;'>{overall['risk_label']}</span>",
        ),
        (
            "Total Excursion Time",
            f"{overall['total_excursion_minutes']:.0f} min",
            kpi_accent,
            f"Heat: {overall['heat_excursions']} pts • Freeze: {overall['freeze_excursions']} pts",
        ),
        (
            "Chamber Temperature",
            f"{overall['mean_temp_c']:.1f} °C",
            kpi_accent,
            f"Range: {overall['min_temp_c']:.1f} to {overall['max_temp_c']:.1f} °C (Limit {min_t:.1f}–{max_t:.1f})",
        ),
        (
            "Outages & Door Events",
            f"{overall['compressor_off_minutes']:.0f}m / {overall['total_door_opens']}",
            kpi_accent,
            "Compressor OFF mins / Door events",
        ),
    ]
    for slot, (title, val, accent_hex, sub_html) in zip(kpi_slots, kpi_cards):
        slot.markdown(
            f"""
            <div class="cc-kpi-box">
                <div class="cc-kpi-label">{title}</div>
                <div class="cc-kpi-value" style="color:{accent_hex};">{val}</div>
                <div class="cc-kpi-sub">{sub_html}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Populate What-If Result Box
    base_b = f"{sim['baseline_breach_hr']:.1f} h" if sim["baseline_breach_hr"] is not None else "No breach"
    upg_b = f"{sim['upgraded_breach_hr']:.1f} h" if sim["upgraded_breach_hr"] is not None else "No breach"
    is_pass = "PASS" in sim["advice"] or "minimal" in sim["advice"]
    if dark_mode:
        advice_bg, advice_fg = ("#2b3b32", "#bdd1c2") if is_pass else ("#402d30", "#d6b2b0")
    else:
        advice_bg, advice_fg = ("#e7efe9", "#3f644c") if is_pass else ("#f3e9e8", "#854f4b")
    whatif_result_slot.markdown(
        f"""
        <div class="cc-whatif-grid">
            <div><small style="opacity:0.75;display:block;">Baseline Breach</small><strong>{base_b}</strong></div>
            <div><small style="opacity:0.75;display:block;">Upgraded Breach</small><strong>{upg_b}</strong></div>
            <div><small style="opacity:0.75;display:block;">Holdover Gain</small><strong>+{sim['holdover_gain_hr']:.1f} h</strong></div>
        </div>
        <div style="padding:0.65rem 0.8rem;border-radius:7px;background:{advice_bg};color:{advice_fg};font-size:0.86rem;font-weight:600;">
            {html.escape(str(sim['advice']))}
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Right Column: 3 Matplotlib Engineering Charts + Unit Breakdown Table
    with right_col:
        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>📈 Telemetry Timeline & Threshold Excursions (Matplotlib)</div>", unsafe_allow_html=True)
            fig_telemetry = plot_telemetry_timeline(
                enriched_df,
                min_temp=min_t,
                max_temp=max_t,
                selected_rooms=selected_rooms,
                dark_mode=dark_mode,
            )
            st.pyplot(fig_telemetry, width="stretch")

        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>📊 Spoilage Risk Breakdown & Ambient Forecast (Matplotlib)</div>", unsafe_allow_html=True)
            fig_risk_ambient = plot_risk_and_ambient(room_summary, weather, dark_mode=dark_mode)
            st.pyplot(fig_risk_ambient, width="stretch")

        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>🔋 What-If Thermal Holdover Projection (Matplotlib)</div>", unsafe_allow_html=True)
            fig_holdover = plot_holdover_simulation(sim, dark_mode=dark_mode)
            st.pyplot(fig_holdover, width="stretch")

        with st.container(border=True):
            st.markdown("<div class='cc-card-title'>🏥 Storage Unit Risk Summary Table</div>", unsafe_allow_html=True)
            if room_summary.empty:
                st.info("No valid room records to tabulate.")
            else:
                st.markdown(_render_room_table_html(room_summary), unsafe_allow_html=True)


if __name__ == "__main__":
    main()
