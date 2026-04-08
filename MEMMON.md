# memmon — RAM Monitor System Tray Tool

A lightweight Windows system tray app that watches physical memory usage and alerts
the user when configurable thresholds are crossed. The user is always in control —
memmon never kills processes automatically.

---

## Files

| File | Purpose |
|---|---|
| `memmon.py` | Main application — all logic lives here |
| `memmon.bat` | Launcher using `pythonw` (no console window) |
| `install.bat` | Runs `pip install -r requirements.txt` |
| `add_to_startup.bat` | Creates `memmon.lnk` in the Windows Startup folder |
| `requirements.txt` | `psutil`, `pystray`, `Pillow` |
| `memmon_config.json` | User settings, auto-created on first run from defaults |

---

## Architecture

```
main()
 ├── Monitor (background thread)
 │    └── _check()  every poll_interval seconds
 │         ├── updates tray icon (make_icon)
 │         ├── if alert fires and DetailsWindow open  → banner in details window
 │         └── if alert fires and DetailsWindow closed → show_alert() popup
 │
 ├── pystray.Icon  (tray icon, owns the main thread)
 │    ├── double-click / "Memory Details…" → show_details()
 │    ├── "Settings…"                      → show_settings()
 │    └── "Exit"                           → Monitor.stop() + icon.stop()
 │
 ├── DetailsWindow  (class, one instance at a time, own thread)
 │    ├── auto-refreshes stats, history graph + process table via root.after()
 │    ├── _draw_graph() — reads Monitor.history, redraws Canvas; also bound to <Configure>
 │    └── show_alert_banner() / clear_alert_banner()  — thread-safe via root.after(0,…)
 │
 ├── show_alert()   (standalone popup, only when DetailsWindow is closed)
 └── show_settings() (simple spinbox form, saves memmon_config.json)
```

### Threading model

- `pystray` owns the **main thread** via `icon.run()`.
- `Monitor._loop` runs on a **daemon thread**; all UI calls go through `root.after()`.
- Each window (`DetailsWindow`, `show_alert`, `show_settings`) runs its own
  `tk.Tk()` + `mainloop()` on a **dedicated daemon thread**.
- One-at-a-time window guards use `threading.Lock` + a module-level variable
  (`_details_window`, `_alert_open`, `_settings_open`).

---

## Config (`memmon_config.json`)

| Key | Default | Meaning |
|---|---|---|
| `warn_threshold` | 75 | % RAM used → amber alert |
| `crit_threshold` | 90 | % RAM used → red alert |
| `poll_interval` | 15 | seconds between monitor checks |
| `alert_cooldown` | 300 | seconds before re-alerting at the same level |
| `top_procs` | 8 | processes shown in alert popup |

Settings are editable in-app via the Settings window and written back to
`memmon_config.json` next to `memmon.py`. Missing keys fall back to defaults
at load time.

---

## Key design decisions

- **`pythonw` in `memmon.bat`** — suppresses the console window on Windows.
- **`WindowStyle = 7` in `add_to_startup.bat`** — minimised/hidden on login.
- **`DetailsWindow` is a class** (not a plain function) so widget refs can be
  held and updated by both the auto-refresh loop and the monitor thread's
  banner calls.
- **`DetailsWindow` receives `monitor`** (not just `cfg`) so it can read
  `monitor.history` for the graph. `self.cfg` is still kept as a direct ref
  and updated via `on_config_updated` for threshold line redraws.
- **Alert banner vs popup**: if `DetailsWindow` is open when an alert fires,
  the monitor calls `show_alert_banner()` on the existing window instead of
  spawning a new popup. The banner is cleared automatically when memory
  recovers below the warn threshold.
- **`root.after(0, fn)`** is the safe way to push work from background threads
  into a tkinter main loop — used in both auto-refresh scheduling and banner
  updates.
- **`pack(before=self._sf)`** is used to insert the banner frame above the
  summary frame when it appears, without reordering the other widgets.
- **History graph** uses a plain tkinter `Canvas` (no matplotlib dependency).
  Segments are coloured green / amber / red based on whether each point crossed
  the warn or crit threshold. Threshold lines are redrawn from live `self.cfg`
  so they move immediately after a settings save. The graph also redraws on
  `<Configure>` so it fills the window correctly after resize.

---

## Running

```bat
# First time — install deps
install.bat

# Run directly (with console)
python memmon.py

# Run silently (no console window)
memmon.bat

# Add to Windows startup
add_to_startup.bat
```

The startup shortcut lands at:
```
%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\memmon.lnk
```

---

## Possible future extensions
- **Notification toast** — use `winotify` or `win10toast` for a native Windows
  toast instead of the custom popup window.
- **Per-process kill button** — add a right-click context menu to the process
  table in `DetailsWindow` with a "Kill process" option (after confirmation).
- **Tray icon text size** — currently tries `arial.ttf` then falls back to
  the default PIL font, which is small; could try `segoeui.ttf` or embed a
  font file for a crisper icon at 64px.
- **System tray tooltip** — already set via `icon.title`; no work needed.
- **Dark mode awareness** — detect Windows dark/light mode via the registry
  and adjust window backgrounds accordingly.
- **Multiple monitors** — centre windows on the monitor that contains the
  tray rather than always the primary screen.
