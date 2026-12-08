"""
app/setup_wizard.py
---------------------------------------------------------
Jendela Setup Wizard Grafis "Tinggal Pakai" untuk PyVault Brain:
- Mode A (Buat Cloud Baru Otomatis):
  Login Token Supabase & Vercel -> Otomatis buat database, upload & jalankan SQL,
  ambil URL/Key, upload website ke Vercel tanpa GitHub, isi Environment Variables,
  dan tampilkan QR Code link https://...vercel.app yang siap dipakai di HP!
- Mode B (Sambung ke Cloud yang Sudah Ada — PC ke-2 / Laptop / Kantor):
  Tempel 1 baris Kode Sambung (PYV1:...) atau isi key manual + tombol "Tes Koneksi".
- Mode C (Pakai Mode Lokal Wi-Fi / Tunnel Dulu):
  Langsung jalan tanpa Cloud, bisa buka Wizard lagi kapan saja.
"""

import secrets
import threading
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk
from typing import Callable, Optional

import qrcode
from PIL import ImageTk

from app.cloud_provisioning import (
    supabase_provision_auto_sync,
    test_cloud_connections_sync,
    vercel_deploy_auto_sync,
)
from app.config import (
    decode_connect_code,
    encode_connect_code,
    get_default_pc_name,
    is_autostart_enabled,
    load_config,
    save_config,
    set_autostart_enabled,
)


