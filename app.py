"""ColdChain Integrity Monitor — Plotly Dash Application (CE-303 CEP)."""

from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

import dash_bootstrap_components as dbc
from dash import Dash, Input, Output, State, ctx, dcc, html, no_update

from src.analytics import STORAGE_PROFILES, analyze_cooling_logs, simulate_thermal_holdover
from src.data_cleaning import load_and_clean_csv
from src.plotting import plot_holdover_simulation, plot_risk_and_ambient, plot_telemetry_timeline
from src.reporting import build_clean_csv_string, build_text_report
from src.weather_client import PAKISTANI_CITIES, fetch_city_weather

DEFAULT_CSV_PATH = Path(__file__).resolve().parent / "data" / "cooling_logs.csv"
USER_GUIDE_PATH = Path(__file__).resolve().parent / "USER_GUIDE.md"


def _read_user_guide_markdown() -> str:
    """Load the simple-English user manual from USER_GUIDE.md."""
    try:
        if USER_GUIDE_PATH.exists():
            return USER_GUIDE_PATH.read_text(encoding="utf-8")
    except OSError:
        pass
    return "User guide file (`USER_GUIDE.md`) not found."

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.FLATLY],
    title="ColdChain Integrity Monitor | CE-303",
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)
server = app.server


def _load_source_dataframe(raw_store: dict[str, Any] | None):
    """Load and clean either uploaded CSV content or the default repository dataset."""
    if raw_store and raw_store.get("csv_bytes_b64"):
        raw_bytes = base64.b64decode(raw_store["csv_bytes_b64"])
        df, audit = load_and_clean_csv(raw_bytes)
        source_name = raw_store.get("filename", "Uploaded CSV")
        return df, audit, source_name

    df, audit = load_and_clean_csv(DEFAULT_CSV_PATH)
    return df, audit, "data/cooling_logs.csv (Default)"


def _kpi_card(title: str, value_id: str, sub_id: str, accent: str = "primary") -> dbc.Card:
    """Create a uniform KPI summary card."""
    return dbc.Card(
        dbc.CardBody(
            [
                html.Div(title, className="text-muted small fw-semibold text-uppercase"),
                html.H3(id=value_id, className=f"fw-bold text-{accent} mb-1 mt-1"),
                html.Div(id=sub_id, className="small text-secondary"),
            ]
        ),
        className="shadow-sm h-100 cc-card",
    )


