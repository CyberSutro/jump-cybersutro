#!/usr/bin/env python3
# JUMP-CYBERSUTRO · Captura Bluetooth. Licencia GPL-3.0-or-later.
#
# Graba lo que envía una alfombra de contacto Bluetooth (BLE) mientras el atleta se baja, se sube
# y salta, para escribir después el lector de esa alfombra en JUMP-CYBERSUTRO. No cambia nada en
# la alfombra: solo lee lo que publica y se suscribe a sus notificaciones.
#
#   python3 captura_bluetooth.py              guiado: busca, eliges la alfombra, sigues las fases
#   python3 captura_bluetooth.py --buscar     solo lista los dispositivos Bluetooth cercanos
#   python3 captura_bluetooth.py --autoprueba prueba completa con una alfombra simulada
#
# Necesita la biblioteca bleak (pip install bleak). Los programas armados ya la traen.
"""Captura Bluetooth para alfombras de salto (JUMP-CYBERSUTRO)."""

import argparse
import asyncio
import datetime as _dt
import json
import os
import platform
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

VERSION = "1.0.0"
TOOL = "JUMP-CYBERSUTRO captura Bluetooth"

# Fases guiadas: (clave, instrucción, segundos)
PHASES = [
    ("fuera", "Bájate de la alfombra y no la toques", 8),
    ("encima", "Súbete con los dos pies y quédate quieto", 8),
    ("saltos", "Haz 5 saltos: salta y cae siempre sobre la alfombra", 20),
    ("fuera2", "Bájate de la alfombra", 6),
]
NAME_HINT = re.compile(r"jump|dm|salt|mat|alfom|contact|platf|plataf", re.I)
MAX_BYTES_ANALYZED = 32


# ───────────────────────── consola ─────────────────────────

def _setup_console():
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if os.name == "nt":
        os.system("")  # activa los colores ANSI en la consola de Windows


def _c(code, text):
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return text
    return f"\033[{code}m{text}\033[0m"


def title(t): print(_c("1;36", t))
def ok(t): print(_c("1;32", "✓ " + t))
def warn(t): print(_c("1;33", "! " + t))
def err(t): print(_c("1;31", "✗ " + t))


def hexs(data):
    return bytes(data).hex(" ")


# ───────────────────────── grabación ─────────────────────────

