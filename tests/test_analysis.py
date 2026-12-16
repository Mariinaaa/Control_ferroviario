from app.analysis.anomalies import baseline_alert, detect, detect_station_incidents, summarize


def _train(i, delay, next_code="60000"):
    return {"id": f"ld-{i}", "trainCode": str(18000 + i), "delay": delay,
            "nextStation": "Madrid Puerta de Atocha", "nextStationCode": next_code}


def test_detects_individual_delays_and_propagation_to_same_stop():
    trains = [_train(1, 35), _train(2, 16), _train(3, 18), _train(4, 0, next_code="71801")]
    anomalies = detect(trains, severe=15, critical=30, cluster_min=3)

    tipos = [a["tipo"] for a in anomalies]
    assert tipos.count("retraso_severo") == 3
    propagation = [a for a in anomalies if a["tipo"] == "propagacion"]
    assert len(propagation) == 1 and propagation[0]["trenes"] == 3
    assert anomalies[0]["severidad"] == "alta"


def test_summarize_percentage_and_average():
    trains = [_train(1, 20), _train(2, 0), _train(3, 0), _train(4, 0)]
    summary = summarize(trains, severe=15)
    assert summary["delayed"] == 1
    assert summary["delayed_pct"] == 25.0


def test_baseline_alert_needs_history_and_large_deviation():
    history = [2.0, 3.0, 2.0, 3.0, 2.0]
    assert baseline_alert(20.0, history) is not None
    assert baseline_alert(4.0, history) is None
    assert baseline_alert(20.0, [2.0, 3.0]) is None


def test_station_incident_requires_delays_and_official_notice():
    boards = {"60000": [{"delay": 20}, {"delay": 25}, {"delay": 30}], "71801": [{"delay": 20}] * 3}
    alerts = [{"text": "Obras en Atocha", "stopIds": ["60000"]}]
    incidents = detect_station_incidents(boards, alerts, severe=15, cluster_min=3)
    assert [i["codigo"] for i in incidents] == ["60000"]
