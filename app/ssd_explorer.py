"""
app/ssd_explorer.py
---------------------------------------------------------
Modul inti untuk menjelajahi Multi-Folder & Full SSD (C: dan H:) dari HP:
- Membaca isi folder & subfolder dengan cepat memakai os.scandir()
- Mencegah celah keamanan Path Traversal (keluar dari folder yang diizinkan)
- Menampilkan sisa kapasitas SSD (Free / Total GB)
- Mendukung ambil (download) file kecil maupun file besar (bergiga-giga)
  secara streaming tanpa membebani RAM PC.
"""

import os
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, UploadFile

from app.config import HIDDEN_SYSTEM_ITEMS, load_config

# Daftar ekstensi file yang sudah terkompresi dari sananya.
# Saat membungkus folder SSD ke .zip, file jenis ini memakai mode ZIP_STORED
# agar proses pembuatan ZIP ratusan MB / bergiga-giga selesai super cepat tanpa membebani CPU!
PRECOMPRESSED_EXTS = {
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".mp3", ".aac", ".ogg", ".flac",
    ".jpg", ".jpeg", ".png", ".webp", ".gif", ".zip", ".rar", ".7z", ".gz",
    ".apk", ".exe", ".msi", ".pdf", ".docx", ".xlsx", ".pptx",
}


def format_size(num_bytes: float) -> str:
    """Mengubah ukuran byte menjadi teks yang mudah dibaca (KB, MB, GB)."""
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if abs(num_bytes) < 1024.0:
            return f"{num_bytes:.0f} B" if unit == "B" else f"{num_bytes:.1f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.1f} PB"


def get_mount_by_id(mount_id: str) -> Dict[str, str]:
    """Mencari konfigurasi SSD / Folder berdasarkan ID-nya."""
    cfg = load_config()
    for m in cfg.get("mounts", []):
        if m["id"] == mount_id:
            return m
    raise HTTPException(status_code=404, detail=f"Mount '{mount_id}' tidak ditemukan.")


def resolve_safe_path(mount_id: str, subpath: str = "") -> Path:
    """
    Menggabungkan path SSD/Folder utama dengan subfolder yang diklik di HP,
    sekaligus memastikan path tetap berada di dalam SSD/Folder tersebut (Aman!).
    """
    mount = get_mount_by_id(mount_id)
    root_path = Path(mount["path"]).resolve()

    if not root_path.exists():
        raise HTTPException(status_code=404, detail=f"Lokasi SSD/Folder tidak ditemukan: {root_path}")

    clean_sub = subpath.strip().lstrip("/\\")
    target_path = (root_path / clean_sub).resolve() if clean_sub else root_path

    # Pastikan target_path masih berada di dalam root_path
    try:
        target_path.relative_to(root_path)
    except ValueError:
        raise HTTPException(status_code=403, detail="Akses ditolak: di luar batas SSD/Folder yang diizinkan.")

    if not target_path.exists():
        raise HTTPException(status_code=404, detail="File atau subfolder tidak ditemukan.")

    return target_path


def get_mounts_with_usage() -> List[Dict[str, Any]]:
    """
    Mengambil daftar semua SSD & Pintasan Folder beserta info kapasitas
    penyimpanan SSD-nya (Total, Terpakai, Sisa).
    """
    cfg = load_config()
    result: List[Dict[str, Any]] = []

    for m in cfg.get("mounts", []):
        p = Path(m["path"])
        exists = p.exists()
        disk_info = None
        if exists:
            try:
                usage = shutil.disk_usage(p)
                used_pct = round((usage.used / usage.total) * 100, 1) if usage.total else 0
                disk_info = {
                    "total_fmt": format_size(usage.total),
                    "free_fmt": format_size(usage.free),
                    "used_fmt": format_size(usage.used),
                    "used_percent": used_pct,
                }
            except Exception:
                disk_info = None

        result.append({
            **m,
            "exists": exists,
            "disk": disk_info,
        })
    return result


