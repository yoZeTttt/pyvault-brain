"""
app/cloud_provisioning.py
---------------------------------------------------------
Mesin Otomasi Cloud "Tinggal Pakai" untuk Installer & Setup Wizard PyVault:
1. Tes Koneksi Langsung (Supabase Storage/DB & Google Gemini AI)
2. Otomasi Supabase Management API (menggunakan Personal Access Token sbp_...):
   - Cek daftar project / buat project baru otomatis di region Singapore
   - Tunggu database siap lalu jalankan SETUP_SUPABASE.sql otomatis!
   - Ambil Project URL & Secret Key (service_role / sb_secret) otomatis!
3. Otomasi Vercel REST API (menggunakan Vercel Access Token):
   - Buat project Vercel & isi Environment Variables otomatis
   - Upload seluruh kode web Python + PWA langsung ke Vercel TANPA GitHub!
   - Pantau proses build sampai READY dan kembalikan link https://...vercel.app!

Catatan Keamanan: Token akun Supabase (sbp_...) & Token Vercel HANYA dipakai di RAM
selama proses setup berlangsung dan TIDAK PERNAH disimpan ke disk/config.json.
"""

import base64
import io
import re
import secrets
import time
import zipfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.config import BASE_DIR

# SQL lengkap tersemat langsung agar 100% selalu tersedia di dalam file .exe mandiri
EMBEDDED_SETUP_SQL = """
create table if not exists public.pyvault_files (
  id text primary key,
  name text not null,
  storage_path text not null,
  category text not null default 'Dokumen',
  size_bytes bigint not null default 0,
  size_fmt text not null default '0 B',
  created_at_fmt text not null default '',
  summary text not null default '',
  extracted_text text not null default '',
  created_ts timestamptz not null default now()
);

create table if not exists public.pyvault_clipboard (
  id text primary key,
  text text not null,
  source text not null default 'Perangkat',
  created_at text not null default '',
  created_ts timestamptz not null default now()
);

create table if not exists public.pyvault_pc_status (
  id text primary key,
  tunnel_url text not null default '',
  local_url text not null default '',
  pc_online boolean not null default false,
  updated_ts timestamptz not null default now()
);

insert into storage.buckets (id, name, public)
values ('pyvault-files', 'pyvault-files', false)
on conflict (id) do nothing;

grant usage on schema public to service_role, anon, authenticated;
grant all on table public.pyvault_files, public.pyvault_clipboard, public.pyvault_pc_status to service_role;
""".strip()


# ==================== 1. TES KONEKSI SUPABASE & GEMINI ====================

def test_cloud_connections_sync(
    supabase_url: str,
    supabase_key: str,
    gemini_api_key: str = "",
) -> Dict[str, Any]:
    """Menguji apakah URL/Key Supabase dan API Key Gemini benar-benar valid & siap pakai."""
    sb_url = (supabase_url or "").strip().rstrip("/")
    sb_key = (supabase_key or "").strip()
    gem_key = (gemini_api_key or "").strip()

    result: Dict[str, Any] = {
        "supabase_ok": False,
        "supabase_msg": "Belum diisi",
        "gemini_ok": False,
        "gemini_msg": "Tidak diisi (opsional — memakai pencarian pintar Python lokal)",
    }

    if sb_url and sb_key:
        headers = {"apikey": sb_key, "Authorization": f"Bearer {sb_key}"}
        try:
            with httpx.Client(timeout=12.0) as client:
                # Pastikan bucket ada / bisa diakses
                r_b = client.get(f"{sb_url}/storage/v1/bucket", headers=headers)
                if r_b.status_code != 200:
                    result["supabase_msg"] = f"Gagal akses Storage (HTTP {r_b.status_code}) — pastikan memakai Secret/service_role key!"
                else:
                    # Pastikan bucket pyvault-files dibuat jika belum ada
                    buckets = [b.get("id") for b in r_b.json() if isinstance(b, dict)]
                    if "pyvault-files" not in buckets:
                        client.post(
                            f"{sb_url}/storage/v1/bucket",
                            headers={**headers, "Content-Type": "application/json"},
                            json={"id": "pyvault-files", "name": "pyvault-files", "public": False},
                        )

                    # Cek akses tabel pyvault_files
                    r_t = client.get(f"{sb_url}/rest/v1/pyvault_files?select=id&limit=1", headers=headers)
                    if r_t.status_code == 200:
                        result["supabase_ok"] = True
                        result["supabase_msg"] = "Terhubung sempurna (Tabel & Storage siap!)"
                    elif r_t.status_code == 403:
                        result["supabase_msg"] = "Tabel terkunci izin GRANT (jalankan SETUP_SUPABASE.sql)!"
                    elif r_t.status_code == 404:
                        result["supabase_msg"] = "Tabel belum ada (jalankan SETUP_SUPABASE.sql terlebih dahulu)!"
                    else:
                        result["supabase_msg"] = f"Respon tabel HTTP {r_t.status_code}: {r_t.text[:120]}"
        except Exception as exc:
            result["supabase_msg"] = f"Koneksi gagal: {exc}"

    if gem_key:
        test_models = ["gemini-2.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-flash-lite-latest"]
        try:
            with httpx.Client(timeout=10.0) as client:
                last_code = 0
                for m in test_models:
                    r_g = client.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={gem_key}",
                        json={"contents": [{"parts": [{"text": "OK"}]}]},
                    )
                    last_code = r_g.status_code
                    if r_g.status_code == 200:
                        result["gemini_ok"] = True
                        result["gemini_msg"] = f"Valid & Aktif ({m})"
                        break
                    if r_g.status_code in (400, 403) and "API_KEY_INVALID" in r_g.text:
                        result["gemini_msg"] = "API Key Gemini tidak valid!"
                        break
                if not result["gemini_ok"] and "tidak valid" not in result["gemini_msg"]:
                    result["gemini_msg"] = f"Gagal/sibuk (HTTP {last_code}) — cek kembali API Key."
        except Exception as exc:
            result["gemini_msg"] = f"Gagal menghubungi Gemini: {exc}"

    return result


