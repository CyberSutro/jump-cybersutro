# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Lectura de la alfombra en Windows 10/11 (API de joystick winmm, solo librería estándar).

Windows reconoce la alfombra USB (p. ej. DragonRise 0079:0011, «USB Gamepad») como control de
juego. Se consulta su estado ~1000 veces por segundo con joyGetPosEx y cada cambio de un botón,
eje o hat se entrega al mismo JumpDetector que usa Linux, con los mismos nombres de canal:
  K<n>  botón n (1..32)        → «Sector n» en la prueba de alfombra
  A<n>  eje n (0=X 1=Y 2=Z 3=R 4=U 5=V) y A16 = hat/POV → «Eje n»
Los tiempos se toman con un reloj de alta resolución (perf_counter) anclado a time.time().
"""
import ctypes
import sys
import threading
import time

import mat

JOY_RETURNALL = 0xFF
JOYERR_NOERROR = 0
JOY_POVCENTERED = 0xFFFF
MAX_JOYSTICKS = 16
PREFERRED_IDS = (0x0079, 0x0011)    # DragonRise «USB Gamepad», la alfombra probada

_D = ctypes.c_uint32


class JOYINFOEX(ctypes.Structure):
    _fields_ = [("dwSize", _D), ("dwFlags", _D), ("dwXpos", _D), ("dwYpos", _D), ("dwZpos", _D),
                ("dwRpos", _D), ("dwUpos", _D), ("dwVpos", _D), ("dwButtons", _D),
                ("dwButtonNumber", _D), ("dwPOV", _D), ("dwReserved1", _D), ("dwReserved2", _D)]


class JOYCAPSW(ctypes.Structure):
    _fields_ = [("wMid", ctypes.c_uint16), ("wPid", ctypes.c_uint16), ("szPname", ctypes.c_wchar * 32),
                ("wXmin", _D), ("wXmax", _D), ("wYmin", _D), ("wYmax", _D), ("wZmin", _D), ("wZmax", _D),
                ("wNumButtons", _D), ("wPeriodMin", _D), ("wPeriodMax", _D),
                ("wRmin", _D), ("wRmax", _D), ("wUmin", _D), ("wUmax", _D), ("wVmin", _D), ("wVmax", _D),
                ("wCaps", _D), ("wMaxAxes", _D), ("wNumAxes", _D), ("wMaxButtons", _D),
                ("szRegKey", ctypes.c_wchar * 32), ("szOEMVxD", ctypes.c_wchar * 260)]


AXES = ("X", "Y", "Z", "R", "U", "V")


def axis_ranges(caps):
    """[(mín, máx)] de los 6 ejes según las capacidades del dispositivo (0..65535 si no las informa)."""
    out = []
    for a in AXES:
        lo, hi = getattr(caps, f"w{a}min", 0), getattr(caps, f"w{a}max", 0)
        out.append((lo, hi) if hi > lo else (0, 65535))
    return out


def channels_from(info, ranges, n_axes=6):
    """Estado crudo {canal: pisado} a partir de una lectura de joyGetPosEx.

    Botones: bit n-1 de dwButtons = botón n. Ejes: pisado si se aleja del centro más de un cuarto
    del recorrido (los encoders de las alfombras baratas van de un extremo al otro, sin valores
    intermedios). Hat: pisado si no está centrado."""
    ch = {}
    for n in range(32):
        ch[f"K{n + 1}"] = bool(info.dwButtons & (1 << n))
    values = (info.dwXpos, info.dwYpos, info.dwZpos, info.dwRpos, info.dwUpos, info.dwVpos)
    for i in range(min(n_axes, 6)):
        lo, hi = ranges[i]
        rest = (lo + hi) / 2
        ch[f"A{i}"] = abs(values[i] - rest) > (hi - lo) / 4
    ch["A16"] = info.dwPOV != JOY_POVCENTERED and info.dwPOV != 0xFFFFFFFF
    return ch


class _Clock:
    """time.time() con resolución de perf_counter (en Windows time.time() puede saltar de a 15,6 ms)."""

    def __init__(self):
        self.base_wall, self.base_perf = time.time(), time.perf_counter()

    def __call__(self):
        return self.base_wall + (time.perf_counter() - self.base_perf)


class WinMatReader(mat.MatReader):
    """Misma interfaz que mat.MatReader (start/stop, eventos status/contact/takeoff/landing/channel)."""

    POLL_S = 0.001

    def __init__(self, on_event, device_path=None, **tuning):
        super().__init__(on_event, device_path, **tuning)
        self._winmm = ctypes.WinDLL("winmm") if sys.platform == "win32" else None
        self.clock = _Clock()

    # --- acceso a winmm (los tests lo reemplazan) ---
    def _read(self, joy_id):
        info = JOYINFOEX()
        info.dwSize = ctypes.sizeof(JOYINFOEX)
        info.dwFlags = JOY_RETURNALL
        ok = self._winmm.joyGetPosEx(joy_id, ctypes.byref(info)) == JOYERR_NOERROR
        return info if ok else None

    def _caps(self, joy_id):
        caps = JOYCAPSW()
        if self._winmm.joyGetDevCapsW(joy_id, ctypes.byref(caps), ctypes.sizeof(JOYCAPSW)) != JOYERR_NOERROR:
            return None
        return caps

    def _find_joystick(self):
        """(id, caps) del control conectado, prefiriendo la alfombra DragonRise; o (None, None)."""
        found = []
        for jid in range(MAX_JOYSTICKS):
            if self._read(jid) is None:
                continue
            caps = self._caps(jid)
            if caps is None:
                continue
            found.append((jid, caps))
            if (caps.wMid, caps.wPid) == PREFERRED_IDS:
                return jid, caps
        return found[0] if found else (None, None)

    def _run(self):
        if self._winmm is not None:
            try:
                self._winmm.timeBeginPeriod(1)     # sleep() de ~1 ms en vez de ~15,6 ms
            except Exception:
                pass
        announced_missing = False
        try:
            while not self._stop.is_set():
                jid, caps = self._find_joystick()
                if jid is None:
                    if not announced_missing:
                        self._emit({"type": "status", "connected": False, "device": ""})
                        announced_missing = True
                    self._stop.wait(self.RETRY_S)
                    continue
                announced_missing = False
                name = (caps.szPname or "Control de juego").strip()
                self.connected, self.device = True, name
                self._emit({"type": "status", "connected": True, "device": name})
                self._poll(jid, axis_ranges(caps), caps.wNumAxes or 6)
                self.connected = False
                if self.detector.reset():
                    self._emit({"type": "contact", "on": False, "t": self.clock()})
                self._emit({"type": "status", "connected": False, "device": name})
                announced_missing = True
                self._stop.wait(self.RETRY_S)
        finally:
            if self._winmm is not None:
                try:
                    self._winmm.timeEndPeriod(1)
                except Exception:
                    pass

    def _poll(self, jid, ranges, n_axes):
        """Lee el control hasta que se desconecte o se pida parar."""
        last = {}
        while not self._stop.is_set():
            info = self._read(jid)
            now = self.clock()
            if info is None:
                return                                    # desconectado
            for ch, on in channels_from(info, ranges, n_axes).items():
                if last.get(ch) != on:
                    if ch in last or on:                  # al conectar solo se informan los pisados
                        self.detector.feed(now, ch, on)
                    last[ch] = on
            self.detector.tick(now)
            time.sleep(self.POLL_S)