class Recorder:
    """Guarda todo con la hora relativa al inicio y la fase en curso."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.t0 = clock()
        self.phase = "preparacion"
        self.events = []
        self.phases = []
        self._last = {}
        self.echo = None  # función para mostrar en pantalla los cambios

    def now(self):
        return round(self.clock() - self.t0, 4)

    def add(self, kind, src, data=None, text=None):
        ev = {"t": self.now(), "fase": self.phase, "tipo": kind, "fuente": src}
        if data is not None:
            ev["hex"] = bytes(data).hex()
        if text is not None:
            ev["texto"] = text
        self.events.append(ev)
        if data is not None and self.echo:
            # notificaciones: se muestran cuando cambian; anuncios (se repiten y a veces alternan
            # entre varios paquetes): solo los valores nuevos en cada fase
            if kind == "anuncio":
                seen = self._last.setdefault((src, self.phase), set())
                show = ev["hex"] not in seen
                seen.add(ev["hex"])
            else:
                show = self._last.get(src) != ev["hex"]
                self._last[src] = ev["hex"]
            if show:
                self.echo(ev)
        return ev

    def start_phase(self, key, instruction):
        if self.phases and self.phases[-1]["fin"] is None:
            self.phases[-1]["fin"] = self.now()
        self.phase = key
        self.phases.append({"nombre": key, "instruccion": instruction, "inicio": self.now(), "fin": None})
        self.add("marca", "fase", text=key)

    def end_phases(self):
        if self.phases and self.phases[-1]["fin"] is None:
            self.phases[-1]["fin"] = self.now()
        self.phase = "final"


# ───────────────────────── análisis ─────────────────────────

def _series(events):
    """{fuente: [(t, bytes)]} de notificaciones, lecturas y anuncios."""
    out = {}
    for ev in events:
        if ev["tipo"] in ("notif", "lectura", "anuncio") and "hex" in ev:
            out.setdefault(ev["fuente"], []).append((ev["t"], bytes.fromhex(ev["hex"])))
    for s in out.values():
        s.sort(key=lambda x: x[0])
    return out


def _value_at(series, t):
    v = None
    for ts, data in series:
        if ts > t:
            break
        v = data
    return v


def _dominant(series, a, b, key):
    """Valor (según key) que más tiempo estuvo presente entre a y b; None si no hay datos."""
    weights = Counter()
    cur = _value_at(series, a)
    last_t = a
    for ts, data in series:
        if ts <= a:
            continue
        if ts >= b:
            break
        if cur is not None:
            k = key(cur)
            if k is not None:
                weights[k] += ts - last_t
        cur, last_t = data, ts
    if cur is not None:
        k = key(cur)
        if k is not None:
            weights[k] += b - last_t
    if not weights:
        return None
    return max(weights.items(), key=lambda kv: kv[1])[0]


def _takeoffs(series, a, b, key, on, off):
    """Despegues (contacto → aire) entre a y b, usando los valores on/off según key."""
    state = None
    first = _value_at(series, a)
    if first is not None:
        k = key(first)
        state = "on" if k == on else "off" if k == off else None
    n = 0
    for ts, data in series:
        if ts <= a:
            continue
        if ts >= b:  # lo que llega justo al cambiar de fase ya es de la fase siguiente
            break
        k = key(data)
        new = "on" if k == on else "off" if k == off else None
        if new is None:
            continue
        if state == "on" and new == "off":
            n += 1
        state = new
    return n


def analyze(events, phases):
    """Busca qué dato cambia al subirse a la alfombra y cuenta los saltos con él."""
    win = {p["nombre"]: (p["inicio"], p["fin"]) for p in phases if p.get("fin") is not None}
    series = _series(events)
    sources = []
    candidates = []
    for src, s in sorted(series.items()):
        counts = Counter(ev["fase"] for ev in events if ev.get("fuente") == src and "hex" in ev)
        distinct = len({d for _, d in s})
        sources.append({"fuente": src, "eventos": len(s), "valores_distintos": distinct,
                        "por_fase": dict(counts),
                        "ejemplos": [d.hex() for d in list(dict.fromkeys(d for _, d in s))[:6]]})
        if "fuera" not in win or "encima" not in win:
            continue
        keys = [("paquete", lambda d: d.hex())]
        width = max(len(d) for _, d in s)
        if width > 1:
            keys += [(f"byte {i}", (lambda i: lambda d: d[i] if len(d) > i else None)(i))
                     for i in range(min(width, MAX_BYTES_ANALYZED))]
        for label, key in keys:
            off = _dominant(s, *win["fuera"], key)
            on = _dominant(s, *win["encima"], key)
            if off is None or on is None or off == on:
                continue
            jumps = _takeoffs(s, *win["saltos"], key, on, off) if "saltos" in win else 0
            back = _dominant(s, *win["fuera2"], key) if "fuera2" in win else None
            fmt = (lambda v: v if isinstance(v, str) else f"{v:02x}")
            candidates.append({
                "fuente": src, "parte": label, "fuera": fmt(off), "encima": fmt(on),
                "despegues_en_saltos": jumps,
                "vuelve_al_bajarse": back == off if back is not None else None,
            })
            if label == "paquete" and width == 1:
                break
    # primero los que además contaron saltos y vuelven al valor de "fuera" al bajarse
    candidates.sort(key=lambda c: (c["despegues_en_saltos"] == 0, c["vuelve_al_bajarse"] is False,
                                   c["parte"] == "paquete", -c["despegues_en_saltos"]))
    return {"fuentes": sources, "candidatos": candidates[:20]}


def describe_analysis(an):
    lines = []
    good = [c for c in an["candidatos"] if c["despegues_en_saltos"] > 0]
    if good:
        c = good[0]
        lines.append(f"La alfombra SÍ envía el contacto: «{c['fuente']}» ({c['parte']}) vale "
                     f"{c['fuera']} fuera y {c['encima']} encima, y contó "
                     f"{c['despegues_en_saltos']} despegue(s) en la fase de saltos.")
    elif an["candidatos"]:
        c = an["candidatos"][0]
        lines.append(f"Hay un dato que cambia al subirse («{c['fuente']}», {c['parte']}), "
                     "pero no se vieron saltos con él.")
    elif any(s["eventos"] for s in an["fuentes"]):
        lines.append("Llegaron datos, pero ninguno cambió claramente al subirse. "
                     "Puede que la alfombra necesite una orden para empezar a enviar (ver la guía).")
    else:
        lines.append("No llegó ningún dato de la alfombra durante las fases.")
    return lines


# ───────────────────────── Bluetooth ─────────────────────────

def load_bleak():
    try:
        import bleak  # noqa: F401
        return bleak
    except ImportError:
        err("Falta la biblioteca bleak. Instálala con:  python3 -m pip install bleak")
        sys.exit(2)


def bleak_version():
    try:
        from importlib.metadata import version
        return version("bleak")
    except Exception:
        return "?"


def adv_dict(adv):
    return {
        "nombre_local": adv.local_name,
        "rssi": adv.rssi,
        "tx_power": adv.tx_power,
        "servicios": list(adv.service_uuids or []),
        "fabricante": {str(k): bytes(v).hex() for k, v in (adv.manufacturer_data or {}).items()},
        "datos_servicio": {k: bytes(v).hex() for k, v in (adv.service_data or {}).items()},
    }


def record_adv(rec, adv):
    for k, v in (adv.manufacturer_data or {}).items():
        rec.add("anuncio", f"anuncio:fabricante:{k}", v)
    for k, v in (adv.service_data or {}).items():
        rec.add("anuncio", f"anuncio:servicio:{k}", v)


async def scan(seconds, scanner_cls=None):
    """{dirección: (BLEDevice, AdvertisementData)} visto durante `seconds`."""
    if scanner_cls is None:
        from bleak import BleakScanner as scanner_cls
    found = {}

    def cb(dev, adv):
        found[dev.address] = (dev, adv)

    async with scanner_cls(detection_callback=cb):
        await asyncio.sleep(seconds)
    return found


def device_rows(found):
    rows = []
    for addr, (dev, adv) in found.items():
        name = adv.local_name or dev.name or ""
        rows.append((addr, name, adv.rssi if adv.rssi is not None else -999, dev, adv))
    # primero los que parecen alfombra, después por señal
    rows.sort(key=lambda r: (not NAME_HINT.search(r[1] or ""), not r[1], -r[2]))
    return rows


def print_devices(rows):
    if not rows:
        warn("No se encontró ningún dispositivo Bluetooth.")
        return
    print(f"\n  {'N°':>3}  {'señal':>6}  nombre / dirección")
    for i, (addr, name, rssi, _, adv) in enumerate(rows, 1):
        star = _c("1;33", "★") if NAME_HINT.search(name or "") else " "
        extra = ""
        if adv.manufacturer_data:
            extra = "  fabricante " + ",".join(f"0x{k:04x}" for k in adv.manufacturer_data)
        print(f"  {i:>3}  {rssi:>4}dB {star} {name or _c('2', '(sin nombre)')}  {_c('2', addr + extra)}")
    print(_c("2", "  ★ = el nombre parece de alfombra · señal más cercana a 0 = más cerca"))


async def describe_gatt(client, rec):
    """Lista servicios y características; lee las legibles. Devuelve las que notifican."""
    services, notifiers = [], []
    for svc in client.services:
        sd = {"uuid": svc.uuid, "descripcion": svc.description, "caracteristicas": []}
        print(f"  servicio {svc.uuid}  {_c('2', svc.description or '')}")
        for ch in svc.characteristics:
            props = list(ch.properties)
            cd = {"uuid": ch.uuid, "handle": ch.handle, "propiedades": props,
                  "descripcion": ch.description,
                  "descriptores": [{"uuid": d.uuid, "handle": d.handle} for d in ch.descriptors]}
            src = f"{ch.uuid}#{ch.handle}"
            line = f"    · {ch.uuid}  [{', '.join(props)}]"
            if "read" in props:
                try:
                    val = await client.read_gatt_char(ch)
                    rec.add("lectura", src, val)
                    cd["valor_inicial"] = bytes(val).hex()
                    txt = bytes(val).decode("utf-8", "replace") if val and all(32 <= b < 127 for b in val) else ""
                    line += f"  = {hexs(val)}" + (f"  «{txt}»" if txt else "")
                except Exception as e:  # algunas piden emparejar o no dejan leer
                    cd["error_lectura"] = str(e)
                    line += _c("2", f"  (no se pudo leer: {e})")
            if "notify" in props or "indicate" in props:
                notifiers.append(ch)
            print(line)
            sd["caracteristicas"].append(cd)
        services.append(sd)
    return services, notifiers


async def subscribe(client, rec, notifiers):
    active = []
    for ch in notifiers:
        src = f"{ch.uuid}#{ch.handle}"

        def cb(_ch, data, src=src):
            rec.add("notif", src, data)

        try:
            await client.start_notify(ch, cb)
            active.append(ch)
            ok(f"Escuchando {ch.uuid}")
        except Exception as e:
            rec.add("error", f"{ch.uuid}#{ch.handle}", text=f"start_notify: {e}")
            warn(f"No se pudo escuchar {ch.uuid}: {e}")
    return active


async def reread(client, rec, services):
    for sd in services:
        for cd in sd["caracteristicas"]:
            if "read" in cd["propiedades"] and "error_lectura" not in cd:
                try:
                    ch = client.services.get_characteristic(cd["handle"])
                    rec.add("lectura", f"{cd['uuid']}#{cd['handle']}", await client.read_gatt_char(ch))
                except Exception as e:
                    rec.add("error", f"{cd['uuid']}#{cd['handle']}", text=f"lectura final: {e}")


async def run_phases(rec, speed=1.0, on_tick=None):
    for key, instruction, secs in PHASES:
        rec.start_phase(key, instruction)
        print()
        title(f"▶ {instruction}  ({secs} s)")
        end = time.monotonic() + secs * speed
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            if on_tick:
                on_tick(key, left)
            await asyncio.sleep(min(0.05 if speed < 1 else 1.0, left))
            if speed >= 1 and sys.stdout.isatty():
                print(_c("2", f"   … {max(0, int(round(end - time.monotonic())))} s"), end="\r", flush=True)
    rec.end_phases()
    print()


# ───────────────────────── resultado ─────────────────────────

def output_dir():
    home = Path.home()
    cands = []
    if os.name == "nt":
        od = os.environ.get("OneDrive")
        if od:
            cands += [Path(od) / "Escritorio", Path(od) / "Desktop"]
    cands += [home / "Escritorio", home / "Desktop"]
    for c in cands:
        if c.is_dir():
            return c
    return home


def safe_name(s):
    s = re.sub(r"[^A-Za-z0-9_-]+", "-", s or "").strip("-")
    return s[:40] or "alfombra"


def build_report(rec, device, mode, services, note, extra=None):
    an = analyze(rec.events, rec.phases)
    report = {
        "herramienta": TOOL, "version": VERSION,
        "fecha": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sistema": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(), "bleak": bleak_version(),
        "nota": note, "modo": mode, "dispositivo": device,
        "servicios": services, "fases": rec.phases,
        "analisis": an, "resumen": describe_analysis(an),
        "eventos": rec.events,
    }
    if extra:
        report.update(extra)
    return report


def save_report(report, out=None):
    if out is None:
        stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        name = safe_name((report.get("dispositivo") or {}).get("nombre"))
        out = output_dir() / f"captura-bluetooth-{name}-{stamp}.json"
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def show_summary(report, path):
    print()
    title("Resultado")
    for line in report["resumen"]:
        print("  " + line)
    n = sum(1 for e in report["eventos"] if e["tipo"] in ("notif", "anuncio"))
    print(f"  Datos recibidos: {n}")
    print()
    ok(f"Captura guardada en:\n  {path}")
    print("\n  Envía ese archivo para escribir el lector de tu alfombra:")
    print("  https://github.com/cybersutro/jump-cybersutro/issues/new"
          "  (título «Captura Bluetooth: <marca y modelo>», arrastra el archivo al mensaje)")


def open_folder(path):
    try:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["/usr/bin/open", "-R", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(Path(path).parent)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception:
        pass


# ───────────────────────── flujo guiado ─────────────────────────

async def ask(prompt):
    """input() sin bloquear el bucle. Hilo daemon: con Ctrl+C el programa no queda esperando."""
    import threading
    loop = asyncio.get_running_loop()
    fut = loop.create_future()

    def worker():
        try:
            res = input(prompt).strip()
        except Exception:  # EOFError sin consola, etc.
            res = ""
        loop.call_soon_threadsafe(lambda: fut.done() or fut.set_result(res))

    threading.Thread(target=worker, daemon=True).start()
    return await fut


def echo_event(ev):
    if ev["tipo"] == "lectura":
        return
    tag = "notif " if ev["tipo"] == "notif" else "anuncio"
    print(f"   {ev['t']:8.2f}s  {tag} {ev['fuente'][:44]:<44} {bytes.fromhex(ev['hex']).hex(' ')}")


async def choose_device(args):
    from bleak import BleakScanner
    while True:
        print()
        title(f"Buscando dispositivos Bluetooth ({args.segundos} s)…")
        found = await scan(args.segundos, BleakScanner)
        rows = device_rows(found)
        print_devices(rows)
        if args.buscar:
            return None
        ans = await ask("\nNúmero de tu alfombra (Enter = buscar de nuevo, q = salir): ")
        if ans.lower() in ("q", "s", "salir"):
            return None
        if ans.isdigit() and 1 <= int(ans) <= len(rows):
            addr, name, rssi, dev, adv = rows[int(ans) - 1]
            return dev, adv


async def guided(args):
    load_bleak()
    from bleak import BleakClient, BleakScanner

    title(f"{TOOL} {VERSION}")
    print("Graba lo que envía tu alfombra Bluetooth para poder agregarla a JUMP-CYBERSUTRO.\n"
          "Antes de empezar: enciende la alfombra, déjala cerca del computador y cierra la app\n"
          "del celular que la usa (muchas alfombras aceptan una sola conexión a la vez).")

    if args.direccion:
        found = await scan(args.segundos, BleakScanner)
        hit = next(((d, a) for addr, (d, a) in found.items() if addr.lower() == args.direccion.lower()), None)
        if not hit:
            err(f"No se encontró {args.direccion}. ¿Está encendida y cerca?")
            return 1
        dev, adv = hit
    else:
        chosen = await choose_device(args)
        if not chosen:
            return 0
        dev, adv = chosen

    name = adv.local_name or dev.name or ""
    device = {"nombre": name, "direccion": dev.address, "anuncio": adv_dict(adv)}
    note = args.nota if args.nota is not None else await ask(
        "Marca y modelo de la alfombra (opcional, Enter para omitir): ")

    rec = Recorder()
    rec.echo = echo_event
    record_adv(rec, adv)
    services, mode, client, scanner = [], "conexion", None, None
    extra = {}

    if not args.solo_anuncios:
        print()
        title(f"Conectando con {name or dev.address}…")

        def on_disconnect(_c):
            rec.add("error", "conexion", text="la alfombra se desconectó")
            warn("La alfombra se desconectó.")

        try:
            client = BleakClient(dev, disconnected_callback=on_disconnect, timeout=args.timeout)
            await client.connect()
            ok("Conectado")
            services, notifiers = await describe_gatt(client, rec)
            active = await subscribe(client, rec, notifiers)
            extra["suscritas"] = [f"{c.uuid}#{c.handle}" for c in active]
            if not active:
                warn("Esta alfombra no tiene datos que se puedan escuchar; también se graban sus anuncios.")
        except Exception as e:
            warn(f"No se pudo conectar ({e}). Se graban solo los anuncios que emite.")
            rec.add("error", "conexion", text=str(e))
            mode, client = "anuncios", None
    else:
        mode = "anuncios"

    # Los anuncios se graban siempre que se pueda (algunas alfombras publican el contacto en ellos)
    target = dev.address

    def on_adv(d, a):
        if d.address == target:
            record_adv(rec, a)

    try:
        scanner = BleakScanner(detection_callback=on_adv)
        await scanner.start()
    except Exception as e:  # algunos sistemas no buscan mientras hay una conexión
        scanner = None
        rec.add("error", "anuncios", text=str(e))

    print()
    print("Ahora el atleta sigue las instrucciones de cada fase. Verás aquí los datos que cambian.")
    await ask(_c("1", "Presiona Enter cuando esté listo para empezar… "))
    interrupted = False
    try:
        await run_phases(rec)
        if client is not None and client.is_connected:
            await reread(client, rec, services)
    except asyncio.CancelledError:  # Ctrl+C: se guarda lo grabado hasta ahí
        interrupted = True
        rec.end_phases()
        rec.add("error", "captura", text="interrumpida con Ctrl+C")
    finally:
        if scanner is not None:
            try:
                await scanner.stop()
            except Exception:
                pass
        if client is not None:
            try:
                await client.disconnect()
            except Exception:
                pass

    if interrupted:
        extra["interrumpida"] = True
    report = build_report(rec, device, mode, services, note, extra)
    path = save_report(report, args.salida)
    if interrupted:
        warn("Captura interrumpida: se guardó lo grabado hasta ese momento.")
    show_summary(report, path)
    if not args.no_abrir and not interrupted:
        open_folder(path)
    return 0


async def only_scan(args):
    load_bleak()
    from bleak import BleakScanner
    title(f"Buscando dispositivos Bluetooth ({args.segundos} s)…")
    rows = device_rows(await scan(args.segundos, BleakScanner))
    print_devices(rows)
    return 0


# ───────────────────────── alfombra simulada (autoprueba) ─────────────────────────

class _SimDesc:
    def __init__(self, uuid, handle):
        self.uuid, self.handle = uuid, handle


class _SimChar:
    def __init__(self, uuid, handle, props, desc=""):
        self.uuid, self.handle, self.properties, self.description = uuid, handle, props, desc
        self.descriptors = [_SimDesc("00002902-0000-1000-8000-00805f9b34fb", handle + 1)] \
            if "notify" in props else []


class _SimService:
    def __init__(self, uuid, chars, desc=""):
        self.uuid, self.characteristics, self.description = uuid, chars, desc


class _SimServices(list):
    def get_characteristic(self, handle):
        for s in self:
            for c in s.characteristics:
                if c.handle == handle:
                    return c


class SimMat:
    """Alfombra BLE de mentira: notifica [contador, contacto] y un latido con contador."""

    CONTACT = "0000fff1-0000-1000-8000-00805f9b34fb"
    BEAT = "0000fff2-0000-1000-8000-00805f9b34fb"

    def __init__(self, rec, speed):
        self.rec, self.speed = rec, speed
        self.is_connected = False
        self.services = _SimServices([
            _SimService("0000180a-0000-1000-8000-00805f9b34fb",
                        [_SimChar("00002a29-0000-1000-8000-00805f9b34fb", 3, ["read"], "Manufacturer Name String")],
                        "Device Information"),
            _SimService("0000fff0-0000-1000-8000-00805f9b34fb", [
                _SimChar(self.CONTACT, 10, ["read", "notify"]),
                _SimChar(self.BEAT, 13, ["notify"]),
                _SimChar("0000fff3-0000-1000-8000-00805f9b34fb", 16, ["write"]),
            ]),
        ])
        self.cbs = {}
        self.contact = False
        self.seq = 0
        self.task = None

    async def connect(self):
        self.is_connected = True
        self.task = asyncio.ensure_future(self._run())

    async def disconnect(self):
        self.is_connected = False
        if self.task:
            self.task.cancel()

    async def read_gatt_char(self, ch):
        if ch.handle == 3:
            return bytearray(b"SimMat")
        return bytearray([self.seq & 0xFF, 1 if self.contact else 0])

    async def start_notify(self, ch, cb):
        self.cbs[ch.handle] = (ch, cb)

    def _send(self, handle, data):
        if handle in self.cbs:
            ch, cb = self.cbs[handle]
            cb(ch, bytearray(data))

    def _set(self, contact):
        if contact != self.contact:
            self.contact = contact
            self.seq += 1
            self._send(10, [self.seq & 0xFF, 1 if contact else 0])

    async def _run(self):
        beat = 0
        t_jump = None
        step = 0.01
        while self.is_connected:
            ph = self.rec.phase
            if ph == "encima":
                self._set(True)
            elif ph == "saltos":
                # 5 saltos: contacto y vuelo de duración fija (sin escalar, para que se vean aun
                # en equipos lentos o con reloj de 15 ms como Windows), luego quieto encima
                t_jump = t_jump if t_jump is not None else time.monotonic()
                el = time.monotonic() - t_jump
                contact, flight = (0.40, 0.45) if self.speed >= 1 else (0.12, 0.12)
                cycle = contact + flight
                n = int(el // cycle)
                self._set(True if n >= 5 else (el % cycle) < contact)
            else:
                self._set(False)
            beat += 1
            if beat % 10 == 0:
                self._send(13, [beat & 0xFF, 0x5A])
            await asyncio.sleep(step)


async def selftest(args):
    """Toda la cadena (grabar, fases, análisis, archivo) con la alfombra simulada,
    y comprueba que el backend Bluetooth del sistema esté incluido."""
    import importlib
    title(f"{TOOL} {VERSION} · autoprueba")
    load_bleak()
    backend = {"win32": "bleak.backends.winrt.client", "darwin": "bleak.backends.corebluetooth.client"}.get(
        sys.platform, "bleak.backends.bluezdbus.client")
    importlib.import_module(backend)
    ok(f"bleak {bleak_version()} con el backend {backend}")

    speed = 0.15  # fase de saltos de 3 s: alcanza para los 5 saltos simulados (1,2 s)
    rec = Recorder()
    rec.echo = echo_event if args.verboso else None
    sim = SimMat(rec, speed)
    await sim.connect()
    services, notifiers = await describe_gatt(sim, rec)
    await subscribe(sim, rec, notifiers)
    await run_phases(rec, speed=speed)
    await reread(sim, rec, services)
    await sim.disconnect()
    device = {"nombre": "SimMat", "direccion": "00:00:00:00:00:00", "anuncio": {}}
    report = build_report(rec, device, "conexion", services, "autoprueba")
    out = args.salida or (Path(os.environ.get("TMPDIR", "/tmp") if os.name != "nt"
                               else os.environ.get("TEMP", ".")) / "captura-bluetooth-autoprueba.json")
    path = save_report(report, out)
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    best = next((c for c in data["analisis"]["candidatos"] if c["despegues_en_saltos"] > 0), None)
    for line in data["resumen"]:
        print("  " + line)
    problems = []
    if not best or best["fuente"] != f"{SimMat.CONTACT}#10" or best["parte"] != "byte 1":
        problems.append(f"no encontró el canal de contacto: {best}")
    elif best["despegues_en_saltos"] != 5:
        problems.append(f"contó {best['despegues_en_saltos']} saltos en vez de 5")
    elif not best["vuelve_al_bajarse"]:
        problems.append("no vio que el contacto vuelve a 'fuera' al bajarse")
    if [p["nombre"] for p in data["fases"]] != [k for k, _, _ in PHASES]:
        problems.append("fases incompletas")
    if problems:
        for p in problems:
            err(p)
        return 1
    ok(f"Autoprueba correcta · archivo {path}")
    return 0


# ───────────────────────── main ─────────────────────────

def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Graba lo que envía una alfombra de salto Bluetooth (BLE).")
    p.add_argument("--buscar", action="store_true", help="solo lista los dispositivos cercanos")
    p.add_argument("--direccion", help="dirección de la alfombra (sin elegir de la lista)")
    p.add_argument("--solo-anuncios", action="store_true", help="no conectar; grabar solo sus anuncios")
    p.add_argument("--segundos", type=float, default=10, help="segundos de búsqueda (10)")
    p.add_argument("--timeout", type=float, default=20, help="segundos para conectar (20)")
    p.add_argument("--nota", help="marca y modelo (si no, se pregunta)")
    p.add_argument("--salida", help="archivo .json de salida")
    p.add_argument("--no-abrir", action="store_true", help="no abrir la carpeta al terminar")
    p.add_argument("--autoprueba", action="store_true", help="prueba con una alfombra simulada")
    p.add_argument("--verboso", action="store_true", help="en la autoprueba, mostrar los datos")
    p.add_argument("--version", action="version", version=f"{TOOL} {VERSION}")
    return p.parse_args(argv)


def _pause_if_double_clicked():
    # En Windows, al abrir el .exe con doble clic la ventana se cerraría sin dejar leer el final
    if os.name == "nt" and getattr(sys, "frozen", False) and sys.stdin and sys.stdin.isatty():
        try:
            input("\nPresiona Enter para cerrar…")
        except Exception:
            pass


def main(argv=None):
    _setup_console()
    args = parse_args(argv)
    if args.autoprueba:
        return asyncio.run(selftest(args))
    code = 1
    try:
        code = asyncio.run(only_scan(args) if args.buscar else guided(args))
    except KeyboardInterrupt:
        print()
        warn("Cancelado.")
        code = 130
    except Exception as e:
        msg = str(e) or type(e).__name__
        err(f"Error: {msg}")
        low = msg.lower()
        if any(w in low for w in ("adapter", "powered", "not available", "turned off", "bluetooth is", "org.bluez")):
            print("  Revisa que el Bluetooth del computador esté encendido.")
        if sys.platform == "darwin":
            print("  En Mac: Ajustes del Sistema → Privacidad y seguridad → Bluetooth → permite Terminal.")
        code = 1
    if not args.buscar:
        _pause_if_double_clicked()
    return code


if __name__ == "__main__":
    sys.exit(main())
