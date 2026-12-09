# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Pruebas de science.py. Valores esperados calculados a mano (g = 9.81)."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import science as s  # noqa: E402


def jump(flight, contact=None, test="cmj", mass=70.0, excluded=False, drop=None):
    return {"flight_ms": flight, "contact_ms": contact, "excluded": excluded,
            "metrics": s.compute_jump(test, flight, contact, mass, 0.0, drop)}


class TestStructure(unittest.TestCase):
    def test_required_tests(self):
        for tid in ("sj", "cmj", "abk", "dj", "rj", "free"):
            self.assertIn(tid, s.TESTS)

    def test_test_fields_and_metrics_exist(self):
        fields = {"name", "short", "description", "protocol", "mode", "needs_drop_height",
                  "uses_contact", "primary_metric", "metrics"}
        for tid, t in s.TESTS.items():
            self.assertTrue(fields <= set(t), tid)
            self.assertIn(t["mode"], ("single", "continuous"))
            self.assertIn(t["primary_metric"], t["metrics"])
            for k in t["metrics"] + t.get("optional_metrics", []):
                self.assertIn(k, s.METRICS, f"{tid}:{k}")

    def test_metric_fields(self):
        for k, m in s.METRICS.items():
            self.assertTrue({"label", "unit", "decimals", "higher_is_better", "description"} <= set(m), k)

    def test_no_rfd(self):
        self.assertFalse(any("rfd" in k for k in s.METRICS))


class TestComputeJump(unittest.TestCase):
    def test_height_500ms(self):
        # h = 9.81 * 0.5^2 / 8 = 0.306563 m
        m = s.compute_jump("cmj", 500, None, 70)
        self.assertEqual(m["height_cm"], 30.66)
        self.assertEqual(m["v0_ms"], 2.45)          # 9.81*0.5/2 = 2.4525
        self.assertEqual(m["impulse_ns"], 171.7)     # 70*2.4525 = 171.675

    def test_height_other_values(self):
        self.assertEqual(s.compute_jump("sj", 400, None, 70)["height_cm"], 19.62)   # 9.81*0.16/8
        self.assertEqual(s.compute_jump("sj", 600, None, 70)["height_cm"], 44.15)   # 0.441450

    def test_sayers(self):
        # 60.7*30.65625 + 45.3*70 - 2055 = 2976.84 W ; /70 = 42.53 W/kg
        m = s.compute_jump("cmj", 500, None, 70)
        self.assertEqual(m["power_w"], 2977)
        self.assertEqual(m["power_wkg"], 42.5)

    def test_extra_mass(self):
        # m_tot = 90 ; Sayers = 1860.84 + 4077 - 2055 = 3882.84 ; /70 (masa corporal) = 55.47
        m = s.compute_jump("cmj", 500, None, 70, 20)
        self.assertEqual(m["power_w"], 3883)
        self.assertEqual(m["power_wkg"], 55.5)
        self.assertEqual(m["impulse_ns"], 220.7)     # 90*2.4525

    def test_cmj_ignores_contact(self):
        m = s.compute_jump("cmj", 500, 3000, 70)
        self.assertNotIn("rsi", m)
        self.assertNotIn("contact_ms", m)

    def test_reactive_rj(self):
        # TV 0.5, TC 0.2, m 70
        m = s.compute_jump("rj", 500, 200, 70)
        self.assertEqual(m["rsi"], 1.53)           # 0.306563/0.2
        self.assertEqual(m["tv_tc"], 2.5)
        # Bosco: 9.81^2*0.5*0.7/(4*0.2) = 42.10 W/kg ; *70 = 2947 W
        self.assertEqual(m["bosco_power_wkg"], 42.1)
        self.assertEqual(m["bosco_power_w"], 2947)
        # Fmax = 70*9.81*pi/2*(2.5+1) = 3775.4 N
        self.assertEqual(m["peak_force_n"], 3775)
        self.assertEqual(m["rel_force_nkg"], 53.9)
        # dy = 3775.4*0.04/(70*pi^2) - 9.81*0.04/8 = 0.21859 - 0.04905 = 0.16954 ; k = 22.27 kN/m
        self.assertEqual(m["k_vert_knm"], 22.3)

    def test_first_rebound_jump_without_reactive_contact(self):
        m = s.compute_jump("rj", 500, 2500, 70)
        self.assertIsNone(m["rsi"])
        self.assertIsNone(m["k_vert_knm"])
        self.assertEqual(m["height_cm"], 30.66)

    def test_dj(self):
        m = s.compute_jump("dj", 500, 200, 70, 0, 30)
        # v_in = sqrt(2*9.81*0.3) = 2.4261 ; Fmax = pi/0.4*70*(2.4261+2.4525+1.962) = 3760.7
        self.assertEqual(m["impact_velocity_ms"], 2.43)
        self.assertEqual(m["peak_force_n"], 3761)
        self.assertNotIn("k_vert_knm", m)
        self.assertEqual(m["rsi"], 1.53)

    def test_sine_wave_consistency(self):
        # Con v_in = v_out la forma general coincide con la clásica de Morin 2005
        a = s.sine_wave_peak_force(70, 0.5, 0.2)
        b = 70 * 9.81 * math.pi / 2 * (0.5 / 0.2 + 1)
        self.assertAlmostEqual(a, b, places=6)

    def test_samozino_optional(self):
        # h=0.306563, hpo=0.4: F = 70*9.81*(0.766406+1) = 1212.97 ; v = sqrt(9.81*0.306563/2)=1.22626
        m = s.compute_jump("sj", 500, None, 70, push_off_cm=40)
        self.assertEqual(m["mean_force_n"], 1213)
        self.assertEqual(m["mean_velocity_ms"], 1.23)
        self.assertEqual(m["mean_power_w"], 1487)    # 1212.97*1.22626
        self.assertIsNone(s.compute_jump("sj", 500, None, 70)["mean_force_n"])

    def test_free_mode(self):
        m = s.compute_jump("free", 500, None, 70)
        self.assertEqual(m["power_w"], 2977)
        self.assertIsNone(m["rsi"])
        m = s.compute_jump("free", 500, 200, 70)
        self.assertEqual(m["rsi"], 1.53)

    def test_bad_input(self):
        with self.assertRaises(ValueError):
            s.compute_jump("xx", 500, None, 70)
        with self.assertRaises(ValueError):
            s.compute_jump("cmj", 500, None, 0)


