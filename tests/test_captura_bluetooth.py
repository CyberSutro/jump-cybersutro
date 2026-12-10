"""Pruebas de tools/captura_bluetooth.py (análisis y flujo con alfombra simulada; sin Bluetooth real)."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import captura_bluetooth as cb  # noqa: E402

cb._setup_console()  # en Windows la consola de CI es cp1252: sin esto ▶ y ✓ fallan al imprimirse


def phases(**over):
    base = [("fuera", 0, 8), ("encima", 8, 16), ("saltos", 16, 36), ("fuera2", 36, 42)]
    return [{"nombre": n, "inicio": a, "fin": b} for n, a, b in base]


def ev(t, src, data, fase="x", tipo="notif"):
    return {"t": t, "fase": fase, "tipo": tipo, "fuente": src, "hex": bytes(data).hex()}


class AnalysisTest(unittest.TestCase):
    def test_single_byte_inverted_logic(self):
        # 01 = sin contacto, 00 = contacto (lógica invertida); 3 saltos
        evs = [ev(0.5, "c", [1]), ev(9, "c", [0])]
        t = 17.0
        for _ in range(3):
            evs += [ev(t, "c", [1]), ev(t + 0.4, "c", [0])]
            t += 2
        evs.append(ev(37, "c", [1]))
        an = cb.analyze(evs, phases())
        best = an["candidatos"][0]
        self.assertEqual((best["fuera"], best["encima"]), ("01", "00"))
        self.assertEqual(best["despegues_en_saltos"], 3)
        self.assertTrue(best["vuelve_al_bajarse"])
        self.assertIn("SÍ envía el contacto", cb.describe_analysis(an)[0])

    def test_state_byte_inside_packet_with_counter(self):
        evs, seq, t = [], 0, 0.2
        def add(state):
            nonlocal seq
            seq += 1
            evs.append(ev(t, "p", [0xAA, seq & 0xFF, state, 0x10]))
        add(0); t = 8.5; add(1)
        t = 18
        for _ in range(4):
            add(0); t += 0.5; add(1); t += 1.5
        t = 37; add(0)
        best = cb.analyze(evs, phases())["candidatos"][0]
        self.assertEqual(best["parte"], "byte 2")
        self.assertEqual(best["despegues_en_saltos"], 4)

    def test_advert_channel(self):
        src = "anuncio:fabricante:1234"
        evs = [ev(1, src, [0, 7], tipo="anuncio"), ev(9, src, [1, 7], tipo="anuncio"),
               ev(20, src, [0, 7], tipo="anuncio"), ev(21, src, [1, 7], tipo="anuncio"),
               ev(38, src, [0, 7], tipo="anuncio")]
        best = cb.analyze(evs, phases())["candidatos"][0]
        self.assertEqual((best["fuente"], best["despegues_en_saltos"]), (src, 1))

    def test_step_off_at_phase_boundary_is_not_a_jump(self):
        # bajarse con la misma marca de tiempo del fin de «saltos» (reloj de 15 ms en Windows)
        evs = [ev(1, "c", [0]), ev(9, "c", [1]), ev(20, "c", [0]), ev(20.3, "c", [1]), ev(36, "c", [0])]
        best = cb.analyze(evs, phases())["candidatos"][0]
        self.assertEqual(best["despegues_en_saltos"], 1)

    def test_no_data(self):
        an = cb.analyze([], phases())
        self.assertEqual(an["candidatos"], [])
        self.assertIn("No llegó", cb.describe_analysis(an)[0])

    def test_data_without_change(self):
        evs = [ev(t, "b", [5]) for t in range(0, 42, 2)]
        an = cb.analyze(evs, phases())
        self.assertEqual(an["candidatos"], [])
        self.assertIn("ninguno cambió", cb.describe_analysis(an)[0])

    def test_dominant_is_time_weighted(self):
        s = [(0, b"\x00"), (1, b"\x01"), (1.1, b"\x00")]
        self.assertEqual(cb._dominant(s, 0, 8, lambda d: d.hex()), "00")
        self.assertIsNone(cb._dominant([(9, b"\x00")], 0, 8, lambda d: d.hex()))


class RecorderTest(unittest.TestCase):
    def test_phases_and_echo(self):
        clock = iter(range(100))
        rec = cb.Recorder(clock=lambda: next(clock))
        shown = []
        rec.echo = shown.append
        rec.start_phase("fuera", "x")
        rec.add("notif", "a", b"\x00"); rec.add("notif", "a", b"\x00"); rec.add("notif", "a", b"\x01")
        for _ in range(3):  # anuncios que alternan: solo se muestran los nuevos de la fase
            rec.add("anuncio", "adv", b"\x01"); rec.add("anuncio", "adv", b"\x02")
        rec.start_phase("encima", "y")
        rec.add("anuncio", "adv", b"\x01")
        rec.end_phases()
        self.assertEqual([e["hex"] for e in shown], ["00", "01", "01", "02", "01"])
        self.assertEqual([p["nombre"] for p in rec.phases], ["fuera", "encima"])
        self.assertTrue(all(p["fin"] is not None for p in rec.phases))
        self.assertEqual(rec.phase, "final")


class DeviceListTest(unittest.TestCase):
    def test_mat_like_names_first(self):
        def d(addr, name, rssi):
            return addr, (SimpleNamespace(address=addr, name=name),
                          SimpleNamespace(local_name=name, rssi=rssi, manufacturer_data={}))
        found = dict([d("1", "Auriculares", -40), d("2", None, -30), d("3", "DM Jump", -80)])
        rows = cb.device_rows(found)
        self.assertEqual([r[0] for r in rows], ["3", "1", "2"])

    def test_safe_name(self):
        self.assertEqual(cb.safe_name("DM Jump / v2"), "DM-Jump-v2")
        self.assertEqual(cb.safe_name(None), "alfombra")


class SimulatedCaptureTest(unittest.TestCase):
    def test_full_capture_with_sim_mat(self):
        async def run():
            rec = cb.Recorder()
            sim = cb.SimMat(rec, 0.15)
            await sim.connect()
            services, notif = await cb.describe_gatt(sim, rec)
            active = await cb.subscribe(sim, rec, notif)
            self.assertEqual(len(active), 2)
            await cb.run_phases(rec, speed=0.15)
            await cb.reread(sim, rec, services)
            await sim.disconnect()
            return rec, services

        rec, services = asyncio.run(run())
        report = cb.build_report(rec, {"nombre": "SimMat"}, "conexion", services, "prueba")
        with tempfile.TemporaryDirectory() as tmp:
            path = cb.save_report(report, Path(tmp) / "c.json")
            data = json.loads(path.read_text(encoding="utf-8"))
        best = data["analisis"]["candidatos"][0]
        self.assertEqual(best["fuente"], cb.SimMat.CONTACT + "#10")
        self.assertEqual(best["parte"], "byte 1")
        self.assertEqual(best["despegues_en_saltos"], 5)
        self.assertEqual(len(data["servicios"]), 2)
        self.assertEqual(data["servicios"][0]["caracteristicas"][0]["valor_inicial"], b"SimMat".hex())


if __name__ == "__main__":
    unittest.main()
