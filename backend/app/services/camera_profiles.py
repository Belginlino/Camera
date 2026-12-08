"""Multi-brand RTSP URL templates for plug-and-play home CCTV/NVR support."""

from __future__ import annotations

from urllib.parse import quote

CAMERA_BRANDS: dict[str, dict[str, str]] = {
    "hikvision": {
        "label": "Hikvision DVR / NVR / IP Camera",
        "main": "/Streaming/Channels/{channel}01",
        "sub": "/Streaming/Channels/{channel}02",
    },
    "ezviz": {
        "label": "EZVIZ (Standard / 360°)",
        "main": "/h264_stream",
        "sub": "/h264_stream_sub",
    },
    "dahua": {
        "label": "Dahua DVR / NVR / IP Camera",
        "main": "/cam/realmonitor?channel={channel}&subtype=0",
        "sub": "/cam/realmonitor?channel={channel}&subtype=1",
    },
    "tapo": {
        "label": "TP-Link Tapo",
        "main": "/stream1",
        "sub": "/stream2",
    },
    "reolink": {
        "label": "Reolink",
        "main": "/h264Preview_0{channel}_main",
        "sub": "/h264Preview_0{channel}_sub",
    },
    "generic": {
        "label": "Generic ONVIF / RTSP",
        "main": "/stream1",
        "sub": "/stream2",
    },
}


def build_brand_rtsp_url(
    brand: str,
    ip: str,
    port: int,
    username: str,
    password: str,
    channel: int = 1,
    profile: str = "sub",
) -> str:
    """Build an RTSP URL for any supported camera/DVR brand."""
    spec = CAMERA_BRANDS.get(brand.lower(), CAMERA_BRANDS["hikvision"])
    template = spec["main"] if profile == "main" else spec["sub"]
    path = template.format(channel=channel)

    if username and password:
        auth = f"{quote(username, safe='')}:{quote(password, safe='')}@"
    elif username:
        auth = f"{quote(username, safe='')}@"
    else:
        auth = ""

    return f"rtsp://{auth}{ip}:{port}{path}"
