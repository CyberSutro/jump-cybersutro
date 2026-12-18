# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — CYBER-JUMP
"""Pruebas de mat.py (python3 -m unittest tests.test_mat -v)."""

import os
import struct
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mat  # noqa: E402

LOG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "probe_cmj_y_rebotes.log")


def jumps(events):
    """Empareja takeoff/landing -> [(flight_ms, contact_ms, from_landing)]."""
    out, tko = [], None
    for e in events:
        if e["type"] == "takeoff":
            tko = e
        elif e["type"] == "landing":
            assert tko is not None and abs(tko["t"] - e["takeoff_t"]) < 1e-9
            out.append((e["flight_ms"], tko["contact_ms"], tko["contact_from_landing"]))
            tko = None
    return out


def run(segments, channel="K295", start_on=False, **tuning):
    """segments: [(on, ms), ...] sobre un canal. Devuelve eventos."""
    ev = []
    det = mat.JumpDetector(ev.append, **tuning)
    t = 1000.0
    for on, ms in segments:
        det.feed(t, channel, on)
        t += ms / 1000.0
        det.tick(t)
    det.flush(t + 2.0)
    return ev


STAND = (True, 2000)


class TestRealLog(unittest.TestCase):
    def setUp(self):
        self.events, self.det = mat.detect_log(LOG)
        self.j = jumps(self.events)

    def test_three_cmj_then_five_rebounds(self):
        self.assertEqual(len(self.j), 8, self.j)
        cmj, reb = self.j[:3], self.j[3:]
        # CMJ 1 y 2: 552 y 544 ms (~37 y ~36 cm)
        self.assertAlmostEqual(cmj[0][0], 552, delta=2)
        self.assertAlmostEqual(cmj[1][0], 544, delta=2)
        # CMJ 3: el log solo permite 400 ms con reglas físicas (ver docs/electrónica.md)
        self.assertAlmostEqual(cmj[2][0], 400, delta=2)
        for f, c, fl in cmj:
            self.assertFalse(fl)
            self.assertGreater(c, 800)
        self.assertEqual([round(x[0]) for x in reb], [392, 312, 288, 304, 240])
        self.assertFalse(reb[0][2])                      # primero sale del apoyo
        for f, c, fl in reb[1:]:
            self.assertTrue(fl)
            self.assertTrue(190 <= c <= 240, c)

    def test_no_false_flights(self):
        flights = [round(f) for f, _, _ in self.j]
        for bad in (152, 216, 416):
            self.assertNotIn(bad, flights)
        self.assertEqual(sorted(round(j["flight_ms"]) for j in self.det.seg.discarded),
                         [152, 216, 392, 416])

    def test_event_order_and_fields(self):
        for e in self.events:
            self.assertIn(e["type"], ("contact", "takeoff", "landing"))
            self.assertIsInstance(e["t"], float)
        last = {}
        for e in self.events:
            if e["type"] == "contact":
                self.assertNotEqual(last.get("on"), e["on"])  # alterna
                last = e
        self.assertFalse(last["on"])  # al final del log no hay nadie

    def test_without_prelude_filter(self):
        ev, _ = mat.detect_log(LOG, prelude_ratio=0)
        self.assertEqual(len(jumps(ev)), 12)


