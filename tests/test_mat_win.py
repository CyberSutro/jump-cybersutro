# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Pruebas del lector de Windows (mat_win) con un control de juego simulado: corren en cualquier SO."""
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mat_win  # noqa: E402


def joy(buttons=0, y=32767, pov=0xFFFF):
    info = mat_win.JOYINFOEX()
    info.dwXpos = info.dwZpos = info.dwRpos = info.dwUpos = info.dwVpos = 32767
    info.dwYpos, info.dwButtons, info.dwPOV = y, buttons, pov
    return info


class TestChannels(unittest.TestCase):
    R = [(0, 65535)] * 6

    def on(self, info):
        return sorted(k for k, v in mat_win.channels_from(info, self.R).items() if v)

    def test_rest_is_free(self):
        self.assertEqual(self.on(joy()), [])

    def test_buttons_axes_and_hat(self):
        self.assertEqual(self.on(joy(buttons=0b101)), ["K1", "K3"])
        self.assertEqual(self.on(joy(y=0)), ["A1"])
        self.assertEqual(self.on(joy(y=65535)), ["A1"])
        self.assertEqual(self.on(joy(y=40000)), [])        # ruido cerca del centro: libre
        self.assertEqual(self.on(joy(pov=9000)), ["A16"])

    def test_axis_ranges_from_caps(self):
        caps = mat_win.JOYCAPSW()
        caps.wXmin, caps.wXmax = 0, 255
        r = mat_win.axis_ranges(caps)
        self.assertEqual(r[0], (0, 255))
        self.assertEqual(r[1], (0, 65535))                 # eje sin datos: rango estándar


class FakeJoyReader(mat_win.WinMatReader):
    """Control simulado: de pie hasta t=0,3 s, en el aire 500 ms, de pie otra vez; se desconecta a 2 s (tras 1,2 s de apoyo, que confirma el salto)."""
    RETRY_S = 0.05
    POLL_S = 0          # sin esperas reales: el reloj es virtual y avanza 1 ms por lectura

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.vt = 0.0
        self.clock = lambda: 1000.0 + self.vt

    def _caps(self, jid):
        caps = mat_win.JOYCAPSW()
        caps.wMid, caps.wPid, caps.szPname, caps.wNumAxes = 0x0079, 0x0011, "USB Gamepad", 2
        return caps

    def _read(self, jid):
        if jid != 2:
            return None
        self.vt += 0.001
        dt = self.vt
        if dt > 2.0:
            return None
        return joy(buttons=0 if 0.3 <= dt < 0.8 else 1 << 4)   # botón 5 = un sector


class TestWinReader(unittest.TestCase):
    def test_detects_jump_and_disconnect(self):
        evs, lock = [], threading.Lock()

        def on(e):
            with lock:
                evs.append(e)
        r = FakeJoyReader(on)
        r.start()
        deadline = time.time() + 5
        while time.time() < deadline:
            with lock:
                if [e for e in evs if e["type"] == "status" and not e["connected"]]:
                    break
            time.sleep(0.05)
        r.stop()
        st = [e for e in evs if e["type"] == "status"]
        self.assertEqual((st[0]["connected"], st[0]["device"]), (True, "USB Gamepad"))
        self.assertFalse(st[-1]["connected"])
        land = [e for e in evs if e["type"] == "landing"]
        self.assertEqual(len(land), 1)
        self.assertAlmostEqual(land[0]["flight_ms"], 500, delta=2)


if __name__ == "__main__":
    unittest.main()
