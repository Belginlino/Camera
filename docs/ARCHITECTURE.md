# System Architecture & Database Schema

## High-Level Architecture

```mermaid
flowchart LR
    DVR["Hikvision DVR\n(192.168.1.100:554)\nChannels 101-802"] -->|RTSP/TCP| RTSP["RTSPStreamManager\n(Per-Camera Daemon Threads\n+ Bounded Frame Queues)"]
    RTSP --> Motion["MotionDetectorService\n(OpenCV MOG2 + Filtering)"]
    RTSP -->|Sampled Round-Robin| AI["AIDetectorService\n(Ultralytics YOLO11n)"]
    Motion --> Engine["SurveillanceEngine"]
    AI --> Engine
    Engine -->|JPEG Snapshots| Disk["data/snapshots/"]
    Engine -->|Events & Logs| DB[("PostgreSQL / SQLite\n(SQLAlchemy + Alembic)")]
    Engine -->|Async Pub/Sub| WS["FastAPI WebSockets\n(/ws/cameras, /ws/events)"]
    API["FastAPI REST API\n(JWT + RBAC)"] <--> DB
    UI["React + Vite + Tailwind UI\n(Browser)"] <-->|HTTPS / WSS| API
    UI <-->|WSS| WS
    Remote["Remote Client"] -->|Tailscale Encrypted VPN| UI
```

## Normalized 10-Table Database Schema

```mermaid
erDiagram
    roles ||--o{ users : "assigned_to"
    users ||--o| user_settings : "has"
    users ||--o{ notifications : "receives"
    cameras ||--|| camera_stream_configs : "configures"
    cameras ||--o{ detection_events : "records"
    cameras ||--o{ motion_events : "records"
    cameras ||--o{ event_snapshots : "captures"
    detection_events ||--o{ event_snapshots : "links"
    motion_events ||--o{ event_snapshots : "links"
```

## Security & Tailscale Remote Access Setup

1. **Never expose DVR port `554` or FastAPI port `8000` directly to the public internet.**
2. Install **Tailscale** on the home Windows PC running this system and on your remote laptop/phone.
3. Sign in to the same Tailscale tailnet on both devices and note the home PC's Tailscale IP (e.g. `100.x.y.z`).
4. Add `http://100.x.y.z:5173` (or your MagicDNS hostname) to `CORS_ORIGINS` in `.env`.
5. Access the dashboard securely over the encrypted Tailscale mesh at `http://100.x.y.z:5173` (Vite proxies `/api` and `/ws` to `127.0.0.1:8000`, so only one port needs to be reachable over Tailscale).
6. Change the default `ADMIN_DEFAULT_PASSWORD` in `.env` and rotate `JWT_SECRET_KEY` before remote use.
