from __future__ import annotations

import argparse
import ctypes
import math
import sys
import time
import tkinter as tk
from tkinter import messagebox
from typing import Optional

from scorer import G_ACCEL, SmoothDriveScorer, TelemetrySample, effective_speed_limit_kmh
from scs_telemetry import SCSTelemetryReader
from uploader import upload_trip

VK_SHIFT = 0x10
VK_F8 = 0x77
VK_F9 = 0x78
POLL_INTERVAL_MS = 100

THEME_NORMAL = {
    "bg": "#0b0f14",
    "card": "#151d28",
    "card_border": "#233042",
    "status_bg": "#151d28",
    "text": "#eef2f7",
    "muted": "#93a1b5",
    "dim": "#66758a",
    "ring": "#263345",
    "axis": "#1e293b",
}

THEME_SPEEDING = {
    "bg": "#450a0a",
    "card": "#7f1d1d",
    "card_border": "#ef4444",
    "status_bg": "#991b1b",
    "text": "#fef2f2",
    "muted": "#fecaca",
    "dim": "#fca5a5",
    "ring": "#b91c1c",
    "axis": "#991b1b",
}

THEME_FLASH_START = {
    "bg": "#064e3b",
    "card": "#065f46",
    "card_border": "#10b981",
    "status_bg": "#047857",
    "text": "#ecfdf5",
    "muted": "#a7f3d0",
    "dim": "#6ee7b7",
    "ring": "#10b981",
    "axis": "#059669",
}


def is_vk_pressed(vk_code: int) -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.user32.GetAsyncKeyState(vk_code) & 0x8000)
    except Exception:
        return False


