# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Imprime una página web (web/report.html) a PDF usando WebKit, sin diálogos.

Uso: python3 report.py URL salida.pdf
Espera a que la página marque document.body.dataset.ready == "1" (máx. 30 s).
"""
import os
import sys
from pathlib import Path

# La impresora virtual de GTK se llama "Print to File" solo sin traducción.
os.environ["LANGUAGE"] = "C"
os.environ["LC_MESSAGES"] = "C.UTF-8"

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import GLib, Gtk, WebKit  # noqa: E402

TIMEOUT_S = 30


def main(url, out):
    out = Path(out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        out.unlink()
    Gtk.init()
    loop = GLib.MainLoop()
    result = {"ok": False, "err": None}

    view = WebKit.WebView()
    win = Gtk.Window(default_width=900, default_height=1270)
    win.set_child(view)
    win.set_decorated(False)
    win.set_opacity(0.0)   # ventana invisible para el usuario
    win.present()

    waited = {"t": 0.0}

    def do_print():
        settings = Gtk.PrintSettings()
        settings.set_printer("Print to File")
        settings.set(Gtk.PRINT_SETTINGS_OUTPUT_FILE_FORMAT, "pdf")
        settings.set(Gtk.PRINT_SETTINGS_OUTPUT_URI, out.as_uri())
        setup = Gtk.PageSetup()
        setup.set_paper_size(Gtk.PaperSize.new(Gtk.PAPER_NAME_A4))
        for side in ("top", "bottom", "left", "right"):
            getattr(setup, f"set_{side}_margin")(12, Gtk.Unit.MM)
        op = WebKit.PrintOperation.new(view)
        op.set_print_settings(settings)
        op.set_page_setup(setup)

        def finished(*_):
            result["ok"] = out.exists() and out.stat().st_size > 0
            if not result["ok"]:
                result["err"] = result["err"] or "el PDF quedó vacío"
            loop.quit()

        def failed(_op, err):
            result["err"] = str(err)

        op.connect("finished", finished)
        op.connect("failed", failed)
        op.print_()

    def check_ready():
        def got(v, res):
            try:
                val = v.evaluate_javascript_finish(res)
                ready = val.to_string() == "1"
            except Exception:
                ready = False
            if ready:
                GLib.timeout_add(300, lambda: (do_print(), False)[1])
            elif waited["t"] >= TIMEOUT_S:
                result["err"] = "la página del reporte no terminó de cargar"
                loop.quit()
            else:
                waited["t"] += 0.25
                GLib.timeout_add(250, check_ready)
        view.evaluate_javascript("String(document.body && document.body.dataset.ready || '')", -1,
                                 None, None, None, got)
        return False

    def load_changed(v, ev):
        if ev == WebKit.LoadEvent.FINISHED:
            GLib.timeout_add(200, check_ready)

    def load_failed(v, ev, uri, err):
        result["err"] = f"no se pudo abrir {uri}: {err.message}"
        loop.quit()
        return True

    view.connect("load-changed", load_changed)
    view.connect("load-failed", load_failed)
    view.load_uri(url)
    GLib.timeout_add_seconds(TIMEOUT_S + 30, lambda: (result.update(err=result["err"] or "tiempo agotado"), loop.quit()))
    loop.run()
    win.destroy()
    if not result["ok"]:
        print(f"Error al generar PDF: {result['err']}", file=sys.stderr)
        return 1
    print(out)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
