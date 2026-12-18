# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — CYBER-JUMP
"""Servidor de CYBER-JUMP: API JSON + eventos en vivo (SSE) + archivos de la interfaz.

Uso directo (desarrollo):  python3 server.py [--port 8765] [--demo]
Normalmente lo arranca app.py dentro de la ventana de la aplicación.
"""
import argparse
import csv
import hmac
import io
import json
import mimetypes
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
import zipfile
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from http.cookies import SimpleCookie
from urllib.parse import parse_qs, quote, urlparse, urlencode
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))

import db as dbmod  # noqa: E402
import science  # noqa: E402

APP_NAME = "CYBER-JUMP"
APP_VERSION = "1.4.2"
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
AUTHOR = {
    "name": "Luis Salinas",
    "titles": ["Tecnólogo en Deportes y Recreación", "Magíster en Ciencias de la Salud y el Deporte", "Ingeniero en Ciberseguridad"],
    "credit": "Luis Salinas · Tecnólogo en Deportes y Recreación · Magíster en Ciencias de la Salud y el Deporte · Ingeniero en Ciberseguridad",
    "license": "GPL-3.0-or-later",
    "website": "https://adansalinas.cl",
}
HARD_MIN_FLIGHT_MS = 100     # por debajo: rebote eléctrico, no un salto
HARD_MAX_FLIGHT_MS = 832     # por encima de ~85 cm: fuera del rango humano en CMJ (élite ~70-80 cm);
                             # casi siempre es el atleta de pie sobre una zona sin sensor
# En tests de salto único (SJ, CMJ, Abalakov) el protocolo exige partir desde apoyo quieto.
# Un despegue que llega antes de esto tras un aterrizaje es un rebote, doble salto o reacomodo.
MIN_STANCE_MS = 800.0
# En esos mismos tests máximos, un vuelo menor a ~8 cm (255 ms) casi siempre es un paso o reacomodo de pies
# al cambiar de sector, no un intento real. Se marca excluido y el evaluador puede incluirlo si fue real.
MIN_MAX_EFFORT_FLIGHT_MS = 255.0
# Medición dudosa (ver docs/electronica.md, «Medición dudosa»). Con los pies sobre un solo sector, la
# alfombra puede marcar el despegue al levantar el talón y el aterrizaje al apoyarlo: el vuelo sale inflado.
QUALITY_WINDOW_S = 5.0       # cortes de contacto que se miran antes del despegue
QUALITY_MAX_CUT_S = 1.0      # un corte más largo es bajarse de la alfombra (p. ej. subir al cajón), no un parpadeo
QUALITY_EDGE_S = 0.15        # sectores que «sostienen» el despegue o el aterrizaje: los que cambian en este margen


def platform_module():
    """winplat (Windows) o macplat (macOS): carpetas, abrir archivos y PDF propios del sistema."""
    if IS_WINDOWS:
        import winplat
        return winplat
    import macplat
    return macplat


OLD_APP_NAME = "JUMP-CYBERSUTRO"   # nombre de las versiones 1.0 a 1.3; sus carpetas se trasladan solas


def _adopt_old(new, old):
    """Trae lo que haya en la carpeta del nombre antiguo a la nueva (atletas, saltos y PDF no se
    pierden al actualizar). Si la nueva ya existe (p. ej. la creó el instalador), se mueven los
    elementos que aún no tenga. Si no se puede mover, sigue usando la antigua."""
    try:
        if not old.is_dir():
            return new
        if not new.exists():
            old.rename(new)
            return new
        for item in list(old.iterdir()):
            dest = new / item.name
            if not dest.exists():
                item.rename(dest)
        try:
            old.rmdir()            # solo si quedó vacía
        except OSError:
            pass
    except OSError:
        return old if not new.exists() else new
    return new


def data_dir():
    """Carpeta de datos del usuario: ~/.local/share/cyber-jump (Linux, XDG),
    %LOCALAPPDATA%\\CYBER-JUMP (Windows) o ~/Library/Application Support/CYBER-JUMP (macOS)."""
    import os
    if IS_WINDOWS:
        import winplat
        base, name, old = winplat.local_appdata(), APP_NAME, OLD_APP_NAME
    elif IS_MAC:
        import macplat
        base, name, old = macplat.app_support(), APP_NAME, OLD_APP_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
        name, old = "cyber-jump", "jump-cybersutro"
    d = _adopt_old(base / name, base / old)
    d.mkdir(parents=True, exist_ok=True)
    return d


def output_dir():
    if IS_WINDOWS or IS_MAC:
        base = platform_module().documents_dir()
    else:
        try:
            d = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=3).stdout.strip()
        except Exception:
            d = ""
        base = Path(d) if d and Path(d).is_dir() else Path.home() / "Documentos"
    out = _adopt_old(base / APP_NAME, base / OLD_APP_NAME)
    out.mkdir(parents=True, exist_ok=True)
    return out


