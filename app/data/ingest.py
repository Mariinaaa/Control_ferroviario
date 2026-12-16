import logging
import threading
import time
from datetime import datetime, timezone

from app import metrics
from app.analysis.anomalies import baseline_alert, detect, summarize
from app.config import Settings
from app.data.cleaning import clean_alerts, clean_board, clean_fleet
from app.data.radar_client import RadarClient, UpstreamError
from app.data.store import HistoryStore
from app.state import NetworkState

logger = logging.getLogger(__name__)


class Ingestor:
    """Obtiene datos de RadarDeTrenes en intervalos, los limpia y actualiza el estado y el histórico."""

    def __init__(self, client: RadarClient, state: NetworkState, store: HistoryStore, settings: Settings):
        self._client = client
        self._state = state
        self._store = store
        self._s = settings
        self._health: dict[str, dict] = {}

    def _ok(self, job: str) -> None:
        metrics.INGEST_LAST_OK.labels(job).set(time.time())
        self._health[job] = {"ultimo_ok": datetime.now(timezone.utc).isoformat(), "error": None}

    def _fail(self, job: str, exc: Exception) -> None:
        metrics.INGEST_ERRORS.labels(job).inc()
        self._health.setdefault(job, {"ultimo_ok": None})["error"] = str(exc)
        logger.warning("Ingesta %s fallida: %s", job, exc)

    def health(self) -> dict:
        return {job: dict(info) for job, info in self._health.items()}

    def poll_fleet(self) -> None:
        try:
            trains = clean_fleet(self._client.fleet("ld"))
        except UpstreamError as exc:
            self._fail("fleet", exc)
            return
        summary = summarize(trains, self._s.severe_delay_min)
        anomalies = detect(trains, self._s.severe_delay_min, self._s.critical_delay_min, self._s.cluster_min)
        baseline = baseline_alert(summary["delayed_pct"], self._store.recent_delayed_pct())
        if baseline:
            anomalies.insert(0, baseline)
        self._store.record(summary)
        self._state.set_fleet(trains, summary, anomalies)
        metrics.TRAINS_IN_CIRCULATION.set(summary["total"])
        metrics.TRAINS_DELAYED.set(summary["delayed"])
        metrics.NETWORK_DELAYED_PCT.set(summary["delayed_pct"])
        metrics.ACTIVE_ANOMALIES.set(len(anomalies))
        self._ok("fleet")

    def poll_boards(self) -> None:
        boards: dict[str, list[dict]] = {}
        for code in self._s.hub_stations:
            try:
                boards[code] = clean_board(self._client.board(code))
            except UpstreamError as exc:
                self._fail(f"board:{code}", exc)
        if boards:
            self._state.set_boards(boards)
            self._ok("boards")

    def poll_alerts(self) -> None:
        try:
            alerts = clean_alerts(self._client.network_alerts())
        except UpstreamError as exc:
            self._fail("alerts", exc)
            return
        self._state.set_alerts(alerts)
        self._ok("alerts")

    def poll_once(self) -> None:
        self.poll_fleet()
        self.poll_boards()
        self.poll_alerts()

    def run_forever(self, stop: threading.Event) -> None:
        jobs = [
            ("fleet", self._s.fleet_poll_s, self.poll_fleet),
            ("boards", self._s.board_poll_s, self.poll_boards),
            ("alerts", self._s.alerts_poll_s, self.poll_alerts),
        ]
        next_run = {name: 0.0 for name, _, _ in jobs}
        while not stop.is_set():
            now = time.monotonic()
            for name, interval, job in jobs:
                if now >= next_run[name]:
                    try:
                        job()
                    except Exception as exc:  # la ingesta nunca debe caerse
                        logger.exception("Error inesperado en %s", name)
                        self._fail(name, exc)
                    next_run[name] = time.monotonic() + interval
            stop.wait(1.0)
