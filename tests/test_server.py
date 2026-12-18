# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — CYBER-JUMP
"""Pruebas de integración del servidor (API + flujo de saltos simulados)."""
import json
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import zipfile
import io
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app, cls.httpd = server.start_server(0, demo=True, db_path=cls.tmp.name + "/t.db", with_mat=False)
        cls.base = cls.app.base_url

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.app.db.close()
        cls.tmp.cleanup()

    def call(self, method, path, body=None, raw=False):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "X-Jump-Token": self.app.token})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                payload = r.read()
                return r.status, (payload if raw else json.loads(payload))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_full_flow(self):
        st, meta = self.call("GET", "/api/meta")
        self.assertEqual(st, 200)
        for t in ("sj", "cmj", "abk", "dj", "rj", "free"):
            self.assertIn(t, meta["tests"])
        st, a = self.call("POST", "/api/athletes", {"name": "Adán Prueba", "body_mass": 72})
        self.assertEqual(st, 200)
        st, err = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": "cmj"})
        self.assertEqual(st, 400)
        self.assertIn("error", err)
        st, s = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": "cmj", "body_mass": 72})
        self.assertEqual(st, 200)
        # sin captura activa no se registran saltos
        self.call("POST", "/api/simulate", {"flight_ms": 500})
        self.assertEqual(len(self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]), 0)
        self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})
        for f in (500, 520, 480, 50, 2000):
            self.call("POST", "/api/simulate", {"flight_ms": f})
        st, full = self.call("GET", f"/api/sessions/{s['id']}")
        self.assertEqual(len(full["jumps"]), 3)          # 50 y 2000 ms descartados de plano
        self.assertAlmostEqual(full["jumps"][0]["metrics"]["height_cm"], 30.66, delta=0.1)
        self.assertEqual(full["best_jump_id"], full["jumps"][1]["id"])
        self.assertIn("height_cm", full["stats"])
        # excluir y borrar
        j = full["jumps"][1]
        self.assertTrue(self.call("PATCH", f"/api/jumps/{j['id']}", {"excluded": True})[1]["excluded"])
        self.assertNotEqual(self.call("GET", f"/api/sessions/{s['id']}")[1]["best_jump_id"], j["id"])
        gone = full["jumps"][2]
        self.call("DELETE", f"/api/jumps/{gone['id']}")
        self.assertEqual(len(self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]), 2)
        # deshacer el borrado: vuelve con el mismo id, número y métricas
        st, back = self.call("POST", "/api/jumps/restore", gone)
        self.assertEqual(st, 200)
        self.assertEqual((back["id"], back["idx"]), (gone["id"], gone["idx"]))
        self.assertEqual(back["metrics"], gone["metrics"])
        self.assertEqual(len(self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]), 3)
        self.assertEqual(self.call("POST", "/api/jumps/restore", gone)[0], 409)     # ya existe
        self.assertEqual(self.call("POST", "/api/jumps/restore", {"id": 1})[0], 400)
        self.call("DELETE", f"/api/jumps/{gone['id']}")
        self.assertEqual(len(self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]), 2)
        # historial, sesiones, índices
        st, hist = self.call("GET", f"/api/athletes/{a['id']}/history?test=cmj&metric=height_cm")
        self.assertEqual(len(hist), 1)
        self.assertEqual(hist[0]["n"], 1)
        st, ss = self.call("GET", f"/api/athletes/{a['id']}/sessions")
        self.assertEqual(ss[0]["id"], s["id"])
        self.assertEqual(self.call("GET", f"/api/athletes/{a['id']}/indices")[0], 200)
        # exportar
        st, csv = self.call("GET", f"/api/sessions/{s['id']}/export.csv", raw=True)
        self.assertIn("Adán Prueba", csv.decode("utf-8-sig"))
        st, xl = self.call("GET", f"/api/sessions/{s['id']}/export.xlsx", raw=True)
        self.assertIn("xl/worksheets/sheet1.xml", zipfile.ZipFile(io.BytesIO(xl)).namelist())
        # estado y cierre
        self.assertEqual(self.call("GET", "/api/state")[1]["session"]["id"], s["id"])
        self.assertTrue(self.call("POST", f"/api/sessions/{s['id']}/close")[1]["closed"])
        self.assertIsNone(self.call("GET", "/api/state")[1]["session"])
        self.assertEqual(self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})[0], 409)

    def test_reactive_contact(self):
        a = self.call("POST", "/api/athletes", {"name": "Reactivo"})[1]
        s = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": "rj", "body_mass": 70})[1]
        self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})
        self.call("POST", "/api/simulate", {"flight_ms": 300})                  # primer salto: sin contacto previo
        for _ in range(4):
            self.call("POST", "/api/simulate", {"flight_ms": 300, "contact_ms": 200})
        jumps = self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]
        self.assertIsNone(jumps[0]["contact_ms"])
        self.assertEqual(jumps[1]["contact_ms"], 200)

    def test_single_test_requires_stance(self):
        a = self.call("POST", "/api/athletes", {"name": "Quieto"})[1]
        s = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": "cmj", "body_mass": 70})[1]
        self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})
        self.call("POST", "/api/simulate", {"flight_ms": 420})                     # desde apoyo: válido
        self.call("POST", "/api/simulate", {"flight_ms": 400, "contact_ms": 300})  # rebote: excluido
        jumps = self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]
        self.assertFalse(jumps[0]["excluded"])
        self.assertTrue(jumps[1]["excluded"])
        self.assertIn("quieta", jumps[1]["exclusion_reason"])
        self.call("POST", "/api/simulate", {"flight_ms": 216})                     # reacomodo: excluido
        jumps = self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]
        self.assertTrue(jumps[2]["excluded"])
        self.assertIn("reacomodo", jumps[2]["exclusion_reason"])

    def test_drop_jump_not_excluded(self):
        # Error de 1.0 a 1.4.1: todo DJ quedaba excluido por «no partió desde posición quieta».
        a = self.call("POST", "/api/athletes", {"name": "Cajón"})[1]
        s = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": "dj", "body_mass": 70,
                                                "drop_height_cm": 30})[1]
        self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})
        for f in (480, 520):
            self.call("POST", "/api/simulate", {"flight_ms": f, "contact_ms": 220})
        jumps = self.call("GET", f"/api/sessions/{s['id']}")[1]["jumps"]
        self.assertEqual(len(jumps), 2)
        self.assertEqual([j["excluded"] for j in jumps], [False, False], [j["exclusion_reason"] for j in jumps])
        self.assertEqual(jumps[0]["contact_ms"], 220)
        self.assertIn("rsi", jumps[0]["metrics"])

    def test_sse_receives_events(self):
        got = []

        def listen():
            req = urllib.request.Request(self.base + "/api/events", headers={"X-Jump-Token": self.app.token})
            with urllib.request.urlopen(req, timeout=5) as r:
                for line in r:
                    got.append(line.decode().strip())
                    if line.startswith(b"event: landing"):
                        return
        th = threading.Thread(target=listen, daemon=True)
        th.start()
        time.sleep(0.3)
        self.call("POST", "/api/simulate", {"flight_ms": 400})
        th.join(5)
        self.assertIn("event: contact", got)
        self.assertIn("event: landing", got)

    def test_static_and_traversal(self):
        req = urllib.request.Request(self.base + "/vendor/echarts.min.js", headers={"X-Jump-Token": self.app.token})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)
            self.assertEqual(r.headers["X-Frame-Options"], "SAMEORIGIN")
        st, _ = self.call("GET", "/../server.py")
        self.assertEqual(st, 404)

    def raw(self, method, path, headers=None, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=5)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse()
        r.read()
        return r

    def test_requires_launch_token(self):
        # sin el secreto de esta ejecución: ni API ni páginas
        self.assertEqual(self.raw("GET", "/api/athletes").status, 403)
        self.assertEqual(self.raw("GET", "/").status, 403)
        self.assertEqual(self.raw("DELETE", "/api/athletes/1").status, 403)
        self.assertEqual(self.raw("GET", "/api/athletes", {"X-Jump-Token": "malo"}).status, 403)
        self.assertEqual(self.raw("GET", "/?k=malo").status, 403)
        # con ?k=<secreto> se entrega la cookie y se redirige sin el secreto en la URL
        r = self.raw("GET", f"/report.html?session=3&k={self.app.token}")
        self.assertEqual(r.status, 303)
        self.assertEqual(r.headers["Location"], "/report.html?session=3")
        cookie = r.headers["Set-Cookie"].split(";")[0]
        self.assertIn("HttpOnly", r.headers["Set-Cookie"])
        self.assertEqual(self.raw("GET", "/api/athletes", {"Cookie": cookie}).status, 200)
        self.assertEqual(self.raw("GET", "/", {"Cookie": cookie}).status, 200)

    def test_cross_site_requests_rejected(self):
        tok = {"X-Jump-Token": self.app.token}
        body = json.dumps({"name": "X"})
        r = self.raw("POST", "/api/athletes", {**tok, "Content-Type": "text/plain"}, body)
        self.assertEqual(r.status, 403)
        r = self.raw("POST", "/api/athletes", {**tok, "Content-Type": "application/json", "Origin": "https://malo.example"}, body)
        self.assertEqual(r.status, 403)
        r = self.raw("GET", "/api/athletes", {**tok, "Host": "malo.example"})
        self.assertEqual(r.status, 403)

    def test_simulate_only_in_demo(self):
        self.app.demo = False
        try:
            st, err = self.call("POST", "/api/simulate", {"flight_ms": 500})
            self.assertEqual(st, 403)
        finally:
            self.app.demo = True


