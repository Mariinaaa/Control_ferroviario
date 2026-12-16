import statistics


def summarize(trains: list[dict], severe: int) -> dict:
    delays = [t["delay"] for t in trains]
    delayed = [d for d in delays if d >= severe]
    total = len(trains)
    return {
        "total": total,
        "delayed": len(delayed),
        "delayed_pct": round(100 * len(delayed) / total, 1) if total else 0.0,
        "avg_delay": round(statistics.fmean(delays), 1) if delays else 0.0,
        "max_delay": max(delays, default=0),
        "severe_threshold": severe,
    }


def detect(trains: list[dict], severe: int = 15, critical: int = 30, cluster_min: int = 3) -> list[dict]:
    """Retrasos individuales y propagación: varios trenes retrasados que van hacia la misma parada."""
    anomalies = []
    delayed = [t for t in trains if t["delay"] >= severe]
    for t in delayed:
        name = t.get("trainCode") or t["id"]
        next_stop = t.get("nextStation") or "desconocida"
        anomalies.append({
            "tipo": "retraso_severo",
            "severidad": "alta" if t["delay"] >= critical else "media",
            "tren": name,
            "retraso_min": t["delay"],
            "mensaje": f"Tren {name} con {t['delay']} min de retraso (próxima parada: {next_stop}).",
        })

    groups: dict[str, list[dict]] = {}
    for t in delayed:
        if t.get("nextStationCode"):
            groups.setdefault(t["nextStationCode"], []).append(t)
    for code, group in groups.items():
        if len(group) >= cluster_min:
            name = group[0].get("nextStation") or code
            anomalies.append({
                "tipo": "propagacion",
                "severidad": "alta" if len(group) >= 2 * cluster_min else "media",
                "estacion": name,
                "codigo": code,
                "trenes": len(group),
                "mensaje": f"{len(group)} trenes con retraso ≥{severe} min tienen como próxima parada {name}.",
            })

    order = {"alta": 0, "media": 1}
    anomalies.sort(key=lambda a: order[a["severidad"]])
    return anomalies


def baseline_alert(current_pct: float, history: list[float], min_pct: float = 10.0,
                   min_samples: int = 5) -> dict | None:
    """Compara el porcentaje actual de retrasos con la mediana de snapshots anteriores."""
    if len(history) < min_samples:
        return None
    baseline = statistics.median(history)
    if current_pct >= max(min_pct, 2 * baseline):
        return {
            "tipo": "desviacion_red",
            "severidad": "alta",
            "porcentaje_actual": current_pct,
            "referencia": round(baseline, 1),
            "mensaje": (f"Porcentaje de trenes retrasados ({current_pct} %) muy por encima "
                        f"de su referencia reciente ({round(baseline, 1)} %)."),
        }
    return None


def detect_station_incidents(boards: dict[str, list[dict]], alerts: list[dict],
                             severe: int = 15, cluster_min: int = 3) -> list[dict]:
    """Incidencia que afecta a varios servicios de una estación y figura en avisos oficiales."""
    incidents = []
    for code, departures in boards.items():
        delayed = [d for d in departures if d["delay"] >= severe]
        hits = [a for a in alerts if code in a.get("stopIds", [])]
        if len(delayed) >= cluster_min and hits:
            incidents.append({
                "tipo": "incidencia_estacion",
                "severidad": "alta",
                "codigo": code,
                "trenes": len(delayed),
                "avisos": [a["text"] for a in hits][:3],
                "mensaje": (f"Estación {code}: {len(delayed)} salidas retrasadas y "
                            f"{len(hits)} aviso(s) oficial(es) que la afectan."),
            })
    return incidents
