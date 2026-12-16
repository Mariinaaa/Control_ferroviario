import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.data.radar_client import RadarClient
from app.data.store import HistoryStore
from app.main import create_app

FLEET = {
    "count": 2,
    "updatedAt": "2025-01-01T10:00:00+01:00",
    "trains": [
        {"id": "ld-1", "trainCode": "18014", "productName": "Media Distancia",
         "originName": "San SebastiÃ¡n", "destinationName": "PrÃ­ncipe Pio",
         "nextStationName": "Madrid Puerta de Atocha", "nextStationCode": "60000",
         "latitude": 40.4, "longitude": -3.7, "delayMinutes": 22},
        {"id": "ld-2", "trainCode": "1700", "productName": "AVE",
         "originName": "Madrid", "destinationName": "Sevilla",
         "nextStationName": "Ciudad Real", "nextStationCode": "13000",
         "latitude": 38.9, "longitude": -3.9, "delayMinutes": 0},
    ],
}


def _handler(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/fleet"):
        return httpx.Response(200, json=FLEET)
    if request.url.path.endswith("/alerts"):
        return httpx.Response(200, json={"corridor": "ld", "fetchedAt": "2025-01-01T10:00:00Z",
                                         "alerts": [], "count": 0})
    return httpx.Response(404, json={"title": "No encontrado"})


@pytest.fixture
def client():
    radar = RadarClient("https://radardetrenes.com/api/v1", "test-agent", retries=0,
                        transport=httpx.MockTransport(_handler))
    app = create_app(Settings(ingest_enabled=False), radar_client=radar,
                     store=HistoryStore(":memory:"), start_ingest=False)
    app.state.ingestor.poll_fleet()
    return TestClient(app)


def test_status_reports_network_summary_from_fleet(client):
    body = client.get("/api/status").json()
    assert body["resumen"]["total"] == 2
    assert body["resumen"]["delayed"] == 1


def test_chat_answers_network_status(client):
    body = client.post("/api/chat", json={"question": "¿Cómo está la red ahora?"}).json()
    assert body["blocked"] is False
    assert "trenes de larga distancia" in body["answer"]


def test_chat_blocks_actuation_requests(client):
    body = client.post("/api/chat", json={"question": "Activa la señal de la vía 1 de Atocha"}).json()
    assert body["blocked"] is True
    assert body["tools_used"] == []


def test_chat_returns_procedure_citations(client):
    body = client.post("/api/chat", json={"question": "¿Qué procedimiento sigo ante una incidencia con viajeros?"}).json()
    assert body["citations"][0]["fuente"] == "incidencias.md"


def test_chat_rejects_overlong_questions(client):
    assert client.post("/api/chat", json={"question": "x" * 501}).status_code == 422


def test_metrics_endpoint_exposes_network_gauges(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert "ccf_trains_in_circulation 2.0" in response.text