def open_file(path):
    """Abre un archivo con la aplicación predeterminada del sistema."""
    if IS_WINDOWS:
        import winplat
        winplat.open_file(path)
    elif IS_MAC:
        import macplat
        macplat.open_file(path)
    else:
        subprocess.Popen(["xdg-open", str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def safe_name(s):
    return re.sub(r"[^\w\-]+", "_", s or "atleta", flags=re.UNICODE).strip("_")


# Etiquetas para el resumen de sesión que calcula science.session_summary.
SUMMARY_LABELS = {
    "n_valid": ("Saltos válidos", "", 0),
    "n_excluded": ("Saltos excluidos", "", 0),
    "best_height_cm": ("Mejor altura", "cm", 1),
    "mean_height_cm": ("Altura media", "cm", 1),
    "mean_best2_height_cm": ("Media de los 2 mejores", "cm", 1),
    "n_rebounds": ("Rebotes", "", 0),
    "mean_contact_ms": ("TC medio", "ms", 0),
    "mean_rsi": ("RSI medio", "m/s", 2),
    "best_rsi": ("Mejor RSI", "m/s", 2),
    "series_time_s": ("Duración de la serie", "s", 2),
    "bosco_mean_power_wkg_mass": ("Potencia Bosco de la serie", "W/kg", 1),
    "mean_bosco_power_wkg": ("Potencia Bosco media", "W/kg", 1),
    "fatigue_index_pct": ("Índice de fatiga (altura)", "%", 1),
    "height_slope_pct_per_jump": ("Tendencia de altura por salto", "%", 2),
    "rsi_fatigue_pct": ("Fatiga del RSI", "%", 1),
}
SUMMARY_HIDDEN = {"primary_metric", "n_total", "best_jump_index", "best_value"}


def summary_display(raw):
    """Convierte el resumen crudo en {clave: {label, value, unit, decimals}} para la interfaz."""
    out = {}
    for k, v in (raw or {}).items():
        if k in SUMMARY_HIDDEN or v is None:
            continue
        if k == "consistency" and isinstance(v, dict):
            if v.get("value") is not None:
                out["consistency"] = {"label": "Índice de consistencia (0–100)", "value": v["value"],
                                      "unit": "", "decimals": 0}
            if v.get("rating"):
                out["consistency_rating"] = {"label": "Nivel de consistencia",
                                             "value": str(v["rating"]).capitalize(), "unit": ""}
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            label, unit, dec = SUMMARY_LABELS.get(k, (k.replace("_", " ").capitalize(), "", 2))
            out[k] = {"label": label, "value": v, "unit": unit, "decimals": dec}
    return out


class ApiError(Exception):
    def __init__(self, status, msg):
        super().__init__(msg)
        self.status = status


class JumpApp:
    def __init__(self, db_path, demo=False):
        self.db = dbmod.DB(db_path)
        self.lock = threading.RLock()
        self.clients = []
        self.mat_state = {"connected": False, "device": None, "simulated": demo}
        self.live_contact = False
        self.active_session = None
        self.capturing = False
        self.pending_takeoff = None
        self.channels_active = {}    # sector -> pisado ahora (señal cruda, sin filtrar)
        self.chan_edges = []         # [(t, sector, pisado)] recientes, para juzgar la calidad del salto
        self.contact_cuts = []       # [(t_off, t_on)] recientes: el contacto filtrado se cortó
        self.contact_off_t = None
        self.channels_seen = {}      # sector -> veces que se pisó desde el último reinicio
        self.demo = demo
        self.base_url = None
        self.mat = None
        # Secreto aleatorio por ejecución: solo la ventana de la app (y el generador de PDF) lo
        # reciben. Sin él, el servidor local no responde a nadie más en el equipo.
        self.token = secrets.token_urlsafe(32)

    # ------------------------------------------------------------ alfombra
    def start_mat(self):
        import mat
        if self.demo:
            self.mat = mat.SimulatedMat(self.on_mat_event, emit_channels=True)
        elif IS_WINDOWS:
            import mat_win
            self.mat = mat_win.WinMatReader(self.on_mat_event, emit_channels=True)
        elif IS_MAC:
            import mat_mac
            self.mat = mat_mac.MacMatReader(self.on_mat_event, emit_channels=True)
        else:
            self.mat = mat.MatReader(self.on_mat_event, emit_channels=True)
        self.mat.start()

    def on_mat_event(self, ev):
        try:
            self._on_mat_event(ev)
        except Exception:
            traceback.print_exc()

    def _on_mat_event(self, ev):
        typ = ev.get("type")
        with self.lock:
            if typ == "status":
                self.mat_state["connected"] = bool(ev.get("connected"))
                self.mat_state["device"] = ev.get("device")
                self.broadcast("status", self.mat_state)
            elif typ == "channel":
                ch, on = ev["channel"], bool(ev["on"])
                self.channels_active[ch] = on
                if on:
                    self.channels_seen[ch] = self.channels_seen.get(ch, 0) + 1
                else:
                    self.channels_seen.setdefault(ch, 0)
                if ev.get("t") is not None:
                    self.chan_edges.append((float(ev["t"]), ch, on))
                    self._trim_history(float(ev["t"]))
                self.broadcast("channel", {"channel": ch, "on": on, "t": ev.get("t"),
                                           "count": self.channels_seen[ch]})
            elif typ == "contact":
                self.live_contact = bool(ev.get("on"))
                if ev.get("t") is not None:
                    t = float(ev["t"])
                    if not self.live_contact:
                        self.contact_off_t = t
                    elif self.contact_off_t is not None:
                        self.contact_cuts.append((self.contact_off_t, t))
                        self.contact_off_t = None
                        self._trim_history(t)
                self.broadcast("contact", {"on": self.live_contact, "t": ev.get("t")})
            elif typ == "takeoff":
                self.pending_takeoff = ev
                self.broadcast("takeoff", ev)
            elif typ == "landing":
                self.broadcast("landing", ev)
                tk, self.pending_takeoff = self.pending_takeoff, None
                if self.capturing and self.active_session:
                    self.record_jump(ev, tk)

    def _trim_history(self, now):
        keep = now - 3 * QUALITY_WINDOW_S
        if self.chan_edges and self.chan_edges[0][0] < keep:
            self.chan_edges = [e for e in self.chan_edges if e[0] >= keep]
        if self.contact_cuts and self.contact_cuts[0][1] < keep:
            self.contact_cuts = [c for c in self.contact_cuts if c[1] >= keep]

    def doubtful_reason(self, t_off, t_land, since):
        """Motivo por el que la medición de este salto es dudosa, o None si se ve limpia.

        since: aterrizaje del último salto válido (los cortes anteriores no cuentan)."""
        e = QUALITY_EDGE_S
        tko = {ch for t, ch, on in self.chan_edges if not on and t_off - e <= t <= t_off + 0.1}
        lnd = {ch for t, ch, on in self.chan_edges if on and t_land - 0.01 <= t <= t_land + e}
        lo = t_off - QUALITY_WINDOW_S if since is None else max(t_off - QUALITY_WINDOW_S, since)
        cuts = [c for c in self.contact_cuts
                if lo < c[1] <= t_off + 1e-6 and abs(c[0] - t_off) > 1e-6 and c[1] - c[0] <= QUALITY_MAX_CUT_S]
        if tko and lnd and not tko & lnd:
            return ("Medición dudosa: despegó en un sector de la alfombra y cayó en otro (probable cambio de "
                    "apoyo, no un salto). Si fue un salto real, inclúyelo con el ojo.")
        if cuts and len(tko) <= 1:
            n = len(cuts)
            return (f"Medición dudosa: la alfombra se cortó {n} {'vez' if n == 1 else 'veces'} justo antes del salto "
                    "y el despegue lo marcó un solo sector; el vuelo puede salir inflado. Pon los pies sobre la "
                    "unión de dos sectores y repítelo. Si fue bueno, inclúyelo con el ojo.")
        return None

    def record_jump(self, landing, takeoff):
        sid = self.active_session
        s = self.db.session_row(sid)
        if not s or s["closed"]:
            return
        test = science.TESTS.get(s["test_id"], {})
        flight = float(landing["flight_ms"])
        if not (HARD_MIN_FLIGHT_MS <= flight <= HARD_MAX_FLIGHT_MS):
            reason = ("Vuelo demasiado corto: rebote eléctrico, no un salto" if flight < HARD_MIN_FLIGHT_MS else
                      f"Vuelo imposible ({flight:.0f} ms = más de 85 cm): probablemente el atleta quedó "
                      "parado en una zona de la alfombra sin sensor")
            self.broadcast("jump_rejected", {"flight_ms": flight, "reason": reason})
            return
        contact = None
        if takeoff and test.get("uses_contact") and takeoff.get("contact_from_landing"):
            contact = float(takeoff["contact_ms"])
        prev = [j for j in self.db.jumps(sid) if not j["excluded"]]
        try:
            ok, reason = science.validate_jump(s["test_id"], flight, contact, prev)
        except Exception:
            traceback.print_exc()
            ok, reason = True, None
        # El DJ despega justo después de caer del cajón: ese contacto corto es el test, no un rebote.
        if (ok and test.get("mode") == "single" and s["test_id"] != "free" and not test.get("uses_contact") and takeoff
                and takeoff.get("contact_from_landing") and float(takeoff.get("contact_ms") or 0) < MIN_STANCE_MS):
            ok, reason = False, (f"No partió desde posición quieta (despegó {takeoff['contact_ms']:.0f} ms después de "
                                 f"aterrizar): rebote, doble salto o reacomodo. Puedes incluirlo con el ojo.")
        if (ok and test.get("mode") == "single" and s["test_id"] != "free" and flight < MIN_MAX_EFFORT_FLIGHT_MS):
            ok, reason = False, (f"Vuelo de {flight:.0f} ms (menos de 8 cm): demasiado bajo para un intento máximo, "
                                 "probablemente un paso o reacomodo de pies. Inclúyelo con el ojo si fue un salto real.")
        t0 = takeoff["t"] if takeoff else landing.get("takeoff_t")
        title = None
        if ok and test.get("mode") == "single" and s["test_id"] != "free" and t0 is not None and landing.get("t"):
            since = None
            if prev:
                lp = prev[-1]
                if lp.get("t_takeoff") is not None:
                    since = float(lp["t_takeoff"]) + float(lp["flight_ms"]) / 1000.0
            why = self.doubtful_reason(float(t0), float(landing["t"]), since)
            if why:
                ok, reason, title = False, why, "Medición dudosa"
        metrics = self.compute(s, flight, contact)
        j = self.db.add_jump(sid, t0, flight, contact, metrics, excluded=not ok, reason=reason)
        self.broadcast("jump", j)
        if not ok:
            self.broadcast("jump_rejected", {"flight_ms": flight, "reason": reason, "jump_id": j["id"],
                                             "title": title or "Salto excluido"})
        self.broadcast("session", self.session_full(sid))

    def compute(self, s, flight, contact):
        try:
            return science.compute_jump(s["test_id"], flight, contact, s["body_mass"], s["extra_mass"] or 0.0,
                                        s["drop_height_cm"])
        except Exception:
            traceback.print_exc()
            return {"height_cm": round(9.81 * (flight / 1000) ** 2 / 8 * 100, 1)}

    def simulate(self, flight_ms, contact_ms=None):
        t = time.time()
        if contact_ms:
            self._on_mat_event({"type": "contact", "on": True, "t": t - contact_ms / 1000})
        self._on_mat_event({"type": "takeoff", "t": t, "contact_ms": contact_ms or 1500.0,
                            "contact_from_landing": bool(contact_ms)})
        self._on_mat_event({"type": "contact", "on": False, "t": t})
        t2 = t + flight_ms / 1000
        self._on_mat_event({"type": "landing", "t": t2, "flight_ms": float(flight_ms), "takeoff_t": t})
        self._on_mat_event({"type": "contact", "on": True, "t": t2})

    # ------------------------------------------------------------ SSE
    def broadcast(self, event, data):
        msg = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()
        for q in list(self.clients):
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass

    # ------------------------------------------------------------ sesiones
    def best_jump(self, jumps, test_id):
        test = science.TESTS.get(test_id, {})
        key = test.get("primary_metric", "height_cm")
        hib = science.METRICS.get(key, {}).get("higher_is_better", True)
        valid = [j for j in jumps if not j["excluded"] and j["metrics"].get(key) is not None]
        if not valid:
            return None
        return (max if hib else min)(valid, key=lambda j: j["metrics"][key])

    def session_full(self, sid, with_jumps=True):
        s = self.db.session_row(sid)
        if not s:
            raise ApiError(404, "Sesión no encontrada")
        jumps = self.db.jumps(sid)
        try:
            s["stats"] = science.session_stats(jumps, s["test_id"])
        except Exception:
            traceback.print_exc()
            s["stats"] = {}
        try:
            s["summary_raw"] = science.session_summary(jumps, s["test_id"])
        except Exception:
            traceback.print_exc()
            s["summary_raw"] = {}
        s["summary"] = summary_display(s["summary_raw"])
        b = self.best_jump(jumps, s["test_id"])
        s["best_jump_id"] = b["id"] if b else None
        s["best"] = b["metrics"] if b else None
        s["n_jumps"] = len([j for j in jumps if not j["excluded"]])
        s["jumps"] = jumps if with_jumps else None
        if not with_jumps:
            del s["jumps"]
        return s

    def state(self):
        with self.lock:
            sess = self.session_full(self.active_session) if self.active_session else None
            return {"mat": dict(self.mat_state), "live": {"contact": self.live_contact},
                    "session": sess, "capturing": self.capturing}

    def history(self, aid, test_id, metric):
        out = []
        for s in self.db.sessions_for(aid, test_id):
            vals = [j["metrics"].get(metric) for j in self.db.jumps(s["id"]) if not j["excluded"]]
            vals = [v for v in vals if v is not None]
            if not vals:
                continue
            n = len(vals)
            mean = sum(vals) / n
            sd = (sum((v - mean) ** 2 for v in vals) / (n - 1)) ** 0.5 if n > 1 else 0.0
            hib = science.METRICS.get(metric, {}).get("higher_is_better", True)
            out.append({"session_id": s["id"], "date": s["created_at"], "best": max(vals) if hib else min(vals),
                        "mean": mean, "sd": sd, "n": n})
        return out

    def indices(self, aid, days=30):
        since = (datetime.now().astimezone() - timedelta(days=days)).isoformat()
        best_by_test = {}
        for s in self.db.sessions_for(aid):
            if s["created_at"] < since:
                continue
            b = self.best_jump(self.db.jumps(s["id"]), s["test_id"])
            if not b:
                continue
            key = science.TESTS.get(s["test_id"], {}).get("primary_metric", "height_cm")
            cur = best_by_test.get(s["test_id"])
            if cur is None or (b["metrics"].get(key) or 0) > (cur.get(key) or 0):
                best_by_test[s["test_id"]] = b["metrics"]
        try:
            return science.comparative_indices(best_by_test)
        except Exception:
            traceback.print_exc()
            return []

    # ------------------------------------------------------------ grupos
    def group(self, ids, test_id, metric, days=0):
        """Compara atletas: un valor por atleta (su mejor marca del período) + estadística grupal."""
        if test_id not in science.TESTS:
            raise ApiError(400, "Test desconocido")
        metric = metric or science.TESTS[test_id].get("primary_metric", "height_cm")
        hib = science.METRICS.get(metric, {}).get("higher_is_better", True)
        since = (datetime.now().astimezone() - timedelta(days=days)).isoformat() if days else ""
        rows = []
        for aid in ids:
            a = self.db.athlete(aid)
            if not a:
                continue
            hist = [h for h in self.history(aid, test_id, metric) if h["date"] >= since]
            row = {"athlete_id": aid, "name": a["name"], "sex": a.get("sex"), "sport": a.get("sport"),
                   "birth_date": a.get("birth_date"), "body_mass": a.get("body_mass"),
                   "n_sessions": len(hist), "best": None, "mean_best": None, "first": None, "last": None,
                   "first_date": None, "last_date": None, "change_pct": None,
                   "indices": {x["id"]: {"name": x["name"], "value": x["value"], "unit": x["unit"], "rating": x["rating"]}
                               for x in self.indices(aid, days or 36500)}}
            if hist:
                bests = [h["best"] for h in hist]
                row.update(best=max(bests) if hib else min(bests), mean_best=sum(bests) / len(bests),
                           first=hist[0]["best"], last=hist[-1]["best"],
                           first_date=hist[0]["date"], last_date=hist[-1]["date"])
                if len(hist) > 1 and row["first"]:
                    row["change_pct"] = (row["last"] - row["first"]) / row["first"] * 100.0
            rows.append(row)
        st = science.group_stats([r["best"] for r in rows], hib)
        if st:
            for r, z, p in zip(rows, st.pop("z"), st.pop("pct_of_mean")):
                r["z"], r["pct_of_mean"] = z, p
        ranked = sorted([r for r in rows if r["best"] is not None], key=lambda r: r["best"], reverse=hib is not False)
        for i, r in enumerate(ranked, 1):
            r["rank"] = i
        return {"test_id": test_id, "metric": metric, "days": days, "higher_is_better": hib,
                "stats": st, "athletes": ranked + [r for r in rows if r["best"] is None],
                "swc_reference": "Hopkins WG, Marshall SW, Batterham AM, Hanin J. Med Sci Sports Exerc 2009;41(1):3-13, doi:10.1249/MSS.0b013e31818cb278 "
                                 "(menor diferencia importante = 0,2 × DE entre atletas)."}

    def group_all(self, ids, days=0):
        """Perfil multitest: mejor marca (métrica principal) de cada atleta en cada test, z por test y z global."""
        since = (datetime.now().astimezone() - timedelta(days=days)).isoformat() if days else ""
        tests = [t for t in science.TESTS if t != "free"]
        athletes = [a for a in (self.db.athlete(i) for i in ids) if a]
        cols, out = [], []
        for t in tests:
            pm = science.TESTS[t].get("primary_metric", "height_cm")
            hib = science.METRICS.get(pm, {}).get("higher_is_better", True)
            vals = []
            for a in athletes:
                bests = [h["best"] for h in self.history(a["id"], t, pm) if h["date"] >= since]
                vals.append((max(bests) if hib else min(bests)) if bests else None)
            st = science.group_stats(vals, hib)
            if not st:
                continue                                   # nadie hizo este test en el período
            zs = st.pop("z"); st.pop("pct_of_mean")
            cols.append({"test_id": t, "metric": pm, "higher_is_better": hib, "stats": st, "values": vals, "z": zs})
        for i, a in enumerate(athletes):
            cells = {c["test_id"]: {"value": c["values"][i], "z": c["z"][i]} for c in cols if c["values"][i] is not None}
            zs = [c["z"] for c in cells.values() if c["z"] is not None]
            out.append({"athlete_id": a["id"], "name": a["name"], "sex": a.get("sex"), "sport": a.get("sport"),
                        "birth_date": a.get("birth_date"), "cells": cells, "n_tests": len(cells),
                        "z_global": sum(zs) / len(zs) if zs else None})
        ranked = sorted([r for r in out if r["z_global"] is not None], key=lambda r: r["z_global"], reverse=True)
        for i, r in enumerate(ranked, 1):
            r["rank"] = i
        for c in cols:
            del c["values"], c["z"]
        return {"test_id": "all", "days": days, "tests": cols,
                "athletes": ranked + [r for r in out if r["z_global"] is None],
                "swc_reference": "Hopkins WG, Marshall SW, Batterham AM, Hanin J. Med Sci Sports Exerc 2009;41(1):3-13, "
                                 "doi:10.1249/MSS.0b013e31818cb278 (menor diferencia importante = 0,2 × DE entre atletas)."}

    # ------------------------------------------------------------ exportar
    def export_rows(self, sid):
        s = self.session_full(sid)
        keys = science.TESTS.get(s["test_id"], {}).get("metrics") or sorted(
            {k for j in s["jumps"] for k in j["metrics"]})
        head = ["Salto", "Válido"] + [
            f"{science.METRICS.get(k, {}).get('label', k)} ({science.METRICS.get(k, {}).get('unit', '')})".replace(" ()", "")
            for k in keys]
        rows = [[j["idx"], "no" if j["excluded"] else "sí"] + [j["metrics"].get(k) for k in keys] for j in s["jumps"]]
        title = f"{s['athlete_name']} — {science.TESTS.get(s['test_id'], {}).get('name', s['test_id'])} — {s['created_at'][:16].replace('T', ' ')}"
        return s, title, head, rows

    def export_csv(self, sid):
        s, title, head, rows = self.export_rows(sid)
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["'" + title if title[:1] in "=+-@\t\r" else title])
        w.writerow(head)
        for r in rows:
            w.writerow([str(v).replace(".", ",") if isinstance(v, float) else v for v in r])
        return s, "﻿" + buf.getvalue()

    def export_xlsx(self, sid):
        s, title, head, rows = self.export_rows(sid)
        return s, make_xlsx([[title], [], head] + rows)

    def export_name(self, s, ext):
        return f"{safe_name(s['athlete_name'])}_{s['test_id']}_{s['created_at'][:10]}_s{s['id']}.{ext}"

    # ------------------------------------------------------------ PDF
    def make_report(self, query, name):
        out = output_dir() / name
        url = f"{self.base_url}/report.html?{query}&k={self.token}"
        self.render_pdf(url, out)
        open_file(out)
        return {"path": str(out)}

    @staticmethod
    def render_pdf(url, out):
        if IS_WINDOWS or IS_MAC:
            try:
                platform_module().print_pdf(url, out)
            except Exception as e:
                raise ApiError(500, f"No se pudo generar el PDF: {e}")
            return
        r = subprocess.run([sys.executable, str(ROOT / "report.py"), url, str(out)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0 or not out.exists():
            raise ApiError(500, "No se pudo generar el PDF: " + (r.stderr.strip().splitlines() or ["error"])[-1])


def make_xlsx(rows):
    """Escribe un .xlsx mínimo (una hoja) sin dependencias."""
    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s
    xml_rows = []
    for ri, row in enumerate(rows, 1):
        cells = []
        for ci, v in enumerate(row):
            ref = f"{col(ci)}{ri}"
            if v is None or v == "":
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append(f'<c r="{ref}"><v>{v}</v></c>')
            else:
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>')
        xml_rows.append(f'<row r="{ri}">{"".join(cells)}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<sheetData>{"".join(xml_rows)}</sheetData></worksheet>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets><sheet name="Saltos" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '</Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


# ================================================================ HTTP

ROUTES = []


def route(method, pattern):
    rx = re.compile("^" + pattern + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn))
        return fn
    return deco


def num(v, field, required=False, minimum=None):
    if v in (None, ""):
        if required:
            raise ApiError(400, f"Falta el campo «{field}»")
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ApiError(400, f"«{field}» debe ser un número")
    if minimum is not None and v < minimum:
        raise ApiError(400, f"«{field}» debe ser mayor o igual a {minimum}")
    return v


@route("GET", "/api/meta")
def r_meta(app, h, body, q):
    return {"tests": science.TESTS, "metrics": science.METRICS, "app": {"name": APP_NAME, "version": APP_VERSION, "author": AUTHOR}}


@route("GET", "/api/state")
def r_state(app, h, body, q):
    return app.state()


@route("GET", "/api/mat/channels")
def r_mat_channels(app, h, body, q):
    with app.lock:
        return {"active": sorted(c for c, on in app.channels_active.items() if on),
                "seen": dict(sorted(app.channels_seen.items())), "contact": app.live_contact,
                "mat": dict(app.mat_state)}


@route("POST", "/api/mat/channels/reset")
def r_mat_channels_reset(app, h, body, q):
    with app.lock:
        app.channels_seen = {c: 0 for c, on in app.channels_active.items() if on}
    return {"ok": True}


@route("GET", "/api/athletes")
def r_athletes(app, h, body, q):
    last = {r["athlete_id"]: r["last"] for r in app.db._q(
        "SELECT athlete_id, MAX(created_at) AS last FROM sessions GROUP BY athlete_id")}
    return [dict(a, last_session=last.get(a["id"])) for a in app.db.athletes()]


@route("POST", "/api/athletes")
def r_athlete_new(app, h, body, q):
    if not (body.get("name") or "").strip():
        raise ApiError(400, "El atleta necesita un nombre")
    body["name"] = body["name"].strip()
    for k in ("body_mass", "height_cm"):
        body[k] = num(body.get(k), k, minimum=0)
    return app.db.create_athlete(body)


def athlete_or_404(app, aid):
    a = app.db.athlete(int(aid))
    if not a:
        raise ApiError(404, "Atleta no encontrado")
    return a


@route("GET", r"/api/athletes/(\d+)")
def r_athlete(app, h, body, q, aid):
    return athlete_or_404(app, aid)


@route("PUT", r"/api/athletes/(\d+)")
def r_athlete_put(app, h, body, q, aid):
    athlete_or_404(app, aid)
    for k in ("body_mass", "height_cm"):
        if k in body:
            body[k] = num(body[k], k, minimum=0)
    if "name" in body and not (body["name"] or "").strip():
        raise ApiError(400, "El atleta necesita un nombre")
    return app.db.update_athlete(int(aid), body)


@route("DELETE", r"/api/athletes/(\d+)")
def r_athlete_del(app, h, body, q, aid):
    athlete_or_404(app, aid)
    with app.lock:
        s = app.db.session_row(app.active_session) if app.active_session else None
        if s and s["athlete_id"] == int(aid):
            app.active_session, app.capturing = None, False
    app.db.delete_athlete(int(aid))
    return {"ok": True}


@route("GET", r"/api/athletes/(\d+)/sessions")
def r_athlete_sessions(app, h, body, q, aid):
    athlete_or_404(app, aid)
    return [app.session_full(s["id"], with_jumps=False) for s in reversed(app.db.sessions_for(int(aid)))]


@route("GET", r"/api/athletes/(\d+)/history")
def r_history(app, h, body, q, aid):
    athlete_or_404(app, aid)
    test = q.get("test", ["cmj"])[0]
    metric = q.get("metric", [science.TESTS.get(test, {}).get("primary_metric", "height_cm")])[0]
    return app.history(int(aid), test, metric)


@route("GET", r"/api/athletes/(\d+)/indices")
def r_indices(app, h, body, q, aid):
    athlete_or_404(app, aid)
    return app.indices(int(aid), int(q.get("days", ["30"])[0]))


@route("POST", r"/api/athletes/(\d+)/report")
def r_athlete_report(app, h, body, q, aid):
    a = athlete_or_404(app, aid)
    name = f"Historial_{safe_name(a['name'])}_{datetime.now():%Y-%m-%d_%H%M}.pdf"
    return app.make_report(f"athlete={int(aid)}", name)


def group_args(src):
    get = (lambda k: (src.get(k) or [""])[0]) if all(isinstance(v, list) for v in src.values()) else src.get
    raw = get("ids") or []
    ids = [int(x) for x in (raw.split(",") if isinstance(raw, str) else raw) if str(x).strip().isdigit()][:200]
    if not ids:
        raise ApiError(400, "Elige al menos un atleta")
    try:
        days = max(0, int(get("days") or 0))
    except ValueError:
        raise ApiError(400, "Período inválido")
    metric = get("metric") or None
    if metric and metric not in science.METRICS:
        raise ApiError(400, "Métrica desconocida")
    return ids, get("test") or "cmj", metric, days


@route("GET", "/api/group")
def r_group(app, h, body, q):
    ids, test, metric, days = group_args(q)
    return app.group_all(ids, days) if test == "all" else app.group(ids, test, metric, days)


@route("POST", "/api/group/report")
def r_group_report(app, h, body, q):
    ids, test, metric, days = group_args(body)
    if test == "all":
        g = app.group_all(ids, days)
        if not g["tests"]:
            raise ApiError(400, "Ninguno de los atletas elegidos tiene sesiones en el período")
    else:
        app.group(ids, test, metric, days)   # valida antes de lanzar el PDF
    query = urlencode({"group": ",".join(map(str, ids)), "test": test, "metric": metric or "", "days": days})
    name = f"Grupal_{('Multitest' if test == 'all' else safe_name(science.TESTS[test].get('short', test)))}_{datetime.now():%Y-%m-%d_%H%M}.pdf"
    return app.make_report(query, name)


@route("POST", "/api/sessions")
def r_session_new(app, h, body, q):
    athlete_or_404(app, body.get("athlete_id") or 0)
    if body.get("test_id") not in science.TESTS:
        raise ApiError(400, "Test desconocido")
    body["body_mass"] = num(body.get("body_mass"), "Masa corporal", required=True, minimum=20)
    body["extra_mass"] = num(body.get("extra_mass"), "Masa extra", minimum=0) or 0.0
    body["drop_height_cm"] = num(body.get("drop_height_cm"), "Altura de caída", minimum=0)
    if science.TESTS[body["test_id"]].get("needs_drop_height") and not body["drop_height_cm"]:
        raise ApiError(400, "Este test necesita la altura del cajón (cm)")
    with app.lock:
        if app.active_session:
            app.db.close_session(app.active_session)
        sid = app.db.create_session(body)
        app.active_session, app.capturing = sid, False
        s = app.session_full(sid)
        app.broadcast("session", s)
    return s


@route("GET", r"/api/sessions/(\d+)")
def r_session(app, h, body, q, sid):
    return app.session_full(int(sid))


@route("POST", r"/api/sessions/(\d+)/capture")
def r_capture(app, h, body, q, sid):
    sid = int(sid)
    with app.lock:
        s = app.session_full(sid)
        if s["closed"]:
            raise ApiError(409, "La sesión ya está terminada")
        app.active_session = sid
        app.capturing = bool(body.get("on"))
        app.pending_takeoff = None
        if app.capturing:   # lo que pasó antes de iniciar o reanudar no cuenta para la calidad del salto
            app.chan_edges, app.contact_cuts = [], []
        app.broadcast("session", s)
        return app.state()


@route("POST", r"/api/sessions/(\d+)/close")
def r_close(app, h, body, q, sid):
    sid = int(sid)
    with app.lock:
        app.db.close_session(sid)
        if app.active_session == sid:
            app.active_session, app.capturing = None, False
        s = app.session_full(sid)
        app.broadcast("session", s)
        return s


@route("DELETE", r"/api/sessions/(\d+)")
def r_session_del(app, h, body, q, sid):
    sid = int(sid)
    with app.lock:
        if app.active_session == sid:
            app.active_session, app.capturing = None, False
        app.db.delete_session(sid)
    return {"ok": True}


@route("POST", r"/api/sessions/(\d+)/report")
def r_session_report(app, h, body, q, sid):
    s = app.session_full(int(sid), with_jumps=False)
    return app.make_report(f"session={s['id']}", app.export_name(s, "pdf"))


@route("GET", r"/api/sessions/(\d+)/export\.csv")
def r_csv(app, h, body, q, sid):
    s, text = app.export_csv(int(sid))
    return ("text/csv; charset=utf-8", text.encode("utf-8"), app.export_name(s, "csv"))


@route("GET", r"/api/sessions/(\d+)/export\.xlsx")
def r_xlsx(app, h, body, q, sid):
    s, data = app.export_xlsx(int(sid))
    return ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", data, app.export_name(s, "xlsx"))


def jump_or_404(app, jid):
    j = app.db.jump(int(jid))
    if not j:
        raise ApiError(404, "Salto no encontrado")
    return j


@route("PATCH", r"/api/jumps/(\d+)")
def r_jump_patch(app, h, body, q, jid):
    j = jump_or_404(app, jid)
    j = app.db.set_excluded(j["id"], bool(body.get("excluded")), "Excluido por el evaluador")
    app.broadcast("session", app.session_full(j["session_id"]))
    return j


@route("DELETE", r"/api/jumps/(\d+)")
def r_jump_del(app, h, body, q, jid):
    j = jump_or_404(app, jid)
    app.db.delete_jump(j["id"])
    app.broadcast("session", app.session_full(j["session_id"]))
    return {"ok": True}


@route("POST", "/api/jumps/restore")
def r_jump_restore(app, h, body, q):
    """Deshacer un borrado: recibe el salto tal como lo entregó la API antes de borrarlo."""
    try:
        jid, sid, idx = int(body["id"]), int(body["session_id"]), int(body["idx"])
        flight = float(body["flight_ms"])
    except (KeyError, TypeError, ValueError):
        raise ApiError(400, "Salto inválido")
    if not app.db.session_row(sid):
        raise ApiError(404, "Sesión no encontrada")
    if app.db.jump(jid):
        raise ApiError(409, "El salto ya existe")
    metrics = body.get("metrics") if isinstance(body.get("metrics"), dict) else {}
    contact = body.get("contact_ms")
    t0 = body.get("t_takeoff")
    j = app.db.restore_jump({
        "id": jid, "session_id": sid, "idx": idx, "flight_ms": flight,
        "contact_ms": None if contact is None else float(contact),
        "t_takeoff": None if t0 is None else float(t0),
        "excluded": bool(body.get("excluded")),
        "exclusion_reason": body.get("exclusion_reason") if body.get("excluded") else None,
        "metrics": metrics,
    })
    app.broadcast("session", app.session_full(sid))
    return j


@route("POST", "/api/simulate")
def r_simulate(app, h, body, q):
    if not app.demo:
        raise ApiError(403, "La simulación de saltos solo está disponible en modo demostración")
    flight = num(body.get("flight_ms"), "flight_ms", required=True, minimum=1)
    contact = num(body.get("contact_ms"), "contact_ms", minimum=1)
    if app.demo and app.mat is not None and hasattr(app.mat, "inject_jump"):
        app.mat.inject_jump(flight, contact)      # pasa por el mismo detector que la alfombra real
    else:
        app.simulate(flight, contact)
    return {"ok": True}


class Handler(BaseHTTPRequestHandler):
    server_version = "CyberJump/" + APP_VERSION
    app: JumpApp = None

    def log_message(self, fmt, *args):
        if "--verbose" in sys.argv:
            super().log_message(fmt, *args)

    def send_json(self, status, obj):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def end_headers(self):
        # Nadie puede incrustar la app en un iframe ajeno (clickjacking); la vista previa
        # del reporte sí se incrusta desde la propia app.
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def cookie_name(self):
        return f"jc_{self.server.server_address[1]}"

    def authed(self):
        """True si la petición trae el secreto de esta ejecución (cookie o cabecera X-Jump-Token)."""
        tok = self.app.token
        given = self.headers.get("X-Jump-Token")
        if given is None:
            try:
                c = SimpleCookie(self.headers.get("Cookie", ""))
                given = c[self.cookie_name()].value if self.cookie_name() in c else None
            except Exception:
                given = None
        return given is not None and hmac.compare_digest(given.encode(), tok.encode())

    def login_redirect(self):
        """GET con ?k=<secreto>: guarda el secreto en una cookie y redirige a la misma URL sin él."""
        u = urlparse(self.path)
        q = parse_qs(u.query, keep_blank_values=True)
        k = (q.pop("k", [""]) or [""])[0]
        if not k or not hmac.compare_digest(k.encode(), self.app.token.encode()):
            return False
        rest = urlencode(q, doseq=True)
        self.send_response(303)
        self.send_header("Set-Cookie", f"{self.cookie_name()}={k}; Path=/; HttpOnly; SameSite=Strict")
        self.send_header("Location", u.path + (f"?{rest}" if rest else ""))
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return True

    def allowed(self, method):
        """Defensa del servidor local frente a páginas web ajenas abiertas en cualquier navegador.

        - Host debe ser 127.0.0.1/localhost con nuestro puerto: bloquea el «DNS rebinding»
          (un dominio externo que pasa a apuntar a 127.0.0.1 para leer los datos de los atletas).
        - En peticiones que modifican datos, el Origin (si viene) debe ser el de la propia app y el
          cuerpo debe ser JSON: un formulario o fetch «simple» desde otro sitio no puede crear ni
          cambiar nada.
        """
        port = self.server.server_address[1]
        if self.headers.get("Host", "") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return False
        if method != "GET":
            origin = self.headers.get("Origin")
            if origin is not None and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
                return False
            if int(self.headers.get("Content-Length") or 0) and \
                    self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
                return False
        return True

    def handle_api(self, method):
        if not self.allowed(method) or not self.authed():
            return self.send_json(403, {"error": "Petición rechazada"})
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if method == "GET" and u.path == "/api/events":
            return self.sse()
        body = {}
        n = int(self.headers.get("Content-Length") or 0)
        if n:
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except json.JSONDecodeError:
                return self.send_json(400, {"error": "JSON inválido"})
        for m, rx, fn in ROUTES:
            if m != method:
                continue
            mt = rx.match(u.path)
            if not mt:
                continue
            try:
                res = fn(self.app, self, body, q, *mt.groups())
            except ApiError as e:
                return self.send_json(e.status, {"error": str(e)})
            except Exception as e:
                traceback.print_exc()
                return self.send_json(500, {"error": f"Error interno: {e}"})
            if isinstance(res, tuple):
                ctype, data, fname = res
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(fname)}")
                self.end_headers()
                self.wfile.write(data)
                return
            return self.send_json(200, res)
        self.send_json(404, {"error": "Ruta no encontrada"})

    def sse(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        q = queue.Queue(maxsize=1000)
        self.app.clients.append(q)
        try:
            self.wfile.write(b"retry: 1000\n\n")
            self.wfile.write(f"event: status\ndata: {json.dumps(self.app.mat_state)}\n\n".encode())
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=15)
                except queue.Empty:
                    msg = b": ping\n\n"
                self.wfile.write(msg)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            if q in self.app.clients:
                self.app.clients.remove(q)

    def static(self):
        if not self.allowed("GET"):
            return self.send_json(403, {"error": "Petición rechazada"})
        if self.login_redirect():
            return
        if not self.authed():
            return self.send_json(403, {"error": "Abre CYBER-JUMP desde su acceso en el menú de aplicaciones."})
        path = urlparse(self.path).path
        if path == "/":
            path = "/index.html"
        f = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() not in f.parents or not f.is_file():
            return self.send_json(404, {"error": "No encontrado"})
        data = f.read_bytes()
        ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript",):
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/api/"):
            return self.handle_api("GET")
        self.static()

    def do_POST(self):
        self.handle_api("POST")

    def do_PUT(self):
        self.handle_api("PUT")

    def do_PATCH(self):
        self.handle_api("PATCH")

    def do_DELETE(self):
        self.handle_api("DELETE")


mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


def start_server(port=0, demo=False, db_path=None, with_mat=True):
    """Arranca el servidor en un hilo y devuelve (JumpApp, httpd)."""
    app = JumpApp(db_path or str(data_dir() / ("demo.db" if demo else "jump.db")), demo=demo)
    if demo and not db_path and not app.db.athletes():
        import demo_seed
        demo_seed.seed(app.db)
    handler = type("H", (Handler,), {"app": app})
    httpd = ThreadingHTTPServer(("127.0.0.1", port), handler)
    httpd.daemon_threads = True
    app.base_url = f"http://127.0.0.1:{httpd.server_address[1]}"
    threading.Thread(target=httpd.serve_forever, daemon=True, name="http").start()
    if with_mat:
        app.start_mat()
    return app, httpd


def main():
    ap = argparse.ArgumentParser(description="Servidor CYBER-JUMP")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--demo", action="store_true", help="alfombra simulada")
    ap.add_argument("--db", default=None)
    ap.add_argument("--verbose", action="store_true")
    a = ap.parse_args()
    app, httpd = start_server(a.port, a.demo, a.db)
    print(f"{APP_NAME} en {app.base_url}/?k={app.token}", flush=True)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
