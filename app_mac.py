# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""JUMP-CYBERSUTRO para macOS (11 Big Sur o posterior, Apple Silicon e Intel).

Ventana nativa de Cocoa con WebKit (WKWebView, el motor de Safari, que viene con macOS) a
pantalla completa. Al cerrar la ventana se cierra la app. También imprime los reportes a PDF.

Uso: JUMP-CYBERSUTRO [--demo] [--windowed]
  --demo       alfombra simulada (para probar sin el hardware)
  --windowed   ventana normal en vez de pantalla completa (⌃⌘F o F11 alterna)
  --selftest DIR       prueba interna: ventana + saltos simulados + PDF en DIR, y sale
  --print-pdf URL OUT  imprime URL a PDF (uso interno; URL «-» = leerla de stdin)
Necesita PyObjC (pyobjc-framework-WebKit), que va incluido en el .app.
"""
import argparse
import os
import re
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import objc  # noqa: E402
from AppKit import (  # noqa: E402
    NSAlert, NSApplication, NSApplicationActivationPolicyAccessory, NSApplicationActivationPolicyRegular,
    NSBackingStoreBuffered, NSColor, NSEventModifierFlagCommand, NSEventModifierFlagControl, NSMenu,
    NSMenuItem, NSPrintInfo, NSPrintJobSavingURL, NSPrintSaveJob, NSScreen, NSWindow,
    NSWindowCollectionBehaviorFullScreenPrimary, NSWindowStyleMaskClosable, NSWindowStyleMaskMiniaturizable,
    NSWindowStyleMaskResizable, NSWindowStyleMaskTitled, NSWorkspace,
)
from Foundation import NSURL, NSMakeRect, NSObject, NSTimer, NSURLRequest  # noqa: E402
from WebKit import WKUserScript, WKWebView, WKWebViewConfiguration  # noqa: E402

import server  # noqa: E402

A4_PT = (595.28, 841.89)
MARGIN_PT = 34.0                    # 12 mm, igual que en Linux
PDF_TIMEOUT_S = 45
F11 = "\uf70e"                      # NSF11FunctionKey
EXPORT_RE = re.compile(r"^/api/sessions/\d+/export\.(xlsx|csv)$")


def message(text, error=False):
    try:
        alert = NSAlert.alloc().init()
        alert.setMessageText_(server.APP_NAME)
        alert.setInformativeText_(text)
        alert.setAlertStyle_(2 if error else 1)
        alert.runModal()
    except Exception:
        print(text, file=sys.stderr)


def redirect_output():
    """En el .app no hay terminal: stdout/stderr van a un registro."""
    if getattr(sys, "frozen", False):
        log = open(server.data_dir() / "registro.txt", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stderr = log
        print(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} · {server.APP_NAME} {server.APP_VERSION}", file=log)


# Puente entre la página y la app. Sin bloques de Objective-C (PyObjC no siempre trae su firma):
# la página avisa por window.webkit.messageHandlers.jump.postMessage y la app solo actúa sobre
# mensajes del marco principal del servidor local, validados otra vez en Python.
BRIDGE_JS = r"""(function () {
  if (window.__jump) return;
  const post = (m) => { try { window.webkit.messageHandlers.jump.postMessage(m); } catch (e) {} };
  window.__jump = { post };
  document.addEventListener('click', (e) => {
    const a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if (!a) return;
    let u;
    try { u = new URL(a.getAttribute('href'), location.href); } catch (err) { return; }
    if (u.origin === location.origin) {
      if (/^\/api\/sessions\/\d+\/export\.(xlsx|csv)$/.test(u.pathname)) {
        e.preventDefault(); post({ type: 'download', path: u.pathname });
      }
      return;
    }
    if (u.protocol === 'http:' || u.protocol === 'https:' || u.protocol === 'mailto:') {
      e.preventDefault(); post({ type: 'open', url: u.href });
    }
  }, true);
  const t = setInterval(() => {
    if (document.body && document.body.dataset.ready === '1') { clearInterval(t); post({ type: 'ready' }); }
  }, 200);
})();"""
WK_INJECT_AT_DOCUMENT_END = 1


def _protocols(*names):
    out = []
    for n in names:
        try:
            out.append(objc.protocolNamed(n))
        except Exception:
            pass
    return out


class Bridge(NSObject, protocols=_protocols("WKScriptMessageHandler", "WKUIDelegate")):
    """Recibe los mensajes de la página: enlaces externos, exportaciones, «reporte listo» y
    resultados de JavaScript (pruebas)."""

    def initWithBase_token_(self, base_url, token):
        self = objc.super(Bridge, self).init()
        if self is not None:
            self.base_url, self.token = base_url, token
            self.on_ready = None
            self.results, self.waiters = {}, {}
        return self

    @objc.python_method
    def trusted(self, msg):
        try:
            frame = msg.frameInfo()
            url = str(frame.request().URL().absoluteString())
            return bool(frame.isMainFrame()) and url.startswith(self.base_url + "/")
        except Exception:
            return False

    def userContentController_didReceiveScriptMessage_(self, _ucc, msg):
        try:
            if not self.trusted(msg):
                return
            body = msg.body()
            kind = str(body.get("type", "")) if body is not None else ""
            if kind == "download":
                path = str(body.get("path", ""))
                if EXPORT_RE.match(path):
                    threading.Thread(target=download, args=(self.base_url, self.token, path), daemon=True).start()
            elif kind == "open":
                url = str(body.get("url", ""))
                if url.startswith(("http://", "https://", "mailto:")):
                    NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(url))
            elif kind == "ready":
                if self.on_ready:
                    self.on_ready()
            elif kind == "eval":
                rid = int(body.get("id", -1))
                self.results[rid] = str(body.get("value", ""))
                ev = self.waiters.pop(rid, None)
                if ev:
                    ev.set()
        except Exception:
            traceback.print_exc()

    def webView_createWebViewWithConfiguration_forNavigationAction_windowFeatures_(self, view, cfg, action, feats):
        # window.open / target="_blank": nunca otra ventana dentro de la app
        try:
            url = action.request().URL()
            s = str(url.absoluteString()) if url is not None else ""
            if s.startswith(("http://", "https://", "mailto:")) and not s.startswith(self.base_url + "/"):
                NSWorkspace.sharedWorkspace().openURL_(url)
        except Exception:
            traceback.print_exc()
        return None


def new_webview(frame, bridge):
    cfg = WKWebViewConfiguration.alloc().init()
    ucc = cfg.userContentController()
    ucc.addUserScript_(WKUserScript.alloc().initWithSource_injectionTime_forMainFrameOnly_(
        BRIDGE_JS, WK_INJECT_AT_DOCUMENT_END, True))
    ucc.addScriptMessageHandler_name_(bridge, "jump")
    view = WKWebView.alloc().initWithFrame_configuration_(frame, cfg)
    view.setUIDelegate_(bridge)
    try:
        view.setValue_forKey_(False, "drawsBackground")   # sin destello blanco al cargar
    except Exception:
        pass
    return view


def unique_path(folder, name):
    dest = folder / name
    i = 1
    while dest.exists():
        dest = folder / f"{Path(name).stem}_{i}{Path(name).suffix}"
        i += 1
    return dest


def download(base_url, token, path):
    """Exportaciones (Excel/CSV): las pide al servidor local y las guarda en Descargas."""
    import macplat
    try:
        req = urllib.request.Request(base_url + path, headers={"X-Jump-Token": token})
        with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 — siempre 127.0.0.1
            data = r.read()
            cd = r.headers.get("Content-Disposition", "")
        m = re.search(r"filename\*=UTF-8''([^;]+)", cd)
        name = Path(unquote(m.group(1)) if m else Path(path).name).name or "exportacion"
        dest = unique_path(macplat.downloads_dir(), name)
        dest.write_bytes(data)
        macplat.open_file(dest)
    except Exception:
        traceback.print_exc()


# ---------------------------------------------------------------- ventana principal
class AppDelegate(NSObject):
    def initWithArgs_(self, args):
        self = objc.super(AppDelegate, self).init()
        if self is not None:
            self.args = args
            self.core = self.httpd = self.window = self.view = self.bridge = None
            self.eval_id = 0
            self.selftest_result = None
        return self

    def applicationDidFinishLaunching_(self, _note):
        build_menu(self.args.demo)
        if self.args.selftest:
            self.core, self.httpd = server.start_server(0, demo=True, with_mat=False,
                                                        db_path=str(Path(self.args.selftest) / "selftest.db"))
        else:
            self.core, self.httpd = server.start_server(port=0, demo=self.args.demo)
        frame = NSScreen.mainScreen().visibleFrame()
        style = (NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskMiniaturizable
                 | NSWindowStyleMaskResizable)
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            frame, style, NSBackingStoreBuffered, False)
        self.window.setTitle_(server.APP_NAME)
        self.window.setBackgroundColor_(NSColor.colorWithSRGBRed_green_blue_alpha_(0.04, 0.06, 0.09, 1.0))
        self.window.setCollectionBehavior_(NSWindowCollectionBehaviorFullScreenPrimary)
        self.window.setReleasedWhenClosed_(False)
        # la interfaz está pensada desde 1280×720: más chica se cortaría (salvo pantallas más pequeñas)
        self.window.setContentMinSize_((min(1240, frame.size.width), min(700, frame.size.height)))
        self.bridge = Bridge.alloc().initWithBase_token_(self.core.base_url, self.core.token)
        self.view = new_webview(self.window.contentView().bounds(), self.bridge)
        self.view.setAutoresizingMask_(18)               # ancho y alto flexibles
        self.window.setContentView_(self.view)
        self.view.loadRequest_(NSURLRequest.requestWithURL_(
            NSURL.URLWithString_(f"{self.core.base_url}/?k={self.core.token}")))
        self.window.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        if not self.args.windowed and not self.args.selftest:
            self.window.toggleFullScreen_(None)
        if self.args.selftest:
            threading.Thread(target=self.run_selftest, daemon=True).start()

    def applicationShouldTerminateAfterLastWindowClosed_(self, _app):
        return True

    def applicationWillTerminate_(self, _note):
        try:
            if self.core and self.core.mat:
                self.core.mat.stop()
        finally:
            if self.httpd:
                self.httpd.shutdown()
            if self.core:
                self.core.db.close()

    def switchMode_(self, _sender):
        """Reabre la app en modo demostración (o con la alfombra real, si ya está en demo)."""
        import subprocess
        extra = [] if self.args.demo else ["--demo"]
        if getattr(sys, "frozen", False):
            bundle = str(Path(sys.executable).resolve().parents[2])          # …/JUMP-CYBERSUTRO.app
            cmd = ["/usr/bin/open", "-n", bundle] + (["--args"] + extra if extra else [])
        else:
            cmd = [sys.executable, str(ROOT / "app_mac.py")] + extra
        # la copia nueva arranca cuando esta ya se cerró y soltó la alfombra USB
        subprocess.Popen(["/bin/sh", "-c", 'sleep 1.5; exec "$@"', "sh"] + cmd, start_new_session=True)
        NSApplication.sharedApplication().terminate_(None)

    # Menú «Ver»
    def reload_(self, _sender):
        if self.view:
            self.view.reload_(None)

    def fullScreen_(self, _sender):
        if self.window:
            self.window.toggleFullScreen_(None)

    # --- prueba interna (GitHub Actions): la ventana se conecta, se registran saltos y se imprime un PDF
    @objc.python_method
    def run_selftest(self):
        out = Path(self.args.selftest)
        lines, ok = [f"version={server.APP_VERSION}"], False
        try:
            app = self.core
            t0 = time.time()
            while not app.clients and time.time() - t0 < 60:
                time.sleep(0.2)
            lines.append(f"window_connected={bool(app.clients)}")
            time.sleep(2)                                   # deja que la interfaz termine de dibujar
            nav = int(self.js("document.querySelectorAll('.nav a').length") or 0)
            lines.append(f"nav_items={nav}")
            self.snap(out / "ventana-inicio.png")
            self.js("location.hash = '#/athletes'")
            time.sleep(1.5)
            self.snap(out / "ventana-atletas.png")
            self.js("location.hash = '#/mattest'")
            time.sleep(1.5)
            self.snap(out / "ventana-alfombra.png")
            self.js("location.hash = '#/live'")
            time.sleep(1.5)
            self.snap(out / "ventana-en-vivo.png")
            aid = app.db.create_athlete({"name": "Prueba macOS", "body_mass": 70})
            aid = aid["id"] if isinstance(aid, dict) else aid
            sid = app.db.create_session({"athlete_id": aid, "test_id": "cmj", "body_mass": 70})
            app.active_session, app.capturing = sid, True
            for f in (500, 520, 510):
                app.simulate(f)
            n = len(app.db.jumps(sid))
            lines.append(f"jumps={n}")
            self.js(f"location.hash = '#/session/{sid}'")
            time.sleep(2)
            self.snap(out / "ventana-sesion.png")
            # el botón Excel de la ventana: la exportación debe llegar a Descargas
            import macplat
            dl = macplat.downloads_dir()
            before = set(dl.glob("*.xlsx"))
            self.js("document.querySelector('a[href$=\"export.xlsx\"]').click()")
            t1 = time.time()
            while time.time() - t1 < 15 and not (set(dl.glob("*.xlsx")) - before):
                time.sleep(0.3)
            new = set(dl.glob("*.xlsx")) - before
            window_export = bool(new) and all(f.read_bytes()[:2] == b"PK" for f in new)
            lines.append(f"window_export_ok={window_export} {', '.join(f.name for f in new)}")
            # exportación: la misma ruta que usa el botón Excel de la ventana
            xlsx_ok = False
            try:
                req = urllib.request.Request(f"{app.base_url}/api/sessions/{sid}/export.xlsx",
                                             headers={"X-Jump-Token": app.token})
                with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
                    xlsx_ok = r.read(2) == b"PK"
            except Exception:
                lines.append(traceback.format_exc())
            lines.append(f"xlsx_ok={xlsx_ok}")
            pdf = out / "selftest.pdf"
            macplat.print_pdf(f"{app.base_url}/report.html?session={sid}&k={app.token}", pdf, engine="webkit")
            data = pdf.read_bytes()
            pages = len(re.findall(rb"/Type\s*/Page[^s]", data))
            lines += [f"pdf_bytes={len(data)}", f"pdf_pages={pages}"]
            ok = (bool(app.clients) and bool(nav) and n == 3 and xlsx_ok and window_export
                  and len(data) > 20000)          # páginas y texto los revisa CI con pypdf
        except Exception:
            lines.append(traceback.format_exc())
        (out / "selftest.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.selftest_result = 0 if ok else 1
        self.performSelectorOnMainThread_withObject_waitUntilDone_("finishSelftest:", None, False)

    def finishSelftest_(self, _arg):
        # terminate_ sale siempre con código 0: se limpia y se sale con el resultado de la prueba
        self.applicationWillTerminate_(None)
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(self.selftest_result or 0)

    def snapshot_(self, path):
        """Captura de la interfaz tal como la dibuja WebKit (para revisar la ventana en CI)."""
        def done(image, err):
            try:
                if image is not None:
                    from AppKit import NSBitmapImageFileTypePNG, NSBitmapImageRep
                    rep = NSBitmapImageRep.imageRepWithData_(image.TIFFRepresentation())
                    rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(
                        str(path), True)
            except Exception:
                traceback.print_exc()
            finally:
                self.snap_done.set()
        try:
            self.view.takeSnapshotWithConfiguration_completionHandler_(None, done)
        except Exception:
            traceback.print_exc()
            self.snap_done.set()

    def evalJS_(self, script):
        try:
            self.view.evaluateJavaScript_completionHandler_(script, None)
        except Exception:
            traceback.print_exc()

    @objc.python_method
    def js(self, expr, timeout=10):
        """Evalúa una expresión JavaScript en la ventana (desde el hilo de la prueba); devuelve texto."""
        self.eval_id += 1
        rid, ev = self.eval_id, threading.Event()
        self.bridge.waiters[rid] = ev
        script = ("window.__jump.post({type: 'eval', id: %d, value: String((function () {"
                  " try { return (%s); } catch (e) { return 'ERR:' + e; } })())})" % (rid, expr))
        self.performSelectorOnMainThread_withObject_waitUntilDone_("evalJS:", script, False)
        ev.wait(timeout)
        return self.bridge.results.pop(rid, None)

    @objc.python_method
    def snap(self, path, timeout=10):
        self.snap_done = threading.Event()
        self.performSelectorOnMainThread_withObject_waitUntilDone_("snapshot:", str(path), False)
        self.snap_done.wait(timeout)
        if not Path(path).exists():                    # respaldo: captura de la ventana con screencapture
            import subprocess
            try:
                wid = int(self.window.windowNumber())
                subprocess.run(["/usr/sbin/screencapture", "-x", "-o", f"-l{wid}", str(path)], timeout=20)
            except Exception:
                traceback.print_exc()


def menu_item(title, action, key="", mods=NSEventModifierFlagCommand, target=None):
    item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
    item.setKeyEquivalentModifierMask_(mods)
    if target is not None:
        item.setTarget_(target)
    return item


def build_menu(demo=False):
    """Menús de macOS. El de Edición es necesario para ⌘C/⌘V/⌘A en los campos de texto."""
    app = NSApplication.sharedApplication()
    bar = NSMenu.alloc().init()
    name = server.APP_NAME

    def submenu(title, items):
        top = NSMenuItem.alloc().init()
        m = NSMenu.alloc().initWithTitle_(title)
        for it in items:
            m.addItem_(it if it is not None else NSMenuItem.separatorItem())
        top.setSubmenu_(m)
        bar.addItem_(top)
        return m

    submenu(name, [
        menu_item(f"Acerca de {name}", "orderFrontStandardAboutPanel:"),
        None,
        menu_item("Abrir con la alfombra real" if demo else "Abrir en modo demostración (sin alfombra)",
                  "switchMode:"),
        None,
        menu_item(f"Ocultar {name}", "hide:", "h"),
        menu_item("Ocultar otros", "hideOtherApplications:", "h",
                  NSEventModifierFlagCommand | (1 << 19)),          # ⌥⌘H
        menu_item("Mostrar todo", "unhideAllApplications:"),
        None,
        menu_item(f"Salir de {name}", "terminate:", "q"),
    ])
    submenu("Edición", [
        menu_item("Deshacer", "undo:", "z"),
        menu_item("Rehacer", "redo:", "Z"),
        None,
        menu_item("Cortar", "cut:", "x"),
        menu_item("Copiar", "copy:", "c"),
        menu_item("Pegar", "paste:", "v"),
        menu_item("Seleccionar todo", "selectAll:", "a"),
    ])
    submenu("Ver", [
        menu_item("Recargar", "reload:", "r"),
        menu_item("Pantalla completa", "fullScreen:", "f", NSEventModifierFlagCommand | NSEventModifierFlagControl),
        menu_item("Pantalla completa (F11)", "fullScreen:", F11, 0),
    ])
    win = submenu("Ventana", [
        menu_item("Minimizar", "performMiniaturize:", "m"),
        menu_item("Zoom", "performZoom:"),
    ])
    app.setMainMenu_(bar)
    app.setWindowsMenu_(win)


# ---------------------------------------------------------------- PDF
class PdfJob(NSObject):
    """Carga la URL en un WKWebView fuera de pantalla, espera body.dataset.ready y la imprime a PDF."""

    def initWithURL_out_(self, url, out):
        self = objc.super(PdfJob, self).init()
        if self is not None:
            self.url, self.out = url, Path(out).resolve()
            self.error, self.ok, self.started = None, False, False
        return self

    @objc.python_method
    def start(self):
        w, h = 794, 1123                                   # A4 a 96 ppp
        self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            NSMakeRect(-10000, -10000, w, h), 0, NSBackingStoreBuffered, False)
        self.window.setReleasedWhenClosed_(False)
        u = urlparse(self.url)
        self.bridge = Bridge.alloc().initWithBase_token_(f"{u.scheme}://{u.netloc}", "")
        self.bridge.on_ready = self.ready
        self.view = new_webview(NSMakeRect(0, 0, w, h), self.bridge)
        self.window.setContentView_(self.view)
        self.window.setAlphaValue_(0.0)
        self.window.orderBack_(None)
        self.view.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(self.url)))

    @objc.python_method
    def ready(self):
        """La página marcó body.dataset.ready = "1": se deja terminar el dibujo y se imprime."""
        if self.started:
            return
        self.started = True
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(0.4, self, "printNow:", None, False)

    def printNow_(self, _timer):
        try:
            if self.out.exists():
                self.out.unlink()
            info = NSPrintInfo.sharedPrintInfo().copy()
            info.setPaperSize_(A4_PT)
            for side in ("Top", "Bottom", "Left", "Right"):
                getattr(info, f"set{side}Margin_")(MARGIN_PT)
            info.setHorizontalPagination_(1)               # NSPrintingPaginationModeFit: ajusta el ancho
            info.setVerticalPagination_(0)                 # automático: varias páginas
            info.setHorizontallyCentered_(False)
            info.setVerticallyCentered_(False)
            info.setJobDisposition_(NSPrintSaveJob)
            info.dictionary()[NSPrintJobSavingURL] = NSURL.fileURLWithPath_(str(self.out))
            op = self.view.printOperationWithPrintInfo_(info)
            op.setShowsPrintPanel_(False)
            op.setShowsProgressPanel_(False)
            op.view().setFrame_(NSMakeRect(0, 0, 794, 1123))   # sin esto WebKit imprime páginas vacías
            op.runOperationModalForWindow_delegate_didRunSelector_contextInfo_(
                self.window, self, "printOperationDidRun:success:contextInfo:", None)
        except Exception as e:
            self.finish_(f"{type(e).__name__}: {e}")

    @objc.typedSelector(b"v@:@Z^v")
    def printOperationDidRun_success_contextInfo_(self, _op, success, _ctx):
        if success and self.out.exists() and self.out.stat().st_size > 0:
            self.ok = True
            self.finish_(None)
        else:
            self.finish_("la impresión no generó el archivo")

    def timeout_(self, _timer):
        if not self.ok:
            self.finish_("tiempo agotado" if self.started else "la página del reporte no terminó de cargar")

    def finish_(self, err):
        self.error = err
        NSApplication.sharedApplication().stop_(None)
        # stop_ surte efecto al procesar el siguiente evento: se envía uno vacío
        from AppKit import NSApplicationDefined, NSEvent
        ev = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
            NSApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0)
        NSApplication.sharedApplication().postEvent_atStart_(ev, False)


def print_pdf_main(url, out):
    if url == "-":
        url = sys.stdin.readline().strip()
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)   # sin ícono en el Dock
    job = PdfJob.alloc().initWithURL_out_(url, out)
    job.start()
    NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
        PDF_TIMEOUT_S + 30, job, "timeout:", None, False)
    app.run()
    if not job.ok:
        print(f"Error al generar PDF: {job.error or 'desconocido'}", file=sys.stderr)
        return 1
    print(out)
    return 0


def main():
    ap = argparse.ArgumentParser(description=server.APP_NAME)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--selftest", metavar="DIR")
    ap.add_argument("--print-pdf", nargs=2, metavar=("URL", "OUT"))
    args, _unknown = ap.parse_known_args()          # macOS puede añadir -psn_… al abrir desde Finder

    if args.print_pdf:
        return print_pdf_main(*args.print_pdf)
    if args.selftest:
        Path(args.selftest).mkdir(parents=True, exist_ok=True)
    else:
        redirect_output()

    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
    delegate = AppDelegate.alloc().initWithArgs_(args)
    app.setDelegate_(delegate)
    try:
        app.run()
    except Exception:
        traceback.print_exc()
        message("JUMP-CYBERSUTRO se cerró por un error. El detalle quedó en registro.txt.", error=True)
        return 1
    return delegate.selftest_result or 0


if __name__ == "__main__":
    sys.exit(main())
