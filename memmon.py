"""
memmon.py — RAM Monitor System Tray Tool
Monitors memory usage and alerts when thresholds are crossed.
User stays in control; the tool never kills processes automatically.
"""

import threading
import time
import tkinter as tk
from tkinter import ttk
import psutil
from PIL import Image, ImageDraw, ImageFont
import pystray
from pystray import MenuItem as Item
import json
import os
import sys
from collections import deque

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memmon_config.json")

DEFAULT_CONFIG = {
    "warn_threshold": 75,      # % — yellow alert
    "crit_threshold": 90,      # % — red alert
    "poll_interval": 15,       # seconds between checks
    "alert_cooldown": 300,     # seconds between repeated alerts for same level
    "top_procs": 8,            # how many processes to show in details
}


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE) as f:
                cfg = json.load(f)
            # fill in any missing keys from defaults
            for k, v in DEFAULT_CONFIG.items():
                cfg.setdefault(k, v)
            return cfg
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)


def save_config(cfg):
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=2)


# ---------------------------------------------------------------------------
# Icon drawing
# ---------------------------------------------------------------------------

ICON_SIZE = 64


def _color_for(pct, warn, crit):
    if pct >= crit:
        return (220, 50, 50)    # red
    if pct >= warn:
        return (230, 160, 0)    # amber
    return (60, 180, 60)        # green


def make_icon(pct, warn, crit):
    img = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = _color_for(pct, warn, crit)
    bg = (40, 40, 40, 220)

    # rounded-rect background
    d.rounded_rectangle([0, 0, ICON_SIZE - 1, ICON_SIZE - 1], radius=10, fill=bg)

    # filled bar (bottom-up)
    bar_h = int((ICON_SIZE - 16) * pct / 100)
    bar_top = ICON_SIZE - 8 - bar_h
    d.rounded_rectangle([8, bar_top, ICON_SIZE - 9, ICON_SIZE - 9], radius=3, fill=color)

    # border
    d.rounded_rectangle([0, 0, ICON_SIZE - 1, ICON_SIZE - 1], radius=10, outline=color, width=2)

    # percentage text
    label = f"{pct}%"
    try:
        font = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font = ImageFont.load_default()
    bbox = d.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (ICON_SIZE - tw) // 2
    ty = 3
    d.text((tx, ty), label, font=font, fill=(255, 255, 255))

    return img


# ---------------------------------------------------------------------------
# Top-process snapshot
# ---------------------------------------------------------------------------

def top_processes(n=8):
    procs = []
    for p in psutil.process_iter(["pid", "name", "memory_info"]):
        try:
            mi = p.info["memory_info"]
            if mi:
                procs.append((p.info["name"], p.info["pid"], mi.rss))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    procs.sort(key=lambda x: x[2], reverse=True)
    return procs[:n]


def fmt_bytes(b):
    for unit in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.1f} {unit}"
        b /= 1024
    return f"{b:.1f} TB"


# ---------------------------------------------------------------------------
# Alert window
# ---------------------------------------------------------------------------

_alert_open = False
_alert_lock = threading.Lock()


