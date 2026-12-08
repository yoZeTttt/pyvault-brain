"""
installer_main.py
---------------------------------------------------------
Program Installer Mandiri 'PyVault-Setup.exe' untuk Windows:
- Tidak membutuhkan Python di PC tujuan!
- Mengekstrak aplikasi PyVault.exe ke %LOCALAPPDATA%\\Programs\\PyVault
- Membuat Shortcut di Desktop & Start Menu Windows
- Mendaftarkan menu Uninstall resmi di Windows Installed Apps (Control Panel)
- Langsung membuka Setup Cloud Otomatis (Mode A: Buat Supabase + Upload SQL + Deploy Vercel,
  Mode B: Kode Sambung PC ke-2, atau Mode C: Lokal) di dalam alur instalasi,
  lalu menjalankan PyVault!
"""

import argparse
import os
import subprocess
import sys
import threading
import tkinter as tk
import zipfile
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def get_bundled_resource(rel_name: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")) / rel_name
    return Path(__file__).resolve().parent / "build" / rel_name


def create_windows_shortcut(target_exe: Path, shortcut_lnk: Path, work_dir: Path, description: str) -> None:
    """Membuat file shortcut .lnk Windows menggunakan WScript.Shell tanpa dependency tambahan."""
    shortcut_lnk.parent.mkdir(parents=True, exist_ok=True)
    ps_script = (
        f'$ws = New-Object -ComObject WScript.Shell; '
        f'$s = $ws.CreateShortcut("{shortcut_lnk}"); '
        f'$s.TargetPath = "{target_exe}"; '
        f'$s.WorkingDirectory = "{work_dir}"; '
        f'$s.IconLocation = "{target_exe},0"; '
        f'$s.Description = "{description}"; '
        f'$s.Save()'
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_script],
        creationflags=flags,
        check=False,
    )


def register_uninstaller(install_dir: Path, target_exe: Path) -> None:
    """Membuat skrip uninstaller & mendaftarkannya ke Windows Installed Apps (HKCU)."""
    uninst_bat = install_dir / "Uninstall-PyVault.bat"
    uninst_bat.write_text(
        '@echo off\r\n'
        'title Uninstall PyVault Brain\r\n'
        'echo Menghapus PyVault Brain...\r\n'
        'taskkill /F /IM PyVault.exe >nul 2>&1\r\n'
        'reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run" /v "PyVaultBrain" /f >nul 2>&1\r\n'
        'reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\PyVaultBrain" /f >nul 2>&1\r\n'
        'del /f /q "%USERPROFILE%\\Desktop\\PyVault Brain.lnk" >nul 2>&1\r\n'
        'del /f /q "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\PyVault Brain.lnk" >nul 2>&1\r\n'
        'cd /d "%TEMP%"\r\n'
        f'start /b "" cmd /c "timeout /t 2 /nobreak >nul & rmdir /s /q ""{install_dir}"""\r\n'
        'exit\r\n',
        encoding="utf-8",
    )

    if os.name == "nt":
        try:
            import winreg
            reg_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PyVaultBrain"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, reg_path) as key:
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "PyVault Brain (Hybrid Cloud & SSD Agent)")
                winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(target_exe))
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, "3.0.0")
                winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "PyVault Brain")
                winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
                winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{uninst_bat}"')
                winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
                winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
        except Exception:
            pass


