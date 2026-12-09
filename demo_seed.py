# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — JUMP-CYBERSUTRO
"""Datos de ejemplo para el modo demo: atletas ficticios con meses de historial.

Se usa solo con `--demo` y solo si la base de demo está vacía. Los nombres son inventados.
"""
import random
from datetime import datetime, timedelta

import science

G = 9.81

# (nombre, nacimiento, sexo, deporte, masa, talla, CMJ base cm, ganancia cm/mes)
ATHLETES = [
    ("Camila Rojas", "2004-03-14", "F", "Vóleibol", 62.0, 171, 33.0, 0.45),
    ("Matías Fuentes", "2002-09-02", "M", "Básquetbol", 84.5, 188, 41.0, 0.35),
    ("Valentina Soto", "2006-11-21", "F", "Atletismo (velocidad)", 55.0, 165, 36.0, 0.55),
    ("Benjamín Araya", "2001-06-30", "M", "Fútbol", 74.0, 178, 38.5, 0.25),
    ("Josefa Muñoz", "2005-01-08", "F", "Handball", 66.0, 169, 30.5, 0.40),
]
# Proporción típica de cada test respecto del CMJ (para datos plausibles)
TEST_RATIO = {"sj": 0.91, "cmj": 1.0, "abk": 1.11}


def flight_for(height_cm):
    return (8 * height_cm / 100 / G) ** 0.5 * 1000


def seed(db, months=7, rnd=None):
    rnd = rnd or random.Random(2026)
    now = datetime.now().astimezone().replace(hour=10, minute=0, second=0, microsecond=0)
    for name, birth, sex, sport, mass, height, base, gain in ATHLETES:
        a = db.create_athlete({"name": name, "birth_date": birth, "sex": sex, "sport": sport,
                               "body_mass": mass, "height_cm": height, "notes": "Atleta de ejemplo (modo demo)"})
        for week in range(0, months * 4 + 1, 2):
            day = now - timedelta(weeks=months * 4 - week) + timedelta(hours=rnd.randint(-1, 7))
            level = base + gain * week / 4 + rnd.gauss(0, 0.8)
            m = round(mass + rnd.gauss(0, 0.6), 1)
            plan = ["cmj", "sj"] + (["abk"] if week % 4 == 0 else []) + (["dj"] if week % 6 == 0 else []) \
                + (["rj"] if week % 8 == 0 else [])
            for i, test in enumerate(plan):
                drop = 40.0 if test == "dj" else None
                sid = db.create_session({"athlete_id": a["id"], "test_id": test, "body_mass": m,
                                         "extra_mass": 0.0, "drop_height_cm": drop})
                when = day + timedelta(minutes=12 * i)
                db._x("UPDATE sessions SET created_at=?, closed=1 WHERE id=?", (when.isoformat(timespec="seconds"), sid))
                if test in TEST_RATIO:
                    jumps = [(flight_for(level * TEST_RATIO[test] * (1 + rnd.gauss(0, 0.035))), None) for _ in range(3)]
                elif test == "dj":
                    jumps = [(flight_for(level * 0.93 * (1 + rnd.gauss(0, 0.04))), rnd.uniform(175, 235)) for _ in range(3)]
                else:  # rj: serie de rebotes con fatiga leve
                    jumps = [(flight_for(level * 0.62 * (1 - 0.02 * k) * (1 + rnd.gauss(0, 0.03))),
                              None if k == 0 else rnd.uniform(165, 215) * (1 + 0.015 * k)) for k in range(10)]
                for k, (fl, tc) in enumerate(jumps):
                    fl = round(fl / 8) * 8          # resolución real de la alfombra: 8 ms
                    tc = round(tc / 8) * 8 if tc else None
                    met = science.compute_jump(test, fl, tc, m, 0.0, drop)
                    db.add_jump(sid, when.timestamp() + k * 20, fl, tc, met)
