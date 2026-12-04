---
title: ColdChain Integrity Monitor
emoji: ❄️
colorFrom: blue
colorTo: indigo
sdk: docker
pinned: false
---

# ❄️ ColdChain Integrity Monitor (CE-303 CEP)

Real-time Python analytics and decision-support dashboard for **Cold-Storage & Medicine Fridge Cooling Guard** built with **Plotly Dash**, **Pandas**, **NumPy**, **Matplotlib**, and the **Open-Meteo Weather API**.

## Features
- **Live Public Weather API + Offline Cache (`src/weather_client.py`)**: Fetches live temperature and humidity for Pakistani cities (Bahawalpur, Lahore, Karachi, Islamabad, Multan) from Open-Meteo and automatically falls back to `data/weather_cache.json` inside `try/except` blocks when offline.
- **Regex & Pandas Data Cleaning (`src/data_cleaning.py`)**: Validates `room_id` and ISO `timestamp` formats using Python `re`, removes duplicate logs, filters extreme physical sensor spikes (e.g. `99.9 °C`), and repairs short missing gaps.
- **Data Health Box**: Displays raw rows loaded, clean rows retained, Regex rejections, duplicates removed, spikes filtered, repaired NaNs, and live vs. offline API status.
- **NumPy Risk Scoring & "What-If" Holdover Simulator (`src/analytics.py`)**: Computes per-unit Spoilage Risk Scores (`0–100`) and simulates power-outage thermal holdover using Newton's Law of Cooling across adjustable insulation multipliers, battery/PCM backup hours, door-opening rates, and ambient temperatures.
- **Matplotlib Engineering Charts (`src/plotting.py`)**: Thread-safe subplots with safe threshold bands, moving averages, excursion markers, spoilage risk rankings, and holdover curves—adapting automatically to Light & Dark mode.
- **Light & Dark Mode (`☀️ / 🌙`) + Simple User Guide**: One-click theme toggle button with Sun/Moon icon (`assets/theme.css`) and an in-app **❓ User Guide** popup backed by `USER_GUIDE.md` (plus `USER_GUIDE.ipynb` Jupyter Notebook edition).
- **Custom CSV Upload & Report Export (`src/reporting.py`)**: Upload any test CSV file live and export cleaned `.csv` logs or a `.txt` engineering summary report.

## Project Structure
```text
ColdChain-Integrity-Monitor/
├── app.py                   # Plotly Dash dashboard, theme toggle, Help modal & callbacks
├── USER_GUIDE.md            # Simple-English user manual (powers in-app User Guide popup)
├── USER_GUIDE.ipynb         # Editable Jupyter Notebook Markdown edition of the User Guide
├── requirements.txt         # Python dependencies
├── Dockerfile               # Hugging Face Spaces Docker deployment (port 7860)
├── assets/
│   └── theme.css            # Light & Dark mode styling (offline-ready)
├── data/
│   └── cooling_logs.csv     # 400+ row messy multi-room cold-chain dataset
├── src/
│   ├── weather_client.py    # Open-Meteo client + local JSON cache fallback
│   ├── data_cleaning.py     # Regex + Pandas validation and cleaning audit
│   ├── analytics.py         # NumPy spoilage risk & Newton's cooling holdover
│   ├── plotting.py          # Thread-safe Matplotlib chart generators
│   └── reporting.py         # Clean CSV & plain-text summary exporters
└── tests/
    └── test_pipeline.py     # Unit and edge-case tests
```

## Run Locally
```bash
pip install -r requirements.txt
python app.py
```
Then open `http://127.0.0.1:8050` in your browser.

## Run Tests
```bash
python -m unittest discover -s tests -v
```

## Deploy to Hugging Face Spaces
1. Create a new **Space** on Hugging Face with SDK set to **Docker**.
2. Connect your GitHub repository (the included `Dockerfile` and YAML frontmatter above expose `app:server` via `gunicorn` on port `7860`).
