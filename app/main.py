"""
app/main.py
---------------------------------------------------------
Server Hybrid PyVault Brain (FastAPI):
- Bisa berjalan di PC Rumah (akses penuh SSD C: & H: + Cloud Vault + Auto-Tunnel)
- Bisa berjalan di Cloud Vercel 24/7 (Cloud Vault + Clipboard + Ask AI tetap hidup
  meskipun PC Rumah MATI, dan otomatis menyambungkan HP ke Tunnel SSD PC saat PC NYALA!)
"""

import hashlib
import io
import re
from pathlib import Path
from typing import Optional

import qrcode
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.background import BackgroundTask

from app.cloud_provisioning import test_cloud_connections_sync
from app.config import (
    BASE_DIR,
    IS_CLOUD_SERVER,
    decode_connect_code,
    encode_connect_code,
    get_local_wifi_ip,
    has_supabase_configured,
    is_autostart_enabled,
    load_config,
    save_config,
    set_autostart_enabled,
)
from app.ssd_explorer import (
    create_ssd_folder_zip,
    get_mounts_with_usage,
    list_directory,
    resolve_safe_path,
    save_uploaded_file_to_ssd,
)
from app.supabase_cloud import sb_get_remote_pc_status, sb_push_pc_heartbeat_sync, sb_remove_pc_record
from app.tunnel_agent import get_current_tunnel_url, get_tunnel_status_msg
from app.vault_brain import (
    add_clipboard_item,
    add_file_to_vault_from_upload,
    ask_ai_brain,
    create_vault_batch_zip,
    delete_clipboard_item,
    delete_vault_file,
    finalize_direct_cloud_upload,
    list_clipboard,
    list_vault_files,
    pin_ssd_file_to_vault,
    prepare_direct_cloud_upload,
    resolve_vault_download,
)

app = FastAPI(
    title="PyVault Brain Hybrid",
    description="Hybrid Personal Cloud Vault 24/7, Multi-SSD Explorer (C: & H:), dan AI Second Brain",
    version="2.0.0",
)

# Izinkan CORS agar Web App Cloud (https://...vercel.app) di HP bisa langsung
# memanggil Tunnel HTTPS PC Rumah (https://...trycloudflare.com) untuk akses SSD C: & H:
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = BASE_DIR / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ==================== AUTENTIKASI PIN ====================

def _make_token(pin: str) -> str:
    return hashlib.sha256(f"pyvault-salt::{pin}".encode("utf-8")).hexdigest()


