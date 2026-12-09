# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Piezas propias de macOS, solo con la librería estándar.

- Carpetas del usuario: datos en ~/Library/Application Support, documentos en ~/Documents.
- PDF: el mismo programa, lanzado con --print-pdf, imprime el reporte con WebKit (WKWebView,
  ver app_mac.py). Si eso fallara y hay Chrome o Edge instalado, se usa en modo headless.
"""
import os
import subprocess
import sys
from pathlib import Path

APP_NAME = "JUMP-CYBERSUTRO"
ROOT = Path(__file__).resolve().parent
CHROMIUM_APPS = ("Google Chrome.app/Contents/MacOS/Google Chrome",
                 "Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                 "Chromium.app/Contents/MacOS/Chromium",
                 "Brave Browser.app/Contents/MacOS/Brave Browser")


def app_support():
    return Path.home() / "Library" / "Application Support"


def documents_dir():
    return Path.home() / "Documents"


def downloads_dir():
    d = Path.home() / "Downloads"
    return d if d.is_dir() else documents_dir()


def open_file(path):
    subprocess.Popen(["/usr/bin/open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def self_command():
    """Comando para relanzar este programa: el ejecutable del .app o python + app_mac.py."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(ROOT / "app_mac.py")]


def find_chromium():
    for base in ("/Applications", str(Path.home() / "Applications")):
        for rel in CHROMIUM_APPS:
            p = os.path.join(base, rel)
            if os.path.isfile(p):
                return p
    return None


def print_pdf(url, out, timeout=120, engine="auto"):
    """Imprime `url` a PDF. engine: auto (WebKit y, si falla, Chrome/Edge), webkit o chromium.
    Lanza RuntimeError si no se pudo."""
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    err = "no se pudo generar"
    if engine in ("auto", "webkit"):
        if out.exists():
            out.unlink()
        try:
            # la URL lleva el secreto de la sesión: va por stdin, no visible en la lista de procesos
            r = subprocess.run(self_command() + ["--print-pdf", "-", str(out)], input=url,
                               capture_output=True, text=True, timeout=timeout)
            if r.returncode == 0 and out.exists() and out.stat().st_size > 0:
                return out
            err = ((r.stderr or "").strip().splitlines() or [f"WebKit terminó con código {r.returncode}"])[-1]
        except subprocess.TimeoutExpired:
            err = "WebKit no terminó a tiempo"
        if engine == "webkit":
            raise RuntimeError(err)
    browser = find_chromium()
    if browser:
        import winplat
        return winplat.print_pdf(url, out, timeout=timeout, browser=browser)
    raise RuntimeError(err)
