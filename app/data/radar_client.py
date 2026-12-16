import time

import httpx

from app import metrics


class UpstreamError(Exception):
    """Error al consultar RadarDeTrenes tras los reintentos."""


class RadarClient:
    """Cliente HTTP de RadarDeTrenes (API pública sin clave).

    La API exige un User-Agent identificable; sin él algunos endpoints devuelven 403.
    """

    def __init__(self, base_url: str, user_agent: str, timeout: float = 10.0,
                 retries: int = 2, backoff_s: float = 0.5, transport=None):
        self._http = httpx.Client(
            base_url=base_url.rstrip("/") + "/",
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            timeout=timeout,
            transport=transport,
        )
        self._retries = retries
        self._backoff = backoff_s

    def _get(self, path: str, params: dict | None = None) -> dict:
        endpoint = path.split("?")[0]
        last_exc: Exception | None = None
        for attempt in range(self._retries + 1):
            try:
                response = self._http.get(path.lstrip("/"), params=params)
                if response.status_code == 429 or response.status_code >= 500:
                    raise UpstreamError(f"HTTP {response.status_code} en {endpoint}")
                response.raise_for_status()
                metrics.UPSTREAM_REQUESTS.labels(endpoint, "ok").inc()
                return response.json()
            except httpx.HTTPStatusError as exc:
                metrics.UPSTREAM_REQUESTS.labels(endpoint, "http_error").inc()
                raise UpstreamError(f"HTTP {exc.response.status_code} en {endpoint}") from exc
            except (httpx.TransportError, UpstreamError, ValueError) as exc:
                last_exc = exc
                if attempt < self._retries:
                    time.sleep(self._backoff * (2 ** attempt))
        metrics.UPSTREAM_REQUESTS.labels(endpoint, "failed").inc()
        raise UpstreamError(f"Fallo tras {self._retries + 1} intentos en {endpoint}: {last_exc}") from last_exc

    def fleet(self, train_type: str = "ld") -> dict:
        return self._get("/fleet", {"type": train_type})

    def board(self, station_code: str) -> dict:
        return self._get(f"/stations/{station_code}/board-renfe")

    def network_alerts(self) -> dict:
        return self._get("/alerts")

    def close(self) -> None:
        self._http.close()