class TestValidate(unittest.TestCase):
    def test_short_flight(self):
        ok, why = s.validate_jump("cmj", 120, None, [])
        self.assertFalse(ok)
        self.assertIn("corto", why)

    def test_too_high(self):
        self.assertTrue(s.validate_jump("cmj", 940, None, [])[0])      # ~108 cm
        ok, why = s.validate_jump("cmj", 960, None, [])                # ~113 cm
        self.assertFalse(ok)
        self.assertIn("imposible", why)

    def test_contact(self):
        self.assertFalse(s.validate_jump("rj", 400, 60, [])[0])
        self.assertTrue(s.validate_jump("rj", 400, 180, [])[0])
        self.assertTrue(s.validate_jump("cmj", 400, 60, [])[0])      # SJ/CMJ no usan contacto
        self.assertFalse(s.validate_jump("dj", 400, None, [])[0])
        self.assertFalse(s.validate_jump("dj", 400, 1500, [])[0])

    def test_outliers_need_three_previous(self):
        prev = [jump(500), jump(505)]
        self.assertTrue(s.validate_jump("cmj", 300, None, prev)[0])

    def test_outlier_detected(self):
        prev = [jump(500), jump(510), jump(495), jump(505)]
        ok, why = s.validate_jump("cmj", 300, None, prev)
        self.assertFalse(ok)
        self.assertIn("atípico", why)
        ok, _ = s.validate_jump("cmj", 700, None, prev)
        self.assertFalse(ok)
        self.assertTrue(s.validate_jump("cmj", 540, None, prev)[0])   # +8 %: normal

    def test_outlier_ignores_excluded(self):
        prev = [jump(500), jump(510), jump(300, excluded=True), jump(300, excluded=True)]
        self.assertTrue(s.validate_jump("cmj", 300, None, prev)[0])   # solo 2 válidos

    def test_continuous_allows_fatigue_drop(self):
        prev = [jump(500, 200, "rj"), jump(505, 200, "rj"), jump(495, 200, "rj"), jump(500, 200, "rj")]
        self.assertTrue(s.validate_jump("rj", 300, 250, prev)[0])
        self.assertFalse(s.validate_jump("rj", 800, 250, prev)[0])

    def test_detect_outliers(self):
        self.assertEqual(s.detect_outliers([500, 510, 495, 505, 300]), [4])
        self.assertEqual(s.detect_outliers([500, 300]), [])