def open_setup_wizard(
    parent: Optional[tk.Misc] = None,
    on_complete: Optional[Callable[[], None]] = None,
    custom_exe_for_autostart: Optional[str] = None,
) -> None:
    """Membuka jendela Setup Wizard PyVault (baik sebagai modal maupun standalone)."""
    is_root = parent is None
    win = tk.Tk() if is_root else tk.Toplevel(parent)
    win.title("PyVault Brain — Setup Cloud & Multi-PC Wizard")
    win.geometry("620x690")
    win.configure(bg="#0f172a")
    win.resizable(False, False)
    if not is_root:
        win.transient(parent)
        win.grab_set()

    cfg = load_config()

    # Header Banner
    hdr = tk.Frame(win, bg="#1e293b", padx=20, pady=14)
    hdr.pack(fill="x")
    tk.Label(
        hdr,
        text="🧙‍♂️ Setup PyVault Brain — Tinggal Pakai!",
        font=("Segoe UI", 14, "bold"),
        fg="#f8fafc",
        bg="#1e293b",
    ).pack(anchor="w")
    tk.Label(
        hdr,
        text="Atur Cloud 24/7 otomatis (Supabase SQL + Deploy Vercel) atau sambungkan PC baru ke Cloud lama.",
        font=("Segoe UI", 9),
        fg="#94a3b8",
        bg="#1e293b",
    ).pack(anchor="w", pady=(2, 0))

    # Pengaturan Umum PC (Nama PC, PIN, Auto-Start)
    common_card = tk.Frame(win, bg="#1e293b", padx=16, pady=10)
    common_card.pack(fill="x", padx=16, pady=(12, 8))

    row1 = tk.Frame(common_card, bg="#1e293b")
    row1.pack(fill="x")

    tk.Label(row1, text="🖥️ Nama PC Ini:", font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#1e293b").grid(row=0, column=0, sticky="w")
    pc_name_var = tk.StringVar(value=cfg.get("pc_name") or get_default_pc_name())
    tk.Entry(row1, textvariable=pc_name_var, width=24, font=("Segoe UI", 10), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").grid(row=0, column=1, padx=(8, 18), pady=3)

    tk.Label(row1, text="🔐 PIN Aplikasi:", font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#1e293b").grid(row=0, column=2, sticky="w")
    pin_var = tk.StringVar(value=str(cfg.get("pin") or "1234"))
    tk.Entry(row1, textvariable=pin_var, width=12, font=("Segoe UI", 10), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").grid(row=0, column=3, padx=(8, 0), pady=3)

    autostart_var = tk.BooleanVar(value=is_autostart_enabled() or True)
    tk.Checkbutton(
        common_card,
        text="Jalankan PyVault secara otomatis setiap kali Windows menyala",
        variable=autostart_var,
        bg="#1e293b",
        fg="#cbd5e1",
        selectcolor="#0f172a",
        activebackground="#1e293b",
        activeforeground="#ffffff",
        font=("Segoe UI", 9),
    ).pack(anchor="w", pady=(6, 0))

    # Style Notebook Tabs
    style = ttk.Style(win)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("TNotebook", background="#0f172a", borderwidth=0)
    style.configure("TNotebook.Tab", background="#1e293b", foreground="#cbd5e1", padding=[12, 7], font=("Segoe UI", 9, "bold"))
    style.map("TNotebook.Tab", background=[("selected", "#2563eb")], foreground=[("selected", "#ffffff")])

    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=16, pady=4)

    # ==================== TAB A: BUAT CLOUD BARU OTOMATIS ====================
    tab_a = tk.Frame(nb, bg="#1e293b", padx=16, pady=12)
    nb.add(tab_a, text="🚀 Mode A: Buat Cloud Baru Otomatis")

    tk.Label(
        tab_a,
        text="Cocok untuk PC Pertama / Akun Baru. Program otomatis membuat Database, menjalankan SQL,\ndan meng-upload website ke Vercel tanpa perlu GitHub!",
        font=("Segoe UI", 8),
        fg="#93c5fd",
        bg="#1e293b",
        justify="left",
    ).pack(anchor="w", pady=(0, 8))

    # 1. Supabase PAT
    sb_hdr = tk.Frame(tab_a, bg="#1e293b")
    sb_hdr.pack(fill="x")
    tk.Label(sb_hdr, text="1. Supabase Access Token (diawali sbp_...):", font=("Segoe UI", 9, "bold"), fg="#f8fafc", bg="#1e293b").pack(side="left")
    tk.Button(
        sb_hdr, text="🌐 Buka Halaman Token Supabase",
        command=lambda: webbrowser.open("https://supabase.com/dashboard/account/tokens"),
        font=("Segoe UI", 8, "bold"), bg="#334155", fg="#38bdf8", relief="flat", padx=8, pady=2, cursor="hand2"
    ).pack(side="right")

    sb_pat_var = tk.StringVar()
    tk.Entry(tab_a, textvariable=sb_pat_var, show="•", font=("Consolas", 10), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").pack(fill="x", pady=(4, 8), ipady=4)

    # 2. Vercel Token
    vc_hdr = tk.Frame(tab_a, bg="#1e293b")
    vc_hdr.pack(fill="x")
    tk.Label(vc_hdr, text="2. Vercel Access Token (buat deploy website otomatis):", font=("Segoe UI", 9, "bold"), fg="#f8fafc", bg="#1e293b").pack(side="left")
    tk.Button(
        vc_hdr, text="🌐 Buka Halaman Token Vercel",
        command=lambda: webbrowser.open("https://vercel.com/account/tokens"),
        font=("Segoe UI", 8, "bold"), bg="#334155", fg="#38bdf8", relief="flat", padx=8, pady=2, cursor="hand2"
    ).pack(side="right")

    vc_tok_var = tk.StringVar()
    tk.Entry(tab_a, textvariable=vc_tok_var, show="•", font=("Consolas", 10), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").pack(fill="x", pady=(4, 8), ipady=4)

    # Nama Project Vercel & Gemini Key
    sub_grid = tk.Frame(tab_a, bg="#1e293b")
    sub_grid.pack(fill="x", pady=(0, 8))

    tk.Label(sub_grid, text="Nama Subdomain Web Vercel:", font=("Segoe UI", 8, "bold"), fg="#cbd5e1", bg="#1e293b").grid(row=0, column=0, sticky="w")
    default_slug = f"pyvault-{secrets.token_hex(2)}"
    vc_slug_var = tk.StringVar(value=default_slug)
    tk.Entry(sub_grid, textvariable=vc_slug_var, width=22, font=("Consolas", 9), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").grid(row=1, column=0, sticky="we", padx=(0, 10), ipady=3)

    gem_hdr = tk.Frame(sub_grid, bg="#1e293b")
    gem_hdr.grid(row=0, column=1, sticky="we")
    tk.Label(gem_hdr, text="3. Gemini AI Key (Opsional):", font=("Segoe UI", 8, "bold"), fg="#cbd5e1", bg="#1e293b").pack(side="left")
    tk.Button(
        gem_hdr, text="Ambil Key Gratis",
        command=lambda: webbrowser.open("https://aistudio.google.com/apikey"),
        font=("Segoe UI", 7, "bold"), bg="#334155", fg="#38bdf8", relief="flat", padx=6, cursor="hand2"
    ).pack(side="right")

    gem_a_var = tk.StringVar(value=cfg.get("gemini_api_key") or "")
    tk.Entry(sub_grid, textvariable=gem_a_var, show="•", width=34, font=("Consolas", 9), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").grid(row=1, column=1, sticky="we", ipady=3)
    sub_grid.columnconfigure(1, weight=1)

    # Log Box Mode A
    log_text = tk.Text(tab_a, height=8, bg="#0b1120", fg="#4ade80", font=("Consolas", 8), relief="flat", padx=8, pady=6, state="disabled")
    log_text.pack(fill="both", expand=True, pady=(4, 8))

    def append_log(msg: str):
        def _do():
            log_text.configure(state="normal")
            log_text.insert("end", msg + "\n")
            log_text.see("end")
            log_text.configure(state="disabled")
        win.after(0, _do)

    append_log("Siap menjalankan Setup Cloud Otomatis. Token hanya dipakai sesaat & tidak disimpan.")

    btn_run_auto = tk.Button(
        tab_a,
        text="⚡ JALANKAN AUTO-SETUP (Buat Supabase + Upload SQL + Deploy Vercel)",
        font=("Segoe UI", 10, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        activebackground="#1d4ed8",
        activeforeground="#ffffff",
        relief="flat",
        pady=9,
        cursor="hand2",
    )
    btn_run_auto.pack(fill="x")

    def show_success_qr_popup(vercel_url: str, connect_code: str):
        pop = tk.Toplevel(win)
        pop.title("🎉 Cloud 24/7 Berhasil Dibuat!")
        pop.geometry("420x470")
        pop.configure(bg="#0f172a")
        pop.transient(win)
        pop.grab_set()

        tk.Label(pop, text="🎉 Selamat! Cloud 24/7 Siap Dipakai!", font=("Segoe UI", 13, "bold"), fg="#4ade80", bg="#0f172a").pack(pady=(14, 4))
        tk.Label(pop, text="Scan QR ini pakai kamera HP untuk meng-install aplikasi PyVault:", font=("Segoe UI", 9), fg="#cbd5e1", bg="#0f172a").pack()

        qr = qrcode.QRCode(box_size=5, border=2)
        qr.add_data(vercel_url)
        qr.make(fit=True)
        pil_img = qr.make_image(fill_color="#0f172a", back_color="#ffffff").convert("RGB")
        tk_img = ImageTk.PhotoImage(pil_img)
        lbl = tk.Label(pop, image=tk_img, bg="#ffffff")
        lbl.image = tk_img
        lbl.pack(pady=10)

        tk.Label(pop, text=vercel_url, font=("Consolas", 10, "bold"), fg="#38bdf8", bg="#0f172a").pack()

        def _open_web():
            webbrowser.open(vercel_url)

        def _copy_code():
            pop.clipboard_clear()
            pop.clipboard_append(connect_code)
            messagebox.showinfo("Tersalin!", "Kode Sambung (PYV1:...) berhasil disalin!\nSimpan kode ini kalau mau install PyVault di PC ke-2.", parent=pop)

        def _done_all():
            pop.destroy()
            finish_and_close()

        tk.Button(pop, text="🌐 Buka Website Cloud Sekarang", command=_open_web, font=("Segoe UI", 9, "bold"), bg="#334155", fg="#ffffff", relief="flat", pady=6).pack(fill="x", padx=24, pady=(10, 4))
        tk.Button(pop, text="📋 Salin Kode Sambung (Untuk PC Lain)", command=_copy_code, font=("Segoe UI", 9, "bold"), bg="#334155", fg="#93c5fd", relief="flat", pady=6).pack(fill="x", padx=24, pady=4)
        tk.Button(pop, text="✅ Selesai & Jalankan PyVault", command=_done_all, font=("Segoe UI", 10, "bold"), bg="#16a34a", fg="#ffffff", relief="flat", pady=8).pack(fill="x", padx=24, pady=(8, 12))

    def start_auto_provisioning():
        sb_pat = sb_pat_var.get().strip()
        vc_tok = vc_tok_var.get().strip()
        slug = vc_slug_var.get().strip() or "pyvault-brain"
        gem_k = gem_a_var.get().strip()
        p_name = pc_name_var.get().strip() or get_default_pc_name()
        pin_val = pin_var.get().strip() or "1234"

        if not sb_pat:
            messagebox.showwarning("Token Supabase Kosong", "Silakan isi Supabase Access Token (sbp_...) terlebih dahulu.", parent=win)
            return
        if not vc_tok:
            messagebox.showwarning("Token Vercel Kosong", "Silakan isi Vercel Access Token agar website bisa di-deploy otomatis.", parent=win)
            return

        btn_run_auto.configure(state="disabled", text="⏳ Sedang Membangun Cloud Otomatis... Mohon Tunggu")

        def worker():
            try:
                sb_res = supabase_provision_auto_sync(
                    pat_token=sb_pat,
                    project_name=slug,
                    log_cb=append_log,
                )
                env_payload = {
                    "PYVAULT_PIN": pin_val,
                    "SUPABASE_URL": sb_res["supabase_url"],
                    "SUPABASE_KEY": sb_res["supabase_key"],
                }
                if gem_k:
                    env_payload["GEMINI_API_KEY"] = gem_k

                vc_res = vercel_deploy_auto_sync(
                    vercel_token=vc_tok,
                    project_name=slug,
                    env_vars=env_payload,
                    log_cb=append_log,
                )

                # Simpan konfigurasi hasil setup ke %APPDATA%\PyVault\config.json
                # (Token sbp_... dan Vercel Token TIDAK disimpan demi keamanan!)
                new_cfg = load_config()
                new_cfg["pc_name"] = p_name
                new_cfg["pin"] = pin_val
                new_cfg["supabase_url"] = sb_res["supabase_url"]
                new_cfg["supabase_key"] = sb_res["supabase_key"]
                new_cfg["vercel_url"] = vc_res["vercel_url"]
                if gem_k:
                    new_cfg["gemini_api_key"] = gem_k
                new_cfg["setup_completed"] = True
                save_config(new_cfg)
                set_autostart_enabled(autostart_var.get(), custom_exe_for_autostart)

                # Bersihkan token dari memori input
                win.after(0, lambda: sb_pat_var.set(""))
                win.after(0, lambda: vc_tok_var.set(""))

                c_code = encode_connect_code(new_cfg)
                append_log("✅ SEMUA SELESAI! Token akun telah dihapus dari memori demi keamanan.")
                win.after(0, lambda: show_success_qr_popup(vc_res["vercel_url"], c_code))
            except Exception as exc:
                append_log(f"❌ ERROR: {exc}")
                win.after(0, lambda: messagebox.showerror("Setup Otomatis Gagal", str(exc), parent=win))
            finally:
                win.after(
                    0,
                    lambda: btn_run_auto.configure(
                        state="normal",
                        text="⚡ JALANKAN AUTO-SETUP (Buat Supabase + Upload SQL + Deploy Vercel)",
                    ),
                )

        threading.Thread(target=worker, daemon=True).start()

    btn_run_auto.configure(command=start_auto_provisioning)

    # ==================== TAB B: SAMBUNG KE CLOUD YANG SUDAH ADA ====================
    tab_b = tk.Frame(nb, bg="#1e293b", padx=16, pady=12)
    nb.add(tab_b, text="🔗 Mode B: PC Ke-2 / Cloud Lama")

    tk.Label(
        tab_b,
        text="Sudah punya Cloud PyVault dari PC pertama? Cukup tempel Kode Sambung (PYV1:...) di bawah,\natau isi URL & Secret Key Supabase kamu secara manual!",
        font=("Segoe UI", 8),
        fg="#93c5fd",
        bg="#1e293b",
        justify="left",
    ).pack(anchor="w", pady=(0, 8))

    cc_hdr = tk.Frame(tab_b, bg="#1e293b")
    cc_hdr.pack(fill="x")
    tk.Label(cc_hdr, text="⚡ Kode Sambung Cepat (PYV1:...):", font=("Segoe UI", 9, "bold"), fg="#f8fafc", bg="#1e293b").pack(side="left")

    cc_var = tk.StringVar()

    def paste_connect_code():
        try:
            clip = win.clipboard_get().strip()
            cc_var.set(clip)
            decoded = decode_connect_code(clip)
            sb_url_b_var.set(decoded.get("supabase_url", ""))
            sb_key_b_var.set(decoded.get("supabase_key", ""))
            gem_b_var.set(decoded.get("gemini_api_key", ""))
            pin_var.set(decoded.get("pin", pin_var.get()))
            vc_url_b_var.set(decoded.get("vercel_url", ""))
            messagebox.showinfo("Kode Terbaca!", "Seluruh key Cloud berhasil diisi otomatis dari Kode Sambung! Klik 'Tes Koneksi' atau 'Simpan'.", parent=win)
        except Exception as exc:
            messagebox.showwarning("Info Clipboard", f"Tidak menemukan Kode Sambung PYV1: yang valid di clipboard ({exc}).", parent=win)

    tk.Button(
        cc_hdr, text="📋 Tempel & Baca Kode",
        command=paste_connect_code,
        font=("Segoe UI", 8, "bold"), bg="#2563eb", fg="#ffffff", relief="flat", padx=8, pady=2, cursor="hand2"
    ).pack(side="right")

    tk.Entry(tab_b, textvariable=cc_var, font=("Consolas", 9), bg="#0f172a", fg="#38bdf8", insertbackground="#ffffff", relief="flat").pack(fill="x", pady=(4, 10), ipady=4)

    tk.Label(tab_b, text="— Atau Isi / Edit Manual: —", font=("Segoe UI", 8, "bold"), fg="#94a3b8", bg="#1e293b").pack(anchor="w", pady=(0, 4))

    tk.Label(tab_b, text="☁️ Supabase Project URL:", font=("Segoe UI", 8, "bold"), fg="#e2e8f0", bg="#1e293b").pack(anchor="w")
    sb_url_b_var = tk.StringVar(value=cfg.get("supabase_url") or "")
    tk.Entry(tab_b, textvariable=sb_url_b_var, font=("Consolas", 9), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").pack(fill="x", pady=(2, 6), ipady=3)

    tk.Label(tab_b, text="🔑 Supabase Secret / Service Role Key:", font=("Segoe UI", 8, "bold"), fg="#e2e8f0", bg="#1e293b").pack(anchor="w")
    sb_key_b_var = tk.StringVar(value=cfg.get("supabase_key") or "")
    tk.Entry(tab_b, textvariable=sb_key_b_var, show="•", font=("Consolas", 9), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").pack(fill="x", pady=(2, 6), ipady=3)

    tk.Label(tab_b, text="🧠 Gemini API Key (Opsional):", font=("Segoe UI", 8, "bold"), fg="#e2e8f0", bg="#1e293b").pack(anchor="w")
    gem_b_var = tk.StringVar(value=cfg.get("gemini_api_key") or "")
    tk.Entry(tab_b, textvariable=gem_b_var, show="•", font=("Consolas", 9), bg="#0f172a", fg="#f8fafc", insertbackground="#ffffff", relief="flat").pack(fill="x", pady=(2, 6), ipady=3)

    vc_url_b_var = tk.StringVar(value=cfg.get("vercel_url") or "")

    test_status_var = tk.StringVar(value="Klik 'Tes Koneksi' untuk memastikan key Supabase & Gemini valid.")
    tk.Label(tab_b, textvariable=test_status_var, font=("Segoe UI", 8), fg="#4ade80", bg="#1e293b", wraplength=540, justify="left").pack(anchor="w", pady=(4, 8))

    def do_test_mode_b():
        raw_cc = cc_var.get().strip()
        if raw_cc.startswith("PYV1:") and not sb_url_b_var.get().strip():
            try:
                dec = decode_connect_code(raw_cc)
                sb_url_b_var.set(dec.get("supabase_url", ""))
                sb_key_b_var.set(dec.get("supabase_key", ""))
                gem_b_var.set(dec.get("gemini_api_key", ""))
            except Exception:
                pass

        test_status_var.set("⏳ Sedang mengetes koneksi ke Supabase & Gemini AI...")
        win.update_idletasks()

        def _w():
            res = test_cloud_connections_sync(
                sb_url_b_var.get().strip(),
                sb_key_b_var.get().strip(),
                gem_b_var.get().strip(),
            )
            sb_ico = "✅" if res["supabase_ok"] else "⚠️"
            gm_ico = "✅" if res["gemini_ok"] else "ℹ️"
            msg = f"Supabase: {sb_ico} {res['supabase_msg']}\nGemini AI: {gm_ico} {res['gemini_msg']}"
            win.after(0, lambda: test_status_var.set(msg))

        threading.Thread(target=_w, daemon=True).start()

    def save_mode_b():
        raw_cc = cc_var.get().strip()
        if raw_cc.startswith("PYV1:"):
            try:
                dec = decode_connect_code(raw_cc)
                if dec.get("supabase_url"):
                    sb_url_b_var.set(dec["supabase_url"])
                if dec.get("supabase_key"):
                    sb_key_b_var.set(dec["supabase_key"])
                if dec.get("gemini_api_key"):
                    gem_b_var.set(dec["gemini_api_key"])
                if dec.get("vercel_url"):
                    vc_url_b_var.set(dec["vercel_url"])
                if dec.get("pin"):
                    pin_var.set(dec["pin"])
            except ValueError as exc:
                messagebox.showerror("Kode Sambung Salah", str(exc), parent=win)
                return

        if not sb_url_b_var.get().strip() or not sb_key_b_var.get().strip():
            messagebox.showwarning("Belum Lengkap", "Tempel Kode Sambung atau isi Supabase URL & Secret Key terlebih dahulu.", parent=win)
            return

        new_cfg = load_config()
        new_cfg["pc_name"] = pc_name_var.get().strip() or get_default_pc_name()
        new_cfg["pin"] = pin_var.get().strip() or "1234"
        new_cfg["supabase_url"] = sb_url_b_var.get().strip().rstrip("/")
        new_cfg["supabase_key"] = sb_key_b_var.get().strip()
        if gem_b_var.get().strip():
            new_cfg["gemini_api_key"] = gem_b_var.get().strip()
        if vc_url_b_var.get().strip():
            new_cfg["vercel_url"] = vc_url_b_var.get().strip()
        new_cfg["setup_completed"] = True
        save_config(new_cfg)
        set_autostart_enabled(autostart_var.get(), custom_exe_for_autostart)
        messagebox.showinfo("Berhasil Tersambung!", f"PC '{new_cfg['pc_name']}' berhasil disambungkan ke Cloud 24/7!", parent=win)
        finish_and_close()

    b_btns = tk.Frame(tab_b, bg="#1e293b")
    b_btns.pack(fill="x", pady=(4, 0))
    tk.Button(b_btns, text="🧪 Tes Koneksi", command=do_test_mode_b, font=("Segoe UI", 9, "bold"), bg="#334155", fg="#ffffff", relief="flat", pady=8, cursor="hand2").pack(side="left", expand=True, fill="x", padx=(0, 6))
    tk.Button(b_btns, text="💾 Simpan & Sambungkan PC Ini", command=save_mode_b, font=("Segoe UI", 9, "bold"), bg="#16a34a", fg="#ffffff", relief="flat", pady=8, cursor="hand2").pack(side="left", expand=True, fill="x")

    # ==================== TAB C: MODE LOKAL / NANTI SAJA ====================
    tab_c = tk.Frame(nb, bg="#1e293b", padx=20, pady=20)
    nb.add(tab_c, text="💻 Mode C: Lokal Dulu")

    tk.Label(
        tab_c,
        text="Gunakan Mode Wi-Fi Lokal & Cloudflare Tunnel Saja Dulu",
        font=("Segoe UI", 11, "bold"),
        fg="#f8fafc",
        bg="#1e293b",
    ).pack(anchor="w", pady=(10, 6))
    tk.Label(
        tab_c,
        text="• Kamu tetap bisa mengakses semua SSD PC ini dari HP lewat Wi-Fi maupun Kuota 4G/5G\n  selama PC ini menyala.\n• Kamu bisa membuka kembali Setup Wizard Cloud 24/7 ini kapan saja lewat tombol\n  '🧙‍♂️ Setup Cloud Otomatis' di jendela utama PyVault.",
        font=("Segoe UI", 9),
        fg="#cbd5e1",
        bg="#1e293b",
        justify="left",
    ).pack(anchor="w", pady=(0, 18))

    def save_mode_c():
        new_cfg = load_config()
        new_cfg["pc_name"] = pc_name_var.get().strip() or get_default_pc_name()
        new_cfg["pin"] = pin_var.get().strip() or "1234"
        new_cfg["setup_completed"] = True
        save_config(new_cfg)
        set_autostart_enabled(autostart_var.get(), custom_exe_for_autostart)
        finish_and_close()

    tk.Button(
        tab_c,
        text="▶️ Simpan Nama PC & PIN lalu Jalankan Sekarang",
        command=save_mode_c,
        font=("Segoe UI", 10, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        relief="flat",
        pady=10,
        cursor="hand2",
    ).pack(fill="x")

    # Jika di PC sudah ada setting Supabase, otomatis arahkan ke Tab B supaya mudah cek/tes
    if cfg.get("supabase_url") and cfg.get("supabase_key"):
        nb.select(tab_b)

    def finish_and_close():
        win.destroy()
        if on_complete:
            on_complete()

    if is_root:
        win.mainloop()
