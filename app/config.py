"""
app/config.py
---------------------------------------------------------
Modul konfigurasi Hybrid (Mendukung Mode PC Lokal & Mode Cloud Vercel 24/7):
- Saat jalan di PC: menyimpan konfigurasi ke data/config.json & mendeteksi SSD C: dan H:
- Saat jalan di Cloud (Vercel): otomatis membaca Environment Variables
  (PYVAULT_PIN, SUPABASE_URL, SUPABASE_KEY, GEMINI_API_KEY) dan memakai folder /tmp
  agar aman di server Cloud serverless.
"""

import json
import os
import socket
import tempfile
from pathlib import Path
from typing import Any, Dict, List

# Deteksi apakah kode Python ini sedang berjalan di server Cloud Vercel atau di PC Rumah
IS_CLOUD_SERVER = bool(os.environ.get("VERCEL") or os.environ.get("PYVAULT_CLOUD_ONLY"))

BASE_DIR = Path(__file__).resolve().parent.parent

if IS_CLOUD_SERVER:
    DATA_DIR = Path(tempfile.gettempdir()) / "pyvault_data"
else:
    DATA_DIR = BASE_DIR / "data"

VAULT_FILES_DIR = DATA_DIR / "vault_files"
TOOLS_DIR = BASE_DIR / "tools"
CONFIG_PATH = DATA_DIR / "config.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
VAULT_FILES_DIR.mkdir(parents=True, exist_ok=True)
if not IS_CLOUD_SERVER:
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)

# Daftar folder/file sistem Windows di root SSD (seperti C:\) yang disembunyikan
HIDDEN_SYSTEM_ITEMS = {
    "windows",
    "$recycle.bin",
    "system volume information",
    "recovery",
    "perflogs",
    "programdata",
    "config.msi",
    "$winreagent",
    "documents and settings",
    "pagefile.sys",
    "hiberfil.sys",
    "swapfile.sys",
    "dumpstack.log",
    "dumpstack.log.tmp",
    "bootmgr",
    "bootnxt",
}


def get_default_mounts() -> List[Dict[str, str]]:
    """Mendeteksi SSD C:, SSD H:, dan folder Downloads di PC Rumah."""
    if IS_CLOUD_SERVER:
        return []

    mounts: List[Dict[str, str]] = []
    if Path("C:/").exists():
        mounts.append({
            "id": "ssd_c",
            "label": "⚡ SSD C:",
            "path": "C:\\",
            "mode": "Full SSD",
        })

    if Path("H:/").exists():
        mounts.append({
            "id": "ssd_h",
            "label": "⚡ SSD H:",
            "path": "H:\\",
            "mode": "Full SSD",
        })

    downloads_dir = Path.home() / "Downloads"
    if downloads_dir.exists():
        mounts.append({
            "id": "downloads",
            "label": "📥 Downloads",
            "path": str(downloads_dir),
            "mode": "Pintasan Folder",
        })

    if not mounts:
        mounts.append({
            "id": "workspace",
            "label": "📂 Folder Projek",
            "path": str(BASE_DIR),
            "mode": "Pintasan Folder",
        })

    return mounts


DEFAULT_CONFIG: Dict[str, Any] = {
    "pin": "1234",
    "port": 8765,
    "hide_system_folders": True,
    "enable_cloudflare_tunnel": True,
    "gemini_api_key": "",
    "gemini_model": "gemini-flash-lite-latest",
    "supabase_url": "",
    "supabase_key": "",
    "mounts": get_default_mounts(),
}


def load_config() -> Dict[str, Any]:
    """
    Membaca konfigurasi dari data/config.json, lalu menggabungkannya dengan
    Environment Variables (jika dijalankan di Vercel Cloud).
    """
    merged = dict(DEFAULT_CONFIG)

    if CONFIG_PATH.exists():
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            merged.update(user_cfg)
        except Exception:
            pass
    elif not IS_CLOUD_SERVER:
        save_config(merged)

    # Override dari Environment Variables (penting saat deploy ke Vercel!)
    if os.environ.get("PYVAULT_PIN") is not None:
        merged["pin"] = os.environ["PYVAULT_PIN"].strip()
    if os.environ.get("GEMINI_API_KEY"):
        merged["gemini_api_key"] = os.environ["GEMINI_API_KEY"].strip()
    if os.environ.get("SUPABASE_URL"):
        merged["supabase_url"] = os.environ["SUPABASE_URL"].strip().rstrip("/")
    if os.environ.get("SUPABASE_KEY"):
        merged["supabase_key"] = os.environ["SUPABASE_KEY"].strip()

    if not IS_CLOUD_SERVER and not merged.get("mounts"):
        merged["mounts"] = get_default_mounts()

    return merged


def save_config(cfg: Dict[str, Any]) -> None:
    """Menyimpan konfigurasi ke file JSON."""
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def has_supabase_configured(cfg: Dict[str, Any] | None = None) -> bool:
    """Mengecek apakah URL & API Key Supabase Cloud sudah terisi."""
    c = cfg or load_config()
    return bool((c.get("supabase_url") or "").strip() and (c.get("supabase_key") or "").strip())


def get_local_wifi_ip() -> str:
    """Mendeteksi alamat IP Wi-Fi/LAN PC."""
    if IS_CLOUD_SERVER:
        return "cloud"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