def show_alert(pct, mem, cfg):
    global _alert_open
    with _alert_lock:
        if _alert_open:
            return
        _alert_open = True

    def _build():
        root = tk.Tk()
        root.title("memmon — RAM Alert")
        root.resizable(False, False)
        root.attributes("-topmost", True)
        root.protocol("WM_DELETE_WINDOW", lambda: _dismiss(root))

        # --- header ---
        level = "CRITICAL" if pct >= cfg["crit_threshold"] else "WARNING"
        hdr_color = "#dc3232" if level == "CRITICAL" else "#e6a000"

        hdr = tk.Frame(root, bg=hdr_color, pady=8)
        hdr.pack(fill="x")
        tk.Label(hdr, text=f"RAM {level}  {pct}% used",
                 font=("Segoe UI", 13, "bold"), fg="white", bg=hdr_color).pack()

        # --- memory summary ---
        body = tk.Frame(root, padx=16, pady=10)
        body.pack(fill="both")

        total_gb = mem.total / 1024**3
        avail_gb = mem.available / 1024**3
        used_gb  = (mem.total - mem.available) / 1024**3

        tk.Label(body, text=f"Total: {total_gb:.1f} GB   "
                             f"Used: {used_gb:.1f} GB   "
                             f"Available: {avail_gb:.1f} GB",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=(0, 8))

        # progress bar
        bar = ttk.Progressbar(body, length=420, maximum=100,
                              value=pct, mode="determinate")
        bar.pack(fill="x", pady=(0, 12))

        # --- top processes ---
        tk.Label(body, text="Top memory consumers:",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w")

        cols = ("Process", "PID", "RAM")
        tree = ttk.Treeview(body, columns=cols, show="headings", height=8)
        for c in cols:
            tree.heading(c, text=c)
        tree.column("Process", width=240)
        tree.column("PID",     width=70, anchor="center")
        tree.column("RAM",     width=100, anchor="e")

        for name, pid, rss in top_processes(cfg["top_procs"]):
            tree.insert("", "end", values=(name, pid, fmt_bytes(rss)))
        tree.pack(fill="x", pady=(4, 0))

        sb = ttk.Scrollbar(body, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb.set)

        # --- buttons ---
        btn_frame = tk.Frame(root, padx=16, pady=10)
        btn_frame.pack(fill="x")

        tk.Label(btn_frame,
                 text="No automatic action will be taken. You decide what to do.",
                 font=("Segoe UI", 9), fg="#555").pack(anchor="w", pady=(0, 6))

        btns = tk.Frame(btn_frame)
        btns.pack(anchor="e")
        tk.Button(btns, text="Open Task Manager",
                  command=lambda: (os.startfile("taskmgr"), _dismiss(root)),
                  width=18).pack(side="left", padx=4)
        tk.Button(btns, text="Dismiss",
                  command=lambda: _dismiss(root),
                  width=10).pack(side="left", padx=4)

        # centre on screen
        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        root.geometry(f"+{(sw - w) // 2}+{(sh - h) // 2}")

        root.mainloop()

    def _dismiss(root):
        global _alert_open
        root.destroy()
        with _alert_lock:
            _alert_open = False

    t = threading.Thread(target=_build, daemon=True)
    t.start()


# ---------------------------------------------------------------------------
# Details window
# ---------------------------------------------------------------------------

_details_window = None
_details_lock   = threading.Lock()


class DetailsWindow:
    def __init__(self, monitor):
        self._monitor = monitor
        self.cfg      = monitor.cfg
        self._root    = None
        self._after_id = None
        # widget refs updated on each refresh
        self._stat_label  = None
        self._bar         = None
        self._avail_label = None
        self._tree        = None
        self._mem_total   = None
        # alert banner widgets
        self._banner_frame = None
        self._banner_label = None
        self._sf           = None   # summary frame — used for banner insertion order
        # history graph
        self._graph        = None

    def open(self):
        threading.Thread(target=self._build, daemon=True).start()

    def _build(self):
        root = tk.Tk()
        self._root = root
        root.title("memmon — Memory Details")
        root.resizable(True, True)
        root.minsize(520, 400)
        root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Alert banner — packed before summary when active, hidden otherwise
        self._banner_frame = tk.Frame(root, pady=7)
        self._banner_label = tk.Label(self._banner_frame,
                                      font=("Segoe UI", 12, "bold"), fg="white")
        self._banner_label.pack()

        # Summary
        sf = tk.Frame(root, padx=14, pady=10)
        sf.pack(fill="x")
        self._sf = sf

        self._stat_label = tk.Label(sf, font=("Segoe UI", 11, "bold"))
        self._stat_label.pack(anchor="w")
        self._bar = ttk.Progressbar(sf, length=480, maximum=100, mode="determinate")
        self._bar.pack(fill="x", pady=4)
        self._avail_label = tk.Label(sf, font=("Segoe UI", 9), fg="#444")
        self._avail_label.pack(anchor="w")

        ttk.Separator(root, orient="horizontal").pack(fill="x")

        # History graph
        gf = tk.Frame(root, padx=14, pady=6)
        gf.pack(fill="x")
        tk.Label(gf, text="RAM history:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self._graph = tk.Canvas(gf, height=110, bg="#f5f5f5", highlightthickness=1,
                                highlightbackground="#cccccc")
        self._graph.pack(fill="x", pady=(3, 0))
        self._graph.bind("<Configure>", lambda _e: self._draw_graph())

        ttk.Separator(root, orient="horizontal").pack(fill="x")

        # Process table
        pf = tk.Frame(root, padx=14, pady=8)
        pf.pack(fill="both", expand=True)

        tk.Label(pf, text="Processes by memory usage:",
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))

        cols = ("Process", "PID", "RAM (RSS)", "% of Total")
        self._tree = ttk.Treeview(pf, columns=cols, show="headings")
        for c in cols:
            self._tree.heading(c, text=c)
        self._tree.column("Process",    width=220)
        self._tree.column("PID",        width=70,  anchor="center")
        self._tree.column("RAM (RSS)",  width=110, anchor="e")
        self._tree.column("% of Total", width=90,  anchor="e")

        vsb = ttk.Scrollbar(pf, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self._tree.pack(fill="both", expand=True)

        btn_row = tk.Frame(root, padx=14, pady=8)
        btn_row.pack(fill="x")
        tk.Button(btn_row, text="Refresh",
                  command=self._refresh, width=10).pack(side="left", padx=4)
        tk.Button(btn_row, text="Open Task Manager",
                  command=lambda: os.startfile("taskmgr"), width=18).pack(side="left", padx=4)
        tk.Button(btn_row, text="Close",
                  command=self._on_close, width=10).pack(side="right", padx=4)

        self._refresh()

        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}"
                      f"+{(root.winfo_screenheight() - h) // 2}")

        self._schedule_refresh()
        root.mainloop()

    # -- auto-refresh ---------------------------------------------------------

    def _schedule_refresh(self):
        if self._root:
            ms = max(self.cfg["poll_interval"] * 1000, 5000)
            self._after_id = self._root.after(ms, self._auto_refresh)

    def _auto_refresh(self):
        self._refresh()
        self._schedule_refresh()

    def _refresh(self):
        mem  = psutil.virtual_memory()
        swap = psutil.swap_memory()
        pct  = mem.percent
        self._mem_total = mem.total

        total_gb = mem.total / 1024**3
        used_gb  = (mem.total - mem.available) / 1024**3
        avail_gb = mem.available / 1024**3

        self._stat_label.config(
            text=f"Physical RAM — {used_gb:.2f} GB used of {total_gb:.2f} GB  ({pct}%)")
        self._bar.config(value=pct)
        self._avail_label.config(
            text=f"Available: {avail_gb:.2f} GB    "
                 f"Swap used: {swap.used / 1024**2:.0f} MB / {swap.total / 1024**2:.0f} MB")

        self._tree.delete(*self._tree.get_children())
        for name, pid, rss in top_processes(30):
            pct_of_total = rss / mem.total * 100
            self._tree.insert("", "end",
                              values=(name, pid, fmt_bytes(rss), f"{pct_of_total:.1f}%"))

        self._draw_graph()

    # -- history graph --------------------------------------------------------

    def _draw_graph(self):
        c = self._graph
        if c is None:
            return
        c.delete("all")

        cw = c.winfo_width()
        ch = c.winfo_height()
        if cw < 20 or ch < 20:
            return

        ml, mr, mt, mb = 36, 10, 8, 18   # margins: left, right, top, bottom
        pw = cw - ml - mr                 # plot width
        ph = ch - mt - mb                 # plot height

        def gy(pct):
            return mt + ph - (pct / 100) * ph

        # Plot area background
        c.create_rectangle(ml, mt, ml + pw, mt + ph, fill="white", outline="#cccccc")

        # Horizontal grid lines at 25 / 50 / 75 %
        for g in (25, 50, 75):
            y = gy(g)
            c.create_line(ml, y, ml + pw, y, fill="#e0e0e0", dash=(4, 3))
            c.create_text(ml - 3, y, text=f"{g}%", anchor="e",
                          font=("Segoe UI", 7), fill="#999999")

        c.create_text(ml - 3, gy(0),   text="0%",   anchor="e", font=("Segoe UI", 7), fill="#999999")
        c.create_text(ml - 3, gy(100), text="100%", anchor="e", font=("Segoe UI", 7), fill="#999999")

        # Threshold lines
        cfg = self.cfg
        c.create_line(ml, gy(cfg["warn_threshold"]), ml + pw, gy(cfg["warn_threshold"]),
                      fill="#e6a000", dash=(6, 3), width=1)
        c.create_line(ml, gy(cfg["crit_threshold"]), ml + pw, gy(cfg["crit_threshold"]),
                      fill="#dc3232", dash=(6, 3), width=1)

        pts = list(self._monitor.history)
        if not pts:
            c.create_text(ml + pw // 2, mt + ph // 2, text="Waiting for data…",
                          font=("Segoe UI", 9), fill="#aaaaaa")
            return

        t0, t1 = pts[0][0], pts[-1][0]
        t_span = max(t1 - t0, 1)

        def gx(t):
            return ml + (t - t0) / t_span * pw

        # Line segments colored by threshold level
        for i in range(1, len(pts)):
            ta, pa = pts[i - 1]
            tb, pb = pts[i]
            val = max(pa, pb)
            if val >= cfg["crit_threshold"]:
                color = "#dc3232"
            elif val >= cfg["warn_threshold"]:
                color = "#e6a000"
            else:
                color = "#3cb43c"
            c.create_line(gx(ta), gy(pa), gx(tb), gy(pb), fill=color, width=2)

        # Dot at latest point
        lx, ly = gx(t1), gy(pts[-1][1])
        lv = pts[-1][1]
        dot_color = ("#dc3232" if lv >= cfg["crit_threshold"]
                     else "#e6a000" if lv >= cfg["warn_threshold"] else "#3cb43c")
        c.create_oval(lx - 3, ly - 3, lx + 3, ly + 3, fill=dot_color, outline="white", width=1)

        # X axis labels
        span_s = int(t_span)
        left_label = (f"-{span_s // 60}m" if span_s >= 60 else f"-{span_s}s")
        c.create_text(ml,        mt + ph + 3, text=left_label, anchor="nw",
                      font=("Segoe UI", 7), fill="#999999")
        c.create_text(ml + pw,   mt + ph + 3, text="now",      anchor="ne",
                      font=("Segoe UI", 7), fill="#999999")
        if pw > 120:
            mid_s = span_s // 2
            mid_label = (f"-{mid_s // 60}m" if mid_s >= 60 else f"-{mid_s}s")
            c.create_text(ml + pw // 2, mt + ph + 3, text=mid_label, anchor="n",
                          font=("Segoe UI", 7), fill="#999999")

    # -- alert banner (called from monitor thread) ----------------------------

    def show_alert_banner(self, level, pct):
        if self._root:
            self._root.after(0, lambda: self._show_banner(level, pct))

    def clear_alert_banner(self):
        if self._root:
            self._root.after(0, self._hide_banner)

    def _show_banner(self, level, pct):
        color = "#dc3232" if level == "crit" else "#e6a000"
        text  = "CRITICAL" if level == "crit" else "WARNING"
        self._banner_label.config(text=f"RAM {text}  {pct}% used", bg=color)
        self._banner_frame.config(bg=color)
        self._banner_frame.pack(fill="x", before=self._sf)

    def _hide_banner(self):
        self._banner_frame.pack_forget()

    # -- lifecycle ------------------------------------------------------------

    def _on_close(self):
        global _details_window
        if self._after_id and self._root:
            try:
                self._root.after_cancel(self._after_id)
            except Exception:
                pass
        if self._root:
            self._root.destroy()
            self._root = None
        with _details_lock:
            _details_window = None


