"""
app/supabase_cloud.py
---------------------------------------------------------
Modul koneksi ke Supabase Cloud 24/7 menggunakan Python httpx:
- Menyimpan & mengunduh file Cloud Vault (tetap aktif walau PC mati!)
- Membuat Signed Upload & Signed Download URL (supaya file besar tidak kena
  batas 4.5 MB milik Vercel Serverless!)
- Menyimpan riwayat Clipboard Bersama & teks dokumen untuk AI Second Brain
- Melaporkan & mengecek status Heartbeat PC Rumah (Online / Offline + URL Tunnel SSD)
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import httpx

from app.config import load_config

BUCKET_NAME = "pyvault-files"


def _sb_creds() -> tuple[str, str]:
    cfg = load_config()
    url = (cfg.get("supabase_url") or "").strip().rstrip("/")
    key = (cfg.get("supabase_key") or "").strip()
    return url, key


def _sb_headers(key: str, extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    h = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
    }
    if extra:
        h.update(extra)
    return h


async def ensure_storage_bucket() -> None:
    """Memastikan bucket 'pyvault-files' sudah ada di Supabase Storage."""
    url, key = _sb_creds()
    if not url or not key:
        return
    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.post(
            f"{url}/storage/v1/bucket",
            headers=_sb_headers(key, {"Content-Type": "application/json"}),
            json={"id": BUCKET_NAME, "name": BUCKET_NAME, "public": False},
        )


# ==================== STORAGE (UPLOAD & SIGNED URL) ====================

async def sb_upload_file_bytes(storage_path: str, content: bytes, content_type: str = "application/octet-stream") -> None:
    url, key = _sb_creds()
    await ensure_storage_bucket()
    encoded_path = quote(storage_path, safe="/")
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{url}/storage/v1/object/{BUCKET_NAME}/{encoded_path}",
            headers=_sb_headers(key, {"Content-Type": content_type, "x-upsert": "true"}),
            content=content,
        )
        resp.raise_for_status()


async def sb_create_signed_upload(storage_path: str) -> Dict[str, str]:
    """
    Membuat Signed Upload URL agar HP/PC bisa upload file besar (>4.5 MB)
    langsung ke Supabase Storage tanpa terbentur limit Vercel Serverless.
    """
    url, key = _sb_creds()
    await ensure_storage_bucket()
    encoded_path = quote(storage_path, safe="/")
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{url}/storage/v1/object/upload/sign/{BUCKET_NAME}/{encoded_path}",
            headers=_sb_headers(key, {"Content-Type": "application/json"}),
            json={},
        )
        resp.raise_for_status()
        data = resp.json()
        rel_url = data.get("url", "")
        full_signed_url = f"{url}/storage/v1{rel_url}" if rel_url.startswith("/") else f"{url}/{rel_url}"
        return {
            "signed_url": full_signed_url,
            "token": data.get("token", ""),
            "storage_path": storage_path,
        }


async def sb_create_signed_download(storage_path: str, filename: str, expires_in: int = 3600) -> str:
    """Membuat link download langsung berkecepatan tinggi dari Supabase Storage."""
    url, key = _sb_creds()
    encoded_path = quote(storage_path, safe="/")
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{url}/storage/v1/object/sign/{BUCKET_NAME}/{encoded_path}",
            headers=_sb_headers(key, {"Content-Type": "application/json"}),
            json={"expiresIn": expires_in},
        )
        resp.raise_for_status()
        signed_rel = resp.json().get("signedURL", "")
        dl_param = f"&download={quote(filename)}"
        if signed_rel.startswith("/"):
            return f"{url}/storage/v1{signed_rel}{dl_param}"
        return f"{url}/{signed_rel}{dl_param}"


async def sb_download_bytes(storage_path: str) -> bytes:
    url, key = _sb_creds()
    encoded_path = quote(storage_path, safe="/")
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(
            f"{url}/storage/v1/object/{BUCKET_NAME}/{encoded_path}",
            headers=_sb_headers(key),
        )
        resp.raise_for_status()
        return resp.content


async def sb_delete_storage_object(storage_path: str) -> None:
    url, key = _sb_creds()
    async with httpx.AsyncClient(timeout=15.0) as client:
        await client.request(
            "DELETE",
            f"{url}/storage/v1/object/{BUCKET_NAME}",
            headers=_sb_headers(key, {"Content-Type": "application/json"}),
            json={"prefixes": [storage_path]},
        )


# ==================== TABEL DATABASE CLOUD VAULT ====================

async def sb_insert_file_record(record: Dict[str, Any]) -> None:
    url, key = _sb_creds()
    payload = {
        "id": record["id"],
        "name": record["name"],
        "storage_path": record["stored_name"],
        "category": record["category"],
        "size_bytes": record["size_bytes"],
        "size_fmt": record["size_fmt"],
        "created_at_fmt": record["created_at"],
        "summary": record["summary"],
        "extracted_text": record.get("extracted_text", ""),
    }
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            f"{url}/rest/v1/pyvault_files",
            headers=_sb_headers(key, {"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates"}),
            json=payload,
        )
        resp.raise_for_status()


async def sb_fetch_files(include_text: bool = False) -> List[Dict[str, Any]]:
    url, key = _sb_creds()
    cols = "*" if include_text else "id,name,storage_path,category,size_bytes,size_fmt,created_at_fmt,summary"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{url}/rest/v1/pyvault_files?select={cols}&order=created_ts.desc",
            headers=_sb_headers(key),
        )
        resp.raise_for_status()
        rows = resp.json()

    result = []
    for r in rows:
        item = {
            "id": r["id"],
            "name": r["name"],
            "stored_name": r["storage_path"],
            "category": r["category"],
            "size_bytes": r["size_bytes"],
            "size_fmt": r["size_fmt"],
            "created_at": r["created_at_fmt"],
            "summary": r["summary"],
        }
        if include_text:
            item["extracted_text"] = r.get("extracted_text", "")
        result.append(item)
    return result


async def sb_get_single_file(file_id: str) -> Optional[Dict[str, Any]]:
    url, key = _sb_creds()
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            f"{url}/rest/v1/pyvault_files?id=eq.{quote(file_id)}&select=*",
            headers=_sb_headers(key),
        )
        resp.raise_for_status()
        rows = resp.json()
        return rows[0] if rows else None


async def sb_delete_file_record(file_id: str) -> None:
    row = await sb_get_single_file(file_id)
    if row and row.get("storage_path"):
        await sb_delete_storage_object(row["storage_path"])
    url, key = _sb_creds()
    async with httpx.AsyncClient(timeout=15.0) as client:
        await client.delete(
            f"{url}/rest/v1/pyvault_files?id=eq.{quote(file_id)}",
            headers=_sb_headers(key),
        )


# ==================== TABEL CLIPBOARD SYNC 24/7 ====================

async def sb_list_clipboard() -> List[Dict[str, Any]]:
    url, key = _sb_creds()
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(
            f"{url}/rest/v1/pyvault_clipboard?select=id,text,source,created_at&order=created_ts.desc&limit=50",
            headers=_sb_headers(key),
        )
        resp.raise_for_status()
        return resp.json()


async def sb_insert_clipboard(item: Dict[str, Any]) -> None:
    url, key = _sb_creds()
    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.post(
            f"{url}/rest/v1/pyvault_clipboard",
            headers=_sb_headers(key, {"Content-Type": "application/json"}),
            json=item,
        )
        resp.raise_for_status()


async def sb_delete_clipboard(clip_id: str) -> None:
    url, key = _sb_creds()
    async with httpx.AsyncClient(timeout=12.0) as client:
        await client.delete(
            f"{url}/rest/v1/pyvault_clipboard?id=eq.{quote(clip_id)}",
            headers=_sb_headers(key),
        )


# ==================== HEARTBEAT STATUS PC RUMAH (ONLINE / OFFLINE) ====================

def sb_push_pc_heartbeat_sync(tunnel_url: str, local_url: str, pc_online: bool = True) -> bool:
    """
    Dipanggil secara berkala oleh background thread di PC Rumah untuk memberi tahu
    Server Cloud bahwa PC sedang NYALA beserta link Cloudflare Tunnel SSD-nya!
    """
    url, key = _sb_creds()
    if not url or not key:
        return False

    payload = {
        "id": "main_pc",
        "tunnel_url": tunnel_url,
        "local_url": local_url,
        "pc_online": pc_online,
        "updated_ts": datetime.now(timezone.utc).isoformat(),
    }
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{url}/rest/v1/pyvault_pc_status",
                headers=_sb_headers(key, {
                    "Content-Type": "application/json",
                    "Prefer": "resolution=merge-duplicates",
                }),
                json=payload,
            )
            return resp.status_code < 300
    except Exception:
        return False


async def sb_get_remote_pc_status() -> Dict[str, Any]:
    """
    Mengecek apakah PC Rumah mengirim sinyal hidup dalam 75 detik terakhir.
    Jika PC dimatikan, otomatis terdeteksi Offline!
    """
    url, key = _sb_creds()
    if not url or not key:
        return {"pc_online": False, "tunnel_url": "", "local_url": ""}

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{url}/rest/v1/pyvault_pc_status?id=eq.main_pc&select=*",
                headers=_sb_headers(key),
            )
            if resp.status_code != 200:
                return {"pc_online": False, "tunnel_url": "", "local_url": ""}
            rows = resp.json()
            if not rows:
                return {"pc_online": False, "tunnel_url": "", "local_url": ""}

            row = rows[0]
            if not row.get("pc_online"):
                return {"pc_online": False, "tunnel_url": "", "local_url": row.get("local_url", "")}

            updated_str = row.get("updated_ts", "")
            is_fresh = False
            if updated_str:
                updated_dt = datetime.fromisoformat(updated_str.replace("Z", "+00:00"))
                age_seconds = (datetime.now(timezone.utc) - updated_dt).total_seconds()
                is_fresh = age_seconds <= 75

            return {
                "pc_online": is_fresh,
                "tunnel_url": row.get("tunnel_url", "") if is_fresh else "",
                "local_url": row.get("local_url", ""),
            }
    except Exception:
        return {"pc_online": False, "tunnel_url": "", "local_url": ""}