class TestStats(unittest.TestCase):
    def test_session_stats(self):
        jumps = [jump(500), jump(400), jump(600), jump(200, excluded=True)]
        st = s.session_stats(jumps, "cmj")
        h = st["height_cm"]
        # alturas 30.66, 19.62, 44.15 -> media 31.4767, DE 12.2836, CV 39.0
        self.assertEqual(h["n"], 3)
        self.assertAlmostEqual(h["mean"], 31.477, places=3)
        self.assertAlmostEqual(h["sd"], 12.284, places=2)
        self.assertEqual(h["cv"], 39.0)
        self.assertEqual(h["best"], 44.15)
        self.assertEqual(h["min"], 19.62)
        self.assertEqual(st["flight_ms"]["mean"], 500.0)

    def test_contact_best_is_min(self):
        jumps = [jump(500, 200, "rj"), jump(500, 180, "rj"), jump(500, 220, "rj")]
        self.assertEqual(s.session_stats(jumps, "rj")["contact_ms"]["best"], 180)

    def test_single_n1(self):
        st = s.session_stats([jump(500)], "cmj")
        self.assertIsNone(st["height_cm"]["sd"])
        self.assertIsNone(st["height_cm"]["cv"])

    def test_summary_single(self):
        jumps = [jump(500), jump(520), jump(700, excluded=True), jump(510), jump(505)]
        sm = s.session_summary(jumps, "cmj")
        self.assertEqual(sm["best_jump_index"], 1)
        self.assertEqual(sm["n_valid"], 4)
        self.assertEqual(sm["n_excluded"], 1)
        self.assertIsNotNone(sm["consistency"])
        self.assertGreaterEqual(sm["consistency"]["value"], 75)

    def test_consistency_index(self):
        # valores 9,10,11,10: media 10, DE 0.8165, CV 8.165 -> 100*(1-0.40825) = 59.2
        ci = s.consistency_index([9, 10, 11, 10])
        self.assertEqual(ci["value"], 59.2)
        self.assertEqual(ci["rating"], "normal")
        self.assertIsNone(s.consistency_index([9, 10, 11]))
        # serie lineal perfecta: con detrend CV = 0 -> 100
        self.assertEqual(s.consistency_index([10, 9, 8, 7, 6], detrend=True)["value"], 100.0)

    def test_summary_rj(self):
        jumps = [jump(450, 3000, "rj")]       # salto inicial desde parado
        flights = [500, 500, 490, 480, 470, 460, 450, 440, 430]
        jumps += [jump(f, 200, "rj") for f in flights]
        sm = s.session_summary(jumps, "rj")
        self.assertEqual(sm["n_rebounds"], 9)
        self.assertEqual(sm["best_jump_index"], 1)
        self.assertGreater(sm["fatigue_index_pct"], 0)
        self.assertEqual(sm["mean_contact_ms"], 200)
        # Bosco serie: Tf=4.22 s, Tc=1.8 s, n=9 -> 96.2361*4.22*6.02/(36*1.8) = 37.73
        self.assertAlmostEqual(sm["bosco_mean_power_wkg_mass"], 37.73, places=2)
        self.assertIn("consistency", sm)


class TestIndices(unittest.TestCase):
    def best(self, h_by_test):
        return {t: {"metrics": {"height_cm": h}} for t, h in h_by_test.items()}

    def test_iub_ie(self):
        idx = {i["id"]: i for i in s.comparative_indices(self.best({"sj": 30, "cmj": 33, "abk": 36.5}))}
        self.assertAlmostEqual(idx["iub"]["value"], 10.6)
        self.assertEqual(idx["iub"]["rating"], "bueno")
        self.assertAlmostEqual(idx["ie"]["value"], 10.0)
        self.assertEqual(idx["ie"]["rating"], "bueno")
        for i in idx.values():
            self.assertTrue(i["reference"])
            self.assertTrue(i["interpretation"])

    def test_missing_tests_omitted(self):
        self.assertEqual(s.comparative_indices(self.best({"cmj": 33})), [])
        ids = [i["id"] for i in s.comparative_indices(self.best({"cmj": 33, "dj": 30}))]
        self.assertEqual(ids, ["dj_cmj"])

    def test_negative_ie(self):
        idx = s.comparative_indices(self.best({"sj": 35, "cmj": 33}))
        self.assertEqual(idx[0]["rating"], "bajo")

    def test_accepts_plain_metrics(self):
        idx = s.comparative_indices({"cmj": {"height_cm": 40}, "rj": {"height_cm": 36}})
        self.assertEqual(idx[0]["id"], "rj_cmj")
        self.assertAlmostEqual(idx[0]["value"], 90.0)


if __name__ == "__main__":
    unittest.main()


class TestGroupStats(unittest.TestCase):
    def test_descriptives_and_z(self):
        from science import group_stats
        g = group_stats([30.0, 40.0, None, 50.0])
        self.assertEqual(g["n"], 3)
        self.assertAlmostEqual(g["mean"], 40.0)
        self.assertAlmostEqual(g["sd"], 10.0)
        self.assertAlmostEqual(g["swc"], 2.0)
        self.assertEqual(g["z"], [-1.0, 0.0, None, 1.0])
        self.assertAlmostEqual(g["pct_of_mean"][3], 125.0)

    def test_lower_is_better_flips_z(self):
        from science import group_stats
        self.assertEqual(group_stats([100.0, 200.0], higher_is_better=False)["z"][0] > 0, True)

    def test_empty(self):
        from science import group_stats
        self.assertIsNone(group_stats([None]))