def show_details(monitor):
    global _details_window
    with _details_lock:
        if _details_window is not None:
            if _details_window._root:
                _details_window._root.after(0, _details_window._root.lift)
            return
        _details_window = DetailsWindow(monitor)
    _details_window.open()


# ---------------------------------------------------------------------------
# Settings window
# ---------------------------------------------------------------------------

_settings_open = False
_settings_lock = threading.Lock()


def show_settings(cfg, on_save):
    global _settings_open
    with _settings_lock:
        if _settings_open:
            return
        _settings_open = True

    def _build():
        root = tk.Tk()
        root.title("memmon — Settings")
        root.resizable(False, False)
        root.protocol("WM_DELETE_WINDOW", lambda: _close(root))

        frame = tk.Frame(root, padx=20, pady=16)
        frame.pack()

        def row(label, default, row_n, from_=1, to=100):
            tk.Label(frame, text=label, font=("Segoe UI", 10),
                     anchor="w", width=30).grid(row=row_n, column=0, sticky="w", pady=4)
            var = tk.IntVar(value=default)
            sb = tk.Spinbox(frame, from_=from_, to=to, textvariable=var, width=8,
                            font=("Segoe UI", 10))
            sb.grid(row=row_n, column=1, sticky="w", padx=8)
            return var

        warn_var  = row("Warn threshold (%)",         cfg["warn_threshold"],  0, 10, 99)
        crit_var  = row("Critical threshold (%)",     cfg["crit_threshold"],  1, 11, 100)
        poll_var  = row("Poll interval (seconds)",    cfg["poll_interval"],   2, 5, 600)
        cool_var  = row("Alert cooldown (seconds)",   cfg["alert_cooldown"],  3, 30, 3600)
        procs_var = row("Top processes to show",      cfg["top_procs"],       4, 3, 30)

        ttk.Separator(frame, orient="horizontal").grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=10)

        def _save():
            cfg["warn_threshold"]  = warn_var.get()
            cfg["crit_threshold"]  = crit_var.get()
            cfg["poll_interval"]   = poll_var.get()
            cfg["alert_cooldown"]  = cool_var.get()
            cfg["top_procs"]       = procs_var.get()
            save_config(cfg)
            on_save(cfg)
            _close(root)

        btn_row = tk.Frame(frame)
        btn_row.grid(row=6, column=0, columnspan=2, sticky="e")
        tk.Button(btn_row, text="Save",   command=_save,              width=10).pack(side="left", padx=4)
        tk.Button(btn_row, text="Cancel", command=lambda: _close(root), width=10).pack(side="left", padx=4)

        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        root.geometry(f"+{(sw - w) // 2}+{(sh - h) // 2}")

        root.mainloop()

    def _close(root):
        global _settings_open
        root.destroy()
        with _settings_lock:
            _settings_open = False

    t = threading.Thread(target=_build, daemon=True)
    t.start()


