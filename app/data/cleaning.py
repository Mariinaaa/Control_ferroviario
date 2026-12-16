from datetime import datetime, timezone

# Bounding box aproximada de España peninsular, Baleares y Canarias.
LAT_RANGE = (27.0, 44.5)
LON_RANGE = (-19.0, 5.0)


def fix_text(value):
    """Repara texto UTF-8 decodificado como latin-1 (p. ej. 'SebastiÃ¡n' -> 'Sebastián')."""
    if not isinstance(value, str):
        return value
    try:
        return value.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def _to_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _iso_from_ms(value) -> str | None:
    try:
        return datetime.fromtimestamp(int(value) / 1000, tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def clean_train(raw: dict) -> dict | None:
    """Normaliza un tren del feed; descarta registros sin id o con coordenadas fuera de España."""
    if not raw.get("id"):
        return None
    try:
        lat = float(raw["latitude"])
        lon = float(raw["longitude"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]):
        return None
    speed = raw.get("speedKmh")
    return {
        "id": raw["id"],
        "trainCode": raw.get("trainCode"),
        "product": fix_text(raw.get("productName")),
        "origin": fix_text(raw.get("originName")),
        "destination": fix_text(raw.get("destinationName")),
        "nextStation": fix_text(raw.get("nextStationName")),
        "nextStationCode": raw.get("nextStationCode"),
        "lat": lat,
        "lon": lon,
        "delay": max(0, _to_int(raw.get("delayMinutes"))),
        "speedKmh": float(speed) if isinstance(speed, (int, float)) else None,
        "timestamp": raw.get("timestamp"),
    }


def clean_fleet(payload: dict) -> list[dict]:
    cleaned = (clean_train(t) for t in payload.get("trains", []))
    return [t for t in cleaned if t is not None]


def clean_departure(raw: dict) -> dict:
    return {
        "trainCode": raw.get("trainCode"),
        "product": fix_text(raw.get("product")),
        "origin": fix_text(raw.get("originName")),
        "destination": fix_text(raw.get("destinationName")),
        "plannedTime": _iso_from_ms(raw.get("plannedTime")),
        "delay": max(0, _to_int(raw.get("delayMinutes"))),
        "circulationState": raw.get("circulationState"),
    }


def clean_board(payload: dict) -> list[dict]:
    return [clean_departure(d) for d in payload.get("departures", [])]


def clean_alerts(payload: dict) -> list[dict]:
    return [
        {
            "id": a.get("id"),
            "text": fix_text(a.get("text", "")),
            "routeIds": list(a.get("routeIds", [])),
            "stopIds": [str(s) for s in a.get("stopIds", [])],
            "activeFrom": a.get("activeFrom"),
            "activeUntil": a.get("activeUntil"),
        }
        for a in payload.get("alerts", [])
    ]
