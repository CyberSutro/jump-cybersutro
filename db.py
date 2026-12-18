# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Luis Salinas — CYBER-JUMP
"""Almacenamiento SQLite de CYBER-JUMP (atletas, sesiones, saltos)."""
import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS athletes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    birth_date TEXT, sex TEXT, sport TEXT,
    body_mass REAL, height_cm REAL, notes TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    athlete_id INTEGER NOT NULL REFERENCES athletes(id) ON DELETE CASCADE,
    test_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    body_mass REAL NOT NULL, extra_mass REAL NOT NULL DEFAULT 0,
    drop_height_cm REAL, notes TEXT,
    closed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS jumps (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    idx INTEGER NOT NULL,
    t_takeoff REAL,
    flight_ms REAL NOT NULL, contact_ms REAL,
    excluded INTEGER NOT NULL DEFAULT 0, exclusion_reason TEXT,
    metrics TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ix_sessions_athlete ON sessions(athlete_id, created_at);
CREATE INDEX IF NOT EXISTS ix_jumps_session ON jumps(session_id, idx);
"""

ATHLETE_FIELDS = ("name", "birth_date", "sex", "sport", "body_mass", "height_cm", "notes")


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


class DB:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.executescript(SCHEMA)

    def close(self):
        """Cierra la base (en Windows un archivo abierto no se puede borrar ni mover)."""
        with self.lock:
            self.conn.close()

    def _q(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    def _x(self, sql, args=()):
        with self.lock:
            cur = self.conn.execute(sql, args)
            self.conn.commit()
            return cur.lastrowid

    # ---- atletas
    def athletes(self):
        return self._q("SELECT * FROM athletes ORDER BY name COLLATE NOCASE")

    def athlete(self, aid):
        r = self._q("SELECT * FROM athletes WHERE id=?", (aid,))
        return r[0] if r else None

    def create_athlete(self, data):
        vals = {k: data.get(k) for k in ATHLETE_FIELDS}
        aid = self._x(
            f"INSERT INTO athletes ({','.join(ATHLETE_FIELDS)}, created_at) VALUES ({','.join('?' * len(ATHLETE_FIELDS))}, ?)",
            (*vals.values(), now_iso()))
        return self.athlete(aid)

    def update_athlete(self, aid, data):
        keys = [k for k in ATHLETE_FIELDS if k in data]
        if keys:
            self._x(f"UPDATE athletes SET {', '.join(k + '=?' for k in keys)} WHERE id=?",
                    (*[data[k] for k in keys], aid))
        return self.athlete(aid)

    def delete_athlete(self, aid):
        self._x("DELETE FROM athletes WHERE id=?", (aid,))

    # ---- sesiones
    def create_session(self, d):
        sid = self._x(
            "INSERT INTO sessions (athlete_id, test_id, created_at, body_mass, extra_mass, drop_height_cm, notes)"
            " VALUES (?,?,?,?,?,?,?)",
            (d["athlete_id"], d["test_id"], now_iso(), d["body_mass"], d.get("extra_mass") or 0,
             d.get("drop_height_cm"), d.get("notes")))
        return sid

    def session_row(self, sid):
        r = self._q("SELECT s.*, a.name AS athlete_name FROM sessions s JOIN athletes a ON a.id=s.athlete_id"
                    " WHERE s.id=?", (sid,))
        if not r:
            return None
        r[0]["closed"] = bool(r[0]["closed"])
        return r[0]

    def sessions_for(self, aid, test_id=None):
        sql = ("SELECT s.*, a.name AS athlete_name FROM sessions s JOIN athletes a ON a.id=s.athlete_id"
               " WHERE s.athlete_id=?")
        args = [aid]
        if test_id:
            sql += " AND s.test_id=?"
            args.append(test_id)
        rows = self._q(sql + " ORDER BY s.created_at", args)
        for r in rows:
            r["closed"] = bool(r["closed"])
        return rows

    def close_session(self, sid):
        self._x("UPDATE sessions SET closed=1 WHERE id=?", (sid,))

    def delete_session(self, sid):
        self._x("DELETE FROM sessions WHERE id=?", (sid,))

    # ---- saltos
    def jumps(self, sid):
        rows = self._q("SELECT * FROM jumps WHERE session_id=? ORDER BY idx", (sid,))
        for r in rows:
            r["excluded"] = bool(r["excluded"])
            r["metrics"] = json.loads(r["metrics"])
        return rows

    def jump(self, jid):
        r = self._q("SELECT * FROM jumps WHERE id=?", (jid,))
        if not r:
            return None
        r[0]["excluded"] = bool(r[0]["excluded"])
        r[0]["metrics"] = json.loads(r[0]["metrics"])
        return r[0]

    def add_jump(self, sid, t_takeoff, flight_ms, contact_ms, metrics, excluded=False, reason=None):
        with self.lock:
            idx = (self._q("SELECT COALESCE(MAX(idx),0) AS m FROM jumps WHERE session_id=?", (sid,))[0]["m"]) + 1
            jid = self._x(
                "INSERT INTO jumps (session_id, idx, t_takeoff, flight_ms, contact_ms, excluded, exclusion_reason, metrics)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (sid, idx, t_takeoff, flight_ms, contact_ms, int(excluded), reason, json.dumps(metrics)))
        return self.jump(jid)

    def set_excluded(self, jid, excluded, reason=None):
        self._x("UPDATE jumps SET excluded=?, exclusion_reason=? WHERE id=?",
                (int(excluded), reason if excluded else None, jid))
        return self.jump(jid)

    def restore_jump(self, j):
        """Vuelve a insertar un salto recién borrado (Deshacer), con su mismo id y número."""
        with self.lock:
            self._x(
                "INSERT INTO jumps (id, session_id, idx, t_takeoff, flight_ms, contact_ms, excluded, exclusion_reason, metrics)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (j["id"], j["session_id"], j["idx"], j.get("t_takeoff"), j["flight_ms"], j.get("contact_ms"),
                 int(bool(j.get("excluded"))), j.get("exclusion_reason"), json.dumps(j.get("metrics") or {})))
        return self.jump(j["id"])

    def delete_jump(self, jid):
        self._x("DELETE FROM jumps WHERE id=?", (jid,))