class TestSynthetic(unittest.TestCase):
    def test_clean_cmj(self):
        j = jumps(run([STAND, (False, 500), STAND]))
        self.assertEqual(len(j), 1)
        self.assertAlmostEqual(j[0][0], 500, delta=0.5)

    def test_chatter_at_takeoff_and_landing_keeps_first_edge(self):
        segs = [STAND, (False, 20), (True, 40), (False, 470),   # despegue con rebote
                (True, 30), (False, 20), STAND]                 # aterrizaje con rebote
        j = jumps(run(segs))
        self.assertEqual(len(j), 1)
        self.assertAlmostEqual(j[0][0], 20 + 40 + 470, delta=0.5)

    def test_dropouts_during_stance_are_not_jumps(self):
        segs = [STAND] + [(False, 48), (True, 300)] * 10 + [STAND]
        ev = run(segs)
        self.assertEqual(jumps(ev), [])
        self.assertEqual([e["on"] for e in ev if e["type"] == "contact"], [True])  # sigue encima

    def test_single_channel_blinking_in_stance(self):
        ev = []
        det = mat.JumpDetector(ev.append)
        t = 50.0
        det.feed(t, "K295", True)
        for i in range(200):  # A1 parpadea mientras K295 está firme
            t += 0.016
            det.feed(t, "A1", i % 2 == 0)
        det.flush(t + 2)
        self.assertEqual(jumps(ev), [])
        self.assertEqual(sum(e["type"] == "contact" for e in ev), 1)

    def test_single_channel_blip_in_flight(self):
        for blip in (16, 24, 48, 70):
            segs = [STAND, (False, 200), (True, blip), (False, 300), STAND]
            j = jumps(run(segs))
            self.assertEqual(len(j), 1, (blip, j))
            self.assertAlmostEqual(j[0][0], 500 + blip, delta=0.5)

    def test_long_contact(self):
        ev = run([(True, 60000)])
        self.assertEqual(jumps(ev), [])

    def test_step_off_is_not_a_jump(self):
        self.assertEqual(jumps(run([STAND, (False, 3000), STAND])), [])

    def test_drop_jump_contact_from_landing(self):
        # sobre el cajón (alfombra vacía), cae, contacto 180 ms, vuelo 450 ms
        j = jumps(run([(False, 3000), (True, 180), (False, 450), STAND]))
        self.assertEqual(len(j), 1)
        self.assertAlmostEqual(j[0][1], 180, delta=0.5)
        self.assertTrue(j[0][2])

    def test_rebound_series_all_kept(self):
        segs = [STAND] + [(False, 300), (True, 200)] * 6 + [STAND]
        j = jumps(run(segs))
        self.assertEqual(len(j), 6)
        self.assertTrue(all(fl for _, _, fl in j[1:]))

    def test_short_contact_between_flights_is_artifact(self):
        # 60 ms "contacto" en el aire (< min_contact 80) no parte el vuelo
        j = jumps(run([STAND, (False, 200), (True, 60), (False, 250), STAND]))
        self.assertEqual(len(j), 1)
        self.assertAlmostEqual(j[0][0], 510, delta=0.5)

    def test_countermovement_prelude_removed(self):
        segs = [STAND, (False, 300), (True, 400), (False, 520), STAND]
        j = jumps(run(segs))
        self.assertEqual([round(f) for f, _, _ in j], [520])

    def test_landing_resettle_artifact_removed(self):
        # Caso real (sesión SJ, 18-12-2026): salto de 456 ms y, 112 ms después de aterrizar,
        # la alfombra se abre 280 ms con el atleta encima mientras se reacomoda.
        segs = [STAND, (False, 456), (True, 112), (False, 280), STAND]
        j = jumps(run(segs))
        self.assertEqual([round(f) for f, _, _ in j], [456])
        self.assertAlmostEqual(j[0][1], 2000, delta=0.5)

    def test_prelude_and_resettle_removed(self):
        segs = [STAND, (False, 300), (True, 400), (False, 520), (True, 300), (False, 250), STAND]
        j = jumps(run(segs))
        self.assertEqual([round(f) for f, _, _ in j], [520])
        self.assertAlmostEqual(j[0][1], 2700, delta=0.5)   # apoyo desde el inicio de la cadena

    def test_two_separate_cmj_not_merged(self):
        segs = [STAND, (False, 500), STAND, (False, 450), STAND]
        self.assertEqual(len(jumps(run(segs))), 2)

    def test_unknown_tuning_rejected(self):
        with self.assertRaises(TypeError):
            mat.JumpDetector(lambda e: None, min_fligth_ms=10)

    def test_abs_channel(self):
        cfg = mat.make_tuning()
        self.assertEqual(mat.event_to_sample(mat.EV_ABS, 1, 127, cfg), ("A1", False))
        self.assertEqual(mat.event_to_sample(mat.EV_ABS, 1, 255, cfg), ("A1", True))
        self.assertEqual(mat.event_to_sample(mat.EV_ABS, 1, 0, cfg), ("A1", True))
        # Por defecto cualquier botón cuenta como sector de la alfombra (288, 291... en la unidad real)
        self.assertEqual(mat.event_to_sample(mat.EV_KEY, 291, 1, cfg), ("K291", True))
        self.assertEqual(mat.event_to_sample(mat.EV_ABS, 0, 127, cfg), ("A0", False))
        self.assertEqual(mat.event_to_sample(mat.EV_ABS, 16, 0, cfg), ("A16", False))
        # Con lista explícita, los botones no listados se ignoran
        self.assertIsNone(mat.event_to_sample(mat.EV_KEY, 300, 1, mat.make_tuning(keys=(290,))))


class TestChannelEvents(unittest.TestCase):
    def test_emit_channels_opt_in(self):
        evs = []
        d = mat.JumpDetector(evs.append, emit_channels=True)
        d.feed_event(1.0, mat.EV_KEY, 291, 1)
        d.feed_event(1.0, mat.EV_KEY, 291, 1)          # sin cambio: no se repite
        d.feed_event(1.5, mat.EV_KEY, 291, 0)
        ch = [e for e in evs if e["type"] == "channel"]
        self.assertEqual([(e["channel"], e["on"]) for e in ch], [("K291", True), ("K291", False)])
        quiet = []
        mat.JumpDetector(quiet.append).feed_event(1.0, mat.EV_KEY, 291, 1)
        self.assertFalse([e for e in quiet if e["type"] == "channel"])


