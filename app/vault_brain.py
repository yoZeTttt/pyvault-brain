"""
app/vault_brain.py
---------------------------------------------------------
Modul Hybrid untuk Vault 24/7, Clipboard Sync, & AI Second Brain:
- Otomatis menggunakan SUPABASE CLOUD 24/7 jika SUPABASE_URL & SUPABASE_KEY sudah diisi
  (sehingga tetap aktif 100% di HP pakai kuota meskipun PC Rumah MATI!).
- Otomatis fallback ke penyimpanan lokal JSON/Disk jika Supabase belum diisi.
"""

import asyncio
import json
import os
import re
import shutil
import tempfile
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException, UploadFile

from app.config import DATA_DIR, IS_CLOUD_SERVER, VAULT_FILES_DIR, has_supabase_configured, load_config
from app.ssd_explorer import PRECOMPRESSED_EXTS, format_size
from app.supabase_cloud import (
    sb_create_signed_download,
    sb_create_signed_upload,
    sb_delete_clipboard,
    sb_delete_file_record,
    sb_download_bytes,
    sb_fetch_files,
    sb_get_single_file,
    sb_insert_clipboard,
    sb_insert_file_record,
    sb_list_clipboard,
    sb_upload_file_bytes,
)

DB_PATH = DATA_DIR / "vault_db.json"

TEXT_EXTENSIONS = {
    ".txt", ".md", ".py", ".csv", ".json", ".log", ".ini", ".yaml", ".yml", ".html", ".js", ".css"
}


def _load_db() -> Dict[str, Any]:
    if not DB_PATH.exists():
        initial = {
            "clipboard": [
                {
                    "id": "welcome-clip",
                    "text": "Selamat datang di PyVault Brain! Paste link atau teks di sini untuk pindah cepat PC ↔ HP.",
                    "source": "Sistem PyVault",
                    "created_at": datetime.now().strftime("%d %b %H:%M"),
                }
            ],
            "files": [],
        }
        _save_db(initial)
        return initial

    try:
        with open(DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"clipboard": [], "files": []}


def _save_db(data: Dict[str, Any]) -> None:
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


# ==================== CLIPBOARD SYNC (CLOUD / LOKAL) ====================

async def list_clipboard() -> List[Dict[str, Any]]:
    if has_supabase_configured():
        try:
            return await sb_list_clipboard()
        except Exception:
            pass
    return _load_db().get("clipboard", [])


async def add_clipboard_item(text: str, source: str = "Perangkat") -> Dict[str, Any]:
    clean = text.strip()
    if not clean:
        raise HTTPException(status_code=400, detail="Teks clipboard tidak boleh kosong.")

    item = {
        "id": uuid.uuid4().hex[:10],
        "text": clean,
        "source": source,
        "created_at": datetime.now().strftime("%d %b %H:%M"),
    }

    if has_supabase_configured():
        await sb_insert_clipboard(item)
        return item

    db = _load_db()
    db.setdefault("clipboard", []).insert(0, item)
    db["clipboard"] = db["clipboard"][:50]
    _save_db(db)
    return item


async def delete_clipboard_item(clip_id: str) -> None:
    if has_supabase_configured():
        await sb_delete_clipboard(clip_id)
        return

    db = _load_db()
    db["clipboard"] = [c for c in db.get("clipboard", []) if c["id"] != clip_id]
    _save_db(db)


# ==================== EKSTRAKSI TEKS & KATEGORI OTOMATIS ====================

