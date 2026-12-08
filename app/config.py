"""
app/config.py
---------------------------------------------------------
Modul konfigurasi Hybrid v3 (Multi-PC + Installer Ready + Vercel Cloud 24/7):
- Saat di-install sebagai PyVault.exe di PC mana pun:
  * Menyimpan setting & data di %APPDATA%\\PyVault (aman dari proteksi Program Files!)
  * Otomatis mendeteksi SEMUA drive SSD/Disk yang ada di PC tersebut (C:, D:, H:, dst.)
  * Mendukung Nama PC unik (Multi-PC) & Kode Sambung (Connect Code) 1-klik
  * Mendukung Auto-Start saat Windows menyala lewat Registry HKCU
- Saat berjalan di Cloud Vercel: membaca Environment Variables & memakai folder temp.
"""

import base64
import ctypes
import json
import os
import shutil
import socket
import string
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List

IS_CLOUD_SERVER = bool(os.environ.get("VERCEL") or os.environ.get("PYVAULT_CLOUD_ONLY"))
IS_FROZEN_EXE = bool(getattr(sys, "frozen", False))

# BASE_DIR menunjuk ke lokasi aset statis (folder static/, SETUP_SUPABASE.sql, dll.)
if IS_FROZEN_EXE and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(getattr(sys, "_MEIPASS"))
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

# DATA_DIR menunjuk ke folder yang selalu bebas ditulis (writable) oleh user
if IS_CLOUD_SERVER:
    DATA_DIR = Path(tempfile.gettempdir()) / "pyvault_data"