class PipeReader(mat.MatReader):
    """MatReader que lee de pipes en vez de /dev/input (para simular desconexión)."""
    RETRY_S = 0.05

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.pipes = []
        self.ready = threading.Event()

    def _find_device(self):
        return "pipe"

    def _open_device(self, path):
        r, w = os.pipe()
        os.set_blocking(r, False)
        self.pipes.append(w)
        self.ready.set()
        return r


def ev_bytes(t, etype, code, value):
    sec = int(t)
    return struct.pack(mat.EVENT_FMT, sec, int(round((t - sec) * 1e6)), etype, code, value)


def wait_for(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


@unittest.skipIf(sys.platform == "win32", "lector evdev de Linux (en Windows se prueba mat_win)")
class TestReaderIO(unittest.TestCase):
    def test_disconnect_and_reconnect(self):
        ev = []
        r = PipeReader(ev.append)
        r.start()
        try:
            self.assertTrue(wait_for(lambda: r.pipes))
            w = r.pipes[0]
            # Como el kernel, cada evento lleva la hora real en que ocurre (el lector avanza su reloj
            # con time.time(); eventos con hora del pasado quedarían comprimidos en un instante).
            t_on = time.time()
            os.write(w, ev_bytes(t_on, mat.EV_KEY, 295, 1))
            time.sleep(0.35)
            t_off = time.time()
            os.write(w, ev_bytes(t_off, mat.EV_KEY, 295, 0))
            time.sleep(0.5)
            t_land = time.time()
            os.write(w, ev_bytes(t_land, mat.EV_KEY, 295, 1))
            self.assertTrue(wait_for(lambda: any(e["type"] == "landing" for e in ev)))
            land = [e for e in ev if e["type"] == "landing"][0]
            self.assertAlmostEqual(land["flight_ms"], (t_land - t_off) * 1000, delta=0.5)
            os.close(w)  # "desenchufar"
            self.assertTrue(wait_for(lambda: len(r.pipes) >= 2))
        finally:
            r.stop()
        st = [e for e in ev if e["type"] == "status"]
        self.assertEqual([s["connected"] for s in st][:3], [True, False, True])
        # al desconectar con alguien encima se apaga el indicador
        idx = ev.index(st[1])
        self.assertEqual(ev[idx - 1], {"type": "contact", "on": False, "t": ev[idx - 1]["t"]})

    def test_missing_device_status(self):
        ev = []
        r = mat.MatReader(ev.append, device_path="/nonexistent")
        r._find_device = lambda: None
        r.start()
        try:
            self.assertTrue(wait_for(lambda: ev))
        finally:
            r.stop()
        self.assertEqual(ev[0], {"type": "status", "connected": False, "device": ""})

    @unittest.skipUnless(mat.find_device(), "alfombra no conectada")
    def test_real_device_opens(self):
        ev = []
        r = mat.MatReader(ev.append)
        r.start()
        try:
            self.assertTrue(wait_for(lambda: ev, 2.0))
        finally:
            r.stop()
        self.assertTrue(ev[0]["connected"], ev)


class TestSimulated(unittest.TestCase):
    def test_log_replay_accelerated(self):
        ev = []
        sim = mat.SimulatedMat(ev.append, log_path=LOG, speed=40)
        sim.start()
        try:
            self.assertTrue(wait_for(lambda: len(jumps(ev)) >= 8, 5.0))
        finally:
            sim.stop()
        offline = jumps(mat.detect_log(LOG)[0])
        self.assertEqual(jumps(ev), offline)
        self.assertEqual(ev[0]["type"], "status")

    def test_inject_cmj_and_dj_and_series(self):
        ev = []
        sim = mat.SimulatedMat(ev.append, speed=20)
        sim.start()
        try:
            sim.inject_jump(500)
            self.assertTrue(wait_for(lambda: len(jumps(ev)) >= 1))
            sim.inject_jump(420, contact_ms=180)
            self.assertTrue(wait_for(lambda: len(jumps(ev)) >= 2))
            for _ in range(5):
                sim.inject_jump(300, contact_ms=200)
            self.assertTrue(wait_for(lambda: len(jumps(ev)) >= 7))
        finally:
            sim.stop()
        j = jumps(ev)
        self.assertAlmostEqual(j[0][0], 500, delta=1)
        self.assertFalse(j[0][2])
        self.assertAlmostEqual(j[1][0], 420, delta=1)
        self.assertAlmostEqual(j[1][1], 180, delta=1)
        self.assertTrue(j[1][2])
        self.assertEqual(len(j), 7)
        for f, c, fl in j[2:]:
            self.assertAlmostEqual(f, 300, delta=1)
        for f, c, fl in j[3:]:
            self.assertAlmostEqual(c, 200, delta=1)
            self.assertTrue(fl)


if __name__ == "__main__":
    unittest.main()
