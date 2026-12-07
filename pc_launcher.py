"""
pc_launcher.py
---------------------------------------------------------
Program Kecil Python di PC Rumah (Tahap 2 — Hybrid Cloud & Auto-Tunnel):
- Menyalakan server FastAPI untuk SSD C: & H:
- Otomatis membuka jalur HTTPS Cloudflare Tunnel (bisa diakses dari HP pakai
  kuota 4G/5G luar rumah tanpa setting router!)
- Otomatis mengirim sinyal Heartbeat ke Supabase Cloud supaya Web App Cloud
  tahu apakah PC Rumah sedang NYALA atau MATI.
"""

import argparse
import re
import threading
import webbrowser
from pathlib import Path

import qrcode
import uvicorn
from PIL import ImageTk

from app.config import get_local_wifi_ip, has_supabase_configured, load_config, save_config
from app.tunnel_agent import (
    get_current_tunnel_url,
    get_tunnel_status_msg,
    start_background_tunnel_and_heartbeat,
    stop_tunnel_and_heartbeat,
)


class ServerThread(threading.Thread):
    def __init__(self, host: str, port: int):
        super().__init__(daemon=True)
        config = uvicorn.Config("app.main:app", host=host, port=port, log_level="info")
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
    root.title("PyVault Brain — Hybrid Cloud & SSD Agent")
    root.geometry("480x650")
    root.configure(bg="#0f172a")
    root.resizable(False, False)

    # Header
    header = tk.Frame(root, bg="#1e293b", padx=18, pady=12)
    header.pack(fill="x")
    tk.Label(
        header,
        text="🐍 PyVault Brain — Hybrid PC Agent",
        font=("Segoe UI", 13, "bold"),
        fg="#f8fafc",
        bg="#1e293b",
    ).pack(anchor="w")

    cloud_status_var = tk.StringVar(
        value="☁️ Supabase Cloud 24/7: Terhubung ✓" if has_supabase_configured(cfg)
        else "☁️ Supabase Cloud 24/7: Belum diisi (Klik Pengaturan di Web)"
    )
    tk.Label(
        header,
        textvariable=cloud_status_var,
        font=("Segoe UI", 9),
        fg="#4ade80" if has_supabase_configured(cfg) else "#fbbf24",
        bg="#1e293b",
    ).pack(anchor="w", pady=(2, 0))

    # Card QR Code (Bisa Switch Wi-Fi Lokal vs 4G/5G Luar Rumah!)
    qr_card = tk.Frame(root, bg="#1e293b", padx=16, pady=12)
    qr_card.pack(fill="x", padx=16, pady=12)

    qr_mode = tk.StringVar(value="wifi")

    mode_frame = tk.Frame(qr_card, bg="#1e293b")
    mode_frame.pack(pady=(0, 6))

    def make_qr_image(url_str: str):
        qr = qrcode.QRCode(box_size=5, border=2)
        qr.add_data(url_str)
        qr.make(fit=True)
        pil_img = qr.make_image(fill_color="#0f172a", back_color="#ffffff").convert("RGB")
        return ImageTk.PhotoImage(pil_img)

    qr_lbl = tk.Label(qr_card, bg="#ffffff", bd=0)
    qr_lbl.pack(pady=6)

    url_var = tk.StringVar(value=wifi_url)
    tk.Label(
        qr_card,
        textvariable=url_var,
        font=("Consolas", 10, "bold"),
        fg="#38bdf8",
        bg="#1e293b",
        wraplength=420,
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
        t_url = get_current_tunnel_url()
        target_url = t_url if (qr_mode.get() == "tunnel" and t_url) else wifi_url
        img = make_qr_image(target_url)
        qr_lbl.configure(image=img)
        qr_lbl.image = img
        url_var.set(target_url)

    tk.Radiobutton(
        mode_frame, text="📶 QR Wi-Fi Rumah", variable=qr_mode, value="wifi",
        command=render_selected_qr, bg="#1e293b", fg="#e2e8f0", selectcolor="#0f172a",
        activebackground="#1e293b", activeforeground="#ffffff", font=("Segoe UI", 9, "bold")
    ).pack(side="left", padx=6)

    tk.Radiobutton(
        mode_frame, text="🌍 QR Luar Rumah (4G/5G)", variable=qr_mode, value="tunnel",
        command=render_selected_qr, bg="#1e293b", fg="#e2e8f0", selectcolor="#0f172a",
        activebackground="#1e293b", activeforeground="#ffffff", font=("Segoe UI", 9, "bold")
    ).pack(side="left", padx=6)

    render_selected_qr()

    # Polling tiap 2 detik untuk update status Cloudflare Tunnel & Supabase
    last_seen_tunnel = {"url": ""}

    def poll_status():
        t_url = get_current_tunnel_url()
        tunnel_info_var.set(f"🌐 Tunnel Luar Rumah: {get_tunnel_status_msg()}")
        if t_url and t_url != last_seen_tunnel["url"]:
            last_seen_tunnel["url"] = t_url
            if qr_mode.get() == "tunnel":
                render_selected_qr()
        c_now = load_config()
        if has_supabase_configured(c_now):
            cloud_status_var.set("☁️ Supabase Cloud 24/7: Terhubung & Sinkron ✓")
        root.after(2000, poll_status)

    root.after(2000, poll_status)

    # Mounts label
    mounts_var = tk.StringVar()

    def refresh_mounts_label():
        c = load_config()
        labels = [m["label"] for m in c.get("mounts", [])]
        mounts_var.set("SSD & Folder Aktif: " + "  |  ".join(labels))

    refresh_mounts_label()
    tk.Label(
        root,
        textvariable=mounts_var,
        font=("Segoe UI", 9),
        fg="#cbd5e1",
        bg="#0f172a",
        wraplength=430,
        justify="center",
    ).pack(padx=16, pady=(0, 8))

    def open_pc_browser():
        webbrowser.open(local_url)

    def add_ssd_folder():
        chosen = filedialog.askdirectory(title="Pilih Folder di SSD C: atau H: untuk Dibuka ke HP")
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
        messagebox.showinfo("Berhasil!", f"Pintasan '{label}' berhasil ditambahkan!")

    def on_quit():
        stop_tunnel_and_heartbeat(port)
        srv_thread.stop()
        root.destroy()

    btn_frame = tk.Frame(root, bg="#0f172a", padx=16)
    btn_frame.pack(fill="x", pady=4)

    tk.Button(
        btn_frame,
        text="🌐 Buka Dashboard & Pengaturan Cloud di PC",
        command=open_pc_browser,
        font=("Segoe UI", 10, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        activebackground="#1d4ed8",
        activeforeground="#ffffff",
        relief="flat",
        pady=8,
        cursor="hand2",
    ).pack(fill="x", pady=4)

    tk.Button(
        btn_frame,
        text="➕ Tambah Pintasan Folder SSD (C: / H:)",
        command=add_ssd_folder,
        font=("Segoe UI", 10, "bold"),
        bg="#334155",
        fg="#f8fafc",
        activebackground="#475569",
        activeforeground="#ffffff",
        relief="flat",
        pady=8,
        cursor="hand2",
    ).pack(fill="x", pady=4)

    tk.Button(
        btn_frame,
        text="⏹ Matikan Server & Keluar",
        command=on_quit,
        font=("Segoe UI", 9),
        bg="#7f1d1d",
        fg="#fecaca",
        activebackground="#991b1b",
        activeforeground="#ffffff",
        relief="flat",
        pady=6,
        cursor="hand2",
    ).pack(fill="x", pady=(6, 0))

    root.protocol("WM_DELETE_WINDOW", on_quit)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description="PyVault Brain Hybrid PC Launcher")
    parser.add_argument("--headless", action="store_true", help="Jalankan server tanpa jendela GUI")
    parser.add_argument("--no-tunnel", action="store_true", help="Matikan auto-tunnel Cloudflare")
    args = parser.parse_args()

    cfg = load_config()
    port = int(cfg.get("port", 8765))
    ip = get_local_wifi_ip()

    if args.headless:
        if not args.no_tunnel:
            start_background_tunnel_and_heartbeat(port)
        print("=" * 58)
        print("🐍 PyVault Brain Hybrid Server Aktif!")
        print(f"💻 Buka di PC : http://127.0.0.1:{port}")
        print(f"📱 Buka di HP : http://{ip}:{port}  (PIN: {cfg.get('pin', '1234')})")
        print("=" * 58)
        try:
            uvicorn.run("app.main:app", host="0.0.0.0", port=port)
        finally:
            stop_tunnel_and_heartbeat(port)
    else:
        try:
            run_gui()
        except Exception as exc:
            print(f"Info GUI ({exc}), beralih ke mode terminal:")
            if not args.no_tunnel:
                start_background_tunnel_and_heartbeat(port)
            uvicorn.run("app.main:app", host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
