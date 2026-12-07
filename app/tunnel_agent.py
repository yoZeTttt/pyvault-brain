"""
app/tunnel_agent.py
---------------------------------------------------------
Modul Auto-Tunnel & Cloud Heartbeat untuk PC Rumah:
- Mengunduh binary resmi 'cloudflared.exe' secara otomatis jika belum ada
- Membuka terowongan HTTPS aman (https://xxxx.trycloudflare.com) tanpa perlu
  setting router atau IP Publik sama sekali!
- Mengirim sinyal Heartbeat tiap 25 detik ke Supabase Cloud supaya Web App HP
  di Vercel otomatis tahu saat PC Rumah NYALA vs MATI.
"""

import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

import httpx

from app.config import IS_CLOUD_SERVER, TOOLS_DIR, get_local_wifi_ip, has_supabase_configured, load_config
from app.supabase_cloud import sb_push_pc_heartbeat_sync

CLOUDFLARED_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
CLOUDFLARED_EXE = TOOLS_DIR / "cloudflared.exe"

_tunnel_process: Optional[subprocess.Popen] = None
_current_tunnel_url: str = ""
_tunnel_status_msg: str = "Menyiapkan tunnel..."
_stop_event = threading.Event()


def get_current_tunnel_url() -> str:
    return _current_tunnel_url


def get_tunnel_status_msg() -> str:
    return _tunnel_status_msg


def ensure_cloudflared_binary() -> Optional[Path]:
    """Mengunduh cloudflared.exe resmi ke folder tools/ jika belum tersedia."""
    global _tunnel_status_msg
    if IS_CLOUD_SERVER or os.name != "nt":
        return None

    if CLOUDFLARED_EXE.exists() and CLOUDFLARED_EXE.stat().st_size > 5_000_000:
        return CLOUDFLARED_EXE

    _tunnel_status_msg = "Mengunduh Cloudflare Tunnel (sekali saja)..."
    try:
        TOOLS_DIR.mkdir(parents=True, exist_ok=True)
        tmp_exe = TOOLS_DIR / "cloudflared.exe.part"
        with httpx.Client(follow_redirects=True, timeout=120.0) as client:
            with client.stream("GET", CLOUDFLARED_URL) as resp:
                resp.raise_for_status()
                with open(tmp_exe, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=512 * 1024):
                        f.write(chunk)
        tmp_exe.replace(CLOUDFLARED_EXE)
        return CLOUDFLARED_EXE
    except Exception as exc:
        _tunnel_status_msg = f"Mode Wi-Fi Lokal (Tunnel gagal diunduh: {exc})"
        return None


def _tunnel_worker(port: int) -> None:
    global _tunnel_process, _current_tunnel_url, _tunnel_status_msg

    cfg = load_config()
    if not cfg.get("enable_cloudflare_tunnel", True):
        _tunnel_status_msg = "Tunnel luar rumah dinonaktifkan"
        return

    exe = ensure_cloudflared_binary()
    if not exe:
        return

    _tunnel_status_msg = "Menghubungkan jalur 4G/5G luar rumah..."
    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    try:
        _tunnel_process = subprocess.Popen(
            [str(exe), "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="ignore",
            creationflags=creation_flags,
        )

        url_pattern = re.compile(r"(https://[a-zA-Z0-9\-]+\.trycloudflare\.com)")
        assert _tunnel_process.stdout is not None
        for line in _tunnel_process.stdout:
            if _stop_event.is_set():
                break
            match = url_pattern.search(line)
            if match:
                _current_tunnel_url = match.group(1)
                _tunnel_status_msg = f"Aktif: {_current_tunnel_url}"
                # Segera kirim heartbeat pertama ke Supabase Cloud begitu URL didapat!
                local_url = f"http://{get_local_wifi_ip()}:{port}"
                sb_push_pc_heartbeat_sync(_current_tunnel_url, local_url, pc_online=True)
    except Exception as exc:
        _tunnel_status_msg = f"Tunnel error: {exc}"


def _heartbeat_worker(port: int) -> None:
    """Mengirim sinyal 'PC Rumah Masih Nyala' ke Supabase Cloud setiap 25 detik."""
    while not _stop_event.is_set():
        if has_supabase_configured():
            local_url = f"http://{get_local_wifi_ip()}:{port}"
            sb_push_pc_heartbeat_sync(_current_tunnel_url, local_url, pc_online=True)
        _stop_event.wait(25.0)


def start_background_tunnel_and_heartbeat(port: int) -> None:
    """Menjalankan Cloudflare Tunnel & Supabase Heartbeat di background thread."""
    if IS_CLOUD_SERVER:
        return
    _stop_event.clear()
    threading.Thread(target=_tunnel_worker, args=(port,), daemon=True).start()
    threading.Thread(target=_heartbeat_worker, args=(port,), daemon=True).start()


def stop_tunnel_and_heartbeat(port: int = 8765) -> None:
    """Mematikan tunnel & memberi tahu Supabase bahwa PC Rumah sekarang MATI/Offline."""
    global _tunnel_process, _current_tunnel_url
    _stop_event.set()
    if has_supabase_configured():
        local_url = f"http://{get_local_wifi_ip()}:{port}"
        sb_push_pc_heartbeat_sync("", local_url, pc_online=False)
    _current_tunnel_url = ""
    if _tunnel_process and _tunnel_process.poll() is None:
        try:
            _tunnel_process.terminate()
        except Exception:
            pass
