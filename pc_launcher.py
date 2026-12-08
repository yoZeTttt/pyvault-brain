"""
pc_launcher.py
---------------------------------------------------------
Program Utama Desktop PC PyVault Brain (Mendukung Python & PyInstaller .exe):
- Menjalankan server FastAPI di background thread (aman di mode --windowed tanpa console)
- Otomatis membuka jalur Cloudflare Tunnel 4G/5G & mengirim Heartbeat Multi-PC ke Supabase
- Memiliki tombol '🧙‍♂️ Setup Cloud Otomatis / Multi-PC' (buat Supabase, SQL, & Vercel otomatis!)
- Memiliki tombol '📋 Copy Kode Sambung' & '🧪 Tes Koneksi'
"""

import argparse
import io
import re
import sys
import threading
import webbrowser
from pathlib import Path

# Amankan stdout/stderr apabila dijalankan sebagai PyVault.exe (--windowed tanpa console)
# agar logger Uvicorn/FastAPI tidak pernah error 'NoneType has no attribute isatty'
from app.config import (
    DATA_DIR,
    encode_connect_code,
    get_local_wifi_ip,
    has_supabase_configured,
    load_config,
    save_config,
)

if sys.stdout is None or sys.stderr is None:
    _log_path = DATA_DIR / "pyvault.log"
    _log_stream = open(_log_path, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = _log_stream
    if sys.stderr is None:
        sys.stderr = _log_stream

import qrcode
import uvicorn
from PIL import ImageTk

from app.cloud_provisioning import test_cloud_connections_sync
from app.main import app as fastapi_app
from app.setup_wizard import open_setup_wizard
from app.supabase_cloud import sb_push_pc_heartbeat_sync
from app.tunnel_agent import (
    get_current_tunnel_url,
    get_tunnel_status_msg,
    start_background_tunnel_and_heartbeat,
    stop_tunnel_and_heartbeat,
)


class ServerThread(threading.Thread):
    def __init__(self, host: str, port: int):
        super().__init__(daemon=True)
        config = uvicorn.Config(fastapi_app, host=host, port=port, log_config=None)
        self.server = uvicorn.Server(config)

    def run(self):
        self.server.run()

    def stop(self):
        self.server.should_exit = True


def run_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog

    cfg = load_config()
    port = int(cfg.get("port", 8765))
    ip = get_local_wifi_ip()
    wifi_url = f"http://{ip}:{port}"
    local_url = f"http://127.0.0.1:{port}"

    srv_thread = ServerThread(host="0.0.0.0", port=port)
    srv_thread.start()
    start_background_tunnel_and_heartbeat(port)

    root = tk.Tk()
    pc_title_var = tk.StringVar(value=f"🐍 PyVault Brain — {cfg.get('pc_name', 'PC Utama')}")
    root.title("PyVault Brain — Hybrid Cloud & SSD Agent")
    root.geometry("490x700")
    root.configure(bg="#0f172a")
    root.resizable(False, False)

    # Set window icon jika tersedia
    ico_path = Path(__file__).resolve().parent / "static" / "icons" / "pyvault.ico"
    if ico_path.exists():
        try:
            root.iconbitmap(str(ico_path))
        except Exception:
            pass

    # Header
    header = tk.Frame(root, bg="#1e293b", padx=18, pady=12)
    header.pack(fill="x")
    tk.Label(
        header,
        textvariable=pc_title_var,
        font=("Segoe UI", 13, "bold"),
        fg="#f8fafc",
        bg="#1e293b",
    ).pack(anchor="w")

    cloud_status_var = tk.StringVar()
    cloud_lbl = tk.Label(
        header,
        textvariable=cloud_status_var,
        font=("Segoe UI", 9),
        fg="#4ade80",
        bg="#1e293b",
    )
    cloud_lbl.pack(anchor="w", pady=(2, 0))

    def refresh_header_info():
        c_now = load_config()
        pc_title_var.set(f"🐍 PyVault Brain — {c_now.get('pc_name', 'PC Utama')}")
        if has_supabase_configured(c_now):
            vc = c_now.get("vercel_url", "")
            extra = f" ({vc})" if vc else ""
            cloud_status_var.set(f"☁️ Cloud 24/7: Terhubung ✓{extra}")
            cloud_lbl.configure(fg="#4ade80")
        else:
            cloud_status_var.set("☁️ Cloud 24/7: Belum diatur (Klik 'Setup Cloud Otomatis' di bawah)")
            cloud_lbl.configure(fg="#fbbf24")

    refresh_header_info()

    # Card QR Code (Wi-Fi Lokal / Tunnel 4G / Link Cloud Vercel)
    qr_card = tk.Frame(root, bg="#1e293b", padx=16, pady=10)
    qr_card.pack(fill="x", padx=16, pady=10)

    qr_mode = tk.StringVar(value="cloud" if cfg.get("vercel_url") else "wifi")
    mode_frame = tk.Frame(qr_card, bg="#1e293b")
    mode_frame.pack(pady=(0, 4))

    def make_qr_image(url_str: str):
        qr = qrcode.QRCode(box_size=5, border=2)
        qr.add_data(url_str)
        qr.make(fit=True)
        pil_img = qr.make_image(fill_color="#0f172a", back_color="#ffffff").convert("RGB")
        return ImageTk.PhotoImage(pil_img)

    qr_lbl = tk.Label(qr_card, bg="#ffffff", bd=0)
    qr_lbl.pack(pady=5)

    url_var = tk.StringVar(value=wifi_url)
    tk.Label(
        qr_card,
        textvariable=url_var,
        font=("Consolas", 10, "bold"),
        fg="#38bdf8",
        bg="#1e293b",
        wraplength=430,
    ).pack()

    tunnel_info_var = tk.StringVar(value="🌐 Tunnel 4G/5G: Menyiapkan...")
    tk.Label(
        qr_card,
        textvariable=tunnel_info_var,
        font=("Segoe UI", 8),
        fg="#94a3b8",
        bg="#1e293b",
    ).pack(pady=(3, 0))

    def render_selected_qr():
        c_now = load_config()
        m = qr_mode.get()
        t_url = get_current_tunnel_url()
        vc_url = (c_now.get("vercel_url") or "").strip()
        if m == "cloud" and vc_url:
            target_url = vc_url
        elif m == "tunnel" and t_url:
            target_url = t_url
        else:
            target_url = wifi_url
        img = make_qr_image(target_url)
        qr_lbl.configure(image=img)
        qr_lbl.image = img
        url_var.set(target_url)

    for txt, val in [("☁️ App Cloud 24/7", "cloud"), ("📶 Wi-Fi Lokal", "wifi"), ("🌍 Tunnel 4G/5G", "tunnel")]:
        tk.Radiobutton(
            mode_frame, text=txt, variable=qr_mode, value=val,
            command=render_selected_qr, bg="#1e293b", fg="#e2e8f0", selectcolor="#0f172a",
            activebackground="#1e293b", activeforeground="#ffffff", font=("Segoe UI", 8, "bold")
        ).pack(side="left", padx=4)

    render_selected_qr()

    mounts_var = tk.StringVar()

    def refresh_mounts_label():
        c = load_config()
        labels = [m["label"] for m in c.get("mounts", [])]
        mounts_var.set("SSD & Folder Aktif: " + "  |  ".join(labels))

    refresh_mounts_label()
    tk.Label(
        root,
        textvariable=mounts_var,
        font=("Segoe UI", 8),
        fg="#cbd5e1",
        bg="#0f172a",
        wraplength=440,
        justify="center",
    ).pack(padx=16, pady=(0, 6))

    last_seen_tunnel = {"url": ""}

    def poll_status():
        t_url = get_current_tunnel_url()
        tunnel_info_var.set(f"🌐 Tunnel Luar Rumah: {get_tunnel_status_msg()}")
        if t_url and t_url != last_seen_tunnel["url"]:
            last_seen_tunnel["url"] = t_url
            if qr_mode.get() == "tunnel":
                render_selected_qr()
        refresh_header_info()
        root.after(2500, poll_status)

    root.after(2500, poll_status)

    def on_wizard_done():
        refresh_header_info()
        refresh_mounts_label()
        render_selected_qr()
        c_now = load_config()
        if has_supabase_configured(c_now):
            sb_push_pc_heartbeat_sync(get_current_tunnel_url(), wifi_url, pc_online=True)

    def launch_wizard_modal():
        open_setup_wizard(parent=root, on_complete=on_wizard_done)

    def copy_connect_code_action():
        c_now = load_config()
        if not has_supabase_configured(c_now):
            messagebox.showwarning("Cloud Belum Diatur", "Jalankan 'Setup Cloud Otomatis' terlebih dahulu sebelum membuat Kode Sambung.", parent=root)
            return
        code = encode_connect_code(c_now)
        root.clipboard_clear()
        root.clipboard_append(code)
        messagebox.showinfo("Kode Sambung Disalin!", "Kode Sambung (PYV1:...) sudah disalin ke Clipboard!\n\nTempel kode ini saat meng-install PyVault di PC ke-2 / Laptop agar langsung terhubung ke Cloud yang sama.", parent=root)

    def test_conn_action():
        c_now = load_config()
        res = test_cloud_connections_sync(
            c_now.get("supabase_url", ""),
            c_now.get("supabase_key", ""),
            c_now.get("gemini_api_key", ""),
        )
        sb_ico = "✅" if res["supabase_ok"] else "⚠️"
        gm_ico = "✅" if res["gemini_ok"] else "ℹ️"
        messagebox.showinfo(
            "Hasil Tes Koneksi",
            f"☁️ Supabase:\n{sb_ico} {res['supabase_msg']}\n\n🧠 Gemini AI:\n{gm_ico} {res['gemini_msg']}",
            parent=root,
        )

    def add_ssd_folder():
        chosen = filedialog.askdirectory(title="Pilih Folder di SSD untuk Dibuka ke HP", parent=root)
        if not chosen:
            return
        folder_path = Path(chosen)
        default_name = f"📂 {folder_path.name or str(folder_path)}"
        label = simpledialog.askstring(
            "Nama Pintasan di HP",
            "Beri nama tombol pintasan untuk folder ini:",
            initialvalue=default_name,
            parent=root,
        )
        if not label:
            return

        c = load_config()
        slug = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_") or "ssd_folder"
        existing = {m["id"] for m in c.get("mounts", [])}
        m_id = slug
        i = 2
        while m_id in existing:
            m_id = f"{slug}_{i}"
            i += 1

        c.setdefault("mounts", []).append({
            "id": m_id,
            "label": label.strip(),
            "path": str(folder_path),
            "mode": "Pintasan Folder",
        })
        save_config(c)
        refresh_mounts_label()
        messagebox.showinfo("Berhasil!", f"Pintasan '{label}' berhasil ditambahkan!", parent=root)

    def on_quit():
        stop_tunnel_and_heartbeat(port)
        srv_thread.stop()
        root.destroy()

    btn_frame = tk.Frame(root, bg="#0f172a", padx=16)
    btn_frame.pack(fill="x", pady=2)

    tk.Button(
        btn_frame,
        text="🌐 Buka Dashboard Web Lengkap di Browser PC",
        command=lambda: webbrowser.open(local_url),
        font=("Segoe UI", 9, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        activebackground="#1d4ed8",
        activeforeground="#ffffff",
        relief="flat",
        pady=7,
        cursor="hand2",
    ).pack(fill="x", pady=3)

    tk.Button(
        btn_frame,
        text="🧙‍♂️ Setup Cloud Otomatis / Sambung PC Baru",
        command=launch_wizard_modal,
        font=("Segoe UI", 9, "bold"),
        bg="#0284c7",
        fg="#ffffff",
        activebackground="#0369a1",
        activeforeground="#ffffff",
        relief="flat",
        pady=7,
        cursor="hand2",
    ).pack(fill="x", pady=3)

    row_tools = tk.Frame(btn_frame, bg="#0f172a")
    row_tools.pack(fill="x", pady=3)
    tk.Button(
        row_tools,
        text="➕ Pintasan SSD",
        command=add_ssd_folder,
        font=("Segoe UI", 8, "bold"),
        bg="#334155",
        fg="#f8fafc",
        relief="flat",
        pady=6,
        cursor="hand2",
    ).pack(side="left", expand=True, fill="x", padx=(0, 4))
    tk.Button(
        row_tools,
        text="📋 Copy Kode Sambung",
        command=copy_connect_code_action,
        font=("Segoe UI", 8, "bold"),
        bg="#334155",
        fg="#93c5fd",
        relief="flat",
        pady=6,
        cursor="hand2",
    ).pack(side="left", expand=True, fill="x", padx=4)
    tk.Button(
        row_tools,
        text="🧪 Tes Koneksi",
        command=test_conn_action,
        font=("Segoe UI", 8, "bold"),
        bg="#334155",
        fg="#4ade80",
        relief="flat",
        pady=6,
        cursor="hand2",
    ).pack(side="left", expand=True, fill="x", padx=(4, 0))

    tk.Button(
        btn_frame,
        text="⏹ Matikan Server & Keluar",
        command=on_quit,
        font=("Segoe UI", 8, "bold"),
        bg="#7f1d1d",
        fg="#fecaca",
        activebackground="#991b1b",
        activeforeground="#ffffff",
        relief="flat",
        pady=6,
        cursor="hand2",
    ).pack(fill="x", pady=(5, 0))

    root.protocol("WM_DELETE_WINDOW", on_quit)

    # Jika di PC baru belum pernah setup sama sekali, tampilkan Setup Wizard otomatis!
    if not cfg.get("setup_completed") and not has_supabase_configured(cfg):
        root.after(400, launch_wizard_modal)

    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description="PyVault Brain Hybrid PC Launcher")
    parser.add_argument("--headless", action="store_true", help="Jalankan server tanpa jendela GUI")
    parser.add_argument("--no-tunnel", action="store_true", help="Matikan auto-tunnel Cloudflare")
    parser.add_argument("--wizard", action="store_true", help="Buka jendela Setup Cloud Wizard saja")
    args = parser.parse_args()

    if args.wizard:
        open_setup_wizard()
        return

    cfg = load_config()
    port = int(cfg.get("port", 8765))
    ip = get_local_wifi_ip()

    if args.headless:
        if not args.no_tunnel:
            start_background_tunnel_and_heartbeat(port)
        print("=" * 58)
        print(f"🐍 PyVault Brain Hybrid Server Aktif! [{cfg.get('pc_name')}]")
        print(f"💻 Buka di PC : http://127.0.0.1:{port}")
        print(f"📱 Buka di HP : http://{ip}:{port}  (PIN: {cfg.get('pin', '1234')})")
        print("=" * 58)
        try:
            uvicorn.run(fastapi_app, host="0.0.0.0", port=port)
        finally:
            stop_tunnel_and_heartbeat(port)
    else:
        try:
            run_gui()
        except Exception as exc:
            print(f"Info GUI ({exc}), beralih ke mode terminal:")
            if not args.no_tunnel:
                start_background_tunnel_and_heartbeat(port)
            uvicorn.run(fastapi_app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