if __name__ == "__main__":
    unittest.main()


class RenameMigrationTest(unittest.TestCase):
    """1.4.0: la app pasó de JUMP-CYBERSUTRO a CYBER-JUMP; las carpetas antiguas se trasladan."""

    def test_old_data_folder_is_adopted(self):
        import os
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "jump-cybersutro"
            old.mkdir()
            (old / "jump.db").write_text("datos")
            with mock.patch.object(server, "IS_WINDOWS", False), mock.patch.object(server, "IS_MAC", False), \
                    mock.patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
                d = server.data_dir()
            self.assertEqual(d, Path(tmp) / "cyber-jump")
            self.assertEqual((d / "jump.db").read_text(), "datos")
            self.assertFalse(old.exists())

    def test_merge_when_installer_created_new_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            new, old = Path(tmp) / "cyber-jump", Path(tmp) / "jump-cybersutro"
            (new / "app").mkdir(parents=True)
            (old / "app").mkdir(parents=True)
            (old / "jump.db").write_text("datos")
            (new / "app" / "nuevo.py").write_text("v1.4")
            self.assertEqual(server._adopt_old(new, old), new)
            self.assertEqual((new / "jump.db").read_text(), "datos")
            self.assertTrue((new / "app" / "nuevo.py").exists())   # no pisa lo nuevo
            self.assertTrue((old / "app").exists())                 # lo repetido queda en la antigua

    def test_report_folder_is_adopted(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            old = Path(tmp) / "JUMP-CYBERSUTRO"
            old.mkdir()
            (old / "informe.pdf").write_text("pdf")
            fake = mock.Mock(stdout=tmp)
            with mock.patch.object(server, "IS_WINDOWS", False), mock.patch.object(server, "IS_MAC", False), \
                    mock.patch.object(server.subprocess, "run", return_value=fake):
                out = server.output_dir()
            self.assertEqual(out, Path(tmp) / "CYBER-JUMP")
            self.assertTrue((out / "informe.pdf").exists())

    def test_name(self):
        self.assertEqual(server.APP_NAME, "CYBER-JUMP")
