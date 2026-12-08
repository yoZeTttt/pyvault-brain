# ✅ Installer PyVault untuk PC Lain (SELESAI DIBUAT!)

Status: **Selesai & Sudah Diuji**
Lokasi File Installer Siap Pakai: **`OUTPUT_INSTALLER\PyVault-Setup.exe`** (~50 MB)

---

## 🚀 Cara Pakai di PC Lain (Tanpa Perlu Install Python / Git!)
Cukup salin **1 file saja**: **`OUTPUT_INSTALLER\PyVault-Setup.exe`** ke Flashdisk / Cloud / WhatsApp, lalu *double-click* di PC atau Laptop Windows 10/11 mana pun!

### Apa yang Dilakukan `PyVault-Setup.exe` Saat Dijalankan:
1. **Halaman 1 — Lokasi & Shortcut Windows:**
   - Memasang aplikasi ke `%LOCALAPPDATA%\Programs\PyVault` (tidak bentrok izin *Program Files*).
   - Membuat Shortcut **PyVault Brain** di **Desktop** dan **Start Menu**.
   - Mendaftarkan menu **Uninstall** resmi di *Windows Installed Apps / Control Panel*.
   - Mengaktifkan fitur **Auto-Start** saat Windows menyala (bisa dicentang/lepas).
   - Otomatis mendeteksi seluruh drive penyimpanan yang ada di PC tersebut (`C:`, `D:`, `E:`, `H:`, dst.).

2. **Halaman 2 — Setup Cloud & Multi-PC Wizard ("Tinggal Pakai"):**
   - **🚀 Mode A — Buat Cloud Baru Otomatis (Untuk Akun Baru / Orang Baru):**
     1. Klik tombol *"Buka Halaman Token Supabase"* -> tempel *Personal Access Token* (`sbp_...`). Program otomatis membuat project database di Singapore, **meng-upload & menjalankan `SETUP_SUPABASE.sql` otomatis**, serta mengambil URL & Secret Key-nya!
     2. Klik tombol *"Buka Halaman Token Vercel"* -> tempel *Vercel Access Token*. Program otomatis membuat project Vercel, mengisi seluruh *Environment Variables*, dan **meng-upload website langsung ke Vercel tanpa perlu GitHub**!
     3. Isi API Key Gemini (opsional) -> selesai! Langsung muncul QR Code link `https://...vercel.app` untuk dipasang di HP. *(Token akun otomatis dihapus dari memori setelah setup selesai demi keamanan).*
   - **🔗 Mode B — Sambung ke Cloud yang Sudah Ada (Untuk PC Ke-2, Laptop, PC Kantor):**
     - Di PC pertama, klik tombol **`📋 Copy Kode Sambung`** (di aplikasi PC atau menu ⚙️ web).
     - Di installer PC ke-2, isi **Nama PC** (misal: `Laptop` atau `PC Kantor`), tempel **Kode Sambung (`PYV1:...`)**, klik **`🧪 Tes Koneksi`**, lalu **Simpan**!
     - Di layar HP kamu akan muncul tombol pemilih Multi-PC (`🟢 PC Rumah` | `🟢 Laptop` | `⚫ PC Kantor`) untuk berpindah SSD antar-PC!
   - **💻 Mode C — Mode Lokal Dulu:**
     - Langsung pakai lewat Wi-Fi / Cloudflare Tunnel tanpa Cloud (bisa buka Wizard Cloud kapan saja lewat tombol **`🧙‍♂️ Setup Cloud Otomatis`** di aplikasi).

---

## 🔄 Kalau Nanti Kode Python Kamu Diubah & Mau Update Installer-nya
Cukup klik 2x file **`BUILD_ULANG_INSTALLER.bat`** (atau jalankan `.\.venv\Scripts\python.exe build_installer.py`), maka file **`OUTPUT_INSTALLER\PyVault-Setup.exe`** akan langsung diperbarui dengan kode terbaru!
