# Telematics Cab Log

A lightweight ETS2 Smooth Drive telemetry tracker and web trip logbook.

## Components

1. **`server/`**: Node.js + Express + `node:sqlite` API storing trips, computing `Avg Smooth Drive` & 14-day comparisons, and serving the web app.
2. **`web/`**: React + Vite public logbook displaying trip cards, interactive timeline charts, and pilot-style post-session reports.
3. **`tracker/`**: Lightweight Python desktop app reading `Local\SCSTelemetry` (`scs-telemetry.dll`) with a live Polar G-Force gauge, red speeding warning, instant `F9` pause/resume, 30s undo, and automatic upload on engine shutoff.

## Quick Start

### 1. Start the Web Server
```powershell
cd server
npm install
npm start
```
Open `http://localhost:3001` in your browser. (Run `cd web; npm install; npm run build` whenever you modify the frontend).

### 2. Run the Desktop Tracker
```powershell
tracker\.venv\Scripts\python.exe tracker\app.py
```
Or run with simulated telemetry to test without ETS2:
```powershell
tracker\.venv\Scripts\python.exe tracker\app.py --demo
```
