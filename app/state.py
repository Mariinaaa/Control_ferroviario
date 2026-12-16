import threading
from datetime import datetime, timezone

from app.analysis.anomalies import detect_station_incidents
from app.config import Settings


class NetworkState:
    """Último estado conocido de la red, compartido entre el hilo de ingesta y la API."""

    def __init__(self, settings: Settings):
        self._s = settings
        self._lock = threading.RLock()
        self._trains: list[dict] = []
        self._summary: dict = {"total": 0, "delayed": 0, "delayed_pct": 0.0, "avg_delay": 0.0, "max_delay": 0}
        self._anomalies: list[dict] = []
        self._boards: dict[str, list[dict]] = {}
        self._alerts: list[dict] = []
        self._updated_at: str | None = None

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def set_fleet(self, trains: list[dict], summary: dict, anomalies: list[dict]) -> None:
        with self._lock:
            self._trains, self._summary, self._anomalies = trains, summary, anomalies
            self._updated_at = self._now()

    def set_boards(self, boards: dict[str, list[dict]]) -> None:
        with self._lock:
            self._boards = boards

    def set_alerts(self, alerts: list[dict]) -> None:
        with self._lock:
            self._alerts = alerts

    def trains(self, delayed_only: bool = False) -> list[dict]:
        with self._lock:
            trains = list(self._trains)
        if delayed_only:
            trains = [t for t in trains if t["delay"] >= self._s.severe_delay_min]
        return trains

    def summary(self) -> dict:
        with self._lock:
            return {**self._summary, "updated_at": self._updated_at}

    def anomalies(self) -> list[dict]:
        with self._lock:
            fleet, boards, alerts = list(self._anomalies), dict(self._boards), list(self._alerts)
        station = detect_station_incidents(boards, alerts, self._s.severe_delay_min, self._s.cluster_min)
        return fleet + station

    def boards(self) -> dict[str, list[dict]]:
        with self._lock:
            return {k: list(v) for k, v in self._boards.items()}

    def alerts(self) -> list[dict]:
        with self._lock:
            return list(self._alerts)

    @property
    def updated_at(self) -> str | None:
        with self._lock:
            return self._updated_at
