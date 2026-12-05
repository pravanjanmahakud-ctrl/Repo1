# Hora Trader

A desktop Vedic **Hora** timing assistant for the Indian share market (NSE/BSE, 09:15–15:30 IST).
Built with Python 3.11, PySide6 (Qt 6) and the Swiss Ephemeris. It runs on Windows, macOS and Linux.

> ⚠ **Traditional astrology for educational use. It is not financial advice.**
> The app shows this disclaimer at all times.

![Now tab](docs/now.png)
![Today tab](docs/today.png)

> **Also in this repo:** [`nse_swing/`](nse_swing/README.md), a separate Streamlit app for NSE swing-trade
> selection (market gate, scanner, risk engine, fundamentals/AI review, backtests). It has its own
> requirements and tests; see its README.

---

## Features

| Area | What you get |
|---|---|
| **Location** | Auto-detect by IP (ipapi.co → ipwho.is → ip-api.com), falling back to the OS location service (Qt Positioning: Windows Location / CoreLocation / GeoClue). You can override it with an offline city search (111 bundled cities) or an online OpenStreetMap search, or type latitude, longitude and timezone yourself. The timezone is found offline with `timezonefinder`. The default is `Asia/Kolkata`. |
| **Sunrise** | True sunrise and sunset (upper limb, standard refraction) from the Swiss Ephemeris built-in Moshier ephemeris. No ephemeris files and no internet are needed. `astral` is the fallback. |
| **Hora engine** | The Vedic day runs from sunrise to the next sunrise, so before sunrise the previous weekday's lord still rules. There are 12 unequal day horas and 12 unequal night horas. The first hora belongs to the weekday lord, then the Chaldean order runs (Sun → Venus → Mercury → Moon → Saturn → Jupiter → Mars). The maths is done in UTC, so it stays correct across DST changes. |
| **Now tab** | A large current-hora card (planet glyph, countdown ring, start and end times) and the next 3 horas. It also shows guidance (nature, do's and don'ts, sectors, market tone and bias), the Beeja or Gayatri mantra in Devanagari and transliteration, and a **chant timer** (mala counter with auto-pace and optional audio). |
| **Today tab** | The full 24-hora table with the market overlap highlighted, a green/amber/red market timeline, best and avoid windows, Dasha-lord sectors, and a date picker. **Export to CSV or PDF.** |
| **Dasha tab** | A saved birth profile, the sidereal chart (Lahiri, whole-sign houses), and the Moon nakshatra and pada. It shows the Vimshottari **Mahadasha, Antardasha and Pratyantardasha** with dates, and how each lord relates to the current hora lord (Same, Friend, Neutral or Enemy). It also shows each lord's house and dignity, and the **Hora–Dasha Harmony score (0–100)** with a breakdown. |
| **Sectors tab** | Edit the sector focus for each planet, including Rahu and Ketu, which are used only as Dasha lords. Rows are tagged with the current hora lord and your MD/AD/PD lords. |
| **Settings tab** | Location tools, notifications (tray message *N* minutes before each hora change, optionally only during market hours), the 12/24-hour clock, minimise-to-tray, market hours, and the guidance JSON tools (open, reload, reset). |
| **Live** | Refreshes every second. The tray icon changes to the ruling planet. |

---

## Windows: one-click install (easiest)

1. Download the code: **Code → Download ZIP** on GitHub, then extract it.
2. Double-click **`install_windows.bat`**.

The installer finds Python 3.11 (or installs it with `winget`), builds the app, installs it to
`%LOCALAPPDATA%\Programs\HoraTrader`, and adds **Hora Trader** shortcuts on the Desktop and in the Start Menu.
It doesn't need admin rights. To remove the app, double-click `uninstall_windows.bat`.

If Windows SmartScreen warns about the `.bat` file, click **More info → Run anyway**.

## Windows: manual setup and run

1. **Install Python 3.11 (64-bit)** from <https://www.python.org/downloads/windows/>.
   During setup, tick **"Add python.exe to PATH"** and keep the **py launcher**.
2. Open **Command Prompt** in the project folder (the one that has `run.py`).
3. Create a virtual environment and install the dependencies:

```bat
py -3.11 -m venv .venv
```

```bat
.venv\Scripts\activate
```

```bat
python -m pip install --upgrade pip
```

```bat
pip install -r requirements.txt
```

4. **Run the app:**

```bat
python run.py
```

(`python -m hora_trader` also works.)

5. **Run the tests** (optional):

```bat
pip install -r requirements-dev.txt
```

```bat
python -m pytest -q
```

### Build a Windows .exe (PyInstaller)

Run the build script. It creates `.venv`, installs everything, runs the tests and builds the app:

```bat
build_windows.bat
```

Or build it by hand inside the activated venv:

```bat
pyinstaller --noconfirm hora_trader.spec
```

The result is `dist\HoraTrader\HoraTrader.exe`. Copy the whole `dist\HoraTrader` folder anywhere you like, or zip it to share.

**Troubleshooting on Windows**

* *`pip` tries to compile pyswisseph and fails:* make sure you are on 64-bit Python **3.11**, which has prebuilt wheels. If it still compiles, install the "Microsoft C++ Build Tools" (Desktop development with C++) and try again.
* *No tray notifications:* check Windows **Settings ▸ System ▸ Notifications** and allow notifications for Python or HoraTrader. Also turn off Focus Assist during market hours.
* *"Use OS location service" does nothing:* turn on **Settings ▸ Privacy & security ▸ Location** and allow desktop apps to use it. IP detection and city search do not need this.
* *Timezone errors:* `tzdata` must be installed (it is in `requirements.txt`). Windows has no built-in IANA timezone database.

### macOS / Linux

```bash
python3.11 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt
```