def list_directory(mount_id: str, subpath: str = "", search_query: str = "") -> Dict[str, Any]:
    """
    Membaca isi folder/subfolder di SSD dengan sangat cepat menggunakan os.scandir.
    Folder diurutkan paling atas, diikuti file berdasarkan nama.
    """
    cfg = load_config()
    hide_sys = cfg.get("hide_system_folders", True)
    mount = get_mount_by_id(mount_id)
    root_path = Path(mount["path"]).resolve()
    target_dir = resolve_safe_path(mount_id, subpath)

    if not target_dir.is_dir():
        raise HTTPException(status_code=400, detail="Target bukan sebuah folder.")

    is_drive_root = (target_dir == root_path) and (len(root_path.parts) == 1)
    q_lower = search_query.strip().lower()

    folders: List[Dict[str, Any]] = []
    files: List[Dict[str, Any]] = []

    try:
        with os.scandir(target_dir) as entries:
            for entry in entries:
                name = entry.name
                name_low = name.lower()

                # Sembunyikan file/folder sistem Windows yang sensitif
                if hide_sys:
                    if name_low in HIDDEN_SYSTEM_ITEMS:
                        continue
                    if is_drive_root and name.startswith("$"):
                        continue

                if q_lower and q_lower not in name_low:
                    continue

                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                    stat = entry.stat(follow_symlinks=False)
                    mtime = datetime.fromtimestamp(stat.st_mtime).strftime("%d %b %Y, %H:%M")
                except PermissionError:
                    # Lewati folder sistem Windows yang terkunci permission
                    continue
                except OSError:
                    continue

                rel_path = str(Path(entry.path).resolve().relative_to(root_path)).replace("\\", "/")

                if is_dir:
                    folders.append({
                        "name": name,
                        "is_dir": True,
                        "rel_path": rel_path,
                        "size_bytes": 0,
                        "size_fmt": "Folder",
                        "modified": mtime,
                        "ext": "",
                    })
                else:
                    ext = Path(name).suffix.lower()
                    size_b = stat.st_size
                    # Label ukuran untuk memudahkan identifikasi file kecil vs file gede di HP
                    if size_b >= 500 * 1024 * 1024:
                        size_tag = "File Gede"
                    elif size_b >= 20 * 1024 * 1024:
                        size_tag = "Sedang"
                    else:
                        size_tag = "File Kecil"

                    files.append({
                        "name": name,
                        "is_dir": False,
                        "rel_path": rel_path,
                        "size_bytes": size_b,
                        "size_fmt": format_size(size_b),
                        "size_tag": size_tag,
                        "modified": mtime,
                        "ext": ext,
                    })
    except PermissionError:
        raise HTTPException(status_code=403, detail="Folder ini diproteksi oleh sistem Windows.")

    folders.sort(key=lambda x: x["name"].lower())
    files.sort(key=lambda x: x["name"].lower())

    # Buat struktur breadcrumb supaya navigasi kembali di layar HP sangat mudah
    rel_current = "" if target_dir == root_path else str(target_dir.relative_to(root_path)).replace("\\", "/")
    breadcrumbs = [{"label": mount["label"], "subpath": ""}]
    if rel_current:
        parts = rel_current.split("/")
        acc = []
        for p in parts:
            acc.append(p)
            breadcrumbs.append({"label": p, "subpath": "/".join(acc)})

    parent_subpath: Optional[str] = None
    if rel_current:
        parent_parts = rel_current.split("/")[:-1]
        parent_subpath = "/".join(parent_parts)

    return {
        "mount": mount,
        "is_drive_root": is_drive_root,
        "current_subpath": rel_current,
        "display_path": str(target_dir),
        "parent_subpath": parent_subpath,
        "breadcrumbs": breadcrumbs,
        "folder_count": len(folders),
        "file_count": len(files),
        "items": folders + files,
    }


