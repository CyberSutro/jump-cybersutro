# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Lectura de la alfombra en macOS (IOKit HID Manager por ctypes, solo librería estándar).

macOS reconoce la alfombra USB (p. ej. DragonRise 0079:0011, «USB Gamepad») como control de
juego HID. El HID Manager entrega cada cambio de un botón, eje o hat con la marca de tiempo del
kernel, y cada cambio va al mismo JumpDetector que usan Linux y Windows, con los mismos canales:
  K<n>  botón n                      → «Sector n» en la prueba de alfombra
  A<n>  eje n (0=X 1=Y 2=Z 3=Rx 4=Ry 5=Rz) y A16 = hat → «Eje n»
Los controles de juego no necesitan el permiso de «Monitoreo de entrada» (solo los teclados).
"""
import ctypes
import ctypes.util
import sys
import time

import mat

PREFERRED_IDS = (0x0079, 0x0011)    # DragonRise «USB Gamepad», la alfombra probada

PAGE_GENERIC_DESKTOP, PAGE_BUTTON = 0x01, 0x09
USAGE_JOYSTICK, USAGE_GAMEPAD, USAGE_MULTI_AXIS = 0x04, 0x05, 0x08
AXIS_USAGES = {0x30: 0, 0x31: 1, 0x32: 2, 0x33: 3, 0x34: 4, 0x35: 5}   # X Y Z Rx Ry Rz
USAGE_HAT = 0x39
ELEMENT_INPUT_TYPES = (1, 2, 3)     # kIOHIDElementTypeInput_Misc, _Button, _Axis


def channel_for(page, usage):
    """Nombre del canal para un elemento HID, o None si no interesa."""
    if page == PAGE_BUTTON and 1 <= usage <= 128:
        return f"K{usage}"
    if page == PAGE_GENERIC_DESKTOP:
        if usage in AXIS_USAGES:
            return f"A{AXIS_USAGES[usage]}"
        if usage == USAGE_HAT:
            return "A16"
    return None


def is_pressed(page, usage, value, lmin, lmax):
    """Botón: distinto de 0. Eje: lejos del centro más de un cuarto del recorrido (los encoders de
    las alfombras baratas van de un extremo al otro). Hat: dentro de su rango lógico (fuera = centrado)."""
    if page == PAGE_BUTTON:
        return value != 0
    if usage == USAGE_HAT:
        return lmin <= value <= lmax and lmax > lmin
    if lmax <= lmin:
        lmin, lmax = 0, 255
    return abs(value - (lmin + lmax) / 2) > (lmax - lmin) / 4


class MacMatReader(mat.MatReader):
    """Misma interfaz que mat.MatReader (start/stop, eventos status/contact/takeoff/landing/channel).

    El HID (IOKit) se abre en _open_hid; los tests lo reemplazan por uno simulado con la misma forma:
      pump(segundos)        procesa eventos pendientes (llama a los on_* de abajo)
      now()                 reloj en segundos, comparable con las marcas de tiempo de los eventos
      initial_values(dev)   [(page, usage, lmin, lmax, value)] del estado actual del dispositivo
      close()
    """

    TICK_S = 0.01

    def __init__(self, on_event, device_path=None, **tuning):
        super().__init__(on_event, device_path, **tuning)
        self.hid = None
        self._devices = {}          # id → (nombre, preferido)
        self._active = None
        self._last = {}

    def _open_hid(self):
        return IOKitHID(self._on_added, self._on_removed, self._on_value)

    def _now(self):
        return self.hid.now() if self.hid else time.time()

    # --- callbacks del HID (corren en el hilo del lector) ---
    def _on_added(self, dev, name, vid, pid):
        self._devices[dev] = (name or "Control de juego", (vid, pid) == PREFERRED_IDS)
        if self._active is None or (self._devices[dev][1] and not self._devices[self._active][1]):
            self._activate(dev)

    def _on_removed(self, dev):
        self._devices.pop(dev, None)
        if dev != self._active:
            return
        name = self.device
        self._deactivate()
        self._emit({"type": "status", "connected": False, "device": name})
        rest = sorted(self._devices, key=lambda d: not self._devices[d][1])
        if rest:
            self._activate(rest[0])

    def _on_value(self, dev, page, usage, lmin, lmax, value, t):
        if dev != self._active:
            return
        ch = channel_for(page, usage)
        if ch is None:
            return
        on = is_pressed(page, usage, value, lmin, lmax)
        if self._last.get(ch) != on:
            if ch in self._last or on:
                self.detector.feed(t, ch, on)
            self._last[ch] = on

    def _activate(self, dev):
        if self._active is not None:
            self._deactivate()
        self._active = dev
        name = self._devices[dev][0]
        self.connected, self.device = True, name
        self._emit({"type": "status", "connected": True, "device": name})
        now = self._now()
        try:
            values = self.hid.initial_values(dev) if self.hid else []
        except Exception:
            values = []
        for page, usage, lmin, lmax, value in values:     # quien ya está de pie al conectar
            self._on_value(dev, page, usage, lmin, lmax, value, now)

    def _deactivate(self):
        self._active = None
        self._last = {}
        self.connected = False
        if self.detector.reset():
            self._emit({"type": "contact", "on": False, "t": self._now()})

    def _run(self):
        announced_missing = False
        while not self._stop.is_set():
            try:
                self.hid = self._open_hid()
            except Exception as e:
                print(f"HID de macOS no disponible: {e}", file=sys.stderr)
                self.hid = None
            if self.hid is None:
                if not announced_missing:
                    self._emit({"type": "status", "connected": False, "device": ""})
                    announced_missing = True
                self._stop.wait(self.RETRY_S)
                continue
            try:
                self.hid.pump(0.05)                  # los dispositivos ya conectados llegan aquí
                if self._active is None:
                    self._emit({"type": "status", "connected": False, "device": ""})
                while not self._stop.is_set():
                    self.hid.pump(self.TICK_S)
                    self.detector.tick(self._now())
                return
            finally:
                try:
                    self.hid.close()
                except Exception:
                    pass


# --- IOKit por ctypes ----------------------------------------------------------
_CB = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p)
_UTF8 = 0x08000100                  # kCFStringEncodingUTF8
_SINT32 = 3                         # kCFNumberSInt32Type


class _Timebase(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


def _proto(lib, name, restype, *argtypes):
    f = getattr(lib, name)
    f.restype, f.argtypes = restype, list(argtypes)
    return f


class IOKitHID:
    """HID Manager de IOKit con su propio CFRunLoop (el del hilo que lo crea)."""

    def __init__(self, on_added, on_removed, on_value):
        vp, i32, u32, u64, idx = ctypes.c_void_p, ctypes.c_int32, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_long
        cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        io = ctypes.CDLL(ctypes.util.find_library("IOKit"))
        libc = ctypes.CDLL(None)
        self.cf, self.io = cf, io
        self.on_added, self.on_removed, self.on_value = on_added, on_removed, on_value

        self.CFRelease = _proto(cf, "CFRelease", None, vp)
        self.CFStringCreateWithCString = _proto(cf, "CFStringCreateWithCString", vp, vp, ctypes.c_char_p, u32)
        self.CFStringGetCString = _proto(cf, "CFStringGetCString", ctypes.c_bool, vp, ctypes.c_char_p, idx, u32)
        self.CFNumberCreate = _proto(cf, "CFNumberCreate", vp, vp, idx, vp)
        self.CFNumberGetValue = _proto(cf, "CFNumberGetValue", ctypes.c_bool, vp, idx, vp)
        self.CFGetTypeID = _proto(cf, "CFGetTypeID", ctypes.c_ulong, vp)
        self.CFStringGetTypeID = _proto(cf, "CFStringGetTypeID", ctypes.c_ulong)
        self.CFNumberGetTypeID = _proto(cf, "CFNumberGetTypeID", ctypes.c_ulong)
        self.CFDictionaryCreate = _proto(cf, "CFDictionaryCreate", vp, vp, vp, vp, idx, vp, vp)
        self.CFArrayCreate = _proto(cf, "CFArrayCreate", vp, vp, vp, idx, vp)
        self.CFArrayGetCount = _proto(cf, "CFArrayGetCount", idx, vp)
        self.CFArrayGetValueAtIndex = _proto(cf, "CFArrayGetValueAtIndex", vp, vp, idx)
        self.CFRunLoopGetCurrent = _proto(cf, "CFRunLoopGetCurrent", vp)
        self.CFRunLoopRunInMode = _proto(cf, "CFRunLoopRunInMode", i32, vp, ctypes.c_double, ctypes.c_bool)
        self.mode = vp.in_dll(cf, "kCFRunLoopDefaultMode")

        self.IOHIDManagerCreate = _proto(io, "IOHIDManagerCreate", vp, vp, u32)
        self.IOHIDManagerSetDeviceMatchingMultiple = _proto(io, "IOHIDManagerSetDeviceMatchingMultiple", None, vp, vp)
        self.IOHIDManagerRegisterDeviceMatchingCallback = _proto(io, "IOHIDManagerRegisterDeviceMatchingCallback", None, vp, _CB, vp)
        self.IOHIDManagerRegisterDeviceRemovalCallback = _proto(io, "IOHIDManagerRegisterDeviceRemovalCallback", None, vp, _CB, vp)
        self.IOHIDManagerRegisterInputValueCallback = _proto(io, "IOHIDManagerRegisterInputValueCallback", None, vp, _CB, vp)
        self.IOHIDManagerScheduleWithRunLoop = _proto(io, "IOHIDManagerScheduleWithRunLoop", None, vp, vp, vp)
        self.IOHIDManagerUnscheduleFromRunLoop = _proto(io, "IOHIDManagerUnscheduleFromRunLoop", None, vp, vp, vp)
        self.IOHIDManagerOpen = _proto(io, "IOHIDManagerOpen", i32, vp, u32)
        self.IOHIDManagerClose = _proto(io, "IOHIDManagerClose", i32, vp, u32)
        self.IOHIDDeviceGetProperty = _proto(io, "IOHIDDeviceGetProperty", vp, vp, vp)
        self.IOHIDDeviceCopyMatchingElements = _proto(io, "IOHIDDeviceCopyMatchingElements", vp, vp, vp, u32)
        self.IOHIDDeviceGetValue = _proto(io, "IOHIDDeviceGetValue", i32, vp, vp, ctypes.POINTER(vp))
        self.IOHIDValueGetElement = _proto(io, "IOHIDValueGetElement", vp, vp)
        self.IOHIDValueGetIntegerValue = _proto(io, "IOHIDValueGetIntegerValue", idx, vp)
        self.IOHIDValueGetTimeStamp = _proto(io, "IOHIDValueGetTimeStamp", u64, vp)
        self.IOHIDValueGetLength = _proto(io, "IOHIDValueGetLength", idx, vp)
        self.IOHIDElementGetDevice = _proto(io, "IOHIDElementGetDevice", vp, vp)
        self.IOHIDElementGetType = _proto(io, "IOHIDElementGetType", u32, vp)
        self.IOHIDElementGetUsagePage = _proto(io, "IOHIDElementGetUsagePage", u32, vp)
        self.IOHIDElementGetUsage = _proto(io, "IOHIDElementGetUsage", u32, vp)
        self.IOHIDElementGetLogicalMin = _proto(io, "IOHIDElementGetLogicalMin", idx, vp)
        self.IOHIDElementGetLogicalMax = _proto(io, "IOHIDElementGetLogicalMax", idx, vp)

        # Reloj: marcas de tiempo HID en unidades de mach_absolute_time, ancladas a time.time()
        tb = _Timebase()
        _proto(libc, "mach_timebase_info", i32, ctypes.POINTER(_Timebase))(ctypes.byref(tb))
        self._mach = _proto(libc, "mach_absolute_time", u64)
        self._scale = tb.numer / tb.denom / 1e9
        self._base_wall, self._base_mach = time.time(), self._mach()

        self.mgr = self.IOHIDManagerCreate(None, 0)
        if not self.mgr:
            raise OSError("IOHIDManagerCreate falló")
        dicts = [self._match(PAGE_GENERIC_DESKTOP, u) for u in (USAGE_JOYSTICK, USAGE_GAMEPAD, USAGE_MULTI_AXIS)]
        arr = (vp * len(dicts))(*dicts)
        matching = self.CFArrayCreate(None, arr, len(dicts), ctypes.addressof(vp.in_dll(cf, "kCFTypeArrayCallBacks")))
        self.IOHIDManagerSetDeviceMatchingMultiple(self.mgr, matching)
        self.CFRelease(matching)
        for d in dicts:
            self.CFRelease(d)

        self._cb_added, self._cb_removed, self._cb_value = _CB(self._added), _CB(self._removed), _CB(self._value)
        self.IOHIDManagerRegisterDeviceMatchingCallback(self.mgr, self._cb_added, None)
        self.IOHIDManagerRegisterDeviceRemovalCallback(self.mgr, self._cb_removed, None)
        self.IOHIDManagerRegisterInputValueCallback(self.mgr, self._cb_value, None)
        self.runloop = self.CFRunLoopGetCurrent()
        self.IOHIDManagerScheduleWithRunLoop(self.mgr, self.runloop, self.mode)
        r = self.IOHIDManagerOpen(self.mgr, 0)
        if r != 0:
            self.close()
            raise OSError(f"IOHIDManagerOpen falló (0x{r & 0xFFFFFFFF:08x})")

    # --- ayudas CF ---
    def _cfstr(self, s):
        return self.CFStringCreateWithCString(None, s.encode(), _UTF8)

    def _cfnum(self, n):
        v = ctypes.c_int32(n)
        return self.CFNumberCreate(None, _SINT32, ctypes.byref(v))

    def _match(self, page, usage):
        vp = ctypes.c_void_p
        keys = [self._cfstr("DeviceUsagePage"), self._cfstr("DeviceUsage")]
        vals = [self._cfnum(page), self._cfnum(usage)]
        d = self.CFDictionaryCreate(None, (vp * 2)(*keys), (vp * 2)(*vals), 2,
                                    ctypes.addressof(vp.in_dll(self.cf, "kCFTypeDictionaryKeyCallBacks")),
                                    ctypes.addressof(vp.in_dll(self.cf, "kCFTypeDictionaryValueCallBacks")))
        for o in keys + vals:
            self.CFRelease(o)
        return d

    def _prop(self, dev, key):
        k = self._cfstr(key)
        try:
            v = self.IOHIDDeviceGetProperty(dev, k)
        finally:
            self.CFRelease(k)
        if not v:
            return None
        tid = self.CFGetTypeID(v)
        if tid == self.CFStringGetTypeID():
            buf = ctypes.create_string_buffer(256)
            return buf.value.decode("utf-8", "replace") if self.CFStringGetCString(v, buf, 256, _UTF8) else None
        if tid == self.CFNumberGetTypeID():
            n = ctypes.c_int32()
            return n.value if self.CFNumberGetValue(v, _SINT32, ctypes.byref(n)) else None
        return None

    def _element(self, el):
        return (self.IOHIDElementGetUsagePage(el), self.IOHIDElementGetUsage(el),
                self.IOHIDElementGetLogicalMin(el), self.IOHIDElementGetLogicalMax(el))

    # --- callbacks C (no deben lanzar excepciones hacia IOKit) ---
    def _added(self, _ctx, _res, _sender, dev):
        try:
            self.on_added(dev, (self._prop(dev, "Product") or "").strip(),
                          self._prop(dev, "VendorID"), self._prop(dev, "ProductID"))
        except Exception:
            import traceback
            traceback.print_exc()

    def _removed(self, _ctx, _res, _sender, dev):
        try:
            self.on_removed(dev)
        except Exception:
            import traceback
            traceback.print_exc()

    def _value(self, _ctx, _res, _sender, value):
        try:
            if not value or self.IOHIDValueGetLength(value) > 8:
                return
            el = self.IOHIDValueGetElement(value)
            page, usage, lmin, lmax = self._element(el)
            t = self._to_wall(self.IOHIDValueGetTimeStamp(value))
            self.on_value(self.IOHIDElementGetDevice(el), page, usage, lmin, lmax,
                          self.IOHIDValueGetIntegerValue(value), t)
        except Exception:
            import traceback
            traceback.print_exc()

    # --- interfaz para MacMatReader ---
    def _to_wall(self, mach_t):
        return self._base_wall + (mach_t - self._base_mach) * self._scale

    def now(self):
        return self._to_wall(self._mach())

    def pump(self, seconds):
        # 1 = kCFRunLoopRunFinished (sin fuentes): se espera igual para no girar en vacío
        if self.CFRunLoopRunInMode(self.mode, seconds, False) == 1:
            time.sleep(seconds)

    def initial_values(self, dev):
        out = []
        arr = self.IOHIDDeviceCopyMatchingElements(dev, None, 0)
        if not arr:
            return out
        try:
            for i in range(self.CFArrayGetCount(arr)):
                el = self.CFArrayGetValueAtIndex(arr, i)
                if self.IOHIDElementGetType(el) not in ELEMENT_INPUT_TYPES:
                    continue
                page, usage, lmin, lmax = self._element(el)
                if channel_for(page, usage) is None:
                    continue
                v = ctypes.c_void_p()
                if self.IOHIDDeviceGetValue(dev, el, ctypes.byref(v)) == 0 and v.value \
                        and self.IOHIDValueGetLength(v) <= 8:
                    out.append((page, usage, lmin, lmax, self.IOHIDValueGetIntegerValue(v)))
        finally:
            self.CFRelease(arr)
        return out

    def close(self):
        if self.mgr:
            self.IOHIDManagerUnscheduleFromRunLoop(self.mgr, self.runloop, self.mode)
            self.IOHIDManagerClose(self.mgr, 0)
            self.CFRelease(self.mgr)
            self.mgr = None
