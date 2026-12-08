@echo off
title Build Ulang Installer PyVault-Setup.exe
cd /d "%~dp0"
echo Memulai pembuatan ulang OUTPUT_INSTALLER\PyVault-Setup.exe...
".venv\Scripts\python.exe" build_installer.py
echo.
pause
