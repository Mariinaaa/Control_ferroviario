import logging
import platform
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app import metrics
from app.agents.guardrails import MAX_QUESTION_LENGTH
from app.agents.llm import LLMClient
from app.agents.rail_agent import RailAgent
from app.config import Settings, load_settings
from app.data.ingest import Ingestor
from app.data.radar_client import RadarClient
from app.data.store import HistoryStore
from app.rag.knowledge import KnowledgeBase, load_chunks
from app.state import NetworkState

STATIC_DIR = Path(__file__).resolve().parent / "static"
logging.basicConfig(level=logging.INFO)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


def create_app(settings: Settings | None = None, radar_client=None, store=None,
               start_ingest: bool | None = None) -> FastAPI:
    settings = settings or load_settings()
    start_ingest = settings.ingest_enabled if start_ingest is None else start_ingest
    started_at = time.time()

    radar = radar_client or RadarClient(settings.radar_base_url, settings.user_agent)
    history = store or HistoryStore(settings.db_path)
    state = NetworkState(settings)
    ingestor = Ingestor(radar, state, history, settings)
    kb = KnowledgeBase(load_chunks(settings.kb_dir))
    llm = (LLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout_s)
           if settings.llm_enabled else None)
    agent = RailAgent(state, kb, llm, settings.severe_delay_min)
    stop = threading.Event()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        worker = None
        if start_ingest:
            worker = threading.Thread(target=ingestor.run_forever, args=(stop,), daemon=True, name="ingest")
            worker.start()
        yield
        stop.set()
        if worker:
            worker.join(timeout=5)
        history.close()

    app = FastAPI(title="Centro de control ferroviario", version="1.0.0", lifespan=lifespan)
    app.state.ingestor = ingestor
    app.state.state = state
    app.state.agent = agent

    @app.middleware("http")
    async def observe(request, call_next):
        t0 = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = route.path if route else "no_encontrada"
        metrics.HTTP_REQUESTS.labels(request.method, path, str(response.status_code)).inc()
        metrics.HTTP_LATENCY.labels(path).observe(time.perf_counter() - t0)
        return response

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/status")
    def status():
        return {
            "resumen": state.summary(),
            "avisos_activos": len(state.alerts()),
            "anomalias_activas": len(state.anomalies()),
            "ultima_actualizacion": state.updated_at,
            "ingesta": ingestor.health(),
        }

    @app.get("/api/trains")
    def trains(delayed_only: bool = False):
        result = state.trains(delayed_only)
        return {"count": len(result), "trains": result}

    @app.get("/api/anomalies")
    def anomalies():
        return {"anomalies": state.anomalies()}

    @app.get("/api/alerts")
    def alerts():
        return {"alerts": state.alerts()}

    @app.get("/api/stations/{code}/board")
    def board(code: str):
        departures = state.boards().get(code)
        if departures is None:
            raise HTTPException(status_code=404, detail=f"Sin tablero para la estación {code}")
        return {"station": code, "departures": departures}

    @app.get("/api/system")
    def system():
        return {
            "uptime_s": round(time.time() - started_at, 1),
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "hub_stations": list(settings.hub_stations),
            "ingesta": ingestor.health(),
            "historico_registros": history.count(),
            "documentos_kb": len(kb),
            "llm": "activo" if llm else "desactivado (modo por reglas)",
        }

    @app.post("/api/chat")
    def chat(request: ChatRequest):
        return agent.answer(request.question)

    @app.get("/metrics", include_in_schema=False)
    def prometheus():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app
