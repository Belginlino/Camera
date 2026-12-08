"""Fast local-network RTSP camera & DVR auto-discovery scanner."""

from __future__ import annotations

import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor, as_completed


def get_local_subnet() -> str:
    """Detect the host's active LAN /24 subnet."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
    except OSError:
        local_ip = "192.168.1.1"
    finally:
        s.close()
    net = ipaddress.ip_network(f"{local_ip}/24", strict=False)
    return str(net)


def _check_port(ip: str, port: int, timeout: float = 0.35) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        return sock.connect_ex((ip, port)) == 0
    except OSError:
        return False
    finally:
        sock.close()


def _probe_host(ip: str) -> dict | None:
    if not _check_port(ip, 554, timeout=0.35):
        return None

    brand_hint = "generic"
    if _check_port(ip, 8000, timeout=0.25):
        brand_hint = "hikvision"
    elif _check_port(ip, 37777, timeout=0.25):
        brand_hint = "dahua"

    return {
        "ip": ip,
        "rtsp_port": 554,
        "brand_hint": brand_hint,
    }


def scan_lan_cameras(subnet: str | None = None, max_workers: int = 64) -> list[dict]:
    """Scan the local /24 subnet for devices listening on RTSP port 554."""
    target_subnet = subnet or get_local_subnet()
    network = ipaddress.ip_network(target_subnet, strict=False)
    hosts = [str(h) for h in network.hosts()]

    found: list[dict] = []
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_probe_host, ip): ip for ip in hosts}
        for fut in as_completed(futures):
            res = fut.result()
            if res is not None:
                found.append(res)

    return sorted(found, key=lambda x: ipaddress.ip_address(x["ip"]))
