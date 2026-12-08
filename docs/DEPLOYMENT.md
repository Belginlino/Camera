# Sentinel NVR — Windows Production Deployment Guide

## 1. Prerequisites
- Windows 10/11 PC on the same LAN as the Hikvision DVR (`192.168.1.100`).
- Python 3.11 virtual environment (`.venv`) and built React PWA (`frontend/dist`).
- `.env` configured with DVR RTSP credentials, a strong `JWT_SECRET_KEY`, and a changed `ADMIN_DEFAULT_PASSWORD`.

## 2. Production Startup & Process Recovery
Run the watchdog launcher from the project root:
```powershell
.\start_sentinel.ps1
```
This binds FastAPI + the React PWA to `http://0.0.0.0:8000` and automatically restarts the server within 5 seconds if it exits unexpectedly.

## 3. Automatic Startup on Windows Boot (Task Scheduler)
1. Open **Task Scheduler** -> **Create Basic Task** (`Sentinel NVR`).
2. Trigger: **When the computer starts** (or **When I log on**).
3. Action: **Start a program**
   - Program/script: `powershell.exe`
   - Arguments: `-ExecutionPolicy Bypass -WindowStyle Hidden -File "D:\Documents\Projects\camera\start_sentinel.ps1"`
4. Check **Run whether user is logged on or not** and **Restart task if it fails**.

## 4. Database Backup
Run manually or schedule daily via Task Scheduler:
```powershell
.\.venv\Scripts\python.exe backend\scripts\backup_db.py
```
Backups are saved to `data/backups/`.

## 5. Tailscale Remote Access & Mobile PWA
1. Install **Tailscale** on the Windows PC and on your Android/iOS phone.
2. Open `http://<tailscale-ip>:8000` on your phone's browser.
3. Tap **Add to Home Screen / Install App** to install Sentinel NVR as a standalone mobile app.