```bash
python run.py
```

On Linux, Qt needs a few system libraries (for example `libegl1 libxkbcommon0 libfontconfig1`) and a Devanagari font such as `fonts-noto-core`.

---

## How the numbers are made

### Hora
```
day hora   = (sunset − sunrise) / 12
night hora = (next sunrise − sunset) / 12
hora 1     = weekday lord (Sun=Sunday, Moon=Monday, Mars, Mercury, Jupiter, Venus, Saturn=Saturday)
then       = Chaldean order: Sun → Venus → Mercury → Moon → Saturn → Jupiter → Mars → …
```
Hora 25 always comes out as the next weekday's lord. The unit tests check this.

### Vimshottari Dasha
The sidereal Moon (Lahiri ayanamsa) gives the nakshatra and its lord. The unfinished part of that nakshatra sets the balance of the first Mahadasha. Each Antardasha is MD years × AD years ÷ 120, in the Vimshottari order starting from the MD lord. Pratyantardashas are split the same way. The app uses a 365.25-day year.

### Relationships
These follow the natural friendship table from Parashara, read as "how the Dasha lord regards the hora lord". Rahu and Ketu follow the maxim *Shanivat Rahu, Kujavat Ketu*: Rahu acts like Saturn and Ketu like Mars.

### Hora–Dasha Harmony (0–100)
| Component | Max | Scoring |
|---|---|---|
| Dasha lords → hora lord | 60 | MD 50 %, AD 30 %, PD 20 %. Same = 1.0, Friend = 0.8, Neutral = 0.5, Enemy = 0.15 |
| Hora lord's natal dignity | 25 | Exalted 25, Moolatrikona 23, Own 21, Friend's sign 16, Neutral 12, Enemy's sign 7, Debilitated 3 |
| Hora lord's natal house | 15 | Kendra (1/4/7/10), trikona (5/9) or 11th = 15. 2nd = 11. 3rd = 8. 6/8/12 = 3 |

### Market timeline colours
`window score = harmony (or 55 without a profile) + tone` (supportive +10, neutral 0, cautious −12).
**Green ≥ 65, amber 45–64, red < 45.** The best windows are the green ones and the windows to avoid are the red ones.
Weekends are flagged as closed. **Exchange holidays are not modelled**, so check the NSE holiday calendar.

---

## State machines

Every event-driven workflow is an explicit, tested state machine. These are location detection, city search, hora alerts, the chant session, the window lifecycle and the Today-tab date mode.
Clock- and score-based states (market phase, window rating, tone, harmony band, profile status) are explicit enums.
See **[docs/state-machines.md](docs/state-machines.md)** for diagrams. That file is generated from the code with
`python -m hora_trader.machines --write`, and a test fails if it is out of date.

---

## Editing the guidance data

All planet guidance (nature, do's and don'ts, mantras, counts, sectors, market tone) lives in
`hora_trader/data/hora_guidance.json`. On first run, the app copies it to your data folder, and that copy is the one you edit:

| OS | Data folder |
|---|---|
| Windows | `%APPDATA%\HoraTrader\` |
| macOS | `~/Library/Application Support/HoraTrader/` |
| Linux | `~/.config/HoraTrader/` |

Open it from **Settings ▸ Open guidance JSON**, then press **Reload**. If the file has an error, the app falls back to the defaults instead of crashing. **Reset to defaults** restores the original file. You can edit sectors without touching JSON in the **Sectors** tab.

To use mantra audio, set `"audio_file": "C:\\path\\to\\surya.mp3"` for a planet. The chant timer's **▶ Play audio** button then becomes active.

The same folder holds `settings.json` and `profile.json` (your birth details). Everything stays on your machine and there is no login.
You can set the `HORA_TRADER_HOME` environment variable to use a different folder.

---

## Project structure

```
run.py                     launcher / PyInstaller entry point
hora_trader/
  app.py                   QApplication bootstrap
  fsm.py                   tiny state-machine core (MachineSpec / StateMachine)
  machines.py              registry of all machines + docs generator
  japa.py                  chant-session machine
  astro/
    planets.py             planets, Chaldean order, weekday lords, friendship table
    ephemeris.py           Swiss Ephemeris wrapper (sunrise/sunset, sidereal longitudes, lagna)
    hora.py                Vedic day + 24-hora engine
    chart.py               sidereal chart, whole-sign houses, dignities
    dasha.py               Vimshottari MD / AD / PD
  market/
    harmony.py             relations + Hora–Dasha Harmony score
    planner.py             market-hours windows (green/amber/red), best/avoid
    export.py              CSV + printable HTML (rendered to PDF by Qt)
  location/geo.py          IP geolocation, city search, offline timezone lookup
  data/
    hora_guidance.json     editable guidance (defaults)
    cities.json            offline city list
    guidance.py, storage.py, paths.py
  ui/                      PySide6 widgets: main window, tabs, countdown ring, timelines,
                           chant timer, OS location, theme
tests/
  test_hora.py             weekday lords, sunrise rule, Chaldean sequence, DST
  test_dasha.py            nakshatra lords, dasha balance, sub-periods, dignities, harmony
  test_state_machines.py   every machine, the races they prevent, docs freshness
hora_trader.spec           PyInstaller spec
build_windows.bat          one-click Windows build
```

---

## Notes and limits

* Sunrise uses the Sun's upper limb with refraction (the Swiss Ephemeris default). Some Panchangs use the disc centre instead, which shifts hora times by about 1–2 minutes.
* At polar latitudes, when the Sun does not rise or set, the app falls back to 06:00 and 18:00 and marks the day as approximate.
* The market tone, sector links and mantra counts are **traditional notes**. They are not signals.

**Traditional astrology for educational use. It is not financial advice.**
