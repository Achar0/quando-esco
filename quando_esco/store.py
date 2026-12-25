from datetime import date, datetime
import json
import math
import os
import sqlite3
import threading
import unicodedata

from quando_esco.model import Lesson, Place


def _fold(word: str) -> str:
    decomposed = unicodedata.normalize("NFD", word.strip().lower())
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _percentile(sorted_vals: list[int], p: int) -> int:
    # Nearest-rank percentile on a non-empty sorted list.
    idx = max(0, min(len(sorted_vals) - 1, math.ceil(p / 100 * len(sorted_vals)) - 1))
    return sorted_vals[idx]


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            parent = os.path.dirname(path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            # Some servers ignore the mode at creation, so enforce 0600 with fchmod.
            fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                os.fchmod(fd, 0o600)
            finally:
                os.close(fd)

        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        with self._lock, self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS kv (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS places (
                    word TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    area TEXT NOT NULL,
                    stop_id TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS runs (
                    day TEXT NOT NULL,
                    number INTEGER NOT NULL,
                    station TEXT NOT NULL,
                    line TEXT NOT NULL,
                    dest TEXT NOT NULL,
                    planned TEXT NOT NULL,
                    delay INTEGER,
                    cancelled INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (day, number, station)
                );
                CREATE TABLE IF NOT EXISTS lessons (
                    source TEXT NOT NULL,
                    title TEXT NOT NULL,
                    start TEXT NOT NULL,
                    end TEXT NOT NULL,
                    room TEXT NOT NULL,
                    spot TEXT NOT NULL
                );
                """
            )

    def close(self) -> None:
        self._conn.close()

    def get(self, key: str, default=None):
        with self._lock:
            row = self._conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        if row is None:
            return default
        return json.loads(row[0])

    def set(self, key: str, value) -> None:
        encoded = json.dumps(value)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO kv(key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value WHERE value != excluded.value",      # the same: no write
                (key, encoded),
            )

    def remember(self, word: str, place: Place) -> None:
        key = _fold(word)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO places(word, name, lat, lon, area, stop_id) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(word) DO UPDATE SET "
                "name = excluded.name, lat = excluded.lat, lon = excluded.lon, "
                "area = excluded.area, stop_id = excluded.stop_id",
                (key, place.name, place.lat, place.lon, place.area, place.stop_id),
            )

    def recall(self, word: str) -> Place | None:
        key = _fold(word)
        with self._lock:
            row = self._conn.execute(
                "SELECT name, lat, lon, area, stop_id FROM places WHERE word = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        return Place(name=row[0], lat=row[1], lon=row[2], area=row[3], stop_id=row[4])

    def forget(self, word: str) -> None:
        key = _fold(word)
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM places WHERE word = ?", (key,))

    # source: "file" for the calendar, "hand" for what the owner wrote. A new calendar only replaces the first kind.
    def save_lessons(self, source: str, lessons: list[Lesson]) -> None:
        rows = [(source, x.title, x.start.isoformat(), x.end.isoformat(), x.room, x.spot) for x in lessons]
        with self._lock, self._conn:
            self._conn.execute("DELETE FROM lessons WHERE source = ?", (source,))
            self._conn.executemany("INSERT INTO lessons VALUES (?, ?, ?, ?, ?, ?)", rows)

    def lessons(self, source: str = "") -> list[Lesson]:
        """In order of time. The hours have different offsets in summer, so the database can't sort them."""
        with self._lock:
            rows = self._conn.execute(
                "SELECT title, start, end, room, spot FROM lessons WHERE ? IN ('', source)", (source,)
            ).fetchall()
        found = [Lesson(t, datetime.fromisoformat(a), datetime.fromisoformat(b), room, spot) for t, a, b, room, spot in rows]
        return sorted(found, key=lambda x: (x.start, x.end, x.title))

    def save_run(
        self,
        day: date,
        number: int,
        station: str,
        line: str,
        dest: str,
        planned: datetime,
        delay: int | None,
        cancelled: bool = False,
    ) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO runs(day, number, station, line, dest, planned, delay, cancelled)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(day, number, station) DO UPDATE SET
                    line = CASE excluded.line WHEN '' THEN runs.line ELSE excluded.line END,
                    dest = excluded.dest,
                    planned = excluded.planned,
                    delay = COALESCE(excluded.delay, runs.delay),
                    cancelled = MAX(runs.cancelled, excluded.cancelled)
                """,
                (
                    day.isoformat(),
                    number,
                    station,
                    line,
                    dest,
                    planned.isoformat(),
                    delay,
                    1 if cancelled else 0,
                ),
            )

    def usual(self, number: int, station: str) -> tuple[int, int] | None:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT delay FROM runs
                WHERE number = ? AND station = ? AND delay IS NOT NULL
                ORDER BY day DESC
                LIMIT 60
                """,
                (number, station),
            ).fetchall()
        if len(rows) < 10:
            return None
        # Early trains count as 0 minutes late.
        vals = sorted(max(0, row[0]) for row in rows)
        return (_percentile(vals, 25), _percentile(vals, 75))

    def summary(self, station: str, since: date) -> list[tuple[str, str, int, int, int]]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT
                    line,
                    dest,
                    COUNT(*),
                    SUM(CASE WHEN delay IS NOT NULL AND delay >= 5 THEN 1 ELSE 0 END),
                    SUM(cancelled)
                FROM runs
                WHERE station = ? AND day >= ? AND (delay IS NOT NULL OR cancelled = 1)
                GROUP BY line, dest
                ORDER BY line, dest
                """,
                (station, since.isoformat()),
            ).fetchall()
        return [(r[0], r[1], int(r[2]), int(r[3]), int(r[4])) for r in rows]
