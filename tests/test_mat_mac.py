# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Pruebas del lector de macOS (mat_mac) con un HID simulado: corren en cualquier SO.
En macOS además se abre el HID Manager real de IOKit (sin alfombra conectada)."""
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mat_mac  # noqa: E402

BTN, GD = mat_mac.PAGE_BUTTON, mat_mac.PAGE_GENERIC_DESKTOP


class TestChannels(unittest.TestCase):
    def test_names(self):
        self.assertEqual(mat_mac.channel_for(BTN, 5), "K5")
        self.assertEqual(mat_mac.channel_for(GD, 0x30), "A0")
        self.assertEqual(mat_mac.channel_for(GD, 0x31), "A1")
        self.assertEqual(mat_mac.channel_for(GD, 0x35), "A5")
        self.assertEqual(mat_mac.channel_for(GD, 0x39), "A16")
        self.assertIsNone(mat_mac.channel_for(GD, 0x05))          # la colección «gamepad» no es canal
        self.assertIsNone(mat_mac.channel_for(0xFF00, 1))         # página del fabricante

    def test_pressed(self):
        p = mat_mac.is_pressed
        self.assertTrue(p(BTN, 1, 1, 0, 1))
        self.assertFalse(p(BTN, 1, 0, 0, 1))
        self.assertFalse(p(GD, 0x31, 127, 0, 255))                # eje en reposo (DragonRise: 127)
        self.assertFalse(p(GD, 0x31, 150, 0, 255))                # ruido cerca del centro
        self.assertTrue(p(GD, 0x31, 0, 0, 255))
        self.assertTrue(p(GD, 0x31, 255, 0, 255))
        self.assertTrue(p(GD, 0x31, 255, 0, 0))                   # sin rango informado: 0..255
        self.assertFalse(p(GD, 0x39, 8, 0, 7))                    # hat centrado (fuera de rango)
        self.assertFalse(p(GD, 0x39, 15, 0, 7))
        self.assertTrue(p(GD, 0x39, 2, 0, 7))


class FakeHID:
    """HID simulado con reloj virtual (avanza 1 ms por pump). Guion: lista de (t, acción, args)."""

    def __init__(self, reader, script, initial=None):
        self.r, self.script, self.initial, self.vt, self.closed = reader, sorted(script, key=lambda s: s[0]), initial or {}, 0.0, False

    def now(self):
        return 1000.0 + self.vt

    def pump(self, _seconds):
        self.vt += 0.001
        while self.script and self.script[0][0] <= self.vt:
            _, what, args = self.script.pop(0)
            if what == "add":
                self.r._on_added(*args)
            elif what == "remove":
                self.r._on_removed(*args)
            else:
                dev, page, usage, value = args
                lo, hi = (0, 1) if page == BTN else (0, 255)
                self.r._on_value(dev, page, usage, lo, hi, value, self.now())
        if not self.script:
            time.sleep(0.001)

    def initial_values(self, dev):
        return self.initial.get(dev, [])

    def close(self):
        self.closed = True


class Reader(mat_mac.MacMatReader):
    def __init__(self, on_event, script, initial=None):
        super().__init__(on_event, emit_channels=True)     # como lo crea server.py
        self.script, self.initial = script, initial

    def _open_hid(self):
        return FakeHID(self, list(self.script), self.initial)


def run(script, initial=None, until=lambda evs: False, timeout=5):
    evs, lock = [], threading.Lock()

    def on(e):
        with lock:
            evs.append(e)
    r = Reader(on, script, initial)
    r.start()
    deadline = time.time() + timeout
    while time.time() < deadline:
        with lock:
            if until(evs):
                break
        time.sleep(0.02)
    r.stop()
    return evs


def statuses(evs):
    return [(e["connected"], e["device"]) for e in evs if e["type"] == "status"]


def disconnected(evs):
    return any(e["type"] == "status" and not e["connected"] for e in evs[1:])


class TestMacReader(unittest.TestCase):
    def test_jump_with_button(self):
        """De pie (botón 5) → en el aire 500 ms → de pie 1,2 s → se desconecta."""
        script = [(0.0, "add", (7, "USB Gamepad", 0x0079, 0x0011)),
                  (0.1, "val", (7, BTN, 5, 1)),
                  (0.3, "val", (7, BTN, 5, 0)),
                  (0.8, "val", (7, BTN, 5, 1)),
                  (2.0, "remove", (7,))]
        evs = run(script, until=disconnected)
        self.assertEqual(statuses(evs)[0], (True, "USB Gamepad"))
        self.assertEqual(statuses(evs)[-1], (False, "USB Gamepad"))
        land = [e for e in evs if e["type"] == "landing"]
        self.assertEqual(len(land), 1)
        self.assertAlmostEqual(land[0]["flight_ms"], 500, delta=2)
        ch = [e for e in evs if e["type"] == "channel"]
        self.assertEqual({e["channel"] for e in ch}, {"K5"})

    def test_jump_with_axis_and_noise_ignored(self):
        """Sector cableado como eje Y (DragonRise: reposo 127, pisado 0); el ruido cerca del centro no cuenta."""
        script = [(0.0, "add", (7, "USB Gamepad", 0x0079, 0x0011)),
                  (0.1, "val", (7, GD, 0x31, 0)),
                  (0.2, "val", (7, GD, 0x30, 140)),             # ruido en X: sin efecto
                  (0.3, "val", (7, GD, 0x31, 127)),
                  (0.7, "val", (7, GD, 0x31, 0)),
                  (2.0, "remove", (7,))]
        evs = run(script, until=disconnected)
        land = [e for e in evs if e["type"] == "landing"]
        self.assertEqual(len(land), 1)
        self.assertAlmostEqual(land[0]["flight_ms"], 400, delta=2)
        self.assertEqual({e["channel"] for e in evs if e["type"] == "channel"}, {"A1"})

    def test_standing_at_connect_is_contact(self):
        """Si el atleta ya está de pie al conectar, el estado inicial cuenta como contacto."""
        script = [(0.0, "add", (7, "USB Gamepad", 0x0079, 0x0011)),
                  (0.5, "val", (7, BTN, 3, 0)),
                  (1.0, "val", (7, BTN, 3, 1)),
                  (2.5, "remove", (7,))]
        initial = {7: [(BTN, 3, 0, 1, 1), (GD, 0x31, 0, 255, 127)]}
        evs = run(script, initial, until=disconnected)
        land = [e for e in evs if e["type"] == "landing"]
        self.assertEqual(len(land), 1)
        self.assertAlmostEqual(land[0]["flight_ms"], 500, delta=2)

    def test_prefers_dragonrise_and_ignores_other_pads(self):
        script = [(0.0, "add", (3, "Otro control", 0x045E, 0x028E)),
                  (0.01, "add", (7, "USB Gamepad", 0x0079, 0x0011)),
                  (0.1, "val", (3, BTN, 1, 1)),                 # el otro control no cuenta
                  (0.2, "val", (7, BTN, 2, 1)),
                  (0.4, "val", (7, BTN, 2, 0)),
                  (0.9, "val", (7, BTN, 2, 1)),
                  (2.2, "remove", (7,))]
        evs = run(script, until=lambda e: sum(1 for x in e if x["type"] == "status" and x["connected"]
                                               and x["device"] == "Otro control") >= 2)
        self.assertIn((True, "USB Gamepad"), statuses(evs))
        land = [e for e in evs if e["type"] == "landing"]
        self.assertEqual(len(land), 1)
        self.assertAlmostEqual(land[0]["flight_ms"], 500, delta=2)
        self.assertNotIn("K1", {e["channel"] for e in evs if e["type"] == "channel"})
        # al quitar la alfombra queda el otro control como respaldo
        self.assertEqual(statuses(evs)[-1], (True, "Otro control"))

    def test_disconnect_in_the_air_ends_contact(self):
        script = [(0.0, "add", (7, "USB Gamepad", 0x0079, 0x0011)),
                  (0.1, "val", (7, BTN, 1, 1)),
                  (0.5, "remove", (7,))]
        evs = run(script, until=disconnected)
        contacts = [e["on"] for e in evs if e["type"] == "contact"]
        self.assertEqual(contacts, [True, False])

    def test_no_device_reports_disconnected(self):
        evs = run([], until=lambda e: bool(e))
        self.assertEqual(statuses(evs)[0], (False, ""))


@unittest.skipUnless(sys.platform == "darwin", "solo macOS")
class TestRealIOKit(unittest.TestCase):
    def test_manager_opens_and_pumps(self):
        added = []
        hid = mat_mac.IOKitHID(lambda *a: added.append(a), lambda *a: None, lambda *a: None)
        try:
            t0 = hid.now()
            hid.pump(0.1)
            self.assertAlmostEqual(hid.now(), time.time(), delta=0.5)
            self.assertGreaterEqual(hid.now(), t0)
        finally:
            hid.close()

    def test_reader_starts_and_stops(self):
        evs = []
        r = mat_mac.MacMatReader(evs.append)
        r.start()
        time.sleep(0.5)
        r.stop()
        self.assertFalse(r._thread.is_alive())
        self.assertTrue(any(e["type"] == "status" for e in evs))


if __name__ == "__main__":
    unittest.main()
