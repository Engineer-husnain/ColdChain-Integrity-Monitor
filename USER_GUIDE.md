# 📘 ColdChain Integrity Monitor — Easy User Guide

Welcome! This guide is written in **simple, everyday English** so anyone—even with no computer or engineering background—can use this app easily.

---

## 1. What Does This App Do?
Think of this app as a **smart guard for medicine fridges and cold rooms**.

Vaccines, insulin, and fresh fruits spoil if their fridge gets **too warm** or **too cold** (for example, during a power cut or when the door is left open too long).  
This app helps you:
1. **Check fridge temperature records** and automatically clean out sensor mistakes or blank entries.
2. **See live outside weather** for cities in Pakistan (so you know how hot it is outside the fridge).
3. **Spot danger early** using a simple **0 to 100 Risk Score** (Green = Safe, Yellow = Check Soon, Red = Danger).
4. **Test "What-If" power cuts** using sliders to see how extra insulation, backup batteries, or keeping the door closed protects your medicines.

---

## 2. How to Open the App
1. Open the project folder on your computer.
2. Run this command in the terminal:
   ```bash
   python app.py
   ```
3. Open your web browser (Chrome, Edge, etc.) and go to:
   `http://127.0.0.1:8050`
   *(If you are using the online link on Hugging Face Spaces, just open that web link directly—nothing to install!)*

---

## 3. Top Header Bar (Theme & Help Buttons)

At the very top of the page, you will see three helpful items on the right:

- **☀️ / 🌙 Dark / Light Button:**  
  - Notice the **small Sun (☀️) and Moon (🌙)** inside this button.
  - Click it anytime to switch between **Light Mode** (bright white background, best in daylight) and **Dark Mode** (dark background, softer on your eyes at night).
  - Both the screen **and all charts** change colors automatically, and the app remembers your choice!
- **❓ User Guide Button:**  
  - Click this anytime to open this easy guide right inside the app.
- **Green / Yellow Weather Pill:**  
  - Shows the city name, outside temperature, and humidity.
  - **Green (`Live Open-Meteo API`)** = Connected to live internet weather.
  - **Yellow (`Offline Cache`)** = Internet is off (or offline test mode is on), so the app is safely using saved backup weather.

---

## 4. The Data Health Box (Top Left)
Real fridge sensor files often have mistakes (blank spaces, repeated lines, or crazy numbers like `99.9 °C`). This box checks your file automatically before showing any charts:

- **Loaded:** How many total rows were in the file.
- **Clean:** How many good, usable rows were kept.
- **Regex Rejected:** Rows thrown out because the fridge name or date/time was written in the wrong format.
- **Duplicates:** Repeated rows that were removed so they don't get counted twice.
- **Spikes:** Impossible sensor errors (like `99.9 °C` or `-99 °C`) that were removed.
- **Repaired NaNs:** Small blank gaps that the app safely filled in using nearby readings.

---

## 5. Uploading Your Own File & Downloading Reports (Top Right)

- **Upload Box (`Drag & drop a test CSV file or Click to Browse`):**  
  Click here to pick your own `.csv` temperature log from your computer. Even if your file has mistakes or missing columns, the app will **not crash**—it will either clean it or show a clear warning message.
- **Download Clean CSV (Green Button):**  
  Downloads a fresh, clean `.csv` file with all errors removed.
- **Download Summary (.txt) (Blue Button):**  
  Downloads a neat text report summarizing the risk score, danger periods, and power-outage advice—ready to share or print.
- **Reset Default CSV (Grey Button):**  
  Switches back to the built-in sample dataset (`data/cooling_logs.csv`).

---

## 6. The 4 Summary Cards (Middle Top)
These four boxes give you a quick 5-second health check:
1. **Overall Spoilage Risk:** A score from **0 to 100**.
   - **SAFE (Green):** Under 25 — Everything looks good.
   - **WARNING (Yellow):** 25 to 59 — Temperature drifted slightly; inspect the fridge.
   - **CRITICAL (Red):** 60 to 100 — Medicines/goods were exposed to unsafe heat or freezing!
2. **Total Excursion Time:** Total minutes the fridge spent outside the safe temperature range.
3. **Chamber Temperature:** Average temperature inside the fridge, plus the lowest and highest reading.
4. **Outages & Door Events:** Total minutes the cooling compressor was `OFF` / how many times the door was opened.

---

## 7. Left Side Controls — Every Dropdown, Switch & Slider Explained

### A. Cold-Storage Profile & Live Weather Box

1. **Storage Preset (Dropdown)**
   - **What it does:** Automatically sets safe temperature limits based on what you are storing:
     - `Vaccines (2–8 °C)` — Standard medicine & vaccine fridge.
     - `Fruit Cold-Store (0–4 °C)` — Fresh produce & fruit storage.
     - `Frozen (-20 °C)` — Deep freezer items.

2. **Min Safe Temp (°C) (Slider)**
   - **What it does:** Sets the **coldest** safe temperature allowed.
   - **Move Left:** Allows colder temperatures (for deep freezers).
   - **Move Right:** Raises the minimum limit (for example, `2 °C` so vaccines do not freeze).

3. **Max Safe Temp (°C) (Slider)**
   - **What it does:** Sets the **warmest** safe temperature allowed before spoilage starts.
   - **Move Left:** Makes the safety rule stricter (warns earlier).
   - **Move Right:** Allows warmer temperatures before triggering an alert.

4. **Filter Storage Units (Dropdown)**
   - **What it does:** Lets you view **all fridges together** or pick **one specific unit** (such as `FRIDGE_01` or `FREEZER_01`).
   - *Tip:* Try selecting only `FREEZER_01` together with the `Frozen (-20 °C)` preset to check just your freezer!

