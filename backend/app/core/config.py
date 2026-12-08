"""Application configuration loaded securely from environment variables."""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

# Resolve project root (.env lives at repository root in dev mode)
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_PATH = PROJECT_ROOT / ".env"
if ENV_PATH.exists():
    load_dotenv(dotenv_path=ENV_PATH)

# Persistent application data directory (%APPDATA%/SentinelNVR in Electron, or ./data in dev)
DATA_DIR = Path(os.getenv("SENTINEL_DATA_DIR", str(PROJECT_ROOT / "data"))).resolve()
for _sub in ("database", "models", "snapshots", "recordings", "logs", "config", "backups"):
    (DATA_DIR / _sub).mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class DVRConfig:
    """Configuration for connecting to the Hikvision DVR via RTSP."""

    ip: str
    rtsp_port: int
    username: str
    password: str
    default_channel: str
    rtsp_transport: str
    reconnect_delay_seconds: float
    max_reconnect_delay_seconds: float
    read_timeout_ms: int

    @classmethod
    def from_env(cls) -> "DVRConfig":
        """Load DVR settings from DATA_DIR/config/dvr.json or environment variables."""
        saved: dict = {}
        dvr_json = DATA_DIR / "config" / "dvr.json"
        if dvr_json.exists():
            try:
                saved = json.loads(dvr_json.read_text(encoding="utf-8"))
            except Exception:
                saved = {}

        ip = str(saved.get("ip") or os.getenv("DVR_IP", "192.168.1.100")).strip()
        rtsp_port = int(saved.get("rtsp_port") or os.getenv("DVR_RTSP_PORT", "554"))
        username = str(saved.get("username") or os.getenv("DVR_USERNAME", "")).strip()
        password = str(saved.get("password") or os.getenv("DVR_PASSWORD", "")).strip()
        default_channel = os.getenv("DVR_DEFAULT_CHANNEL", "102").strip()
        rtsp_transport = os.getenv("RTSP_TRANSPORT", "tcp").strip().lower()
        reconnect_delay = float(os.getenv("RTSP_RECONNECT_DELAY_SECONDS", "3.0"))
        max_reconnect_delay = float(os.getenv("RTSP_MAX_RECONNECT_DELAY_SECONDS", "30.0"))
        read_timeout_ms = int(os.getenv("RTSP_READ_TIMEOUT_MS", "5000"))

        return cls(
            ip=ip,
            rtsp_port=rtsp_port,
            username=username,
            password=password,
            default_channel=default_channel,
            rtsp_transport=rtsp_transport,
            reconnect_delay_seconds=reconnect_delay,
            max_reconnect_delay_seconds=max_reconnect_delay,
            read_timeout_ms=read_timeout_ms,
        )

    def build_rtsp_url(self, channel: str | None = None) -> str:
        """Build a Hikvision RTSP URL with URL-encoded credentials."""
        target_channel = channel or self.default_channel
        if self.username and self.password:
            user_enc = quote(self.username, safe="")
            pass_enc = quote(self.password, safe="")
            auth = f"{user_enc}:{pass_enc}@"
        elif self.username:
            user_enc = quote(self.username, safe="")
            auth = f"{user_enc}@"
        else:
            auth = ""
        return f"rtsp://{auth}{self.ip}:{self.rtsp_port}/Streaming/Channels/{target_channel}"

    def masked_rtsp_url(self, channel: str | None = None) -> str:
        """Return the RTSP URL with credentials masked for safe logging."""
        target_channel = channel or self.default_channel
        auth = f"{self.username}:****@" if self.username else ""
        return f"rtsp://{auth}{self.ip}:{self.rtsp_port}/Streaming/Channels/{target_channel}"


@dataclass(frozen=True)
class AppSettings:
    """Backend API, database, and authentication settings."""

    database_url: str
    jwt_secret_key: str
    jwt_algorithm: str
    jwt_expire_minutes: int
    cors_origins: list[str]
    admin_default_username: str
    admin_default_password: str

    @classmethod
    def from_env(cls) -> "AppSettings":
        default_sqlite = f"sqlite:///{(DATA_DIR / 'database' / 'sentinel.db').as_posix()}"
        database_url = os.getenv("DATABASE_URL", default_sqlite).strip()
        jwt_secret = os.getenv("JWT_SECRET_KEY", "").strip()
        if not jwt_secret:
            jwt_secret = secrets.token_urlsafe(48)
        jwt_algorithm = os.getenv("JWT_ALGORITHM", "HS256").strip()
        jwt_expire_minutes = int(os.getenv("JWT_EXPIRE_MINUTES", "720"))
        raw_origins = os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        )
        cors_origins = [o.strip() for o in raw_origins.split(",") if o.strip()]
        admin_user = os.getenv("ADMIN_DEFAULT_USERNAME", "admin").strip()
        admin_pass = os.getenv("ADMIN_DEFAULT_PASSWORD", "").strip()
        return cls(
            database_url=database_url,
            jwt_secret_key=jwt_secret,
            jwt_algorithm=jwt_algorithm,
            jwt_expire_minutes=jwt_expire_minutes,
            cors_origins=cors_origins,
            admin_default_username=admin_user,
            admin_default_password=admin_pass,
        )
