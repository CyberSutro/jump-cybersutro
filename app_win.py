# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""JUMP-CYBERSUTRO para Windows 10/11.

Arranca el servidor local y abre la interfaz en una ventana de Microsoft Edge en modo
aplicación (sin barra de direcciones ni pestañas). La app se cierra sola cuando se cierra esa
ventana: el servidor vigila la conexión de eventos en vivo que la interfaz mantiene abierta.

Uso: JUMP-CYBERSUTRO.exe [--demo] [--windowed]
  --demo       alfombra simulada (para probar sin el hardware)
  --windowed   ventana normal en vez de pantalla completa (F11 alterna)
  --selftest DIR   prueba interna sin ventana: genera un PDF de demostración en DIR y sale
"""
import argparse
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import server   # noqa: E402
import winplat  # noqa: E402

FIRST_CONNECT_S = 90     # tiempo máximo para que Edge abra la ventana y se conecte
IDLE_EXIT_S = 20         # segundos seguidos sin ventana conectada antes de cerrar


def message(text, error=False):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, server.APP_NAME, 0x10 if error else 0x40)
    except Exception:
        print(text, file=sys.stderr)


def redirect_output():
    """En el .exe sin consola stdout/stderr no existen: se escriben en un registro."""
    if sys.stderr is None or sys.stdout is None:
        log = open(server.data_dir() / "registro.txt", "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
        print(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} · {server.APP_NAME} {server.APP_VERSION}", file=log)


def single_instance():
    """True si no hay otra copia abierta (mutex con nombre de Windows)."""
    try:
        import ctypes
        k32 = ctypes.windll.kernel32
        single_instance.handle = k32.CreateMutexW(None, False, "Local\\JUMP-CYBERSUTRO")
        return k32.GetLastError() != 183   # ERROR_ALREADY_EXISTS
    except Exception:
        return True


def selftest(outdir):
    """Comprueba el paquete instalado: servidor, archivos web, saltos simulados y PDF con Edge."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app, httpd = server.start_server(0, demo=True, db_path=str(Path(tmp) / "t.db"), with_mat=False)
        try:
            aid = app.db.create_athlete({"name": "Prueba Windows", "body_mass": 70})
            aid = aid["id"] if isinstance(aid, dict) else aid
            sid = app.db.create_session({"athlete_id": aid, "test_id": "cmj", "body_mass": 70})
            app.active_session, app.capturing = sid, True
            for f in (500, 520, 510):
                app.simulate(f)
            n = len(app.db.jumps(sid))
            out = outdir / "selftest.pdf"
            app.render_pdf(f"{app.base_url}/report.html?session={sid}&k={app.token}", out)
            size = out.stat().st_size
            (outdir / "selftest.txt").write_text(f"version={server.APP_VERSION}\njumps={n}\npdf_bytes={size}\n",
                                                 encoding="utf-8")
            return 0 if n == 3 and size > 20000 else 1
        finally:
            httpd.shutdown()
            httpd.server_close()
            app.db.close()


def main():
    ap = argparse.ArgumentParser(description=server.APP_NAME)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--selftest", metavar="DIR")
    args = ap.parse_args()

    if args.selftest:
        try:
            return selftest(args.selftest)
        except Exception:
            Path(args.selftest).mkdir(parents=True, exist_ok=True)
            (Path(args.selftest) / "selftest.txt").write_text(traceback.format_exc(), encoding="utf-8")
            return 1

    redirect_output()
    if not single_instance():
        message("JUMP-CYBERSUTRO ya está abierto.")
        return 0
    edge = winplat.find_edge()
    if not edge:
        message("No se encontró Microsoft Edge, que JUMP-CYBERSUTRO usa como ventana.\n\n"
                "Instálalo desde https://www.microsoft.com/edge y vuelve a abrir la app.", error=True)
        return 1

    app, httpd = server.start_server(port=0, demo=args.demo)
    url = f"{app.base_url}/?k={app.token}"
    profile = server.data_dir() / "ventana"
    cmd = [edge, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
           "--no-default-browser-check", "--disable-extensions", "--disable-sync",
           "--start-maximized" if args.windowed else "--start-fullscreen"]
    subprocess.Popen(cmd, creationflags=winplat.CREATE_NO_WINDOW)

    # Vive mientras la ventana tenga abierta su conexión de eventos (se reconecta en ~1 s al recargar).
    waited, idle = 0, 0
    while True:
        time.sleep(1)
        if app.clients:
            waited, idle = FIRST_CONNECT_S, 0
        elif waited < FIRST_CONNECT_S:
            waited += 1
            if waited >= FIRST_CONNECT_S:
                message("La ventana de JUMP-CYBERSUTRO no se abrió. Vuelve a intentarlo.", error=True)
                break
        else:
            idle += 1
            if idle >= IDLE_EXIT_S:
                break
    try:
        if app.mat:
            app.mat.stop()
    finally:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