def extract_payload_to_dir(
    install_dir: Path,
    make_desktop_shortcut: bool = True,
    make_startmenu_shortcut: bool = True,
    progress_cb=None,
) -> Path:
    payload_zip = get_bundled_resource("pyvault_app_payload.zip")
    if not payload_zip.exists():
        raise FileNotFoundError(f"Paket instalasi tidak ditemukan: {payload_zip}")

    # Matikan PyVault.exe lama jika sedang berjalan agar file bisa di-update
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.run(["taskkill", "/F", "/IM", "PyVault.exe"], creationflags=flags, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    install_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(payload_zip, "r") as zf:
        members = zf.infolist()
        total = max(len(members), 1)
        for idx, member in enumerate(members, start=1):
            zf.extract(member, install_dir)
            if progress_cb and (idx % 15 == 0 or idx == total):
                progress_cb(int((idx / total) * 100), f"Mengekstrak file ({idx}/{total})...")

    target_exe = install_dir / "PyVault.exe"
    if not target_exe.exists():
        raise FileNotFoundError(f"PyVault.exe gagal diekstrak ke {install_dir}")

    if make_desktop_shortcut:
        desktop = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Desktop"
        create_windows_shortcut(target_exe, desktop / "PyVault Brain.lnk", install_dir, "PyVault Brain — Cloud & SSD Explorer")

    if make_startmenu_shortcut:
        start_menu = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if start_menu.exists():
            create_windows_shortcut(target_exe, start_menu / "PyVault Brain.lnk", install_dir, "PyVault Brain — Cloud & SSD Explorer")

    register_uninstaller(install_dir, target_exe)
    return target_exe


def run_installer_gui():
    from app.config import set_autostart_enabled
    from app.setup_wizard import open_setup_wizard

    root = tk.Tk()
    root.title("PyVault Brain — Installer Setup")
    root.geometry("540x430")
    root.configure(bg="#0f172a")
    root.resizable(False, False)

    ico_path = get_bundled_resource("pyvault.ico")
    if ico_path.exists():
        try:
            root.iconbitmap(str(ico_path))
        except Exception:
            pass

    hdr = tk.Frame(root, bg="#1e293b", padx=22, pady=16)
    hdr.pack(fill="x")
    tk.Label(hdr, text="📦 PyVault Brain Setup Installer", font=("Segoe UI", 14, "bold"), fg="#f8fafc", bg="#1e293b").pack(anchor="w")
    tk.Label(
        hdr,
        text="Instalasi Mandiri Tanpa Perlu Python • Termasuk Auto-Setup Supabase SQL & Vercel",
        font=("Segoe UI", 9),
        fg="#38bdf8",
        bg="#1e293b",
    ).pack(anchor="w", pady=(3, 0))

    body = tk.Frame(root, bg="#0f172a", padx=22, pady=16)
    body.pack(fill="both", expand=True)

    default_dir = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")) / "Programs" / "PyVault"
    dir_var = tk.StringVar(value=str(default_dir))

    tk.Label(body, text="📂 Lokasi Folder Instalasi:", font=("Segoe UI", 9, "bold"), fg="#e2e8f0", bg="#0f172a").pack(anchor="w")
    dir_row = tk.Frame(body, bg="#0f172a")
    dir_row.pack(fill="x", pady=(4, 14))
    tk.Entry(dir_row, textvariable=dir_var, font=("Consolas", 9), bg="#1e293b", fg="#f8fafc", insertbackground="#ffffff", relief="flat").pack(side="left", fill="x", expand=True, ipady=5, padx=(0, 8))

    def choose_dir():
        d = filedialog.askdirectory(initialdir=str(default_dir.parent), title="Pilih Lokasi Install PyVault", parent=root)
        if d:
            dir_var.set(str(Path(d) / "PyVault"))

    tk.Button(dir_row, text="Ubah...", command=choose_dir, font=("Segoe UI", 9, "bold"), bg="#334155", fg="#ffffff", relief="flat", padx=12, pady=4).pack(side="right")

    chk_desktop = tk.BooleanVar(value=True)
    chk_startmenu = tk.BooleanVar(value=True)
    chk_autostart = tk.BooleanVar(value=True)

    for txt, var in [
        ("Buat Shortcut 'PyVault Brain' di Desktop", chk_desktop),
        ("Tambahkan ke Start Menu & Daftar Aplikasi Windows", chk_startmenu),
        ("Jalankan otomatis setiap kali Windows dinyalakan", chk_autostart),
    ]:
        tk.Checkbutton(
            body, text=txt, variable=var, bg="#0f172a", fg="#cbd5e1", selectcolor="#1e293b",
            activebackground="#0f172a", activeforeground="#ffffff", font=("Segoe UI", 9)
        ).pack(anchor="w", pady=2)

    status_var = tk.StringVar(value="Klik 'Instal & Lanjut Setup Cloud' untuk memulai.")
    tk.Label(body, textvariable=status_var, font=("Segoe UI", 8), fg="#94a3b8", bg="#0f172a").pack(anchor="w", pady=(14, 4))

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Horizontal.TProgressbar", troughcolor="#1e293b", background="#2563eb", bordercolor="#1e293b")
    prog = ttk.Progressbar(body, orient="horizontal", mode="determinate", maximum=100)
    prog.pack(fill="x", pady=(0, 14))

    btn_install = tk.Button(
        body,
        text="🚀 Instal & Lanjut Setup Cloud (Supabase / Vercel / Multi-PC) →",
        font=("Segoe UI", 10, "bold"),
        bg="#2563eb",
        fg="#ffffff",
        activebackground="#1d4ed8",
        activeforeground="#ffffff",
        relief="flat",
        pady=10,
        cursor="hand2",
    )
    btn_install.pack(fill="x")

    def start_install():
        target_dir = Path(dir_var.get().strip())
        btn_install.configure(state="disabled", text="⏳ Sedang Menginstal PyVault...")

        def on_prog(pct: int, msg: str):
            root.after(0, lambda: (prog.configure(value=pct), status_var.set(msg)))

        def worker():
            try:
                installed_exe = extract_payload_to_dir(
                    install_dir=target_dir,
                    make_desktop_shortcut=chk_desktop.get(),
                    make_startmenu_shortcut=chk_startmenu.get(),
                    progress_cb=on_prog,
                )
                set_autostart_enabled(chk_autostart.get(), str(installed_exe))

                def launch_cloud_step():
                    prog.configure(value=100)
                    status_var.set("✅ File terpasang! Membuka Setup Cloud & Multi-PC Wizard...")
                    root.withdraw()

                    def after_wizard():
                        # Jalankan aplikasi PyVault.exe yang baru terpasang!
                        try:
                            subprocess.Popen([str(installed_exe)], cwd=str(target_dir))
                        except Exception:
                            pass
                        root.destroy()

                    open_setup_wizard(
                        parent=root,
                        on_complete=after_wizard,
                        custom_exe_for_autostart=str(installed_exe),
                    )

                root.after(0, launch_cloud_step)
            except Exception as exc:
                root.after(0, lambda: messagebox.showerror("Instalasi Gagal", str(exc), parent=root))
                root.after(0, lambda: btn_install.configure(state="normal", text="🚀 Instal & Lanjut Setup Cloud →"))

        threading.Thread(target=worker, daemon=True).start()

    btn_install.configure(command=start_install)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(description="PyVault Brain Setup Installer")
    parser.add_argument("--silent-install-to", type=str, default="", help="Uji ekstraksi installer tanpa GUI")
    args = parser.parse_args()

    if args.silent_install_to:
        dest = Path(args.silent_install_to).resolve()
        exe = extract_payload_to_dir(dest, make_desktop_shortcut=False, make_startmenu_shortcut=False)
        print(f"SILENT_INSTALL_OK:{exe}")
        return

    run_installer_gui()


if __name__ == "__main__":
    main()
