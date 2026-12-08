# AI-Powered Smart CCTV Surveillance & Monitoring System (Sentinel NVR)

> **Download Windows Installer:** [`Sentinel-NVR-Setup.exe` (Latest Release)](https://github.com/Belginlino/Camera/releases/latest/download/Sentinel-NVR-Setup.exe)

Production-oriented AI surveillance platform integrating with Hikvision DVR (`iDS-7208HQHI-M1/FA`), EZVIZ, Dahua, TP-Link Tapo, Reolink, and Generic RTSP cameras over LAN, featuring multi-camera streaming, Ultralytics YOLO11s object detection (`person`, `car`, `motorcycle`, `bicycle`, `dog`, `cat`, `bus`, `truck`), ByteTrack tracking, OpenCV motion detection, snapshot/MP4 retention, and a standalone Windows Electron desktop app.

## Architecture & Schema

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the Mermaid system architecture diagram, 10-table database ER diagram, and Tailscale remote access setup.

## Installation & Setup

### 1. Backend (Python 3.11)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
```

### 2. Environment Configuration

Copy `.env.example` to `.env` and configure your DVR RTSP credentials, `JWT_SECRET_KEY`, `ADMIN_DEFAULT_PASSWORD`, and optional PostgreSQL `DATABASE_URL`:

```powershell
Copy-Item .env.example .env
```

> **Security Note:** `.env` is gitignored. Never commit credentials or hardcode passwords.

### 3. Database Migrations (Alembic)

```powershell
cd backend
..\.venv\Scripts\alembic.exe upgrade head
cd ..
```

By default, if `DATABASE_URL` is not set, SQLAlchemy uses local SQLite (`data/surveillance.db`). To use PostgreSQL in production, set:

```env
DATABASE_URL=postgresql+psycopg://postgres:your_password@localhost:5432/cctv_surveillance
```

### 4. Frontend (Node.js 22+)

```powershell
cd frontend
npm install
npm run build
cd ..
```

## Running the Platform

1. **Start the FastAPI Backend** (from project root):
   ```powershell
   $env:PYTHONPATH="backend"; .\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
   ```
2. **Start the React Frontend** (in a second terminal):
   ```powershell
   cd frontend
   npm run dev
   ```
3. Open `http://localhost:5173` and sign in with your configured `ADMIN_DEFAULT_USERNAME` / `ADMIN_DEFAULT_PASSWORD`.

## Verification & Hardware Test Scripts

- **Phase 1 — Single-camera RTSP & reconnect test:**
  ```powershell
  .\.venv\Scripts\python.exe backend\scripts\test_rtsp_cam1.py
  ```
- **Phase 2 — Multi-camera discovery & live grid:**
  ```powershell
  .\.venv\Scripts\python.exe backend\scripts\test_multicam.py --discover --grid
  ```
- **Phase 3 — Live AI + motion detection benchmark:**
  ```powershell
  .\.venv\Scripts\python.exe backend\scripts\test_ai_pipeline.py --headless --duration 20 --ai-interval 1.0
  ```

## Troubleshooting

- **RTSP timeout / `PPS id out of range` warnings:** Keep `RTSP_TRANSPORT=tcp` in `.env` and use sub-streams (`102`–`802`). Occasional `[hevc @ ...]` warnings at stream startup are normal until the next IDR keyframe arrives.
- **High CPU usage:** Use sub-streams (`02`), keep `fps_limit` at `8–10`, and let `SurveillanceEngine` run YOLO in sampled round-robin mode (`1` inference/sec across active cameras).
- **401 Unauthorized on API/WebSockets:** Sign in again to refresh your JWT token, or verify `JWT_SECRET_KEY` in `.env` has not changed.