elif os.name == "nt":
    appdata_root = Path(os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming"))
    DATA_DIR = appdata_root / "PyVault"
else:
    DATA_DIR = Path.home() / ".pyvault"

VAULT_FILES_DIR = DATA_DIR / "vault_files"
TOOLS_DIR = DATA_DIR / "tools"
CONFIG_PATH = DATA_DIR / "config.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
VAULT_FILES_DIR.mkdir(parents=True, exist_ok=True)
if not IS_CLOUD_SERVER:
    TOOLS_DIR.mkdir(parents=True, exist_ok=True)


def _migrate_legacy_local_data_if_needed() -> None:
    """
    Jika sebelumnya pengguna menjalankan PyVault versi folder (data/config.json),
    salin otomatis ke %APPDATA%\\PyVault agar setting lama tidak hilang!
    """
    if IS_CLOUD_SERVER or IS_FROZEN_EXE:
        return
    legacy_dir = Path(__file__).resolve().parent.parent / "data"
    legacy_cfg = legacy_dir / "config.json"
    if not CONFIG_PATH.exists() and legacy_cfg.exists():
        try:
            shutil.copy2(legacy_cfg, CONFIG_PATH)
            legacy_db = legacy_dir / "vault_db.json"
            if legacy_db.exists() and not (DATA_DIR / "vault_db.json").exists():
                shutil.copy2(legacy_db, DATA_DIR / "vault_db.json")
        except Exception:
            pass

    legacy_cf = Path(__file__).resolve().parent.parent / "tools" / "cloudflared.exe"
    target_cf = TOOLS_DIR / "cloudflared.exe"
    if legacy_cf.exists() and not target_cf.exists():
        try:
            shutil.copy2(legacy_cf, target_cf)
        except Exception:
            pass


_migrate_legacy_local_data_if_needed()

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


def get_default_pc_name() -> str:
    """Mengambil nama komputer Windows secara otomatis (misal: PC-RUMAH / LAPTOP)."""
    raw = os.environ.get("COMPUTERNAME") or socket.gethostname() or "PC Utama"
    return raw.strip()[:32] or "PC Utama"


def get_default_mounts() -> List[Dict[str, str]]:
    """
    Mendeteksi secara otomatis semua drive penyimpanan yang terpasang di PC mana pun
    (misal C:, D:, H:, dst.) + pintasan folder Downloads.
    """
    if IS_CLOUD_SERVER:
        return []

    mounts: List[Dict[str, str]] = []

    if os.name == "nt":
        # DRIVE_REMOVABLE = 2, DRIVE_FIXED = 3
        try:
            get_drive_type = ctypes.windll.kernel32.GetDriveTypeW
        except Exception:
            get_drive_type = None

        for letter in string.ascii_uppercase:
            root = f"{letter}:\\"
            if not Path(root).exists():
                continue
            if get_drive_type is not None:
                dtype = get_drive_type(root)
                if dtype not in (2, 3):
                    continue
            mounts.append({
                "id": f"ssd_{letter.lower()}",
                "label": f"⚡ SSD {letter}:",
                "path": root,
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
            "id": "home_dir",
            "label": "📂 Folder User",
            "path": str(Path.home()),
            "mode": "Pintasan Folder",
        })

    return mounts


DEFAULT_CONFIG: Dict[str, Any] = {
    "pc_name": get_default_pc_name(),
    "pin": "1234",
    "port": 8765,
    "hide_system_folders": True,
    "enable_cloudflare_tunnel": True,
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash-lite",
    "supabase_url": "",
    "supabase_key": "",
    "vercel_url": "",
    "setup_completed": False,
    "mounts": get_default_mounts(),
}


def load_config() -> Dict[str, Any]:
    """Membaca konfigurasi dari %APPDATA%\\PyVault\\config.json + override Env Vars."""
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

    if not (merged.get("pc_name") or "").strip():
        merged["pc_name"] = get_default_pc_name()

    if os.environ.get("PYVAULT_PIN") is not None:
        merged["pin"] = os.environ["PYVAULT_PIN"].strip()
    if os.environ.get("GEMINI_API_KEY"):
        merged["gemini_api_key"] = os.environ["GEMINI_API_KEY"].strip()
    if os.environ.get("SUPABASE_URL"):
        merged["supabase_url"] = os.environ["SUPABASE_URL"].strip().rstrip("/")
    if os.environ.get("SUPABASE_KEY"):
        merged["supabase_key"] = os.environ["SUPABASE_KEY"].strip()

    if not IS_CLOUD_SERVER:
        # Filter mount yang drive-nya benar-benar ada di PC ini (penting jika config disalin antar PC)
        valid_mounts = [m for m in merged.get("mounts", []) if Path(m.get("path", "")).exists()]
        if not valid_mounts:
            valid_mounts = get_default_mounts()
            merged["mounts"] = valid_mounts

    return merged


def save_config(cfg: Dict[str, Any]) -> None:
    """Menyimpan konfigurasi ke %APPDATA%\\PyVault\\config.json."""
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def has_supabase_configured(cfg: Dict[str, Any] | None = None) -> bool:
    c = cfg or load_config()
    return bool((c.get("supabase_url") or "").strip() and (c.get("supabase_key") or "").strip())


def get_local_wifi_ip() -> str:
    if IS_CLOUD_SERVER:
        return "cloud"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


# ==================== KODE SAMBUNG (CONNECT CODE ANTAR PC) ====================

def encode_connect_code(cfg: Dict[str, Any] | None = None) -> str:
    """
    Menggabungkan Supabase URL, Supabase Key, Gemini Key, PIN, & Link Vercel
    menjadi 1 teks ringkas 'PYV1:...' supaya saat install di PC ke-2 / Laptop
    cukup copy-paste 1 baris ini saja!
    """
    c = cfg or load_config()
    payload = {
        "p": str(c.get("pin", "1234")).strip(),
        "u": (c.get("supabase_url") or "").strip().rstrip("/"),
        "k": (c.get("supabase_key") or "").strip(),
        "g": (c.get("gemini_api_key") or "").strip(),
        "v": (c.get("vercel_url") or "").strip(),
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"PYV1:{b64}"


def decode_connect_code(code: str) -> Dict[str, str]:
    """Membaca kembali Kode Sambung 'PYV1:...' menjadi dictionary setting."""
    clean = code.strip()
    if not clean.startswith("PYV1:"):
        raise ValueError("Format Kode Sambung tidak valid (harus diawali PYV1:).")
    b64 = clean[5:]
    pad = "=" * ((4 - len(b64) % 4) % 4)
    raw = base64.urlsafe_b64decode(b64 + pad)
    data = json.loads(raw.decode("utf-8"))
    return {
        "pin": str(data.get("p", "1234")).strip(),
        "supabase_url": str(data.get("u", "")).strip().rstrip("/"),
        "supabase_key": str(data.get("k", "")).strip(),
        "gemini_api_key": str(data.get("g", "")).strip(),
        "vercel_url": str(data.get("v", "")).strip(),
    }


# ==================== WINDOWS STARTUP AUTO-RUN ====================

def get_autostart_command() -> str:
    if IS_FROZEN_EXE:
        return f'"{sys.executable}"'
    launcher = Path(__file__).resolve().parent.parent / "pc_launcher.py"
    return f'"{sys.executable}" "{launcher}"'


def is_autostart_enabled() -> bool:
    if os.name != "nt" or IS_CLOUD_SERVER:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, "PyVaultBrain")
            return bool(val)
    except Exception:
        return False


def set_autostart_enabled(enabled: bool, custom_exe_path: str | None = None) -> bool:
    if os.name != "nt" or IS_CLOUD_SERVER:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                cmd = f'"{custom_exe_path}"' if custom_exe_path else get_autostart_command()
                winreg.SetValueEx(key, "PyVaultBrain", 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(key, "PyVaultBrain")
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False
