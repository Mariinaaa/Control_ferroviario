import os
import sqlite3
import threading
from datetime import datetime, timezone


class HistoryStore:
    """Histórico de resúmenes de red en SQLite (línea base para detectar desviaciones)."""

    def __init__(self, path: str):
        if path != ":memory:":
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS snapshots (
                       ts TEXT NOT NULL,
                       total INTEGER NOT NULL,
                       delayed INTEGER NOT NULL,
                       delayed_pct REAL NOT NULL,
                       avg_delay REAL NOT NULL
                   )"""
            )
            self._conn.commit()

    def record(self, summary: dict) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO snapshots (ts, total, delayed, delayed_pct, avg_delay) VALUES (?, ?, ?, ?, ?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    summary["total"],
                    summary["delayed"],
                    summary["delayed_pct"],
                    summary["avg_delay"],
                ),
            )
            self._conn.commit()

    def recent_delayed_pct(self, limit: int = 50) -> list[float]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT delayed_pct FROM snapshots ORDER BY ts DESC LIMIT ?", (limit,)
            ).fetchall()
        return [r[0] for r in rows]

    def count(self) -> int:
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0]

    def close(self) -> None:
        with self._lock:
            self._conn.close()