app.layout = dbc.Container(
    [
        dcc.Store(id="raw-csv-store", data=None),
        dcc.Store(id="theme-store", data="light", storage_type="local"),
        html.Div(id="theme-sync-sink", style={"display": "none"}),
        dcc.Download(id="download-clean-csv"),
        dcc.Download(id="download-summary-txt"),
        dbc.Modal(
            [
                dbc.ModalHeader(dbc.ModalTitle("📘 ColdChain Monitor — Simple User Guide")),
                dbc.ModalBody(dcc.Markdown(id="user-guide-markdown", children=_read_user_guide_markdown())),
                dbc.ModalFooter(
                    dbc.Button("Close", id="btn-close-guide", color="primary", size="sm")
                ),
            ],
            id="user-guide-modal",
            size="xl",
            scrollable=True,
            is_open=False,
        ),
        # Header
        dbc.Row(
            dbc.Col(
                dbc.Card(
                    dbc.CardBody(
                        dbc.Row(
                            [
                                dbc.Col(
                                    [
                                        html.H2(
                                            "❄️ ColdChain Integrity Monitor",
                                            className="fw-bold mb-1 text-white",
                                        ),
                                        html.Div(
                                            "CE-303 Complex Engineering Problem • Cold-Storage & Medicine Fridge Cooling Guard",
                                            className="text-light opacity-75 small",
                                        ),
                                    ],
                                    md=7,
                                ),
                                dbc.Col(
                                    html.Div(
                                        [
                                            html.Div(
                                                [
                                                    dbc.Button(
                                                        "☀️ / 🌙 Dark",
                                                        id="btn-theme-toggle",
                                                        color="light",
                                                        size="sm",
                                                        className="me-2 fw-semibold",
                                                        title="Switch between Light Mode (Sun) and Dark Mode (Moon)",
                                                    ),
                                                    dbc.Button(
                                                        "❓ User Guide",
                                                        id="btn-open-guide",
                                                        color="light",
                                                        outline=True,
                                                        size="sm",
                                                        className="fw-semibold",
                                                    ),
                                                ],
                                                className="d-inline-flex align-items-center me-md-2 mb-2 mb-md-0",
                                            ),
                                            html.Div(id="header-weather-badge", className="d-inline-block"),
                                        ],
                                        className="d-flex flex-wrap justify-content-md-end align-items-center mt-2 mt-md-0",
                                    ),
                                    md=5,
                                ),
                            ],
                            align="center",
                        )
                    ),
                    color="primary",
                    className="shadow-sm border-0 mb-3 mt-3",
                ),
                width=12,
            )
        ),
        # Must-Have Control (a) Data Health Box & (c) Custom CSV Upload / Summary Download
        dbc.Row(
            [
                dbc.Col(
                    dbc.Card(
                        [
                            dbc.CardHeader("🩺 Data Health Box (Regex + Pandas + API Status)", className="fw-bold cc-card-header"),
                            dbc.CardBody(id="data-health-body"),
                        ],
                        className="shadow-sm h-100 cc-card",
                    ),
                    lg=7,
                    className="mb-3",
                ),
                dbc.Col(
                    dbc.Card(
                        [
                            dbc.CardHeader("📂 Custom CSV Test Upload & Report Export", className="fw-bold cc-card-header"),
                            dbc.CardBody(
                                [
                                    dcc.Upload(
                                        id="upload-csv",
                                        children=html.Div(
                                            [
                                                "Drag & drop a test CSV file or ",
                                                html.B("Click to Browse", className="text-primary"),
                                            ]
                                        ),
                                        className="cc-upload-box",
                                        multiple=False,
                                    ),
                                    html.Div(id="upload-feedback", className="small mt-2"),
                                    dbc.Row(
                                        [
                                            dbc.Col(
                                                dbc.Button(
                                                    "Download Clean CSV",
                                                    id="btn-download-csv",
                                                    color="success",
                                                    size="sm",
                                                    className="w-100",
                                                ),
                                                sm=4,
                                                className="mt-2",
                                            ),
                                            dbc.Col(
                                                dbc.Button(
                                                    "Download Summary (.txt)",
                                                    id="btn-download-txt",
                                                    color="info",
                                                    size="sm",
                                                    className="w-100 text-white",
                                                ),
                                                sm=4,
                                                className="mt-2",
                                            ),
                                            dbc.Col(
                                                dbc.Button(
                                                    "Reset Default CSV",
                                                    id="btn-reset-csv",
                                                    color="secondary",
                                                    outline=True,
                                                    size="sm",
                                                    className="w-100",
                                                ),
                                                sm=4,
                                                className="mt-2",
                                            ),
                                        ]
                                    ),
                                ]
                            ),
                        ],
                        className="shadow-sm h-100 cc-card",
                    ),
                    lg=5,
                    className="mb-3",
                ),
            ]
        ),
        # KPI Cards Row
        dbc.Row(
            [
                dbc.Col(_kpi_card("Overall Spoilage Risk", "kpi-risk-val", "kpi-risk-sub", "danger"), sm=6, lg=3, className="mb-3"),
                dbc.Col(_kpi_card("Total Excursion Time", "kpi-exc-val", "kpi-exc-sub", "warning"), sm=6, lg=3, className="mb-3"),
                dbc.Col(_kpi_card("Chamber Temperature", "kpi-temp-val", "kpi-temp-sub", "primary"), sm=6, lg=3, className="mb-3"),
                dbc.Col(_kpi_card("Outages & Door Events", "kpi-ops-val", "kpi-ops-sub", "info"), sm=6, lg=3, className="mb-3"),
            ]
        ),
        # Main Controls + Matplotlib Charts
        dbc.Row(
            [
                # Left Control Panel
                dbc.Col(
                    [
                        # Profile, Thresholds & Weather Card
                        dbc.Card(
                            [
                                dbc.CardHeader("⚙️ Cold-Storage Profile & Live Weather", className="fw-bold cc-card-header"),
                                dbc.CardBody(
                                    [
                                        dbc.Label("Storage Preset", className="fw-semibold small"),
                                        dcc.Dropdown(
                                            id="profile-dropdown",
                                            options=[{"label": k, "value": k} for k in STORAGE_PROFILES],
                                            value="Vaccines (2–8 °C)",
                                            clearable=False,
                                            className="mb-3",
                                        ),
                                        dbc.Label("Min Safe Temp (°C)", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="min-temp-slider",
                                            min=-30,
                                            max=15,
                                            step=0.5,
                                            value=2.0,
                                            marks={-30: "-30", -20: "-20", -10: "-10", 0: "0", 2: "2", 8: "8", 15: "15"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(className="mb-3"),
                                        dbc.Label("Max Safe Temp (°C)", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="max-temp-slider",
                                            min=-25,
                                            max=25,
                                            step=0.5,
                                            value=8.0,
                                            marks={-25: "-25", -17: "-17", 0: "0", 4: "4", 8: "8", 15: "15", 25: "25"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(className="mb-3"),
                                        dbc.Label("Filter Storage Units", className="fw-semibold small"),
                                        dcc.Dropdown(
                                            id="room-filter-dropdown",
                                            multi=True,
                                            placeholder="All valid units",
                                            className="mb-3",
                                        ),
                                        dbc.Label("Pakistani City (Open-Meteo API)", className="fw-semibold small"),
                                        dcc.Dropdown(
                                            id="city-dropdown",
                                            options=[{"label": c, "value": c} for c in PAKISTANI_CITIES],
                                            value="Bahawalpur",
                                            clearable=False,
                                            className="mb-2",
                                        ),
                                        dbc.Switch(
                                            id="offline-toggle",
                                            label="Simulate Offline Mode (Use Local Cache)",
                                            value=False,
                                            className="mt-2",
                                        ),
                                    ]
                                ),
                            ],
                            className="shadow-sm mb-3 cc-card",
                        ),
                        # Must-Have Control (b): "What-If" Holdover Decision Calculator
                        dbc.Card(
                            [
                                dbc.CardHeader("🧮 What-If Thermal Holdover Calculator", className="fw-bold cc-card-header"),
                                dbc.CardBody(
                                    [
                                        dbc.Switch(
                                            id="use-live-ambient-switch",
                                            label="Use Live/Cached City Ambient Temp",
                                            value=True,
                                            className="mb-2",
                                        ),
                                        dbc.Label("Manual Ambient Override (°C)", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="manual-ambient-slider",
                                            min=10,
                                            max=50,
                                            step=1,
                                            value=38,
                                            marks={10: "10°C", 25: "25°C", 38: "38°C", 50: "50°C"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(className="mb-3"),
                                        dbc.Label("Power Outage Duration (Hours)", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="outage-hours-slider",
                                            min=1,
                                            max=24,
                                            step=0.5,
                                            value=8.0,
                                            marks={1: "1h", 6: "6h", 12: "12h", 18: "18h", 24: "24h"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(className="mb-3"),
                                        dbc.Label("Insulation R-Value Upgrade (Multiplier)", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="insulation-slider",
                                            min=1.0,
                                            max=3.0,
                                            step=0.1,
                                            value=1.6,
                                            marks={1.0: "1.0x", 1.5: "1.5x", 2.0: "2.0x", 2.5: "2.5x", 3.0: "3.0x"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(className="mb-3"),
                                        dbc.Label("Battery / PCM Backup Holdover (Hours)", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="backup-hours-slider",
                                            min=0,
                                            max=12,
                                            step=0.5,
                                            value=3.0,
                                            marks={0: "0h", 3: "3h", 6: "6h", 9: "9h", 12: "12h"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(className="mb-3"),
                                        dbc.Label("Door Openings / Hour During Outage", className="fw-semibold small"),
                                        dcc.Slider(
                                            id="doors-rate-slider",
                                            min=0,
                                            max=4,
                                            step=0.25,
                                            value=0.5,
                                            marks={0: "0", 1: "1", 2: "2", 3: "3", 4: "4"},
                                            tooltip={"placement": "bottom", "always_visible": True},
                                        ),
                                        html.Div(id="whatif-summary-box", className="mt-3"),
                                    ]
                                ),
                            ],
                            className="shadow-sm mb-3 cc-card",
                        ),
                    ],
                    lg=4,
                ),
                # Right Charts & Room Breakdown Column
                dbc.Col(
                    [
                        dbc.Card(
                            [
                                dbc.CardHeader("📈 Telemetry Timeline & Threshold Excursions (Matplotlib)", className="fw-bold cc-card-header"),
                                dbc.CardBody(html.Img(id="chart-telemetry", style={"width": "100%", "height": "auto"})),
                            ],
                            className="shadow-sm mb-3 cc-card",
                        ),
                        dbc.Card(
                            [
                                dbc.CardHeader("📊 Spoilage Risk Breakdown & Ambient Forecast (Matplotlib)", className="fw-bold cc-card-header"),
                                dbc.CardBody(html.Img(id="chart-risk-ambient", style={"width": "100%", "height": "auto"})),
                            ],
                            className="shadow-sm mb-3 cc-card",
                        ),
                        dbc.Card(
                            [
                                dbc.CardHeader("🔋 What-If Thermal Holdover Projection (Matplotlib)", className="fw-bold cc-card-header"),
                                dbc.CardBody(html.Img(id="chart-holdover", style={"width": "100%", "height": "auto"})),
                            ],
                            className="shadow-sm mb-3 cc-card",
                        ),
                        dbc.Card(
                            [
                                dbc.CardHeader("🏥 Storage Unit Risk Summary Table", className="fw-bold cc-card-header"),
                                dbc.CardBody(id="room-summary-table"),
                            ],
                            className="shadow-sm mb-3 cc-card",
                        ),
                    ],
                    lg=8,
                ),
            ]
        ),
    ],
    fluid=True,
    className="cc-page-container",
)


app.clientside_callback(
    """
    function(theme) {
        const mode = (theme === "dark") ? "dark" : "light";
        document.documentElement.setAttribute("data-bs-theme", mode);
        return mode;
    }
    """,
    Output("theme-sync-sink", "children"),
    Input("theme-store", "data"),
)


@app.callback(
    Output("theme-store", "data"),
    Output("btn-theme-toggle", "children"),
    Output("btn-theme-toggle", "color"),
    Input("btn-theme-toggle", "n_clicks"),
    State("theme-store", "data"),
)
def toggle_theme(n_clicks: int | None, current_theme: str | None):
    """Toggle between Light Mode (Sun) and Dark Mode (Moon)."""
    theme = current_theme if current_theme in ("light", "dark") else "light"
    if n_clicks:
        theme = "dark" if theme == "light" else "light"

    if theme == "dark":
        return "dark", "☀️ / 🌙 Light", "dark"
    return "light", "☀️ / 🌙 Dark", "light"


@app.callback(
    Output("user-guide-modal", "is_open"),
    Output("user-guide-markdown", "children"),
    Input("btn-open-guide", "n_clicks"),
    Input("btn-close-guide", "n_clicks"),
    State("user-guide-modal", "is_open"),
    prevent_initial_call=True,
)
def toggle_user_guide(_open_clicks, _close_clicks, is_open: bool):
    """Open or close the simple-English User Guide modal and refresh USER_GUIDE.md."""
    if ctx.triggered_id == "btn-open-guide":
        return True, _read_user_guide_markdown()
    if ctx.triggered_id == "btn-close-guide":
        return False, no_update
    return bool(is_open), no_update


@app.callback(
    Output("raw-csv-store", "data"),
    Output("upload-feedback", "children"),
    Input("upload-csv", "contents"),
    Input("btn-reset-csv", "n_clicks"),
    State("upload-csv", "filename"),
    prevent_initial_call=True,
)
def handle_csv_upload(contents: str | None, _reset_clicks: int | None, filename: str | None):
    """Handle custom CSV upload or reset to the default repository dataset."""
    trigger = ctx.triggered_id
    if trigger == "btn-reset-csv":
        return None, dbc.Badge("Reverted to default cooling_logs.csv", color="secondary")

    if not contents or "," not in contents:
        return no_update, dbc.Alert("Invalid file payload.", color="danger", className="py-1 px-2 mb-0")

    try:
        _, b64_content = contents.split(",", 1)
        return (
            {"filename": filename or "custom_upload.csv", "csv_bytes_b64": b64_content},
            dbc.Badge(f"Loaded: {filename or 'custom_upload.csv'}", color="primary"),
        )
    except Exception as exc:  # noqa: BLE001
        return no_update, dbc.Alert(f"Upload error: {exc}", color="danger", className="py-1 px-2 mb-0")


@app.callback(
    Output("min-temp-slider", "value"),
    Output("max-temp-slider", "value"),
    Input("profile-dropdown", "value"),
    prevent_initial_call=True,
)
def sync_profile_thresholds(profile_name: str):
    """Update safe min/max sliders when the user selects a storage preset."""
    preset = STORAGE_PROFILES.get(profile_name, STORAGE_PROFILES["Vaccines (2–8 °C)"])
    return preset["min_temp"], preset["max_temp"]


@app.callback(
    Output("room-filter-dropdown", "options"),
    Output("room-filter-dropdown", "value"),
    Input("raw-csv-store", "data"),
)
def sync_room_options(raw_store: dict[str, Any] | None):
    """Populate available valid room IDs whenever the active CSV changes."""
    df, _, _ = _load_source_dataframe(raw_store)
    if df.empty:
        return [], []
    rooms = sorted(df["room_id"].unique().tolist())
    return [{"label": r, "value": r} for r in rooms], rooms


@app.callback(
    Output("header-weather-badge", "children"),
    Output("data-health-body", "children"),
    Output("kpi-risk-val", "children"),
    Output("kpi-risk-sub", "children"),
    Output("kpi-exc-val", "children"),
    Output("kpi-exc-sub", "children"),
    Output("kpi-temp-val", "children"),
    Output("kpi-temp-sub", "children"),
    Output("kpi-ops-val", "children"),
    Output("kpi-ops-sub", "children"),
    Output("whatif-summary-box", "children"),
    Output("chart-telemetry", "src"),
    Output("chart-risk-ambient", "src"),
    Output("chart-holdover", "src"),
    Output("room-summary-table", "children"),
    Input("raw-csv-store", "data"),
    Input("profile-dropdown", "value"),
    Input("min-temp-slider", "value"),
    Input("max-temp-slider", "value"),
    Input("room-filter-dropdown", "value"),
    Input("city-dropdown", "value"),
    Input("offline-toggle", "value"),
    Input("use-live-ambient-switch", "value"),
    Input("manual-ambient-slider", "value"),
    Input("outage-hours-slider", "value"),
    Input("insulation-slider", "value"),
    Input("backup-hours-slider", "value"),
    Input("doors-rate-slider", "value"),
    Input("theme-store", "data"),
)
def update_dashboard(
    raw_store,
    profile_name,
    min_temp,
    max_temp,
    selected_rooms,
    city,
    force_offline,
    use_live_ambient,
    manual_ambient,
    outage_hours,
    insulation_mult,
    backup_hours,
    doors_rate,
    theme_mode,
):
    """Run cleaning, Open-Meteo weather fetch, NumPy analytics, What-If simulation, and Matplotlib plots."""
    min_t = float(min_temp if min_temp is not None else 2.0)
    max_t = float(max_temp if max_temp is not None else 8.0)
    if min_t >= max_t:
        max_t = min_t + 0.5

    weather = fetch_city_weather(city=city or "Bahawalpur", force_offline=bool(force_offline))
    df, audit, source_name = _load_source_dataframe(raw_store)

    # Filter rooms if user selected specific units
    active_df = df.copy()
    if selected_rooms and not active_df.empty:
        filtered = active_df[active_df["room_id"].isin(selected_rooms)]
        if not filtered.empty:
            active_df = filtered

    analysis = analyze_cooling_logs(active_df, min_temp=min_t, max_temp=max_t)
    overall = analysis["overall"]
    room_summary = analysis["room_summary"]
    enriched_df = analysis["enriched_df"]

    # Determine initial temp & ambient temp for What-If simulation
    preset_t0 = STORAGE_PROFILES.get(profile_name, {}).get("default_t0", (min_t + max_t) / 2.0)
    initial_temp = float(overall["mean_temp_c"]) if not active_df.empty and min_t <= overall["mean_temp_c"] <= max_t else float(preset_t0)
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

    # Header weather badge
    badge_color = "success" if weather.get("is_live") else "warning"
    header_badge = html.Div(
        [
            dbc.Badge(
                f"{weather['source']} • {weather['city']}: {weather['current_temp_c']} °C ({weather['current_humidity_pct']}% RH)",
                color=badge_color,
                className="p-2 fs-6",
            ),
        ]
    )

    # Data Health Box
    health_items = [
        dbc.Row(
            [
                dbc.Col(html.Div([html.Small("Active File: ", className="text-muted"), html.Strong(source_name)]), md=6),
                dbc.Col(
                    html.Div(
                        [
                            html.Small("Weather Feed: ", className="text-muted"),
                            dbc.Badge(weather["source"], color=badge_color, className="me-1"),
                            html.Small(weather.get("note", ""), className="text-muted"),
                        ]
                    ),
                    md=6,
                ),
            ],
            className="mb-2",
        ),
        dbc.Row(
            [
                dbc.Col(dbc.Badge(f"Loaded: {audit['total_rows']} rows", color="dark", className="w-100 py-2"), xs=6, sm=4, md=2, className="mb-1"),
                dbc.Col(dbc.Badge(f"Clean: {audit['clean_rows']}", color="success", className="w-100 py-2"), xs=6, sm=4, md=2, className="mb-1"),
                dbc.Col(dbc.Badge(f"Regex Rejected: {audit['regex_rejected']}", color="danger", className="w-100 py-2"), xs=6, sm=4, md=2, className="mb-1"),
                dbc.Col(dbc.Badge(f"Duplicates: {audit['duplicates_removed']}", color="warning", className="w-100 py-2 text-dark"), xs=6, sm=4, md=2, className="mb-1"),
                dbc.Col(dbc.Badge(f"Spikes: {audit['spikes_filtered']}", color="info", className="w-100 py-2 text-dark"), xs=6, sm=4, md=2, className="mb-1"),
                dbc.Col(dbc.Badge(f"Repaired NaNs: {audit['missing_fixed']}", color="secondary", className="w-100 py-2"), xs=6, sm=4, md=2, className="mb-1"),
            ]
        ),
    ]
    if audit.get("error"):
        health_items.append(dbc.Alert(f"CSV Warning: {audit['error']}", color="danger", className="mt-2 mb-0 py-2"))
    data_health_body = html.Div(health_items)

    # KPI Values
    risk_val = f"{overall['overall_risk_score']:.1f} / 100"
    risk_sub = dbc.Badge(overall["risk_label"], color=overall["risk_color"])
    exc_val = f"{overall['total_excursion_minutes']:.0f} min"
    exc_sub = f"Heat: {overall['heat_excursions']} pts • Freeze: {overall['freeze_excursions']} pts"
    temp_val = f"{overall['mean_temp_c']:.1f} °C"
    temp_sub = f"Range: {overall['min_temp_c']:.1f} to {overall['max_temp_c']:.1f} °C (Limit {min_t:.1f}–{max_t:.1f})"
    ops_val = f"{overall['compressor_off_minutes']:.0f}m / {overall['total_door_opens']}"
    ops_sub = "Compressor OFF mins / Door events"

    # What-If summary box
    base_b = f"{sim['baseline_breach_hr']:.1f} h" if sim["baseline_breach_hr"] is not None else "No breach"
    upg_b = f"{sim['upgraded_breach_hr']:.1f} h" if sim["upgraded_breach_hr"] is not None else "No breach"
    alert_color = "success" if "PASS" in sim["advice"] or "minimal" in sim["advice"] else "danger"
    whatif_box = html.Div(
        [
            dbc.Row(
                [
                    dbc.Col(html.Div([html.Small("Baseline Breach", className="text-muted d-block"), html.Strong(base_b)]), width=4),
                    dbc.Col(html.Div([html.Small("Upgraded Breach", className="text-muted d-block"), html.Strong(upg_b)]), width=4),
                    dbc.Col(
                        html.Div([html.Small("Holdover Gain", className="text-muted d-block"), html.Strong(f"+{sim['holdover_gain_hr']:.1f} h")]),
                        width=4,
                    ),
                ],
                className="text-center rounded py-2 mb-2 cc-subbox",
            ),
            dbc.Alert(sim["advice"], color=alert_color, className="mb-0 py-2 small"),
        ]
    )

    # Matplotlib Charts (theme-aware)
    dark_mode = theme_mode == "dark"
    img_telemetry = plot_telemetry_timeline(
        enriched_df,
        min_temp=min_t,
        max_temp=max_t,
        selected_rooms=selected_rooms,
        dark_mode=dark_mode,
    )
    img_risk_ambient = plot_risk_and_ambient(room_summary, weather, dark_mode=dark_mode)
    img_holdover = plot_holdover_simulation(sim, dark_mode=dark_mode)

    # Room Summary Table
    if room_summary.empty:
        table_node = dbc.Alert("No valid room records to tabulate.", color="secondary", className="mb-0")
    else:
        header = html.Thead(
            html.Tr(
                [
                    html.Th("Unit"),
                    html.Th("Readings"),
                    html.Th("Avg (°C)"),
                    html.Th("Min / Max (°C)"),
                    html.Th("Excursion (min)"),
                    html.Th("Doors"),
                    html.Th("Risk Score"),
                    html.Th("Status"),
                ]
            )
        )
        rows_ui = [
            html.Tr(
                [
                    html.Td(html.Strong(row["room_id"])),
                    html.Td(int(row["readings"])),
                    html.Td(f"{row['avg_temp_c']:.2f}"),
                    html.Td(f"{row['min_temp_c']:.1f} / {row['max_temp_c']:.1f}"),
                    html.Td(f"{row['excursion_minutes']:.0f}"),
                    html.Td(int(row["door_opens"])),
                    html.Td(f"{row['risk_score']:.1f}"),
                    html.Td(dbc.Badge(row["status"], color=row["status_color"])),
                ]
            )
            for _, row in room_summary.iterrows()
        ]
        table_node = dbc.Table([header, html.Tbody(rows_ui)], bordered=True, hover=True, responsive=True, size="sm", className="mb-0")

    return (
        header_badge,
        data_health_body,
        risk_val,
        risk_sub,
        exc_val,
        exc_sub,
        temp_val,
        temp_sub,
        ops_val,
        ops_sub,
        whatif_box,
        img_telemetry,
        img_risk_ambient,
        img_holdover,
        table_node,
    )


@app.callback(
    Output("download-clean-csv", "data"),
    Input("btn-download-csv", "n_clicks"),
    State("raw-csv-store", "data"),
    prevent_initial_call=True,
)
def export_clean_csv(_n_clicks: int, raw_store: dict[str, Any] | None):
    """Download the Regex + Pandas cleaned dataset as CSV."""
    df, _, _ = _load_source_dataframe(raw_store)
    csv_text = build_clean_csv_string(df)
    return {"content": csv_text, "filename": "cleaned_cooling_logs.csv"}


@app.callback(
    Output("download-summary-txt", "data"),
    Input("btn-download-txt", "n_clicks"),
    State("raw-csv-store", "data"),
    State("profile-dropdown", "value"),
    State("min-temp-slider", "value"),
    State("max-temp-slider", "value"),
    State("city-dropdown", "value"),
    State("offline-toggle", "value"),
    State("use-live-ambient-switch", "value"),
    State("manual-ambient-slider", "value"),
    State("outage-hours-slider", "value"),
    State("insulation-slider", "value"),
    State("backup-hours-slider", "value"),
    State("doors-rate-slider", "value"),
    prevent_initial_call=True,
)
def export_summary_report(
    _n_clicks,
    raw_store,
    profile_name,
    min_temp,
    max_temp,
    city,
    force_offline,
    use_live_ambient,
    manual_ambient,
    outage_hours,
    insulation_mult,
    backup_hours,
    doors_rate,
):
    """Download a plain-text cold-chain integrity and What-If engineering report."""
    min_t = float(min_temp if min_temp is not None else 2.0)
    max_t = float(max_temp if max_temp is not None else 8.0)
    if min_t >= max_t:
        max_t = min_t + 0.5

    df, audit, _ = _load_source_dataframe(raw_store)
    weather = fetch_city_weather(city=city or "Bahawalpur", force_offline=bool(force_offline))
    analysis = analyze_cooling_logs(df, min_temp=min_t, max_temp=max_t)
    overall = analysis["overall"]

    preset_t0 = STORAGE_PROFILES.get(profile_name, {}).get("default_t0", (min_t + max_t) / 2.0)
    initial_temp = float(overall["mean_temp_c"]) if not df.empty and min_t <= overall["mean_temp_c"] <= max_t else float(preset_t0)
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

    report_text = build_text_report(
        audit=audit,
        analysis=analysis,
        weather_data=weather,
        sim_result=sim,
        profile_name=profile_name or "Custom",
        min_temp=min_t,
        max_temp=max_t,
    )
    return {"content": report_text, "filename": "coldchain_integrity_report.txt"}


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8050))
    app.run(host="0.0.0.0", port=port, debug=False)
