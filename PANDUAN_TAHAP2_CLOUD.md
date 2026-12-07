# 🌐 Panduan Tahap 2: Mengaktifkan Cloud 24/7 (Gratis / Rp 0)

Semua kode Python di folder ini sudah **100% siap Cloud Hybrid**! Ikuti 4 langkah mudah ini (cukup sekali saja, sekitar 5 menit) supaya kamu punya link `https://...vercel.app` yang **tetap hidup 24 jam di HP pakai kuota meskipun PC di rumah MATI**:

---

## Langkah 1 — Buat Database & Storage Gratis di Supabase (2 Menit)
1. Buka **https://supabase.com** -> Klik **Start your project** -> Login pakai akun **GitHub** kamu.
2. Klik **New Project** -> Beri nama `pyvault-brain`, buat password database bebas, pilih Region **Singapore**, lalu klik **Create new project** (tunggu ~1 menit sampai aktif).
3. Di menu sebelah kiri Supabase, klik **SQL Editor** -> klik **New query**.
4. Buka file **`SETUP_SUPABASE.sql`** di folder ini, *copy* semua isinya, *paste* ke kotak SQL Supabase, lalu klik tombol **Run** (akan muncul tulisan *Success*).
5. Di menu kiri bawah Supabase, klik **Project Settings (ikon ⚙️)** -> pilih **API** (atau **Data API / API Keys**):
   - Salin **Project URL** (contoh: `https://abcdefgh.supabase.co`)
   - Salin **`service_role` (`secret`) key** (klik *Reveal* lalu *Copy*).

---

## Langkah 2 — Upload Kode Ini ke GitHub Kamu (1 Menit)
*(Tenang: file `.gitignore` sudah mengamankan folder `data/`, jadi PIN dan API Key lokalmu TIDAK akan pernah ikut ter-upload ke GitHub!)*

1. Buat repository baru (pilih **Private** supaya makin aman!) di **https://github.com/new**, beri nama `pyvault-brain`.
2. Buka terminal / PowerShell di folder projek ini, lalu jalankan perintah yang diberikan GitHub:
   ```powershell
   git init
   git add .
   git commit -m "PyVault Brain Hybrid Cloud"
   git branch -M main
   git remote add origin https://github.com/USERNAME_KAMU/pyvault-brain.git
   git push -u origin main
   ```
   *(Atau bilang ke saya link repo GitHub kosongmu, nanti bisa saya bantu push-kan dari sini!)*

---

## Langkah 3 — Deploy 24/7 Gratis ke Vercel (2 Menit)
1. Buka **https://vercel.com** -> Login dengan akun **GitHub** kamu.
2. Klik **Add New... -> Project** -> Pilih repository **`pyvault-brain`** -> Klik **Import**.
3. Sebelum klik Deploy, buka bagian **Environment Variables**, lalu tambahkan variabel berikut:
   - `PYVAULT_PIN` = `1234` *(atau PIN rahasia pilihanmu — samakan dengan PIN di PC)*
   - `SUPABASE_URL` = *(tempel Project URL dari Langkah 1)*
   - `SUPABASE_KEY` = *(tempel `service_role` secret key dari Langkah 1)*
   - `GEMINI_API_KEY` = *(opsional: API Key gratis dari https://aistudio.google.com/apikey agar Ask AI memakai Gemini 2.5 Flash)*
4. Klik **Deploy**! Dalam ~20 detik kamu akan mendapat link resmi seperti **`https://pyvault-brain-kamu.vercel.app`**.
5. Buka link tersebut di Chrome/Safari HP -> pilih menu **"Add to Home Screen / Tambahkan ke Layar Utama"**!

---

## Langkah 4 — Sambungkan Program PC Kamu ke Supabase yang Sama
1. Jalankan **`JALANKAN_PYVAULT.bat`** di PC, buka dashboard PC (`http://127.0.0.1:8765`), lalu klik tombol **⚙️ (Pengaturan)** di kanan atas.
2. Tempel **`Supabase Project URL`** dan **`Supabase Secret / Service Role Key`** yang sama, lalu klik **Simpan ke PC**.

🎉 **SELESAI!**
- Saat **PC Nyala**: Program Python di PC otomatis membuka *Cloudflare Tunnel* & lapor ke Supabase. Buka link Vercel di HP (pakai kuota 4G/5G di mana aja) -> kamu bisa jelajahi & download isi **SSD `C:` dan `H:`** dari luar rumah!
- Saat **PC Dimatikan**: Buka link Vercel yang sama di HP -> status otomatis menjadi **PC Rumah: Mati**, dan seluruh file di **Cloud Vault 24/7**, **Clipboard**, serta **Ask AI** tetap bisa dipakai & di-download kapan saja!