def create_ssd_folder_zip(mount_id: str, subpath: str = "") -> tuple[Path, str]:
    """
    Membungkus seluruh isi sebuah folder (termasuk subfolder di dalamnya) di SSD
    menjadi 1 file .zip sementara di disk (hemat RAM!) agar HP tinggal download 1x saja.
    """
    cfg = load_config()
    hide_sys = cfg.get("hide_system_folders", True)
    target_dir = resolve_safe_path(mount_id, subpath)

    if not target_dir.is_dir():
        raise HTTPException(status_code=400, detail="Target yang dipilih bukan sebuah folder.")

    # Cegah men-ZIP root drive utuh seperti C:\ atau H:\ secara tidak sengaja
    if len(target_dir.parts) == 1:
        raise HTTPException(
            status_code=400,
            detail="Tidak dapat men-ZIP seluruh drive SSD sekaligus. Silakan pilih folder di dalamnya!",
        )

    folder_title = target_dir.name or "Folder_SSD"
    safe_zip_name = f"{folder_title}.zip"

    tmp_fd, tmp_path_str = tempfile.mkstemp(suffix=".zip", prefix="pyvault_ssd_")
    os.close(tmp_fd)
    tmp_zip_path = Path(tmp_path_str)

    files_added = 0
    try:
        with zipfile.ZipFile(tmp_zip_path, "w", allowZip64=True) as zf:
            for root, dirs, files in os.walk(target_dir):
                if hide_sys:
                    dirs[:] = [
                        d for d in dirs
                        if d.lower() not in HIDDEN_SYSTEM_ITEMS and not d.startswith("$")
                    ]

                root_p = Path(root)
                for fname in files:
                    if hide_sys and fname.lower() in HIDDEN_SYSTEM_ITEMS:
                        continue
                    full_f = root_p / fname
                    try:
                        rel_inside = full_f.relative_to(target_dir)
                        arcname = str(Path(folder_title) / rel_inside).replace("\\", "/")
                        ext = full_f.suffix.lower()
                        comp = zipfile.ZIP_STORED if ext in PRECOMPRESSED_EXTS else zipfile.ZIP_DEFLATED
                        zf.write(full_f, arcname=arcname, compress_type=comp)
                        files_added += 1
                    except (PermissionError, OSError):
                        # Lewati jika ada 1 file yang sedang dikunci aplikasi Windows lain
                        continue

            # Jika folder ternyata kosong melompong, tetap buat entry folder-nya agar ZIP valid
            if files_added == 0:
                zf.writestr(f"{folder_title}/", b"")

        return tmp_zip_path, safe_zip_name
    except Exception as exc:
        try:
            tmp_zip_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail=f"Gagal membungkus folder ke ZIP: {exc}")


def save_uploaded_file_to_ssd(mount_id: str, subpath: str, upload: UploadFile) -> Dict[str, Any]:
    """
    Menyimpan file kiriman dari HP langsung ke folder SSD yang sedang dibuka.
    Menggunakan teknik chunk-streaming (per 1 MB) supaya kirim video bergiga-giga
    dari HP ke SSD PC tetap ringan dan tidak membuat RAM penuh!
    """
    target_dir = resolve_safe_path(mount_id, subpath)
    if not target_dir.is_dir():
        raise HTTPException(status_code=400, detail="Tujuan upload harus berupa folder.")

    safe_name = Path(upload.filename or "kiriman_hp.bin").name
    dest_path = target_dir / safe_name

    # Jika nama file sudah ada, tambahkan angka otomatis agar file lama tidak tertimpa
    if dest_path.exists():
        stem = dest_path.stem
        suffix = dest_path.suffix
        counter = 1
        while dest_path.exists():
            dest_path = target_dir / f"{stem}_{counter}{suffix}"
            counter += 1

    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(upload.file, buffer, length=1024 * 1024)

    size_b = dest_path.stat().st_size
    return {
        "name": dest_path.name,
        "saved_to": str(dest_path),
        "size_fmt": format_size(size_b),
    }