5. **Pakistani City (Dropdown)**
   - **What it does:** Picks which city's live outside weather is pulled from Open-Meteo (`Bahawalpur`, `Lahore`, `Karachi`, `Islamabad`, or `Multan`).

6. **Simulate Offline Mode (Switch)**
   - **What it does:** Lets you test how the app works **without internet**. Turn it ON to see the app safely switch to saved local weather (`Offline Cache`) without crashing.

---

### B. What-If Thermal Holdover Calculator (Power-Cut Simulator)
Use these sliders to ask: *"If electricity goes out today, how many hours will my fridge stay safe?"*

1. **Use Live/Cached City Ambient Temp (Switch)**
   - **ON:** Automatically uses the real outside temperature of your chosen Pakistani city.
   - **OFF:** Lets you test any custom hot or cold weather using the slider below.

2. **Manual Ambient Override (°C) (Slider)** *(used when the switch above is OFF)*
   - **Move Left:** Simulates cool weather (e.g., `15 °C` winter night — fridge warms up slowly).
   - **Move Right:** Simulates extreme summer heatwave (e.g., `45 °C` — fridge warms up very fast).

3. **Power Outage Duration (Hours) (Slider)**
   - **What it does:** Sets how long the electricity cut lasts (`1` to `24` hours).
   - **Move Right:** Tests longer load-shedding / power cuts.

4. **Insulation R-Value Upgrade (Multiplier) (Slider)**
   - **What it does:** Tests adding thicker fridge door seals or foam insulation (`1.0x` = normal fridge, `2.0x` = double insulation, `3.0x` = heavy-duty cold box).
   - **Move Right:** Slows down heat entering the fridge so it stays cold longer.

5. **Battery / PCM Backup Holdover (Hours) (Slider)**
   - **What it does:** Sets how many hours a **solar battery, UPS, or ice-pack (PCM) lining** keeps the fridge actively cooled after power fails (`0` to `12` hours).
   - **Move Right:** Delays warming during the outage.

6. **Door Openings / Hour During Outage (Slider)**
   - **What it does:** Sets how often staff open the fridge door during a power cut (`0` = keep door strictly shut, `4` = opened 4 times every hour).
   - **Move Right:** Lets warm outside air rush in, causing temperature to rise much faster!

- **What-If Result Box (Bottom of Left Panel):**
  - **Baseline Breach:** How many hours a normal fridge survives before crossing the danger line.
  - **Upgraded Breach:** How many hours your improved fridge survives.
  - **Holdover Gain:** Extra safe hours you gained (`+X.X h`).
  - **Green (`PASS`) / Red (`ALERT`) Box:** Plain advice telling you whether your fridge will survive the outage or needs more backup hours.

---

## 8. How to Read the Charts & Table (Right Side)

1. **Chart 1 — Telemetry Timeline & Threshold Excursions:**
   - **Green Shaded Band:** The safe temperature zone. Keep the lines inside this band!
   - **Red Dots:** Moments when temperature went outside the safe band.
   - **Orange Triangles (`▲`):** Moments when someone opened the fridge door.
   - **Bottom Panel:** Shows fridge humidity (%) and pink vertical shading whenever the compressor was `OFF`.

2. **Chart 2 — Spoilage Risk Breakdown & Ambient Forecast:**
   - **Left Bar Chart:** Compares every fridge's risk score side by side against the Yellow (`25`) and Red (`60`) lines.
   - **Right Line Chart:** Shows the 24-hour outside temperature for your selected city and highlights the hottest hour of the day.

3. **Chart 3 — What-If Thermal Holdover Projection:**
   - **Red Dashed Line:** Normal fridge warming up during a power cut.
   - **Blue Solid Line:** Your upgraded fridge (with better insulation / battery backup).
   - **Green Line:** Maximum safe temperature limit. Wherever a line crosses above the green line, spoilage begins.

4. **Storage Unit Risk Summary Table (Bottom):**
   - A simple table showing each fridge's reading count, average temperature, min/max temperatures, excursion minutes, door openings, risk score, and `SAFE` / `WARNING` / `CRITICAL` badge.

---

## 9. Quick Troubleshooting

- **I turned off Wi-Fi — will the app break?**  
  No! It automatically switches to `Offline Cache` and keeps running normally.
- **I uploaded a broken CSV file and got a red warning — what should I do?**  
  Make sure your CSV file has at least these 3 column names: `timestamp`, `room_id`, and `internal_temp_c`, or click **Reset Default CSV** to return to the sample data.
- **Why does `FREEZER_01` show `CRITICAL` when Vaccines (`2–8 °C`) is selected?**  
  Because `FREEZER_01` is at `-20 °C`! If you store vaccines inside a `-20 °C` freezer, they will freeze and spoil. To check the freezer properly, select `FREEZER_01` in **Filter Storage Units** and choose `Frozen (-20 °C)` in **Storage Preset**.

---

## 10. Note for Developers / Partners (How to Update This Guide)
Whenever you or your professor change a button name, add a new chart, or modify the layout:
1. Edit this file (`USER_GUIDE.md`)—the **❓ User Guide** popup inside the web app reads directly from `USER_GUIDE.md`, so the live app updates immediately!
2. If you want the Jupyter Notebook version (`USER_GUIDE.ipynb`) updated at the same time, run:
   ```powershell
   python -c "import nbformat as nbf; from pathlib import Path; md = Path('USER_GUIDE.md').read_text(encoding='utf-8'); nb = nbf.v4.new_notebook(cells=[nbf.v4.new_markdown_cell(s.strip()) for s in md.split('\n---\n') if s.strip()]); nbf.write(nb, 'USER_GUIDE.ipynb')"
   ```
