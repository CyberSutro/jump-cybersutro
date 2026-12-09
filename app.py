# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""JUMP-CYBERSUTRO — ventana de la aplicación (GTK4 + WebKit, pantalla completa).

Uso: python3 app.py [--demo] [--windowed] [--dev]
  --demo      alfombra simulada (para probar sin el hardware)
  --windowed  abrir en ventana en vez de pantalla completa
  --dev       habilita el inspector web (clic derecho → Inspeccionar)
Teclas: F11 alterna pantalla completa · Ctrl+R recarga · Ctrl+Q sale.
"""
import argparse
import subprocess
import sys
from pathlib import Path

if sys.platform == "win32":          # Windows 10/11: ventana de Microsoft Edge (ver app_win.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import app_win
    sys.exit(app_win.main())
if sys.platform == "darwin":         # macOS: ventana nativa de Cocoa con WebKit (ver app_mac.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import app_mac
    sys.exit(app_mac.main())

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit  # noqa: E402

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

APP_ID = "cl.cybersutro.JumpCybersutro"


class JumpWindow(Gtk.ApplicationWindow):
    def __init__(self, app, url, args):
        super().__init__(application=app, title=server.APP_NAME)
        self.set_default_size(1600, 900)
        self.set_icon_name("cl.cybersutro.JumpCybersutro")

        self.view = WebKit.WebView()
        s = self.view.get_settings()
        s.set_enable_developer_extras(args.dev)
        s.set_javascript_can_access_clipboard(True)
        s.set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.ALWAYS)
        self.view.set_background_color(Gdk.RGBA(red=0.04, green=0.06, blue=0.09, alpha=1.0))
        if not args.dev:
            self.view.connect("context-menu", lambda *a: True)
        self.view.get_network_session().connect("download-started", self.on_download)
        self.view.connect("decide-policy", self.on_policy)
        self.set_child(self.view)
        self.view.load_uri(url)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.on_key)
        self.add_controller(keys)

        if not args.windowed:
            self.fullscreen()

    def on_key(self, _ctl, keyval, _code, state):
        ctrl = state & Gdk.ModifierType.CONTROL_MASK
        if keyval == Gdk.KEY_F11:
            if self.is_fullscreen():
                self.unfullscreen()
            else:
                self.fullscreen()
            return True
        if ctrl and keyval in (Gdk.KEY_r, Gdk.KEY_R):
            self.view.reload()
            return True
        if ctrl and keyval in (Gdk.KEY_q, Gdk.KEY_Q):
            self.get_application().quit()
            return True
        return False

    def on_policy(self, view, decision, kind):
        # Enlaces externos (http/https fuera de la app) se abren en el navegador del sistema.
        if kind in (WebKit.PolicyDecisionType.NAVIGATION_ACTION, WebKit.PolicyDecisionType.NEW_WINDOW_ACTION):
            uri = decision.get_navigation_action().get_request().get_uri()
            if not uri.startswith(server_url()) and uri.startswith(("http://", "https://")):
                Gio.AppInfo.launch_default_for_uri(uri, None)
                decision.ignore()
                return True
        return False

    def on_download(self, _session, download):
        outdir = server.output_dir()

        def decide(dl, suggested):
            dest = outdir / (suggested or "exportacion")
            i = 1
            while dest.exists():
                dest = outdir / f"{Path(suggested).stem}_{i}{Path(suggested).suffix}"
                i += 1
            dl.set_destination(str(dest))
            dl._dest = dest
            return True

        def finished(dl):
            dest = getattr(dl, "_dest", None)
            if dest and dest.exists():
                subprocess.Popen(["xdg-open", str(dest)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        download.connect("decide-destination", decide)
        download.connect("finished", finished)


_URL = {"v": ""}


def server_url():
    return _URL["v"]


class JumpApplication(Gtk.Application):
    def __init__(self, args):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.args = args
        self.window = None
        self.core = None

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        self.core, self.httpd = server.start_server(port=0, demo=self.args.demo)
        _URL["v"] = self.core.base_url
        self.window = JumpWindow(self, f"{self.core.base_url}/?k={self.core.token}", self.args)
        self.window.present()

    def do_shutdown(self):
        try:
            if self.core and self.core.mat:
                self.core.mat.stop()
            if self.core:
                self.httpd.shutdown()
        finally:
            Gtk.Application.do_shutdown(self)


def main():
    ap = argparse.ArgumentParser(description="JUMP-CYBERSUTRO")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--dev", action="store_true")
    args = ap.parse_args()
    GLib.set_prgname("jump-cybersutro")
    GLib.set_application_name(server.APP_NAME)
    return JumpApplication(args).run([sys.argv[0]])


if __name__ == "__main__":
    sys.exit(main())
