"""SQLite repository. All booking writes and collision checks are atomic."""

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

ROOMS = [
    {"id": "A101", "name": "Sala seminaryjna", "capacity": 12, "equipment": ["tablica"]},
    {"id": "B202", "name": "Sala projektowa", "capacity": 24, "equipment": ["projektor", "tablica"]},
    {"id": "C303", "name": "Sala konferencyjna", "capacity": 40, "equipment": ["projektor", "wideokonferencja"]},
]


class Store:
    def __init__(self, path, ttl=3600):
        self.path, self.ttl = str(path), ttl
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=NORMAL")
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, token TEXT NOT NULL, state TEXT NOT NULL,
                    updated REAL NOT NULL, mode TEXT NOT NULL, style TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL,
                    room TEXT NOT NULL, day TEXT NOT NULL, start TEXT NOT NULL, duration INTEGER NOT NULL,
                    FOREIGN KEY(session) REFERENCES sessions(id) ON DELETE CASCADE);
            """)

    @contextmanager
    def db(self):
        with self.lock:
            db = self.connection
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise

    def close(self):
        with self.lock:
            self.connection.close()

    def __del__(self):
        if hasattr(self, "connection"):
            self.connection.close()

    def create_session(self, mode="clarify", style="formal"):
        sid, token = secrets.token_urlsafe(18), secrets.token_urlsafe(32)
        with self.db() as db:
            db.execute("DELETE FROM sessions WHERE updated < ?", (time.time() - self.ttl,))
            if db.execute("SELECT count(*) FROM sessions").fetchone()[0] >= 1000:
                raise ValueError("Osiągnięto limit sesji. Spróbuj później.")
            db.execute(
                "INSERT INTO sessions VALUES (?,?,?,?,?,?)",
                (sid, hashlib.sha256(token.encode()).hexdigest(), "{}", time.time(), mode, style),
            )
        return {"id": sid, "token": token, "mode": mode, "style": style}

    def session(self, sid, token):
        with self.db() as db:
            row = db.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if not row or not secrets.compare_digest(row["token"], hashlib.sha256(token.encode()).hexdigest()):
                raise PermissionError("Nieprawidłowa sesja lub token.")
            if row["updated"] < time.time() - self.ttl:
                db.execute("DELETE FROM sessions WHERE id=?", (sid,))
                expired = True
            else:
                expired = False
        if expired:
            raise PermissionError("Sesja wygasła. Rozpocznij nową rozmowę.")
        return dict(row) | {"state": json.loads(row["state"])}

    def save_state(self, sid, state):
        with self.db() as db:
            db.execute("UPDATE sessions SET state=?,updated=? WHERE id=?", (json.dumps(state), time.time(), sid))

    def delete_session(self, sid):
        with self.db() as db:
            db.execute("DELETE FROM sessions WHERE id=?", (sid,))

    def bookings(self, sid):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM bookings WHERE session=? ORDER BY id", (sid,))]

    @staticmethod
    def overlaps(a, duration, b, other_duration):
        start = sum(int(x) * factor for x, factor in zip(a.split(":"), [60, 1]))
        other = sum(int(x) * factor for x, factor in zip(b.split(":"), [60, 1]))
        return start < other + other_duration and other < start + duration

    def available(self, slots, excluding=None):
        with self.db() as db:
            rows = db.execute("SELECT * FROM bookings WHERE room=? AND day=?", (slots["room"], slots["date"]))
            return not any(
                r["id"] != excluding and self.overlaps(slots["start"], slots["duration"], r["start"], r["duration"]) for r in rows
            )

    def execute(self, sid, action, slots):
        with self.db() as db:
            db.execute("BEGIN IMMEDIATE")
            bid = slots.get("booking_id")
            if action in ("cancel", "change"):
                row = db.execute("SELECT * FROM bookings WHERE id=? AND session=?", (bid, sid)).fetchone()
                if not row:
                    raise ValueError("Nie znaleziono rezerwacji w tej sesji.")
            if action == "cancel":
                db.execute("DELETE FROM bookings WHERE id=? AND session=?", (bid, sid))
                return bid
            rows = db.execute("SELECT * FROM bookings WHERE room=? AND day=?", (slots["room"], slots["date"]))
            if any(
                r["id"] != (bid if action == "change" else None)
                and self.overlaps(slots["start"], slots["duration"], r["start"], r["duration"])
                for r in rows
            ):
                raise ValueError("Sala jest już zajęta w tym terminie. Wybierz inny termin.")
            values = (slots["room"], slots["date"], slots["start"], slots["duration"])
            if action == "change":
                db.execute("UPDATE bookings SET room=?,day=?,start=?,duration=? WHERE id=? AND session=?", values + (bid, sid))
            else:
                bid = db.execute("INSERT INTO bookings(room,day,start,duration,session) VALUES(?,?,?,?,?)", values + (sid,)).lastrowid
            return bid