# ---------------------------------------------------------------------------
# Monitor thread
# ---------------------------------------------------------------------------

class Monitor:
    def __init__(self):
        self.cfg = load_config()
        self.history = deque(maxlen=120)  # (timestamp, pct) — ~30 min at default 15 s interval
        self._stop = threading.Event()
        self._last_alert_level = None   # "warn" | "crit" | None
        self._last_alert_time  = 0
        self._icon = None

    def start(self, icon):
        self._icon = icon
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()

    def _loop(self):
        while not self._stop.wait(self.cfg["poll_interval"]):
            self._check()

    def _check(self):
        mem = psutil.virtual_memory()
        pct = int(mem.percent)
        cfg = self.cfg

        self.history.append((time.time(), pct))

        # update tray icon
        if self._icon:
            self._icon.icon = make_icon(pct, cfg["warn_threshold"], cfg["crit_threshold"])
            self._icon.title = f"RAM: {pct}%  ({fmt_bytes(mem.available)} free)"

        # decide alert level
        now = time.time()
        level = None
        if pct >= cfg["crit_threshold"]:
            level = "crit"
        elif pct >= cfg["warn_threshold"]:
            level = "warn"

        if level is None:
            self._last_alert_level = None
            if _details_window is not None:
                _details_window.clear_alert_banner()
            return

        cooldown_ok   = (now - self._last_alert_time) >= cfg["alert_cooldown"]
        level_changed = (level != self._last_alert_level)

        if cooldown_ok or level_changed:
            self._last_alert_level = level
            self._last_alert_time  = now
            if _details_window is not None:
                _details_window.show_alert_banner(level, pct)
            else:
                show_alert(pct, mem, cfg)

    def on_config_updated(self, new_cfg):
        self.cfg = new_cfg
        if _details_window is not None:
            _details_window.cfg = new_cfg
        # Reset alert state so new thresholds are evaluated fresh
        self._last_alert_level = None
        self._last_alert_time  = 0

    def stop(self):
        self._stop.set()


# ---------------------------------------------------------------------------
# Tray setup
# ---------------------------------------------------------------------------

def build_menu(monitor):
    def _details(_):
        show_details(monitor)

    def _settings(_):
        show_settings(monitor.cfg, monitor.on_config_updated)

    def _exit(icon):
        monitor.stop()
        icon.stop()

    return (
        Item("Memory Details…",  _details, default=True),
        Item("Settings…",        _settings),
        pystray.Menu.SEPARATOR,
        Item("Exit",             _exit),
    )


def main():
    cfg = load_config()
    monitor = Monitor()

    initial_pct = int(psutil.virtual_memory().percent)
    icon_img = make_icon(initial_pct, cfg["warn_threshold"], cfg["crit_threshold"])

    icon = pystray.Icon(
        name="memmon",
        icon=icon_img,
        title=f"RAM: {initial_pct}%",
        menu=pystray.Menu(*build_menu(monitor)),
    )

    monitor.start(icon)
    icon.run()


if __name__ == "__main__":
    main()
