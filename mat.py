# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — CYBER-JUMP
"""mat.py - lectura de la alfombra de contacto, filtrado y detección de saltos.

CYBER-JUMP. Solo librería estándar. Implementación propia, basada en la
documentación pública del kernel de Linux (struct input_event, EV_KEY, EV_ABS,
ioctl EVIOCGKEY / EVIOCGABS).

Estructura:
  * ContactDebouncer  - capa 1: estado "contacto" filtrado (rebotes, histéresis).
  * JumpSegmenter     - capa 2: vuelos/contactos válidos y agrupación en cadenas.
  * JumpDetector      - fachada pura (sin E/S): feed(t, canal, activo) / tick(now).
  * MatReader         - E/S real con evdev (hilo daemon, reconexión automática).
  * SimulatedMat      - misma interfaz; reproduce un log o inyecta saltos (demo).

Eventos entregados a on_event(dict):
  status  {connected, device}
  contact {on, t}
  takeoff {t, contact_ms, contact_from_landing}
  landing {t, flight_ms, takeoff_t}
Todos los tiempos `t` son timestamps del kernel (segundos, float).
Ver docs/electrónica.md para la justificación de cada parámetro.
"""

import errno
import glob
import heapq
import itertools
import os
import re
import select
import struct
import threading
import time

try:
    import fcntl          # solo Linux; en Windows la alfombra se lee con mat_win.py
except ImportError:
    fcntl = None

__all__ = [
    "DEFAULT_TUNING", "make_tuning", "event_to_sample", "read_log",
    "ContactDebouncer", "JumpSegmenter", "JumpDetector", "detect_log",
    "MatReader", "SimulatedMat",
]

# --- Constantes del kernel (include/uapi/linux/input.h, input-event-codes.h) ---
EV_SYN, EV_KEY, EV_ABS = 0x00, 0x01, 0x03
SYN_DROPPED = 3
EVENT_FMT = "llHHi"                      # timeval(sec, usec), type, code, value
EVENT_SIZE = struct.calcsize(EVENT_FMT)  # 24 bytes en x86_64
KEY_MAX = 0x2FF
_IOC_WRITE, _IOC_READ = 1, 2


def _ioc(direction, nr, size):
    return (direction << 30) | (size << 16) | (ord("E") << 8) | nr


