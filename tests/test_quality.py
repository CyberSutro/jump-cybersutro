# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — CYBER-JUMP
"""Medición dudosa, con grabaciones reales de la alfombra DragonRise (18-12-2026).

python3 -m unittest tests.test_quality -v
"""

import json
import os
import sys
import tempfile
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import mat  # noqa: E402
import server  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


class QualityFromRealLogs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.app, cls.httpd = server.start_server(0, demo=True, db_path=cls.tmp.name + "/q.db", with_mat=False)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.app.db.close()
        cls.tmp.cleanup()

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.app.base_url + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "X-Jump-Token": self.app.token})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def replay(self, log, test_id):
        """Reproduce el log por el mismo camino que la alfombra real (eventos channel/contact/takeoff/landing)."""
        a = self.call("POST", "/api/athletes", {"name": "Grabación " + log})
        s = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": test_id, "body_mass": 70})
        self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})
        self.app.contact_off_t = None
        det = mat.JumpDetector(self.app.on_mat_event, emit_channels=True)
        for t, et, code, val in mat.read_log(os.path.join(HERE, log)):
            det.feed_event(t, et, code, val)
        det.flush()
        jumps = self.call("GET", f"/api/sessions/{s['id']}")["jumps"]
        self.call("POST", f"/api/sessions/{s['id']}/close", {})
        return jumps

    @staticmethod
    def valid(jumps):
        return [round(j["flight_ms"]) for j in jumps if not j["excluded"]]

    @staticmethod
    def doubtful(jumps):
        return [round(j["flight_ms"]) for j in jumps if (j["exclusion_reason"] or "").startswith("Medición dudosa")]

    def test_good_cmj_all_clean(self):
        j = self.replay("probe_cmj_x3.log", "cmj")
        self.assertEqual(self.valid(j), [456, 424, 424])

    def test_good_abk_all_clean(self):
        j = self.replay("probe_abk_x3.log", "abk")
        self.assertEqual(self.valid(j), [480, 480, 464])
        self.assertEqual(self.doubtful(j), [])

    def test_sj_one_sector_after_cuts_is_doubtful(self):
        # SJ 1: la alfombra se cortó en la sentadilla y solo K294 sostenía el despegue. SJ 2 y 3: dos sectores.
        j = self.replay("probe_sj_x3.log", "sj")
        self.assertEqual(self.valid(j), [440, 416])
        self.assertEqual(self.doubtful(j), [464])

    def test_inflated_sj_39cm_is_doubtful(self):
        # El atleta hizo 2 SJ, 2 CMJ y 2 ABK en el test SJ. El SJ de 568 ms (39,5 cm) era imposible para él.
        j = self.replay("probe_sj_cmj_abk_un_sector.log", "sj")
        self.assertIn(568, self.doubtful(j))
        self.assertNotIn(568, self.valid(j))
        for good in (440, 456, 448, 432):     # CMJ y ABK con dos sectores
            self.assertIn(good, self.valid(j))

    def test_simulated_jumps_stay_clean(self):
        a = self.call("POST", "/api/athletes", {"name": "Simulado"})
        s = self.call("POST", "/api/sessions", {"athlete_id": a["id"], "test_id": "cmj", "body_mass": 70})
        self.call("POST", f"/api/sessions/{s['id']}/capture", {"on": True})
        for f in (480, 500):
            self.call("POST", "/api/simulate", {"flight_ms": f})
        jumps = self.call("GET", f"/api/sessions/{s['id']}")["jumps"]
        self.call("POST", f"/api/sessions/{s['id']}/close", {})
        self.assertEqual([j["excluded"] for j in jumps], [False, False])


if __name__ == "__main__":
    unittest.main()