def detect_category(filename: str, extracted_text: str) -> str:
    ext = Path(filename).suffix.lower()
    combined = (filename + " " + extracted_text[:1500]).lower()

    finance_words = ["rupiah", "rp ", "rp.", "invoice", "struk", "tagihan", "pengeluaran", "gaji", "transfer", "total"]
    if any(w in combined for w in finance_words) or ext in {".xlsx", ".xls", ".csv"}:
        return "Keuangan"
    if ext in {".apk", ".zip", ".rar", ".7z", ".exe", ".msi"}:
        return "Aplikasi"
    if ext in {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mkv", ".mp3"}:
        return "Media"
    if ext in {".py", ".js", ".html", ".css", ".json"}:
        return "Koding"
    return "Dokumen"


def _clean_display_relpath(raw_name: str) -> str:
    """
    Membersihkan nama file sambil tetap mempertahankan nama folder jika di-upload
    menggunakan tombol '📁 Folder' (misal: 'Materi Kuliah/Bab 1.pdf'), tanpa mengizinkan '..'.
    """
    norm = (raw_name or "dokumen_cloud.bin").replace("\\", "/").strip("/")
    parts = [p.strip() for p in norm.split("/") if p.strip() and p.strip() not in (".", "..")]
    if not parts:
        return "dokumen_cloud.bin"
    # Batasi maksimal kedalaman 4 level supaya tetap rapi di layar HP
    if len(parts) > 4:
        parts = [parts[0]] + parts[-3:]
    return "/".join(parts)


def _make_safe_storage_key(file_id: str, filename: str) -> str:
    """
    Membuat key penyimpanan yang 100% aman untuk Supabase Storage (hanya huruf,
    angka, titik, garis bawah, dan strip) agar nama file yang mengandung karakter
    khusus seperti [ ], #, %, &, spasi, atau emoji TIDAK pernah gagal (InvalidKey)!
    Nama asli file tetap disimpan utuh di kolom 'name' database.
    """
    leaf_name = Path((filename or "file.bin").replace("\\", "/")).name
    p = Path(leaf_name or "file.bin")
    clean_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", p.stem).strip("_")[:60] or "file"
    clean_ext = re.sub(r"[^a-zA-Z0-9.]+", "", p.suffix.lower())[:12]
    return f"{file_id}_{clean_stem}{clean_ext}"


def extract_text_from_file(file_path: Path, max_chars: int = 80000) -> str:
    ext = file_path.suffix.lower()
    raw_out = ""
    try:
        if ext == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            pages_text = []
            total_len = 0
            for idx, page in enumerate(reader.pages, start=1):
                txt = (page.extract_text() or "").strip()
                if txt:
                    chunk = f"[Hal. {idx}] {txt}"
                    pages_text.append(chunk)
                    total_len += len(chunk)
                    if total_len >= max_chars:
                        break
            raw_out = "\n\n".join(pages_text)[:max_chars]

        elif ext == ".docx":
            from docx import Document

            doc = Document(str(file_path))
            paras = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
            raw_out = "\n".join(paras)[:max_chars]

        elif ext in TEXT_EXTENSIONS:
            raw_out = file_path.read_text(encoding="utf-8", errors="ignore")[:max_chars]

    except Exception as exc:
        raw_out = f"(Catatan ekstraksi: {exc})"

    # Hapus karakter null-byte (\x00) dari font PDF agar tidak pernah ditolak PostgreSQL!
    return raw_out.replace("\x00", "")


def build_extractive_summary(filename: str, text: str) -> str:
    if not text.strip():
        ext = Path(filename).suffix.upper() or "FILE"
        return f"File {ext} tersimpan aman di Cloud Vault & siap di-download kapan saja dari HP."

    cleaned = re.sub(r"\s+", " ", text).strip()
    preview = cleaned[:240]
    if len(cleaned) > 240:
        preview += "..."
    return preview


# Daftar model Gemini lengkap (diurutkan dari yang paling ringan & stabil).
# Saat jam sibuk (HTTP 503), Python otomatis beralih ke model lain yang kosong!
GEMINI_MODEL_CHAIN = [
    "gemini-2.5-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-3.6-flash",
    "gemini-3.7-flash",
    "gemini-3.8-flash",
    "gemini-3.1-flash-lite",
]


def _extract_gemini_reply(data: Dict[str, Any]) -> Optional[str]:
    """Mengambil teks jawaban utama dari response JSON Gemini API."""
    try:
        parts = data["candidates"][0]["content"]["parts"]
        normal_texts = [p["text"] for p in parts if "text" in p and not p.get("thought")]
        if normal_texts:
            return "\n".join(normal_texts).strip()
        if parts and "text" in parts[-1]:
            return parts[-1]["text"].strip()
    except Exception:
        return None
    return None


async def _try_one_gemini_model(client: httpx.AsyncClient, api_key: str, model_name: str, prompt: str) -> tuple[Optional[str], str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    try:
        resp = await client.post(url, json={"contents": [{"parts": [{"text": prompt}]}]})
        if resp.status_code == 200:
            txt = _extract_gemini_reply(resp.json())
            if txt:
                return txt, model_name
        return None, f"{model_name} -> HTTP {resp.status_code}"
    except Exception as exc:
        return None, f"{model_name} -> {type(exc).__name__}"


async def _call_gemini_with_fallback(api_key: str, prompt: str, timeout_sec: float = 9.0) -> tuple[Optional[str], str]:
    """
    Mencoba model Gemini satu per satu dengan batas waktu singkat (9 detik).
    Jika semua sedang penuh (503) di detik tersebut, tunggu 1.2 detik lalu jalankan
    balapan paralel (race) pada 3 model tercepat supaya anti-gagal di jam sibuk!
    """
    last_err = ""
    async with httpx.AsyncClient(timeout=timeout_sec) as client:
        for model_name in GEMINI_MODEL_CHAIN:
            txt, info = await _try_one_gemini_model(client, api_key, model_name, prompt)
            if txt:
                return txt, info
            last_err = info

        # Putaran cadangan paralel setelah jeda singkat apabila semua kena lonjakan 503
        await asyncio.sleep(1.2)
        fast_trio = ["gemini-2.5-flash-lite", "gemini-3.5-flash-lite", "gemini-3.6-flash"]
        tasks = [asyncio.create_task(_try_one_gemini_model(client, api_key, m, prompt)) for m in fast_trio]
        for coro in asyncio.as_completed(tasks):
            txt, info = await coro
            if txt:
                for t in tasks:
                    if not t.done():
                        t.cancel()
                return txt, info
            last_err = info

    return None, last_err


async def maybe_generate_gemini_summary(filename: str, text: str) -> Optional[str]:
    cfg = load_config()
    api_key = (cfg.get("gemini_api_key") or "").strip()
    if not api_key or not text.strip():
        return None

    prompt = (
        f"Ringkas isi dokumen bernama '{filename}' berikut dalam Bahasa Indonesia "
        f"maksimal 2 kalimat padat dan jelas:\n\n{text[:10000]}"
    )
    # Timeout singkat (4.5 detik) saat upload banyak file agar antrean upload ngebut & tidak timeout di Vercel
    reply, _ = await _call_gemini_with_fallback(api_key, prompt, timeout_sec=4.5)
    return reply


# ==================== MANAJEMEN FILE VAULT (CLOUD 24/7 + LOKAL) ====================

async def list_vault_files(category: str = "all", query: str = "") -> List[Dict[str, Any]]:
    q = query.strip().lower()

    if has_supabase_configured():
        files = await sb_fetch_files(include_text=bool(q))
    else:
        files = _load_db().get("files", [])

    result = []
    for f in files:
        if category and category != "all" and f.get("category") != category:
            continue
        if q:
            haystack = f"{f.get('name', '')} {f.get('summary', '')} {f.get('extracted_text', '')}".lower()
            if q not in haystack:
                continue
        item_copy = {k: v for k, v in f.items() if k != "extracted_text"}
        result.append(item_copy)

    return result


async def prepare_direct_cloud_upload(filename: str) -> Dict[str, Any]:
    """
    Membuat Signed Upload URL ke Supabase Storage dengan key ASCII aman agar
    semua nama file (termasuk folder path, spasi, kurung siku, #, %) berhasil 100%!
    """
    if not has_supabase_configured():
        return {"direct_cloud": False}

    file_id = uuid.uuid4().hex[:12]
    orig_name = _clean_display_relpath(filename or "dokumen_cloud.bin")
    storage_path = _make_safe_storage_key(file_id, orig_name)
    signed = await sb_create_signed_upload(storage_path)
    return {
        "direct_cloud": True,
        "file_id": file_id,
        "orig_name": orig_name,
        "storage_path": storage_path,
        "signed_url": signed["signed_url"],
    }


async def finalize_direct_cloud_upload(file_id: str, orig_name: str, storage_path: str, size_bytes: int) -> Dict[str, Any]:
    """Setelah file mendarat di Supabase Storage, ekstrak teksnya (jika PDF/Word/TXT) & simpan ke DB."""
    ext = Path(orig_name).suffix.lower()
    extracted = ""

    # Hanya unduh sementara untuk ekstraksi teks apabila ukuran wajar (< 25 MB) dan tipe dokumen
    if ext in ({".pdf", ".docx"} | TEXT_EXTENSIONS) and size_bytes < 25 * 1024 * 1024:
        try:
            raw_bytes = await sb_download_bytes(storage_path)
            with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                tmp.write(raw_bytes)
                tmp_path = Path(tmp.name)
            extracted = extract_text_from_file(tmp_path)
            try:
                tmp_path.unlink()
            except OSError:
                pass
        except Exception:
            extracted = ""

    category = detect_category(orig_name, extracted)
    ai_summary = await maybe_generate_gemini_summary(orig_name, extracted)
    summary = (ai_summary or build_extractive_summary(orig_name, extracted)).replace("\x00", "")

    record = {
        "id": file_id,
        "name": orig_name,
        "stored_name": storage_path,
        "category": category,
        "size_bytes": size_bytes,
        "size_fmt": format_size(size_bytes),
        "created_at": datetime.now().strftime("%d %b %Y, %H:%M"),
        "summary": summary,
        "extracted_text": extracted,
    }
    await sb_insert_file_record(record)
    return {k: v for k, v in record.items() if k != "extracted_text"}


async def add_file_to_vault_from_upload(upload: UploadFile) -> Dict[str, Any]:
    file_id = uuid.uuid4().hex[:12]
    orig_name = _clean_display_relpath(upload.filename or "dokumen_vault.bin")
    stored_name = _make_safe_storage_key(file_id, orig_name)
    dest_path = VAULT_FILES_DIR / stored_name

    with open(dest_path, "wb") as buffer:
        shutil.copyfileobj(upload.file, buffer, length=1024 * 1024)

    return await _register_vault_file(file_id, orig_name, stored_name, dest_path)


async def pin_ssd_file_to_vault(source_path: Path) -> Dict[str, Any]:
    """Menyalin file pilihan dari SSD (C: / H:) langsung ke Cloud Vault 24/7 & AI Second Brain."""
    if not source_path.exists() or not source_path.is_file():
        raise HTTPException(status_code=404, detail="File sumber di SSD tidak ditemukan.")

    file_id = uuid.uuid4().hex[:12]
    orig_name = source_path.name
    stored_name = _make_safe_storage_key(file_id, orig_name)
    dest_path = VAULT_FILES_DIR / stored_name

    shutil.copy2(source_path, dest_path)
    return await _register_vault_file(file_id, orig_name, stored_name, dest_path)


async def _register_vault_file(file_id: str, orig_name: str, stored_name: str, dest_path: Path) -> Dict[str, Any]:
    extracted = extract_text_from_file(dest_path)
    category = detect_category(orig_name, extracted)
    ai_summary = await maybe_generate_gemini_summary(orig_name, extracted)
    summary = ai_summary or build_extractive_summary(orig_name, extracted)
    size_b = dest_path.stat().st_size

    record = {
        "id": file_id,
        "name": orig_name,
        "stored_name": stored_name,
        "category": category,
        "size_bytes": size_b,
        "size_fmt": format_size(size_b),
        "created_at": datetime.now().strftime("%d %b %Y, %H:%M"),
        "summary": summary,
        "extracted_text": extracted,
    }

    if has_supabase_configured():
        await sb_upload_file_bytes(stored_name, dest_path.read_bytes())
        await sb_insert_file_record(record)
    else:
        db = _load_db()
        db.setdefault("files", []).insert(0, record)
        _save_db(db)

    out = {k: v for k, v in record.items() if k != "extracted_text"}
    out["has_text"] = bool(extracted.strip())
    return out


async def resolve_vault_download(file_id: str) -> Dict[str, Any]:
    """Jika memakai Supabase Cloud, kembalikan Signed URL cepat; jika lokal, kembalikan path file."""
    if has_supabase_configured():
        row = await sb_get_single_file(file_id)
        if not row:
            raise HTTPException(status_code=404, detail="File tidak ditemukan di Cloud Vault.")
        leaf_filename = Path(row["name"].replace("\\", "/")).name
        signed_url = await sb_create_signed_download(row["storage_path"], leaf_filename)
        return {"is_cloud_redirect": True, "url": signed_url}

    db = _load_db()
    for f in db.get("files", []):
        if f["id"] == file_id:
            p = VAULT_FILES_DIR / f["stored_name"]
            if not p.exists():
                raise HTTPException(status_code=404, detail="File fisik tidak ditemukan di Vault lokal.")
            leaf_filename = Path(f["name"].replace("\\", "/")).name
            return {"is_cloud_redirect": False, "path": p, "name": leaf_filename}
    raise HTTPException(status_code=404, detail="ID file Vault tidak ditemukan.")


async def create_vault_batch_zip(
    folder_prefix: str = "",
    category: str = "all",
    query: str = "",
    ids_csv: str = "",
) -> Dict[str, Any]:
    """
    Membungkus satu folder atau banyak file dari Cloud Vault 24/7 menjadi 1 file .zip
    agar pengguna bisa download sekaligus tanpa harus klik satu-satu!
    """
    files = await list_vault_files(category=category, query=query)
    selected_ids = {x.strip() for x in ids_csv.split(",") if x.strip()}
    clean_folder = folder_prefix.strip().strip("/")

    targets = []
    for f in files:
        if selected_ids and f["id"] not in selected_ids:
            continue
        if clean_folder:
            norm_name = f["name"].replace("\\", "/")
            if not (norm_name.startswith(clean_folder + "/") or norm_name == clean_folder):
                continue
        targets.append(f)

    if not targets:
        raise HTTPException(status_code=404, detail="Tidak ada file di Vault yang cocok untuk dibungkus ke ZIP.")

    zip_title = re.sub(r"[^a-zA-Z0-9_\- ]+", "_", clean_folder).strip() if clean_folder else "Cloud_Vault_PyVault"
    zip_filename = f"{zip_title}.zip"

    tmp_fd, tmp_path_str = tempfile.mkstemp(suffix=".zip", prefix="pyvault_cloud_")
    os.close(tmp_fd)
    tmp_zip_path = Path(tmp_path_str)

    use_sb = has_supabase_configured()
    used_arcnames: set[str] = set()

    try:
        with zipfile.ZipFile(tmp_zip_path, "w", allowZip64=True) as zf:
            for item in targets:
                arcname = item["name"].replace("\\", "/").lstrip("/") or "file.bin"
                # Cegah duplikat nama file di dalam ZIP yang sama
                if arcname in used_arcnames:
                    p_arc = Path(arcname)
                    arcname = str(p_arc.with_name(f"{p_arc.stem}_{item['id'][:5]}{p_arc.suffix}")).replace("\\", "/")
                used_arcnames.add(arcname)

                ext = Path(arcname).suffix.lower()
                comp = zipfile.ZIP_STORED if ext in PRECOMPRESSED_EXTS else zipfile.ZIP_DEFLATED

                if use_sb:
                    raw_bytes = await sb_download_bytes(item["stored_name"])
                    zf.writestr(arcname, raw_bytes, compress_type=comp)
                else:
                    local_p = VAULT_FILES_DIR / item["stored_name"]
                    if local_p.exists():
                        zf.write(local_p, arcname=arcname, compress_type=comp)

        zip_size = tmp_zip_path.stat().st_size
        # Jika berjalan di Vercel Serverless dan ukuran ZIP > 3.5 MB,
        # unggah sementara ke Supabase Storage lalu redirect agar tidak kena batas 4.5 MB Vercel!
        if IS_CLOUD_SERVER and use_sb and zip_size > 3_500_000:
            temp_storage_key = f"_temp_zips/{uuid.uuid4().hex[:10]}_{re.sub(r'[^a-zA-Z0-9._-]+', '_', zip_filename)}"
            await sb_upload_file_bytes(temp_storage_key, tmp_zip_path.read_bytes(), content_type="application/zip")
            try:
                tmp_zip_path.unlink(missing_ok=True)
            except OSError:
                pass
            signed_url = await sb_create_signed_download(temp_storage_key, zip_filename, expires_in=1800)
            return {"is_cloud_redirect": True, "url": signed_url}

        return {"is_cloud_redirect": False, "path": tmp_zip_path, "name": zip_filename}
    except Exception as exc:
        try:
            tmp_zip_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise HTTPException(status_code=500, detail=f"Gagal membuat ZIP Cloud Vault: {exc}")


async def delete_vault_file(file_id: str) -> None:
    if has_supabase_configured():
        await sb_delete_file_record(file_id)
        return

    db = _load_db()
    remaining = []
    for f in db.get("files", []):
        if f["id"] == file_id:
            p = VAULT_FILES_DIR / f["stored_name"]
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass
        else:
            remaining.append(f)
    db["files"] = remaining
    _save_db(db)


# ==================== AI SECOND BRAIN (CHAT DOKUMEN) ====================

def _offline_smart_answer(question: str, docs: List[Dict[str, Any]]) -> str:
    if not docs:
        return (
            "Belum ada dokumen di Vault. Coba upload PDF/Word/TXT ke tab **Vault** "
            "atau klik tombol **✨ AI** pada file di **SSD C: / H:** terlebih dahulu!"
        )

    text_docs = [d for d in docs if d.get("extracted_text", "").strip()]
    if not text_docs:
        names = ", ".join(d["name"] for d in docs[:5])
        return (
            f"Ada file di Vault ({names}), namun berupa file non-teks (seperti gambar/ZIP/APK). "
            "Masukkan file PDF, Word (.docx), atau TXT agar isinya bisa dibaca."
        )

    stopwords = {
        "apa", "yang", "dari", "di", "ke", "ini", "itu", "dan", "atau", "berapa",
        "tolong", "dong", "cari", "cariin", "rangkum", "rangkumin", "jelaskan", "isi", "file", "ada"
    }
    keywords = [
        w for w in re.findall(r"[a-zA-Z0-9_]+", question.lower())
        if len(w) >= 3 and w not in stopwords
    ]

    q_low = question.lower()
    if any(k in q_low for k in ["rangkum", "ringkas", "poin", "kesimpulan", "jelaskan"]) and not keywords:
        lines = ["Berikut ringkasan otomatis dari dokumen yang dipilih:\n"]
        for d in text_docs[:4]:
            lines.append(f"• **{d['name']}**: {d.get('summary', '')}")
        lines.append("\n*(Tips: Isi Gemini API Key gratis di menu ⚙️ Pengaturan untuk analisis AI percakapan penuh!)*")
        return "\n".join(lines)

    scored_snippets = []
    for d in text_docs:
        raw_text = d.get("extracted_text", "")
        chunks = re.split(r"(?<=[.!?])\s+|\n+", raw_text)
        for ch in chunks:
            ch_clean = ch.strip()
            if len(ch_clean) < 15:
                continue
            ch_low = ch_clean.lower()
            score = sum(2 if kw in ch_low else 0 for kw in keywords)
            if kw_in_name := sum(1 for kw in keywords if kw in d["name"].lower()):
                score += kw_in_name
            if score > 0:
                scored_snippets.append((score, d["name"], ch_clean[:280]))

    scored_snippets.sort(key=lambda x: x[0], reverse=True)

    if not scored_snippets:
        lines = ["Saya belum menemukan kata kunci persis tersebut, namun berikut ringkasan dokumen yang tersedia:\n"]
        for d in text_docs[:3]:
            lines.append(f"• **{d['name']}**: {d.get('summary', '')}")
        return "\n".join(lines)

    top = scored_snippets[:4]
    answer_lines = ["Ditemukan informasi relevan di dokumen kamu:\n"]
    for _, doc_name, snippet in top:
        answer_lines.append(f"📄 **{doc_name}**:\n\"{snippet}\"\n")
    answer_lines.append("*(Mode Pencarian Lokal Python aktif — tambahkan Gemini API Key di ⚙️ Pengaturan bila ingin jawaban AI generatif)*")
    return "\n".join(answer_lines)


async def ask_ai_brain(question: str, doc_id: str = "all") -> Dict[str, Any]:
    q = question.strip()
    if not q:
        raise HTTPException(status_code=400, detail="Pertanyaan tidak boleh kosong.")

    if has_supabase_configured():
        all_files = await sb_fetch_files(include_text=True)
    else:
        all_files = _load_db().get("files", [])

    target_docs = all_files if doc_id == "all" else [f for f in all_files if f["id"] == doc_id]

    cfg = load_config()
    api_key = (cfg.get("gemini_api_key") or "").strip()

    if not api_key:
        return {
            "mode": "python_local",
            "answer": _offline_smart_answer(q, target_docs),
        }

    # Bagikan kapasitas konteks besar (hingga 280.000 karakter) secara merata ke SELURUH
    # dokumen di Vault agar walaupun ada puluhan file sekaligus, semuanya tetap terbaca AI!
    max_total_budget = 280000
    num_docs = max(len(target_docs), 1)
    per_doc_budget = max(4000, min(50000, max_total_budget // num_docs))

    inventory_lines = [f"TOTAL FILE DI CLOUD VAULT YANG DIPILIH: {len(target_docs)} file"]
    context_blocks = []
    for idx, d in enumerate(target_docs, start=1):
        inventory_lines.append(
            f"{idx}. {d['name']} (Kategori: {d['category']}, Ukuran: {d['size_fmt']}, Ringkasan: {d.get('summary', '')})"
        )
        txt = (d.get("extracted_text") or "").strip()
        if not txt:
            context_blocks.append(
                f"=== DOKUMEN #{idx}: {d['name']} (Kategori: {d['category']}, Ukuran: {d['size_fmt']}) ===\n"
                f"[File non-teks / gambar / arsip — Ringkasan: {d.get('summary', '')}]"
            )
            continue
        excerpt = txt[:per_doc_budget]
        context_blocks.append(f"=== DOKUMEN #{idx}: {d['name']} ===\n{excerpt}")

    if target_docs:
        context_str = "\n".join(inventory_lines) + "\n\n" + "\n\n".join(context_blocks)
    else:
        context_str = "(Saat ini belum ada dokumen yang diunggah ke Cloud Vault)"
    system_prompt = (
        "Kamu adalah PyVault AI Second Brain, asisten dokumen pribadi yang ramah dan pintar. "
        "Jawablah pertanyaan pengguna dalam Bahasa Indonesia yang ringkas dan jelas. "
        "Jika ada KONTEKS DOKUMEN, prioritaskan jawaban berdasarkan dokumen tersebut dan sebutkan nama dokumennya. "
        "Jika belum ada dokumen di Vault, jawab pertanyaan pengguna dengan ramah sambil mengingatkan bahwa ia bisa "
        "upload PDF/Word/TXT ke tab Cloud Vault atau klik tombol ☁️+AI dari tab SSD C: & H:.\n\n"
        f"KONTEKS DOKUMEN:\n{context_str}\n\n"
        f"PERTANYAAN PENGGUNA: {q}"
    )

    ai_text, info = await _call_gemini_with_fallback(api_key, system_prompt, timeout_sec=9.0)
    if ai_text:
        return {
            "mode": f"gemini_ai ({info})",
            "answer": ai_text,
        }

    return {
        "mode": "python_local_fallback",
        "answer": f"⚠️ Server Gemini sedang sibuk ({info}). Beralih ke pencarian lokal:\n\n"
                  + _offline_smart_answer(q, target_docs),
    }