# ==================== 2. OTOMASI SUPABASE MANAGEMENT API ====================

def supabase_list_projects_sync(pat_token: str) -> List[Dict[str, Any]]:
    """Mengambil daftar project Supabase milik user menggunakan Personal Access Token (sbp_...)."""
    token = pat_token.strip()
    if not token:
        raise ValueError("Token Supabase (sbp_...) belum diisi.")

    with httpx.Client(timeout=20.0) as client:
        resp = client.get(
            "https://api.supabase.com/v1/projects",
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code == 401:
            raise ValueError("Token Supabase tidak valid! Pastikan menyalin Personal Access Token (diawali sbp_...).")
        resp.raise_for_status()
        return resp.json()


def supabase_provision_auto_sync(
    pat_token: str,
    project_name: str = "pyvault-brain",
    region: str = "ap-southeast-1",
    existing_ref: Optional[str] = None,
    log_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, str]:
    """
    Membuat atau memilih project Supabase, menjalankan SETUP_SUPABASE.sql otomatis,
    dan mengambil Project URL + Secret API Key secara otomatis!
    """
    def log(msg: str):
        if log_cb:
            log_cb(msg)

    token = pat_token.strip()
    auth_headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    with httpx.Client(timeout=30.0) as client:
        log("🔍 Memeriksa akun & daftar project Supabase...")
        projects = supabase_list_projects_sync(token)

        target_ref = existing_ref
        if not target_ref:
            # Cek apakah sudah ada project dengan nama yang sama
            for p in projects:
                if p.get("name", "").strip().lower() == project_name.strip().lower():
                    target_ref = p.get("id")
                    log(f"✅ Menemukan project '{p.get('name')}' ({target_ref}), menggunakan project ini...")
                    break

        if not target_ref:
            # Ambil organization_id pertama milik user
            r_org = client.get("https://api.supabase.com/v1/organizations", headers=auth_headers)
            r_org.raise_for_status()
            orgs = r_org.json()
            if not orgs:
                raise RuntimeError("Akun Supabase kamu belum memiliki Organization. Buat Organization di dashboard Supabase dulu.")
            org_id = orgs[0]["id"]

            # Buat password database acak yang kuat
            alphabet = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
            db_pass = "".join(secrets.choice(alphabet) for _ in range(18)) + "Aa1!"

            log(f"🚀 Membuat project Supabase baru '{project_name}' (Region Singapore)...")
            r_create = client.post(
                "https://api.supabase.com/v1/projects",
                headers=auth_headers,
                json={
                    "name": project_name.strip() or "pyvault-brain",
                    "organization_id": org_id,
                    "db_pass": db_pass,
                    "region": region,
                },
            )
            if r_create.status_code >= 400:
                raise RuntimeError(f"Gagal membuat project Supabase ({r_create.status_code}): {r_create.text[:220]}")
            created = r_create.json()
            target_ref = created["id"]
            log(f"⏳ Project dibuat (ref: {target_ref}). Menunggu server database siap (~45-90 detik)...")

        # Tunggu sampai status project ACTIVE_HEALTHY
        for attempt in range(36):
            r_proj = client.get(f"https://api.supabase.com/v1/projects/{target_ref}", headers=auth_headers)
            if r_proj.status_code == 200:
                st = r_proj.json().get("status", "")
                if st == "ACTIVE_HEALTHY":
                    log("✅ Database Supabase sudah AKTIF!")
                    break
                log(f"⏳ Menunggu database siap (status: {st})... [{attempt * 5} dtk]")
            time.sleep(5)
        else:
            log("⚠️ Database masih menyiapkan layanan tambahan, mencoba lanjut injeksi SQL...")

        # Upload & jalankan SETUP_SUPABASE.sql otomatis!
        log("📤 Mengunggah & menjalankan tabel SQL + izin GRANT otomatis ke Supabase...")
        sql_ok = False
        last_sql_err = ""
        for attempt in range(6):
            r_sql = client.post(
                f"https://api.supabase.com/v1/projects/{target_ref}/database/query",
                headers=auth_headers,
                json={"query": EMBEDDED_SETUP_SQL},
            )
            if r_sql.status_code < 300:
                sql_ok = True
                log("✅ Tabel pyvault_files, pyvault_clipboard, pyvault_pc_status, & Bucket Storage berhasil dibuat!")
                break
            last_sql_err = f"HTTP {r_sql.status_code}: {r_sql.text[:180]}"
            time.sleep(5)

        if not sql_ok:
            raise RuntimeError(f"Gagal menjalankan SQL otomatis ({last_sql_err})")

        # Ambil Secret / service_role API Key otomatis!
        log("🔑 Mengambil Project URL & Secret Key Supabase...")
        secret_key = ""
        for _ in range(5):
            r_keys = client.get(
                f"https://api.supabase.com/v1/projects/{target_ref}/api-keys?reveal=true",
                headers=auth_headers,
            )
            if r_keys.status_code == 200:
                keys_list = r_keys.json()
                # Prioritaskan secret key baru (sb_secret_...) atau service_role JWT
                for k_item in keys_list:
                    val = (k_item.get("api_key") or "").strip()
                    k_type = (k_item.get("type") or "").lower()
                    k_name = (k_item.get("name") or "").lower()
                    if val and (k_type == "secret" or k_name == "service_role" or val.startswith("sb_secret_")):
                        secret_key = val
                        break
                if secret_key:
                    break

                # Jika belum ada secret key di daftar, buat secret key baru via API
                r_new_k = client.post(
                    f"https://api.supabase.com/v1/projects/{target_ref}/api-keys",
                    headers=auth_headers,
                    json={"type": "secret", "name": "pyvault_auto_secret"},
                )
                if r_new_k.status_code < 300:
                    secret_key = (r_new_k.json().get("api_key") or "").strip()
                    if secret_key:
                        break
            time.sleep(4)

        if not secret_key:
            raise RuntimeError("Gagal mengambil Secret / service_role key dari project Supabase.")

        sb_url = f"https://{target_ref}.supabase.co"
        log(f"🎉 Supabase siap dipakai: {sb_url}")
        return {
            "supabase_url": sb_url,
            "supabase_key": secret_key,
            "project_ref": target_ref,
        }


# ==================== 3. OTOMASI VERCEL DIRECT DEPLOY (TANPA GITHUB!) ====================

# Daftar file kode sumber web yang di-upload ke Vercel
VERCEL_WEB_FILES = [
    "vercel.json",
    "requirements.txt",
    "app/__init__.py",
    "app/config.py",
    "app/main.py",
    "app/ssd_explorer.py",
    "app/supabase_cloud.py",
    "app/tunnel_agent.py",
    "app/vault_brain.py",
    "app/cloud_provisioning.py",
    "static/index.html",
    "static/manifest.json",
    "static/sw.js",
    "static/icons/apple-touch-icon.png",
    "static/icons/icon-192.png",
    "static/icons/icon-512.png",
    "static/icons/icon-maskable-512.png",
]


def _collect_vercel_deployment_files() -> List[Dict[str, str]]:
    """
    Mengambil file kode sumber web PyVault (baik dari zip bundle di dalam .exe
    maupun langsung dari folder projek) lalu mengubahnya ke format Base64 Vercel API.
    """
    bundle_zip = BASE_DIR / "static" / "vercel_bundle.zip"
    files_payload: List[Dict[str, str]] = []

    if bundle_zip.exists():
        with zipfile.ZipFile(bundle_zip, "r") as zf:
            for name in zf.namelist():
                if name.endswith("/"):
                    continue
                raw = zf.read(name)
                files_payload.append({
                    "file": name.replace("\\", "/"),
                    "data": base64.b64encode(raw).decode("ascii"),
                    "encoding": "base64",
                })
        return files_payload

    for rel_path in VERCEL_WEB_FILES:
        full_p = BASE_DIR / rel_path
        if full_p.exists() and full_p.is_file():
            raw = full_p.read_bytes()
            files_payload.append({
                "file": rel_path.replace("\\", "/"),
                "data": base64.b64encode(raw).decode("ascii"),
                "encoding": "base64",
            })

    if not files_payload:
        raise RuntimeError("Bundel kode sumber web untuk Vercel tidak ditemukan.")
    return files_payload


def vercel_deploy_auto_sync(
    vercel_token: str,
    project_name: str,
    env_vars: Dict[str, str],
    log_cb: Optional[Callable[[str], None]] = None,
) -> Dict[str, str]:
    """
    Membuat project di Vercel, mengisi Environment Variables otomatis, dan meng-upload
    seluruh kode web langsung ke Production Vercel tanpa perlu akun GitHub!
    """
    def log(msg: str):
        if log_cb:
            log_cb(msg)

    token = vercel_token.strip()
    if not token:
        raise ValueError("Token Vercel belum diisi.")

    slug = re.sub(r"[^a-z0-9-]+", "-", project_name.strip().lower()).strip("-") or "pyvault-brain"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    with httpx.Client(timeout=60.0) as client:
        log("🔍 Memverifikasi akun Vercel...")
        r_user = client.get("https://api.vercel.com/v2/user", headers=headers)
        if r_user.status_code == 401 or r_user.status_code == 403:
            raise ValueError("Token Vercel tidak valid! Buat token baru di vercel.com/account/tokens.")
        r_user.raise_for_status()

        # Pastikan project ada di akun user
        log(f"📦 Menyiapkan project Vercel '{slug}'...")
        r_check = client.get(f"https://api.vercel.com/v9/projects/{slug}", headers=headers)
        if r_check.status_code == 404:
            r_mk = client.post(
                "https://api.vercel.com/v10/projects",
                headers=headers,
                json={"name": slug},
            )
            if r_mk.status_code == 409:
                slug = f"{slug}-{secrets.token_hex(2)}"
                log(f"ℹ️ Nama sudah terpakai, mengganti nama project ke '{slug}'...")
                r_mk2 = client.post("https://api.vercel.com/v10/projects", headers=headers, json={"name": slug})
                r_mk2.raise_for_status()
            elif r_mk.status_code >= 400:
                raise RuntimeError(f"Gagal menyiapkan project Vercel ({r_mk.status_code}): {r_mk.text[:200]}")

        # Simpan Environment Variables (upsert=true)
        log("🔐 Mengisi Environment Variables otomatis ke Vercel (PIN, Supabase, Gemini)...")
        for k, v in env_vars.items():
            if v is None or str(v).strip() == "":
                continue
            r_env = client.post(
                f"https://api.vercel.com/v10/projects/{slug}/env?upsert=true",
                headers=headers,
                json={
                    "key": k,
                    "value": str(v).strip(),
                    "type": "encrypted",
                    "target": ["production", "preview", "development"],
                },
            )
            if r_env.status_code >= 400:
                raise RuntimeError(f"Gagal menyimpan variabel {k} ke Vercel: {r_env.text[:180]}")

        # Kumpulkan & upload file website langsung ke /v13/deployments
        files_payload = _collect_vercel_deployment_files()
        log(f"🚀 Mengunggah {len(files_payload)} file website PyVault langsung ke server Vercel...")
        r_dep = client.post(
            "https://api.vercel.com/v13/deployments?skipAutoDetectionConfirmation=1",
            headers=headers,
            json={
                "name": slug,
                "project": slug,
                "target": "production",
                "files": files_payload,
                "projectSettings": {
                    "framework": None,
                },
            },
        )
        if r_dep.status_code >= 400:
            raise RuntimeError(f"Gagal memulai deployment Vercel ({r_dep.status_code}): {r_dep.text[:220]}")

        dep_data = r_dep.json()
        dep_id = dep_data["id"]

        # Pantau status build sampai READY
        prod_url = f"https://{slug}.vercel.app"
        for attempt in range(40):
            r_st = client.get(f"https://api.vercel.com/v13/deployments/{dep_id}", headers=headers)
            if r_st.status_code == 200:
                st_json = r_st.json()
                state = st_json.get("readyState") or st_json.get("status") or ""
                aliases = st_json.get("alias") or []
                if aliases:
                    prod_url = f"https://{aliases[0]}"
                if state == "READY":
                    log(f"🎉 Website Cloud 24/7 siap dibuka: {prod_url}")
                    return {"vercel_url": prod_url, "project_name": slug}
                if state in ("ERROR", "CANCELED"):
                    err_msg = st_json.get("errorMessage") or "Build error di Vercel"
                    raise RuntimeError(f"Build Vercel gagal ({state}): {err_msg}")
                log(f"⏳ Vercel sedang mem-build aplikasi Python kamu ({state})... [{attempt * 3} dtk]")
            time.sleep(3)

        return {"vercel_url": prod_url, "project_name": slug}