EVIOCGKEY = _ioc(_IOC_READ, 0x18, (KEY_MAX + 7) // 8)


def EVIOCGABS(code):
    return _ioc(_IOC_READ, 0x40 + code, 24)  # struct input_absinfo = 6 x int32


# --- Parámetros -------------------------------------------------------------
DEFAULT_TUNING = {
    # Canales que indican contacto.
    # None = cualquier botón del dispositivo (cada alfombra cablea sectores distintos:
    # en la unidad de prueba aparecieron 288, 290, 291, 294, 295 y 297).
    "keys": None,                   # EV_KEY, value != 0 = pisado
    "abs_rest": {1: 127},           # EV_ABS code -> valor de reposo (los no listados: ver abs_rest_default)
    "abs_deadzone": 0,              # |valor - reposo| > deadzone = pisado
    # Capa 1: debounce asimétrico con fechado al primer flanco.
    "release_confirm_ms": 60.0,     # todos los canales libres al menos esto para creer un despegue
    "touch_confirm_ms": 40.0,       # algún canal activo al menos esto para creer un aterrizaje
    "bounce_ms": 60.0,              # un retorno al estado anterior más corto que esto es rebote
    # Capa 2: límites físicos.
    "min_flight_ms": 100.0,         # vuelo más corto = falso despegue (contacto continuo)
    "max_flight_ms": 1000.0,        # vuelo más largo = alfombra vacía (bajó/subió), no es salto
    "min_contact_ms": 80.0,         # contacto más corto entre vuelos = falso contacto en el aire
    # Capa 3: cadenas y artefactos de contramovimiento.
    "stance_ms": 800.0,             # contacto más largo = apoyo estable (termina cadena, no reactivo)
    "prelude_ratio": 1.2,           # 0/None desactiva el filtro de preludios
    "max_prelude": 3,               # máx. vuelos falsos antes del salto real en una cadena
    # Diagnóstico: emitir {"type": "channel", "channel", "on", "t"} por cada cambio crudo de un sector
    # (sin filtrar). Lo usa la pantalla "Prueba de alfombra" para mostrar qué sectores detectan.
    "emit_channels": False,
}


def make_tuning(**tuning):
    unknown = set(tuning) - set(DEFAULT_TUNING)
    if unknown:
        raise TypeError("parámetros de mat desconocidos: %s" % ", ".join(sorted(unknown)))
    cfg = dict(DEFAULT_TUNING)
    cfg.update(tuning)
    cfg["keys"] = None if cfg["keys"] is None else frozenset(int(k) for k in cfg["keys"])
    cfg["abs_rest"] = {int(k): int(v) for k, v in dict(cfg["abs_rest"]).items()}
    return cfg


def event_to_sample(etype, code, value, cfg):
    """Traduce un evento evdev a (canal, activo) o None si no es un canal de contacto."""
    if etype == EV_KEY and (cfg["keys"] is None or code in cfg["keys"]):
        return "K%d" % code, value != 0
    if etype == EV_ABS:
        rest = cfg["abs_rest"].get(code, abs_rest_default(code))
        return "A%d" % code, abs(value - rest) > cfg["abs_deadzone"]
    return None


def abs_rest_default(code):
    """Reposo de un eje no configurado: los hats (ABS_HAT0X..ABS_HAT3Y = 16..23) descansan en 0;
    los ejes de los encoders USB baratos (rango 0..255) descansan al centro, 127."""
    return 0 if 16 <= code <= 23 else 127


_EPS = 1e-6  # tolerancia para comparar tiempos (usec del kernel en float)


# --- Capa 1 -----------------------------------------------------------------
class ContactDebouncer:
    """Estado de contacto filtrado a partir del OR de los canales crudos.

    Una transición empieza en el primer flanco crudo (t0) y se confirma cuando el
    nuevo estado lleva `*_confirm_ms` seguidos. Los retornos breves al estado
    anterior (< bounce_ms) no la cancelan: son rebotes del interruptor y la
    transición sigue fechada en t0 (primer flanco = instante real).
    """

    def __init__(self, cfg, on_edge):
        self.release_s = cfg["release_confirm_ms"] / 1000.0
        self.touch_s = cfg["touch_confirm_ms"] / 1000.0
        self.bounce_s = cfg["bounce_ms"] / 1000.0
        self.on_edge = on_edge
        self.reset()

    def reset(self):
        self.raw = False
        self.raw_since = None
        self.state = False
        self.pend = None

    def raw_edge(self, t, on):
        self.advance(t)
        if on == self.raw:
            return
        self.raw = on
        self.raw_since = t
        if on != self.state and self.pend is None:
            self.pend = t
        self.advance(t)

    def advance(self, now):
        if self.pend is None:
            return
        if self.raw != self.state:
            need = self.touch_s if self.raw else self.release_s
            if now - self.raw_since >= need - _EPS:
                t0, self.pend = self.pend, None
                self.state = self.raw
                self.on_edge(t0, self.state)
        elif now - self.raw_since >= self.bounce_s - _EPS:
            self.pend = None  # el cambio fue un rebote

    def settled(self, now):
        """Hasta qué instante la salida de esta capa ya es definitiva."""
        return self.pend if self.pend is not None else now


# --- Capa 2 y 3 -------------------------------------------------------------
class JumpSegmenter:
    """Convierte flancos filtrados en saltos válidos y los emite.

    Saltos encadenados (separados por contactos <= stance_ms) se agrupan. Si la
    cadena tiene hasta max_prelude+1 vuelos y uno de ellos es >= prelude_ratio
    veces el mayor de los demás, los demás se consideran artefactos (la alfombra
    se abre al descargar peso en el contramovimiento, o al reacomodarse después
    de aterrizar) y solo se emite el dominante. Si la cadena crece más, es una
    serie reactiva: se emite todo en vivo.
    """

    def __init__(self, cfg, emit):
        self.cfg = cfg
        self.emit = emit
        self.min_flight = cfg["min_flight_ms"] / 1000.0
        self.max_flight = cfg["max_flight_ms"] / 1000.0
        self.min_contact = cfg["min_contact_ms"] / 1000.0
        self.stance = cfg["stance_ms"] / 1000.0
        self.reset()

    def reset(self):
        self.on = False
        self.c_start = None         # inicio del contacto actual
        self.c_from_landing = False  # el contacto empezó con un aterrizaje / subida
        self.tko = None             # despegue en curso: (t, contact_start, from_landing)
        self.land = None            # aterrizaje esperando min_contact: (tko, t_landing)
        self.chain = []
        self.live = False
        self.discarded = []         # preludios descartados (diagnóstico)

    # flancos filtrados
    def edge(self, t, on):
        self.advance(t)
        if on == self.on:
            return
        if not on:  # despegue
            self.on = False
            if self.land is not None:
                # contacto < min_contact: era falso, el vuelo anterior continúa
                self.tko, self.land = self.land[0], None
                return
            self.tko = (t, self.c_start, self.c_from_landing)
            return
        self.on = True
        if self.tko is None:  # alfombra vacía -> alguien sube o cae de un cajón
            self.c_start, self.c_from_landing = t, True
            return
        if t - self.tko[0] < self.min_flight:  # vuelo imposible: contacto continuo
            _, self.c_start, self.c_from_landing = self.tko
            self.tko = None
            return
        self.land = (self.tko, t)
        self.tko = None
        self.c_start, self.c_from_landing = t, True

    def advance(self, now):
        if self.on:
            if self.land is not None and now - self.c_start >= self.min_contact - _EPS:
                (t_off, c_start, from_landing), t_land = self.land
                self.land = None
                contact_ms = (t_off - c_start) * 1000.0
                self._add({
                    "takeoff_t": t_off, "landing_t": t_land,
                    "flight_ms": (t_land - t_off) * 1000.0,
                    "contact_ms": contact_ms, "contact_start": c_start,
                    "from_landing": from_landing,
                })
            if self.land is None and self.chain and now - self.c_start > self.stance:
                self._finish_chain()
        elif self.tko is not None and now - self.tko[0] > self.max_flight:
            self.tko = None  # bajó de la alfombra
            self._finish_chain()

    def flush(self):
        """Fin de datos: cierra lo pendiente sin esperar más tiempo."""
        if self.on and self.land is not None:
            self.advance(self.c_start + self.min_contact)
        self._finish_chain()

    # cadenas
    def _add(self, jump):
        self.chain.append(jump)
        if self.live:
            self._emit(jump)
        elif len(self.chain) > self.cfg["max_prelude"] + 1:
            self.live = True
            for j in self.chain:
                self._emit(j)

    def _finish_chain(self):
        chain, live = self.chain, self.live
        self.chain, self.live = [], False
        if live or not chain:
            return
        ratio = self.cfg["prelude_ratio"]
        if ratio and len(chain) >= 2:
            # El vuelo dominante es el salto real; los demás de la cadena son artefactos:
            # antes, de la descarga del contramovimiento; después, del reacomodo del peso
            # al aterrizar (la alfombra se abre unos 200-300 ms con el atleta encima).
            best = max(range(len(chain)), key=lambda i: chain[i]["flight_ms"])
            last = chain[best]
            others = chain[:best] + chain[best + 1:]
            if last["flight_ms"] >= ratio * max(j["flight_ms"] for j in others):
                self.discarded.extend(others)
                merged = dict(last)
                merged["contact_start"] = chain[0]["contact_start"]
                merged["from_landing"] = chain[0]["from_landing"]
                merged["contact_ms"] = (last["takeoff_t"] - merged["contact_start"]) * 1000.0
                chain = [merged]
        for j in chain:
            self._emit(j)

    def _emit(self, j):
        reactive = j["from_landing"] and j["contact_ms"] <= self.cfg["stance_ms"]
        self.emit({"type": "takeoff", "t": j["takeoff_t"],
                   "contact_ms": round(j["contact_ms"], 1),
                   "contact_from_landing": bool(reactive)})
        self.emit({"type": "landing", "t": j["landing_t"],
                   "flight_ms": round(j["flight_ms"], 1),
                   "takeoff_t": j["takeoff_t"]})


class JumpDetector:
    """Lógica pura: recibe muestras (t, canal, activo) y llama on_event(dict)."""

    def __init__(self, on_event, **tuning):
        self.cfg = make_tuning(**tuning)
        self.on_event = on_event
        self.seg = JumpSegmenter(self.cfg, on_event)
        self.deb = ContactDebouncer(self.cfg, self._edge)
        self.channels = {}
        self.last_t = 0.0

    @property
    def contact(self):
        return self.deb.state

    def _edge(self, t, on):
        self.seg.advance(t)
        self.on_event({"type": "contact", "on": on, "t": t})
        self.seg.edge(t, on)

    def feed(self, t, channel, active):
        before = any(self.channels.values())
        if self.cfg["emit_channels"] and self.channels.get(channel) != bool(active):
            self.on_event({"type": "channel", "channel": channel, "on": bool(active), "t": t})
        self.channels[channel] = bool(active)
        after = any(self.channels.values())
        t = max(t, self.last_t)
        if after != before:
            self.deb.raw_edge(t, after)
        self.tick(t)

    def feed_event(self, t, etype, code, value):
        s = event_to_sample(etype, code, value, self.cfg)
        if s is not None:
            self.feed(t, *s)

    def tick(self, now):
        now = max(now, self.last_t)
        self.last_t = now
        self.deb.advance(now)
        self.seg.advance(self.deb.settled(now))

    def flush(self, now=None):
        """Fin de un log: confirma/cancela lo pendiente y cierra la cadena."""
        if now is None:
            now = self.last_t + 0.5
        self.tick(now)
        self.seg.flush()

    def reset(self):
        """Desconexión: olvida todo. Devuelve True si había contacto."""
        was_on = self.deb.state
        self.channels.clear()
        self.deb.reset()
        self.seg.reset()
        return was_on


# --- Logs -------------------------------------------------------------------
_LOG_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s+(KEY|ABS|SYN)\s+code=(-?\d+)\s+value=(-?\d+)")
_LOG_TYPES = {"KEY": EV_KEY, "ABS": EV_ABS, "SYN": EV_SYN}


def read_log(path):
    """Lee un log `seg.usec TIPO code=N value=V` -> [(t, etype, code, value)]."""
    out = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = _LOG_RE.match(line)
            if m:
                out.append((float(m.group(1)), _LOG_TYPES[m.group(2)],
                            int(m.group(3)), int(m.group(4))))
    return out


def detect_log(path, **tuning):
    """Procesa un log completo sin hilos. Devuelve (eventos, detector)."""
    events = []
    det = JumpDetector(events.append, **tuning)
    for t, et, code, val in read_log(path):
        det.feed_event(t, et, code, val)
    det.flush()
    return events, det


# --- E/S real ---------------------------------------------------------------
def find_device(preferred=None):
    """Ruta del dispositivo de la alfombra o None."""
    if preferred and os.path.exists(preferred):
        return preferred
    for p in sorted(glob.glob("/dev/input/by-id/*Gamepad*event*")):
        if os.path.exists(p):
            return p
    try:
        with open("/proc/bus/input/devices", encoding="utf-8", errors="replace") as fh:
            blocks = fh.read().split("\n\n")
    except OSError:
        return None
    for b in blocks:
        if 'Gamepad' in b or "Vendor=0079 Product=0011" in b:
            m = re.search(r"Handlers=.*?\b(event\d+)\b", b)
            if m and os.path.exists("/dev/input/" + m.group(1)):
                return "/dev/input/" + m.group(1)
    return None


class MatReader:
    """Lee la alfombra real en un hilo daemon y se reconecta sola."""

    RETRY_S = 1.0
    TICK_S = 0.02

    def __init__(self, on_event, device_path=None, **tuning):
        self.on_event = on_event
        self.device_path = device_path
        self.detector = JumpDetector(self._emit, **tuning)
        self.cfg = self.detector.cfg
        self.connected = False
        self.device = ""
        self.simulated = False
        self._stop = threading.Event()
        self._thread = None

    def _emit(self, ev):
        try:
            self.on_event(ev)
        except Exception:  # un error del consumidor no debe matar el lector
            import traceback
            traceback.print_exc()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="MatReader", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    # puntos de extensión (los tests los reemplazan)
    def _find_device(self):
        return find_device(self.device_path)

    def _open_device(self, path):
        return os.open(path, os.O_RDONLY | os.O_NONBLOCK)

    def _run(self):
        announced_missing = False
        while not self._stop.is_set():
            path = self._find_device()
            fd = None
            if path:
                try:
                    fd = self._open_device(path)
                except OSError:
                    fd = None
            if fd is None:
                if not announced_missing:
                    self._emit({"type": "status", "connected": False, "device": path or ""})
                    announced_missing = True
                self._stop.wait(self.RETRY_S)
                continue
            announced_missing = False
            self.connected, self.device = True, path
            self._emit({"type": "status", "connected": True, "device": path})
            try:
                self._read_loop(fd)
            except OSError:
                pass
            finally:
                try:
                    os.close(fd)
                except OSError:
                    pass
            self.connected = False
            if self.detector.reset():
                self._emit({"type": "contact", "on": False, "t": time.time()})
            self._emit({"type": "status", "connected": False, "device": path})
            announced_missing = True
            self._stop.wait(self.RETRY_S)

    def _sync_state(self, fd):
        """Lee el estado actual de teclas/ejes (al abrir y tras SYN_DROPPED)."""
        now = time.time()
        try:
            buf = bytearray((KEY_MAX + 7) // 8)
            fcntl.ioctl(fd, EVIOCGKEY, buf, True)
            codes = self.cfg["keys"]
            if codes is None:   # todas: basta con informar las que están pisadas ahora
                codes = [c for c in range(KEY_MAX + 1) if buf[c // 8] & (1 << (c % 8))]
            for code in codes:
                pressed = bool(buf[code // 8] & (1 << (code % 8)))
                self.detector.feed_event(now, EV_KEY, code, int(pressed))
            for code in self.cfg["abs_rest"]:
                info = bytearray(24)
                fcntl.ioctl(fd, EVIOCGABS(code), info, True)
                value = struct.unpack_from("i", info)[0]
                self.detector.feed_event(now, EV_ABS, code, value)
        except OSError:
            pass  # no es evdev (p. ej. pruebas) o no soportado

    def _read_loop(self, fd):
        self._sync_state(fd)
        pending = b""
        while not self._stop.is_set():
            ready, _, _ = select.select([fd], [], [], self.TICK_S)
            if ready:
                try:
                    data = os.read(fd, EVENT_SIZE * 64)
                except BlockingIOError:
                    data = None
                if data is not None:
                    if not data:
                        raise OSError(errno.ENODEV, "dispositivo desconectado")
                    pending += data
                    n = len(pending) // EVENT_SIZE * EVENT_SIZE
                    for sec, usec, etype, code, value in struct.iter_unpack(EVENT_FMT, pending[:n]):
                        t = sec + usec / 1e6
                        if etype == EV_SYN and code == SYN_DROPPED:
                            self._sync_state(fd)
                        else:
                            self.detector.feed_event(t, etype, code, value)
                    pending = pending[n:]
            # el reloj de los eventos evdev por defecto es CLOCK_REALTIME = time.time()
            self.detector.tick(time.time())


# --- Simulación -------------------------------------------------------------
class SimulatedMat:
    """Misma interfaz que MatReader. Reproduce un log y/o inyecta saltos.

    Usa un reloj virtual: v = base + (tiempo real transcurrido) * speed. Las
    duraciones de los saltos se conservan; speed solo acelera la reproducción.
    """

    TICK_S = 0.01
    SIM_CH = "SIM"

    def __init__(self, on_event, log_path=None, speed=1.0, **tuning):
        if speed <= 0:
            raise ValueError("speed debe ser > 0")
        self.on_event = on_event
        self.log_path = log_path
        self.speed = float(speed)
        self.detector = JumpDetector(self._emit, **tuning)
        self.cfg = self.detector.cfg
        self.connected = False
        self.device = "simulado" + (":" + os.path.basename(log_path) if log_path else "")
        self.simulated = True
        self._lock = threading.RLock()
        self._queue = []
        self._seq = itertools.count()
        self._stop = threading.Event()
        self._thread = None
        self._base = time.time()
        self._wall0 = time.monotonic()
        self._sim_on = False      # último estado programado del canal SIM
        self._sim_end = self._base  # instante del último flanco programado

    def _emit(self, ev):
        try:
            self.on_event(ev)
        except Exception:
            import traceback
            traceback.print_exc()

    def _vnow(self):
        return self._base + (time.monotonic() - self._wall0) * self.speed

    def _schedule(self, vt, etype, code, value):
        heapq.heappush(self._queue, (vt, next(self._seq), etype, code, value))

    def _schedule_sim(self, vt, on):
        heapq.heappush(self._queue, (vt, next(self._seq), None, self.SIM_CH, on))
        self._sim_on, self._sim_end = on, vt

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._base, self._wall0 = time.time(), time.monotonic()
            self._sim_end = self._base
            if self.log_path:
                rows = read_log(self.log_path)
                if rows:
                    off = self._base + 0.2 - rows[0][0]
                    for t, et, code, val in rows:
                        self._schedule(t + off, et, code, val)
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="SimulatedMat", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run(self):
        self.connected = True
        self._emit({"type": "status", "connected": True, "device": self.device})
        while not self._stop.is_set():
            with self._lock:
                now = self._vnow()
                while self._queue and self._queue[0][0] <= now:
                    vt, _, et, code, val = heapq.heappop(self._queue)
                    if et is None:
                        self.detector.feed(vt, code, val)
                    else:
                        self.detector.feed_event(vt, et, code, val)
                self.detector.tick(now)
            self._stop.wait(self.TICK_S)
        self.connected = False
        self._emit({"type": "status", "connected": False, "device": self.device})

    def inject_jump(self, flight_ms, contact_ms=None):
        """Programa un salto sintético (modo demo).

        Sin contact_ms: salto desde apoyo (CMJ/SJ). Con contact_ms: contacto que
        empieza con un aterrizaje (DJ, o rebote si se llama en serie rápida).
        """
        flight = float(flight_ms) / 1000.0
        with self._lock:
            vnow = self._vnow()
            start = max(vnow, self._sim_end) + 0.05
            if contact_ms is None:
                if self._sim_on:
                    off_at = start + 0.3
                else:
                    self._schedule_sim(start, True)
                    off_at = start + 1.0
            else:
                contact = float(contact_ms) / 1000.0
                if self._sim_on and self._sim_end >= vnow - contact:
                    off_at = self._sim_end + contact        # rebote dentro de una serie
                else:
                    if self._sim_on:                         # se sube al cajón
                        self._schedule_sim(start, False)
                        start += self.cfg["max_flight_ms"] / 1000.0 + 0.2
                    self._schedule_sim(start, True)         # cae del cajón
                    off_at = start + contact
            self._schedule_sim(off_at, False)
            self._schedule_sim(off_at + flight, True)
