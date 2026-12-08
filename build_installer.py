"""
build_installer.py
---------------------------------------------------------
Skrip Otomatis Pembuat Installer Mandiri 'PyVault-Setup.exe':
1. Membuat ikon aplikasi Windows (static/icons/pyvault.ico)
2. Membungkus kode sumber web ke static/vercel_bundle.zip (agar dari dalam .exe
   tetap bisa meng-upload website ke Vercel tanpa GitHub & tanpa Python!)
3. Mengompilasi aplikasi utama 'PyVault.exe' menggunakan PyInstaller
4. Memaketkan 'PyVault' ke dalam satu file installer tunggal:
   OUTPUT_INSTALLER/PyVault-Setup.exe
"""

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

from app.cloud_provisioning import VERCEL_WEB_FILES

ROOT = Path(__file__).resolve().parent
BUILD_DIR = ROOT / "build"
DIST_DIR = ROOT / "dist"
OUTPUT_DIR = ROOT / "OUTPUT_INSTALLER"
ICO_PATH = ROOT / "static" / "icons" / "pyvault.ico"
VERCEL_BUNDLE_ZIP = ROOT / "static" / "vercel_bundle.zip"
APP_PAYLOAD_ZIP = BUILD_DIR / "pyvault_app_payload.zip"


def step_1_make_ico():
    print("[1/4] Membuat ikon Windows pyvault.ico...")
    src_png = ROOT / "static" / "icons" / "icon-512.png"
    img = Image.open(src_png).convert("RGBA")
    img.save(ICO_PATH, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def step_2_pack_vercel_web_bundle():
    print("[2/4] Membungkus kode web untuk fitur Deploy Vercel Otomatis...")
    if VERCEL_BUNDLE_ZIP.exists():
        VERCEL_BUNDLE_ZIP.unlink()
    with zipfile.ZipFile(VERCEL_BUNDLE_ZIP, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in VERCEL_WEB_FILES:
            p = ROOT / rel
            if p.exists():
                zf.write(p, arcname=rel)
    print(f"      -> {VERCEL_BUNDLE_ZIP.name} ({VERCEL_BUNDLE_ZIP.stat().st_size // 1024} KB)")


def step_3_build_pyvault_app():
    print("[3/4] Mengompilasi PyVault.exe (mandiri tanpa Python)...")
    for folder in [DIST_DIR / "PyVault", BUILD_DIR / "PyVault"]:
        if folder.exists():
            shutil.rmtree(folder)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name", "PyVault",
        "--icon", str(ICO_PATH),
        "--add-data", f"{ROOT / 'static'};static",
        "--collect-submodules", "uvicorn",
        "--hidden-import", "multipart",
        "--hidden-import", "python_multipart",
        "--hidden-import", "pypdf",
        "--hidden-import", "docx",
        str(ROOT / "pc_launcher.py"),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    app_dir = DIST_DIR / "PyVault"
    assert (app_dir / "PyVault.exe").exists(), "PyVault.exe gagal dibuat!"

    print("      Memadatkan paket aplikasi ke pyvault_app_payload.zip...")
    BUILD_DIR.mkdir(parents=True, exist_ok=True)
    if APP_PAYLOAD_ZIP.exists():
        APP_PAYLOAD_ZIP.unlink()

    with zipfile.ZipFile(APP_PAYLOAD_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for file_p in app_dir.rglob("*"):
            if file_p.is_file():
                rel = file_p.relative_to(app_dir)
                zf.write(file_p, arcname=str(rel))

    shutil.copy2(ICO_PATH, BUILD_DIR / "pyvault.ico")
    print(f"      -> Payload aplikasi siap ({APP_PAYLOAD_ZIP.stat().st_size // (1024 * 1024)} MB)")


def step_4_build_single_file_installer():
    print("[4/4] Membungkus menjadi 1 file Installer: OUTPUT_INSTALLER/PyVault-Setup.exe...")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name", "PyVault-Setup",
        "--icon", str(ICO_PATH),
        "--distpath", str(OUTPUT_DIR),
        "--add-data", f"{APP_PAYLOAD_ZIP};.",
        "--add-data", f"{ICO_PATH};.",
        "--add-data", f"{ROOT / 'static'};static",
        str(ROOT / "installer_main.py"),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    final_exe = OUTPUT_DIR / "PyVault-Setup.exe"
    assert final_exe.exists(), "PyVault-Setup.exe gagal dibuat!"
    size_mb = round(final_exe.stat().st_size / (1024 * 1024), 1)
    print("=" * 62)
    print(f"SELESAI! Installer siap dibagikan: {final_exe} ({size_mb} MB)")
    print("=" * 62)


if __name__ == "__main__":
    step_1_make_ico()
    step_2_pack_vercel_web_bundle()
    step_3_build_pyvault_app()
    step_4_build_single_file_installer()