class CabLogApp:
    def __init__(self, api_url: str = "", api_key: str = "") -> None:
        self.api_url = api_url
        self.api_key = api_key

        self.reader = SCSTelemetryReader()
        self.scorer = SmoothDriveScorer()

        self.last_tick = time.monotonic()
        self.last_sample: Optional[TelemetrySample] = None
        self.f8_was_down = False
        self.f9_was_down = False
        self._active_theme_name = "normal"
        self._flash_until = 0.0

        self.root = tk.Tk()
        self.root.title("Telematics Cab Log")
        self.root.geometry("460x350")
        self.root.resizable(False, False)
        self.root.configure(bg=THEME_NORMAL["bg"])

        self._build_ui()
        self._schedule_tick()

    def _build_ui(self) -> None:
        pad = {"padx": 18}

        self.header = tk.Frame(self.root, bg=THEME_NORMAL["bg"])
        self.header.pack(fill="x", pady=(14, 8), **pad)

        self.title_label = tk.Label(
            self.header,
            text="Telematics Cab Log",
            bg=THEME_NORMAL["bg"],
            fg=THEME_NORMAL["text"],
            font=("Segoe UI", 13, "bold"),
        )
        self.title_label.pack(side="left")

        self.status_label = tk.Label(
            self.header,
            text="Waiting for ETS2",
            bg=THEME_NORMAL["status_bg"],
            fg=THEME_NORMAL["muted"],
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=3,
        )
        self.status_label.pack(side="right")

        self.card = tk.Frame(
            self.root,
            bg=THEME_NORMAL["card"],
            highlightbackground=THEME_NORMAL["card_border"],
            highlightthickness=1,
        )
        self.card.pack(fill="x", pady=(4, 12), **pad)

        self.card_inner = tk.Frame(self.card, bg=THEME_NORMAL["card"])
        self.card_inner.pack(fill="x", padx=14, pady=12)

        self.left_col = tk.Frame(self.card_inner, bg=THEME_NORMAL["card"])
        self.left_col.pack(side="left", fill="both", expand=True)

        self.score_label = tk.Label(
            self.left_col,
            text="100.0%",
            bg=THEME_NORMAL["card"],
            fg="#10b981",
            font=("Consolas", 26, "bold"),
            anchor="w",
        )
        self.score_label.pack(fill="x")

        self.route_label = tk.Label(
            self.left_col,
            text="Press F8 in ETS2 to start trip",
            bg=THEME_NORMAL["card"],
            fg=THEME_NORMAL["muted"],
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.route_label.pack(fill="x", pady=(2, 2))

        self.speed_label = tk.Label(
            self.left_col,
            text="Speed: 0 / 85 km/h",
            bg=THEME_NORMAL["card"],
            fg=THEME_NORMAL["muted"],
            font=("Consolas", 9, "bold"),
            anchor="w",
        )
        self.speed_label.pack(fill="x", pady=(2, 2))

        self.metrics_label = tk.Label(
            self.left_col,
            text="0.0 km  |  00:00  |  Events: 0",
            bg=THEME_NORMAL["card"],
            fg=THEME_NORMAL["dim"],
            font=("Consolas", 9),
            anchor="w",
        )
        self.metrics_label.pack(fill="x", pady=(4, 0))

        self.right_col = tk.Frame(self.card_inner, bg=THEME_NORMAL["card"])
        self.right_col.pack(side="right", padx=(12, 0))

        self.g_size = 124
        self.g_canvas = tk.Canvas(
            self.right_col,
            width=self.g_size,
            height=self.g_size,
            bg=THEME_NORMAL["card"],
            highlightthickness=0,
        )
        self.g_canvas.pack()

        self.g_readout = tk.Label(
            self.right_col,
            text="0.00 G",
            bg=THEME_NORMAL["card"],
            fg=THEME_NORMAL["muted"],
            font=("Consolas", 9, "bold"),
        )
        self.g_readout.pack(pady=(2, 0))

        self._draw_polar_gauge(0.0, 0.0, THEME_NORMAL)

        self.controls = tk.Frame(self.root, bg=THEME_NORMAL["bg"])
        self.controls.pack(fill="x", **pad)

        self.trip_btn = tk.Button(
            self.controls,
            text="Start Trip (F8)",
            command=self.toggle_trip,
            bg="#0f2f2b",
            fg="#34d399",
            activebackground="#134e4a",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 10, "bold"),
            pady=8,
            cursor="hand2",
        )
        self.trip_btn.pack(fill="x", pady=(0, 8))

        self.pause_btn = tk.Button(
            self.controls,
            text="Pause (F9)",
            command=self.toggle_pause,
            bg="#1e293b",
            fg="#eef2f7",
            activebackground="#334155",
            activeforeground="#ffffff",
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            pady=7,
            cursor="hand2",
        )
        self.pause_btn.pack(fill="x")

        self.footer = tk.Frame(self.root, bg=THEME_NORMAL["bg"])
        self.footer.pack(fill="x", pady=(10, 0), **pad)

        self.info_label = tk.Label(
            self.footer,
            text="F8: Start / Finish   ·   F9: Pause",
            bg=THEME_NORMAL["bg"],
            fg=THEME_NORMAL["dim"],
            font=("Segoe UI", 8),
        )
        self.info_label.pack(side="left")

    def _draw_polar_gauge(self, gx: float, gz: float, theme: dict) -> None:
        c = self.g_canvas
        c.delete("all")
        size = self.g_size
        cx = size / 2
        cy = size / 2
        max_r = size / 2 - 10
        max_g = 0.35

        r_outer = max_r * (0.22 / max_g)
        r_inner = max_r * (0.11 / max_g)
        c.create_oval(cx - max_r, cy - max_r, cx + max_r, cy + max_r, outline=theme["ring"], width=1.5)
        c.create_oval(cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer, outline=theme["ring"], dash=(2, 3))
        c.create_oval(cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner, outline=theme["ring"], dash=(2, 3))

        c.create_line(cx - max_r, cy, cx + max_r, cy, fill=theme["axis"], width=1)
        c.create_line(cx, cy - max_r, cx, cy + max_r, fill=theme["axis"], width=1)

        c.create_text(cx, 7, text="BRK", fill=theme["dim"], font=("Consolas", 7))
        c.create_text(cx, size - 6, text="ACC", fill=theme["dim"], font=("Consolas", 7))
        c.create_text(8, cy, text="L", fill=theme["dim"], font=("Consolas", 7))
        c.create_text(size - 8, cy, text="R", fill=theme["dim"], font=("Consolas", 7))

        mag = math.hypot(gx, gz)
        clamped_mag = min(mag, max_g)
        scale = (clamped_mag / mag) if mag > 1e-6 else 0.0
        px = cx + (gx * scale / max_g) * max_r
        py = cy - (gz * scale / max_g) * max_r

        if mag >= 0.20:
            dot_color = "#f43f5e"
        elif mag >= 0.11:
            dot_color = "#f59e0b"
        else:
            dot_color = "#10b981"

        c.create_line(cx, cy, px, py, fill=dot_color, width=2)
        c.create_oval(px - 4.5, py - 4.5, px + 4.5, py + 4.5, fill=dot_color, outline="#ffffff", width=1)
        self.g_readout.config(text=f"{mag:.2f} G", fg=dot_color if mag >= 0.11 else theme["muted"])

    def _apply_theme(self, theme_name: str) -> dict:
        themes = {
            "normal": THEME_NORMAL,
            "speeding": THEME_SPEEDING,
            "flash": THEME_FLASH_START,
        }
        theme = themes[theme_name]
        if theme_name != self._active_theme_name:
            self._active_theme_name = theme_name
            self.root.configure(bg=theme["bg"])
            self.header.configure(bg=theme["bg"])
            self.title_label.configure(bg=theme["bg"], fg=theme["text"])
            self.controls.configure(bg=theme["bg"])
            self.footer.configure(bg=theme["bg"])
            self.info_label.configure(bg=theme["bg"])
            self.card.configure(bg=theme["card"], highlightbackground=theme["card_border"])
            self.card_inner.configure(bg=theme["card"])
            self.left_col.configure(bg=theme["card"])
            self.right_col.configure(bg=theme["card"])
            self.score_label.configure(bg=theme["card"])
            self.route_label.configure(bg=theme["card"], fg=theme["muted"])
            self.speed_label.configure(bg=theme["card"])
            self.metrics_label.configure(bg=theme["card"], fg=theme["dim"])
            self.g_canvas.configure(bg=theme["card"])
            self.g_readout.configure(bg=theme["card"])
        return theme

    def _trigger_start_flash(self) -> None:
        self._flash_until = time.monotonic() + 0.45

    def _schedule_tick(self) -> None:
        self._tick()
        self.root.after(POLL_INTERVAL_MS, self._schedule_tick)

    def _tick(self) -> None:
        now = time.monotonic()
        dt = max(0.0, now - self.last_tick)
        self.last_tick = now

        sample = self.reader.read()
        self.last_sample = sample

        # Global hotkeys: Shift+F8 (hidden Undo 30s), F8 (Start/Finish), F9 (Pause/Resume)
        f8_down = is_vk_pressed(VK_F8)
        if f8_down and not self.f8_was_down:
            if is_vk_pressed(VK_SHIFT):
                self.rewind_trip()
            else:
                self.toggle_trip()
        self.f8_was_down = f8_down

        f9_down = is_vk_pressed(VK_F9)
        if f9_down and not self.f9_was_down:
            self.toggle_pause()
        self.f9_was_down = f9_down

        if sample is None or not sample.sdk_active:
            theme = self._apply_theme("flash" if now < self._flash_until else "normal")
            self._draw_polar_gauge(0.0, 0.0, theme)
            self._refresh_ui("Waiting for ETS2", theme["muted"], theme, sample)
            return

        if self.scorer.active and not self.scorer.manual_paused:
            ev = self.scorer.step(sample, dt)
            if ev is not None:
                self.info_label.config(
                    text=f"Noted: {ev['type'].replace('_', ' ')} ({ev['detail']})",
                    fg="#fbbf24",
                )

        speed_kmh = abs(sample.speed_mps) * 3.6
        eff_limit = effective_speed_limit_kmh(sample.speed_limit_mps)
        is_speeding = (
            self.scorer.active
            and not self.scorer.manual_paused
            and not sample.game_paused
            and speed_kmh > eff_limit
        )

        if now < self._flash_until:
            theme_name = "flash"
        elif is_speeding:
            theme_name = "speeding"
        else:
            theme_name = "normal"
        theme = self._apply_theme(theme_name)

        gx = sample.acc_x_mps2 / G_ACCEL
        gz = sample.acc_z_mps2 / G_ACCEL
        self._draw_polar_gauge(gx, gz, theme)

        if not self.scorer.active:
            self._refresh_ui("Ready (Press F8)", theme["muted"], theme, sample)
        elif self.scorer.manual_paused:
            self._refresh_ui("Paused", "#f59e0b", theme, sample)
        elif sample.game_paused:
            self._refresh_ui("Game Paused", "#38bdf8", theme, sample)
        elif is_speeding:
            self._refresh_ui("SPEEDING", "#fecaca", theme, sample)
        else:
            self._refresh_ui("Recording", "#10b981", theme, sample)

    def _refresh_ui(
        self,
        status_text: str,
        status_color: str,
        theme: dict,
        sample: Optional[TelemetrySample],
    ) -> None:
        self.status_label.config(text=status_text, fg=status_color, bg=theme["status_bg"])

        speed_kmh = abs(sample.speed_mps) * 3.6 if sample else 0.0
        limit_kmh = max(0.0, sample.speed_limit_mps * 3.6) if sample else 0.0
        limit_txt = f"{int(round(limit_kmh))}" if limit_kmh > 0 else "85"
        if self._active_theme_name == "speeding":
            self.speed_label.config(
                text=f"SPEED: {int(round(speed_kmh))} / {limit_txt} km/h (!)",
                fg="#ffffff",
            )
        else:
            self.speed_label.config(
                text=f"Speed: {int(round(speed_kmh))} / {limit_txt} km/h",
                fg=theme["muted"],
            )

        if self.scorer.active:
            score = self.scorer.score
            if self._active_theme_name == "speeding":
                score_color = "#ffffff"
            else:
                score_color = "#10b981" if score >= 95 else ("#f59e0b" if score >= 80 else "#f43f5e")
            self.score_label.config(text=f"{score:.1f}%", fg=score_color)
            self.route_label.config(
                text=f"{self.scorer.source_city} -> {self.scorer.destination_city}  ·  {self.scorer.truck_name}"
            )
            mins = int(self.scorer.elapsed_seconds // 60)
            secs = int(self.scorer.elapsed_seconds % 60)
            self.metrics_label.config(
                text=f"{self.scorer.distance_km:.1f} km  |  {mins:02d}:{secs:02d}  |  Events: {len(self.scorer.events)}"
            )
            self.trip_btn.config(text="Finish & Upload (F8)", bg="#3b1620", fg="#fda4af")
        else:
            self.score_label.config(text="100.0%", fg="#10b981")
            self.route_label.config(text="Press F8 in ETS2 to start trip")
            self.metrics_label.config(text="0.0 km  |  00:00  |  Events: 0")
            self.trip_btn.config(text="Start Trip (F8)", bg="#0f2f2b", fg="#34d399")

        if self.scorer.manual_paused:
            self.pause_btn.config(text="Resume (F9)", bg="#3b2f13", fg="#fbbf24")
        else:
            self.pause_btn.config(text="Pause (F9)", bg="#1e293b", fg="#eef2f7")

    def toggle_trip(self) -> None:
        if not self.scorer.active:
            if self.last_sample is None or not self.last_sample.sdk_active:
                self.info_label.config(text="Open ETS2 first before starting", fg="#f59e0b")
                return
            self.scorer.start_trip(self.last_sample)
            self._trigger_start_flash()
            self.info_label.config(text="Trip started — press F8 when done", fg="#10b981")
        else:
            self.finish_and_upload()

    def toggle_pause(self) -> None:
        if not self.scorer.active:
            return
        new_state = not self.scorer.manual_paused
        self.scorer.set_manual_paused(new_state, self.last_sample)
        if new_state:
            self.info_label.config(text="Recording paused", fg="#f59e0b")
        else:
            self.info_label.config(text="Recording resumed", fg="#10b981")

    def rewind_trip(self) -> None:
        if not self.scorer.active:
            return
        self.scorer.rewind(30.0)

    def finish_and_upload(self) -> None:
        if not self.scorer.active:
            return

        report = self.scorer.build_report()
        ok, info = upload_trip(report, api_base_url=self.api_url, api_key=self.api_key)
        self.scorer.reset()
        self._flash_until = 0.0
        self._apply_theme("normal")

        if ok:
            self.info_label.config(text=f"Uploaded ({info[:24]})", fg="#10b981")
        else:
            self.info_label.config(text=f"Upload failed: {info[:38]}", fg="#f43f5e")
            messagebox.showerror("Upload Error", f"Could not send trip report:\n{info}")

    def run(self) -> None:
        try:
            self.root.mainloop()
        finally:
            self.reader.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Telematics Cab Log Desktop Tracker")
    parser.add_argument("--api-url", default="", help="Web API base URL (default: http://127.0.0.1:3001)")
    parser.add_argument("--api-key", default="", help="Optional API key for protected uploads")
    args = parser.parse_args()

    app = CabLogApp(api_url=args.api_url, api_key=args.api_key)
    app.run()


if __name__ == "__main__":
    main()
