# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Piezas propias de Windows 10/11, solo con la librería estándar.

- Carpetas del usuario (datos en %LOCALAPPDATA%, documentos en «Documentos», aunque OneDrive
  la haya movido).
- Microsoft Edge, que viene con Windows 11: hace de ventana de la app (modo --app) y convierte
  los reportes a PDF (modo headless).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

APP_NAME = "JUMP-CYBERSUTRO"
CREATE_NO_WINDOW = 0x08000000


def local_appdata():
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")


def documents_dir():
    """Carpeta «Documentos» real del usuario (SHGetFolderPathW, CSIDL_PERSONAL)."""
    try:
        import ctypes
        from ctypes import wintypes
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0 and buf.value:
            return Path(buf.value)
    except Exception:
        pass
    return Path.home() / "Documents"


def open_file(path):
    os.startfile(str(path))  # noqa: S606 — abre el PDF con el visor predeterminado


def find_edge():
    """Ruta de msedge.exe o None."""
    candidates = []
    try:
        import winreg
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe") as k:
                    candidates.append(winreg.QueryValue(k, None))
            except OSError:
                pass
    except ImportError:
        pass
    for env in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        base = os.environ.get(env)
        if base:
            candidates.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def print_pdf(url, out, timeout=120, browser=None):
    """Imprime `url` a PDF con Edge (o el navegador Chromium `browser`) sin ventana.
    Lanza RuntimeError si no se pudo."""
    edge = browser or find_edge()
    if not edge:
        raise RuntimeError("no se encontró Microsoft Edge")
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    with tempfile.TemporaryDirectory(prefix="jump-pdf-") as profile:
        cmd = [edge, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--disable-extensions", f"--user-data-dir={profile}",
               "--no-pdf-header-footer", "--print-to-pdf-no-header",
               # el reloj virtual deja terminar la carga de datos y el dibujo de los gráficos
               "--virtual-time-budget=20000", f"--print-to-pdf={out}", url]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0)
    if not out.exists() or out.stat().st_size == 0:
        tail = (r.stderr or "").strip().splitlines()[-1:] or ["Edge no generó el archivo"]
        raise RuntimeError(tail[0])
    return out
