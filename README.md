# memmon

A lightweight Windows system tray app that monitors RAM usage and alerts you when it gets too high. You stay in control — memmon never kills processes automatically.

![Python](https://img.shields.io/badge/python-3.8+-blue) ![Platform](https://img.shields.io/badge/platform-Windows-lightgrey) ![License](https://img.shields.io/badge/license-MIT-green)

---

## Features

- **Live tray icon** — shows current RAM % at a glance, colour-coded green / amber / red
- **Threshold alerts** — popup warning when RAM crosses configurable warn or critical levels
- **Memory details window** — RAM summary, swap usage, and top processes by memory
- **History graph** — rolling chart of RAM % over time, coloured by threshold level
- **Auto-refresh** — details window updates automatically in the background
- **Settings UI** — adjust all thresholds and intervals without editing any files
- **Startup support** — optional installer to launch memmon silently on Windows login

---

## Requirements

- Windows 10 / 11
- Python 3.8+
- Dependencies: `psutil`, `pystray`, `Pillow` (installed via `install.bat`)

---

## Installation

**1. Clone the repo**
```bat
git clone https://github.com/lightning342/memmon
cd memmon
```

**2. Install dependencies**
```bat
install.bat
```

**3. Run**
```bat
memmon.bat
```

The tray icon appears in the bottom-right corner of your taskbar (you may need to expand the hidden icons area).

**4. Optional — run on startup**
```bat
add_to_startup.bat
```
This creates a shortcut in your Windows Startup folder so memmon launches silently every time you log in.

---

## Usage

| Action | Result |
|---|---|
| Double-click tray icon | Open Memory Details window |
| Right-click → Memory Details… | Open Memory Details window |
| Right-click → Settings… | Adjust thresholds and intervals |
| Right-click → Exit | Quit memmon |

### Memory Details window

- Live RAM and swap usage with progress bar
- History graph — RAM % over time, segments coloured green/amber/red
- Scrollable process table sorted by memory usage (auto-refreshes)
- Refresh button for an immediate update
- Alert banner appears inside this window if a threshold is crossed while it is open

### Alert popup

Appears automatically when RAM crosses the warn or critical threshold (and the details window is not already open). Shows current usage, top memory consumers, and a button to open Task Manager.

---

## Configuration

Settings are saved to `memmon_config.json` next to `memmon.py` and are editable via the in-app Settings window.

| Setting | Default | Description |
|---|---|---|
| Warn threshold | 75% | RAM % that triggers an amber alert |
| Critical threshold | 90% | RAM % that triggers a red alert |
| Poll interval | 15 s | How often RAM is checked |
| Alert cooldown | 300 s | Minimum time between repeated alerts at the same level |
| Top processes | 8 | Number of processes shown in the alert popup |

---

## Project structure

```
memmon.py            Main application
memmon.bat           Silent launcher (no console window)
install.bat          Installs Python dependencies
add_to_startup.bat   Adds memmon to Windows startup
requirements.txt     Python package list
MEMMON.md            Full technical documentation
```
