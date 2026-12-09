# Telematics Cab Log (v1.1)

A lightweight ETS2 Smooth Drive telemetry tracker and web trip logbook.

## Features (v1.1)

- **Manual Hotkey Control (`F8` / `F9` / `Shift+F8`)**:
  - `F8`: Start trip (with brief green flash confirmation) / Finish & Upload trip.
  - `F9`: Pause / Resume recording.
  - `Shift+F8`: Undo the last 30 seconds silently.
- **High-Sensitivity G-Force & Live Polar Meter**:
  - Immediate Smooth Drive deductions on rough braking or cornering, with automatic `+0.1%/s` recovery after 180 seconds of clean driving.
  - Live Polar G-Force gauge inside the desktop tracker.
- **Speeding & Damage Rules**:
  - `+4 km/h` tolerance on lower road limits (3s grace), `85 km/h` highway threshold (5s grace), then `-2%/s` while speeding, plus red visual warning.
  - Any truck/trailer/cargo damage deducts `-15%` immediately.
- **Avg Smooth Drive Filtering**:
  - Only trips of 5+ minutes count toward `Avg Smooth Drive` and 14-day comparisons.
- **One-Click Launch & Security**:
  - Double-click `Start Cab Log.bat` to launch the server, web dashboard, and tracker together.
  - Local `.env` API key protection (`CAB_LOG_API_KEY`), strict input validation, rate limiting, and security headers.

## Quick Start

1. Double-click **`Start Cab Log.bat`** (auto-generates `.env` and launches everything).
2. Or run components manually:
   - Server (`http://127.0.0.1:3001`): `cd server && npm install && npm start`
   - Web build (when editing `web/`): `cd web && npm install && npm run build`
   - Tracker: `tracker\.venv\Scripts\python.exe tracker\app.py`
