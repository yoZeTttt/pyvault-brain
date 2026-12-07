# 🧠 PyVault Brain — Multi-SSD Explorer (`C:` & `H:`) + AI Second Brain

Aplikasi Python pribadi untuk mengakses **SSD `C:` & `H:`** serta **Multi-Folder** langsung dari HP tanpa kabel USB, lengkap dengan **Papan Klip Bersama (Clipboard Sync)** dan **AI Second Brain** untuk membaca & tanya-jawab isi dokumen PDF/Word/Catatan.

---

## 🚀 Cara Menjalankan (Sangat Mudah!)

1. **Klik 2x** file **`JALANKAN_PYVAULT.bat`**
   *(Atau lewat terminal: `.\.venv\Scripts\python.exe pc_launcher.py`)*
2. Akan muncul jendela kecil **PyVault Brain — PC Agent** lengkap dengan **QR Code**.
3. Pastikan HP terhubung ke Wi-Fi yang sama dengan PC -> **Scan QR Code** pakai kamera HP.
4. Masukkan PIN keamanan default: **`1234`** *(bisa diganti kapan saja lewat menu ⚙️ di pojok kanan atas)*.

---

## 🐍 Panduan Belajar Struktur Kode Python

Projek ini sengaja dibagi menjadi modul-modul rapi berbahasa Indonesia supaya enak dipelajari:

- **`app/config.py`** — Belajar membaca/menyimpan file konfigurasi JSON (`pathlib` & `json`), mendeteksi drive `C:\` & `H:\`, serta mencari alamat IP Wi-Fi lokal menggunakan `socket`.
- **`app/ssd_explorer.py`** — Belajar membaca ribuan file di SSD secara kilat menggunakan `os.scandir()`, mengecek sisa ruang SSD (`shutil.disk_usage()`), mencegah celah keamanan *Path Traversal*, dan *chunk-streaming* untuk kirim/ambil file ukuran bergiga-giga tanpa membebani RAM.
- **`app/vault_brain.py`** — Belajar mengekstrak teks dari PDF (`pypdf`) dan Word (`python-docx`), membuat pencarian kata kunci pintar dengan Python, serta memanggil REST API **Google Gemini AI** secara *asynchronous* (`httpx`).
- **`app/main.py`** — Belajar membuat REST API modern dengan **`FastAPI`**, validasi data `Pydantic`, autentikasi Token/PIN, `FileResponse` untuk download langsung ke HP, dan membuat gambar QR Code (`qrcode`).
- **`pc_launcher.py`** — Belajar membuat aplikasi jendela desktop Windows menggunakan `tkinter` + menjalankan server di *background thread* (`threading.Thread`).