def verify_auth(
    x_pyvault_token: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> bool:
    cfg = load_config()
    pin = str(cfg.get("pin", "")).strip()
    if not pin:
        return True

    expected = _make_token(pin)
    provided = x_pyvault_token or token
    if provided != expected:
        raise HTTPException(status_code=401, detail="PIN salah atau sesi belum login.")
    return True


# ==================== MODEL DATA REQUEST ====================

class LoginRequest(BaseModel):
    pin: str


class ClipboardCreate(BaseModel):
    text: str
    source: str = "Web Dashboard"


class AiAskRequest(BaseModel):
    question: str
    doc_id: str = "all"


class MountCreateRequest(BaseModel):
    label: str
    path: str
    mode: str = "Pintasan Folder"


class PinSsdRequest(BaseModel):
    mount_id: str
    subpath: str


class PrepareUploadRequest(BaseModel):
    filename: str


class FinalizeUploadRequest(BaseModel):
    file_id: str
    orig_name: str
    storage_path: str
    size_bytes: int


class SettingsUpdateRequest(BaseModel):
    pc_name: Optional[str] = None
    pin: Optional[str] = None
    gemini_api_key: Optional[str] = None
    supabase_url: Optional[str] = None
    supabase_key: Optional[str] = None
    vercel_url: Optional[str] = None
    connect_code: Optional[str] = None
    autostart: Optional[bool] = None
    hide_system_folders: Optional[bool] = None


class ConnectionTestRequest(BaseModel):
    supabase_url: Optional[str] = None
    supabase_key: Optional[str] = None
    gemini_api_key: Optional[str] = None


# ==================== ENDPOINT HALAMAN UTAMA & INFO HYBRID ====================

@app.get("/", response_class=HTMLResponse)
def serve_pwa_dashboard():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return HTMLResponse("<h1>PyVault Brain sedang disiapkan...</h1>")
    return HTMLResponse(index_file.read_text(encoding="utf-8"))


@app.get("/sw.js")
def serve_service_worker():
    """Service Worker harus disajikan dari root (/) agar aplikasi HP (PWA) bisa di-install."""
    sw_file = STATIC_DIR / "sw.js"
    return Response(
        content=sw_file.read_text(encoding="utf-8"),
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
    )


@app.get("/manifest.json")
def serve_manifest():
    return Response(
        content=(STATIC_DIR / "manifest.json").read_text(encoding="utf-8"),
        media_type="application/manifest+json",
    )


@app.get("/api/ping")
def ping_health():
    return {"ok": True, "is_cloud_server": IS_CLOUD_SERVER}


@app.post("/api/auth/login")
def login_with_pin(req: LoginRequest):
    cfg = load_config()
    current_pin = str(cfg.get("pin", "")).strip()
    if current_pin and req.pin.strip() != current_pin:
        raise HTTPException(status_code=401, detail="PIN yang dimasukkan salah!")
    return {
        "ok": True,
        "token": _make_token(current_pin) if current_pin else "no-pin",
    }


@app.get("/api/system/info")
async def system_info(_: bool = Depends(verify_auth)):
    cfg = load_config()
    has_sb = has_supabase_configured(cfg)

    if IS_CLOUD_SERVER:
        remote_pc = await sb_get_remote_pc_status()
        return {
            "is_cloud_server": True,
            "has_supabase": has_sb,
            "pc_online": remote_pc["pc_online"],
            "pc_tunnel_url": remote_pc["tunnel_url"],
            "active_pc_name": remote_pc.get("active_pc_name", ""),
            "pcs": remote_pc.get("pcs", []),
            "mobile_url": remote_pc["tunnel_url"] or remote_pc["local_url"],
            "has_gemini_key": bool((cfg.get("gemini_api_key") or "").strip()),
            "hide_system_folders": cfg.get("hide_system_folders", True),
        }

    ip = get_local_wifi_ip()
    port = cfg.get("port", 8765)
    local_url = f"http://{ip}:{port}"
    tunnel_url = get_current_tunnel_url()
    pc_name = cfg.get("pc_name", "PC Utama")
    return {
        "is_cloud_server": False,
        "has_supabase": has_sb,
        "pc_online": True,
        "pc_name": pc_name,
        "active_pc_name": pc_name,
        "pcs": [{"id": pc_name, "name": pc_name, "pc_online": True, "tunnel_url": tunnel_url, "local_url": local_url}],
        "local_ip": ip,
        "port": port,
        "mobile_url": local_url,
        "pc_tunnel_url": tunnel_url,
        "vercel_url": cfg.get("vercel_url", ""),
        "tunnel_status": get_tunnel_status_msg(),
        "autostart": is_autostart_enabled(),
        "connect_code": encode_connect_code(cfg) if has_sb else "",
        "has_gemini_key": bool((cfg.get("gemini_api_key") or "").strip()),
        "hide_system_folders": cfg.get("hide_system_folders", True),
    }


@app.get("/api/system/qr")
def generate_mobile_qr(target: str = Query(default="local")):
    """Membuat gambar QR Code untuk alamat Wi-Fi Lokal maupun link 4G/5G Luar Rumah."""
    cfg = load_config()
    ip = get_local_wifi_ip()
    port = cfg.get("port", 8765)
    url = get_current_tunnel_url() if (target == "tunnel" and get_current_tunnel_url()) else f"http://{ip}:{port}"

    qr = qrcode.QRCode(box_size=7, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


# ==================== ENDPOINT SSD EXPLORER (KHUSUS SAAT PC NYALA) ====================

def _require_local_pc():
    if IS_CLOUD_SERVER:
        raise HTTPException(
            status_code=503,
            detail="PC Rumah sedang mati/offline. Gunakan tab Cloud Vault 24/7 atau nyalakan PC Rumah.",
        )


@app.get("/api/mounts")
def api_get_mounts(_: bool = Depends(verify_auth)):
    _require_local_pc()
    return {"mounts": get_mounts_with_usage()}


@app.post("/api/mounts")
def api_add_mount(req: MountCreateRequest, _: bool = Depends(verify_auth)):
    _require_local_pc()
    target = Path(req.path.strip())
    if not target.exists() or not target.is_dir():
        raise HTTPException(status_code=400, detail=f"Folder/SSD tidak ditemukan di PC: {req.path}")

    cfg = load_config()
    slug = re.sub(r"[^a-z0-9]+", "_", req.label.lower()).strip("_") or "folder"
    existing_ids = {m["id"] for m in cfg.get("mounts", [])}
    mount_id = slug
    idx = 2
    while mount_id in existing_ids:
        mount_id = f"{slug}_{idx}"
        idx += 1

    cfg.setdefault("mounts", []).append({
        "id": mount_id,
        "label": req.label.strip(),
        "path": str(target),
        "mode": req.mode,
    })
    save_config(cfg)
    return {"ok": True, "mounts": get_mounts_with_usage()}


@app.delete("/api/mounts/{mount_id}")
def api_remove_mount(mount_id: str, _: bool = Depends(verify_auth)):
    _require_local_pc()
    cfg = load_config()
    mounts = cfg.get("mounts", [])
    if len(mounts) <= 1:
        raise HTTPException(status_code=400, detail="Minimal harus ada 1 SSD atau Folder yang aktif.")
    cfg["mounts"] = [m for m in mounts if m["id"] != mount_id]
    save_config(cfg)
    return {"ok": True, "mounts": get_mounts_with_usage()}


@app.get("/api/ssd/browse")
def api_browse_ssd(
    mount_id: str = Query(...),
    subpath: str = Query(default=""),
    q: str = Query(default=""),
    _: bool = Depends(verify_auth),
):
    _require_local_pc()
    return list_directory(mount_id=mount_id, subpath=subpath, search_query=q)


@app.get("/api/ssd/download")
def api_download_from_ssd(
    mount_id: str = Query(...),
    subpath: str = Query(...),
    inline: bool = Query(default=False),
    _: bool = Depends(verify_auth),
):
    _require_local_pc()
    file_path = resolve_safe_path(mount_id, subpath)
    if not file_path.is_file():
        raise HTTPException(status_code=400, detail="Target bukan sebuah file.")

    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(file_path),
        filename=file_path.name,
        content_disposition_type=disposition,
    )


def _cleanup_temp_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


@app.get("/api/ssd/download-folder")
def api_download_ssd_folder_zip(
    mount_id: str = Query(...),
    subpath: str = Query(default=""),
    _: bool = Depends(verify_auth),
):
    """Membungkus 1 folder di SSD beserta subfoldernya ke file .zip lalu mengirimkannya ke HP."""
    _require_local_pc()
    zip_path, zip_name = create_ssd_folder_zip(mount_id=mount_id, subpath=subpath)
    return FileResponse(
        path=str(zip_path),
        filename=zip_name,
        media_type="application/zip",
        content_disposition_type="attachment",
        background=BackgroundTask(_cleanup_temp_file, zip_path),
    )


@app.post("/api/ssd/upload")
def api_upload_to_ssd(
    mount_id: str = Form(...),
    subpath: str = Form(default=""),
    file: UploadFile = File(...),
    _: bool = Depends(verify_auth),
):
    _require_local_pc()
    saved = save_uploaded_file_to_ssd(mount_id=mount_id, subpath=subpath, upload=file)
    return {"ok": True, "file": saved}


@app.post("/api/ssd/pin-to-vault")
async def api_pin_ssd_to_vault(req: PinSsdRequest, _: bool = Depends(verify_auth)):
    _require_local_pc()
    file_path = resolve_safe_path(req.mount_id, req.subpath)
    record = await pin_ssd_file_to_vault(file_path)
    return {"ok": True, "file": record}


# ==================== ENDPOINT CLOUD VAULT 24/7 & AI SECOND BRAIN ====================

@app.get("/api/vault/files")
async def api_list_vault(
    category: str = Query(default="all"),
    q: str = Query(default=""),
    _: bool = Depends(verify_auth),
):
    return {"files": await list_vault_files(category=category, query=q)}


@app.post("/api/vault/prepare-upload")
async def api_prepare_cloud_upload(req: PrepareUploadRequest, _: bool = Depends(verify_auth)):
    return await prepare_direct_cloud_upload(req.filename)


@app.post("/api/vault/finalize-upload")
async def api_finalize_cloud_upload(req: FinalizeUploadRequest, _: bool = Depends(verify_auth)):
    rec = await finalize_direct_cloud_upload(
        file_id=req.file_id,
        orig_name=req.orig_name,
        storage_path=req.storage_path,
        size_bytes=req.size_bytes,
    )
    return {"ok": True, "file": rec}


@app.post("/api/vault/upload")
async def api_upload_vault(file: UploadFile = File(...), _: bool = Depends(verify_auth)):
    record = await add_file_to_vault_from_upload(file)
    return {"ok": True, "file": record}


@app.get("/api/vault/download-zip")
async def api_download_vault_zip(
    folder: str = Query(default=""),
    category: str = Query(default="all"),
    q: str = Query(default=""),
    ids: str = Query(default=""),
    _: bool = Depends(verify_auth),
):
    """Mengunduh 1 folder atau semua file di Cloud Vault sekaligus dalam bentuk .zip."""
    info = await create_vault_batch_zip(folder_prefix=folder, category=category, query=q, ids_csv=ids)
    if info["is_cloud_redirect"]:
        return RedirectResponse(url=info["url"], status_code=302)
    return FileResponse(
        path=str(info["path"]),
        filename=info["name"],
        media_type="application/zip",
        content_disposition_type="attachment",
        background=BackgroundTask(_cleanup_temp_file, info["path"]),
    )


@app.get("/api/vault/download/{file_id}")
async def api_download_vault(file_id: str, _: bool = Depends(verify_auth)):
    info = await resolve_vault_download(file_id)
    if info["is_cloud_redirect"]:
        return RedirectResponse(url=info["url"], status_code=302)
    return FileResponse(path=str(info["path"]), filename=info["name"], content_disposition_type="attachment")


@app.delete("/api/vault/files/{file_id}")
async def api_delete_vault(file_id: str, _: bool = Depends(verify_auth)):
    await delete_vault_file(file_id)
    return {"ok": True}


@app.post("/api/ai/ask")
async def api_ask_ai(req: AiAskRequest, _: bool = Depends(verify_auth)):
    return await ask_ai_brain(question=req.question, doc_id=req.doc_id)


# ==================== ENDPOINT CLIPBOARD & PENGATURAN ====================

@app.get("/api/clipboard")
async def api_get_clipboard(_: bool = Depends(verify_auth)):
    return {"items": await list_clipboard()}


@app.post("/api/clipboard")
async def api_add_clipboard(req: ClipboardCreate, _: bool = Depends(verify_auth)):
    item = await add_clipboard_item(text=req.text, source=req.source)
    return {"ok": True, "item": item}


@app.delete("/api/clipboard/{clip_id}")
async def api_del_clipboard(clip_id: str, _: bool = Depends(verify_auth)):
    await delete_clipboard_item(clip_id)
    return {"ok": True}


@app.delete("/api/pcs/{pc_id}")
async def api_remove_pc(pc_id: str, _: bool = Depends(verify_auth)):
    await sb_remove_pc_record(pc_id)
    return {"ok": True}


@app.post("/api/settings/test-connection")
def api_test_connection(req: ConnectionTestRequest, _: bool = Depends(verify_auth)):
    cfg = load_config()
    sb_url = req.supabase_url.strip() if req.supabase_url else cfg.get("supabase_url", "")
    sb_key = req.supabase_key.strip() if req.supabase_key else cfg.get("supabase_key", "")
    gem_key = req.gemini_api_key.strip() if req.gemini_api_key else cfg.get("gemini_api_key", "")
    return test_cloud_connections_sync(sb_url, sb_key, gem_key)


@app.post("/api/settings")
def api_update_settings(req: SettingsUpdateRequest, _: bool = Depends(verify_auth)):
    if IS_CLOUD_SERVER:
        raise HTTPException(
            status_code=400,
            detail="Di server Cloud Vercel, ubah PIN / API Key melalui menu Environment Variables Vercel.",
        )

    cfg = load_config()
    old_pc_name = (cfg.get("pc_name") or "").strip()

    # Jika pengguna menempelkan Kode Sambung (PYV1:...), ekstrak otomatis seluruh key!
    if req.connect_code and req.connect_code.strip():
        try:
            decoded = decode_connect_code(req.connect_code)
            for k, v in decoded.items():
                if v:
                    cfg[k] = v
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

    if req.pc_name is not None and req.pc_name.strip():
        cfg["pc_name"] = req.pc_name.strip()[:40]
    if req.pin is not None and req.pin.strip():
        cfg["pin"] = req.pin.strip()
    if req.gemini_api_key is not None and req.gemini_api_key.strip():
        cfg["gemini_api_key"] = req.gemini_api_key.strip()
    if req.supabase_url is not None and req.supabase_url.strip():
        cfg["supabase_url"] = req.supabase_url.strip().rstrip("/")
    if req.supabase_key is not None and req.supabase_key.strip():
        cfg["supabase_key"] = req.supabase_key.strip()
    if req.vercel_url is not None and req.vercel_url.strip():
        cfg["vercel_url"] = req.vercel_url.strip().rstrip("/")
    if req.hide_system_folders is not None:
        cfg["hide_system_folders"] = req.hide_system_folders
    if req.autostart is not None:
        set_autostart_enabled(req.autostart)

    cfg["setup_completed"] = True
    save_config(cfg)

    if has_supabase_configured(cfg):
        port = int(cfg.get("port", 8765))
        local_url = f"http://{get_local_wifi_ip()}:{port}"
        if old_pc_name and old_pc_name != cfg.get("pc_name"):
            sb_push_pc_heartbeat_sync("", local_url, pc_online=False, pc_name=old_pc_name)
        sb_push_pc_heartbeat_sync(get_current_tunnel_url(), local_url, pc_online=True, pc_name=cfg.get("pc_name"))

    new_pin = str(cfg.get("pin", "")).strip()
    return {
        "ok": True,
        "new_token": _make_token(new_pin) if new_pin else "no-pin",
        "has_gemini_key": bool((cfg.get("gemini_api_key") or "").strip()),
        "has_supabase": has_supabase_configured(cfg),
        "connect_code": encode_connect_code(cfg) if has_supabase_configured(cfg) else "",
    }
