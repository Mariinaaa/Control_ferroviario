import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    radar_base_url: str = "https://radardetrenes.com/api/v1"
    user_agent: str = "CentroControlFerroviario/1.0 (educativo)"
    fleet_poll_s: int = 60
    board_poll_s: int = 120
    alerts_poll_s: int = 300
    hub_stations: tuple[str, ...] = ("60000", "71801", "17000")
    db_path: str = str(ROOT / "data" / "historico.db")
    kb_dir: str = str(ROOT / "data" / "procedimientos")
    severe_delay_min: int = 15
    critical_delay_min: int = 30
    cluster_min: int = 3
    ingest_enabled: bool = True
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_s: int = 120

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key)


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    defaults = Settings()
    hubs = os.getenv("HUB_STATIONS")
    return Settings(
        radar_base_url=os.getenv("RADAR_BASE_URL", defaults.radar_base_url),
        user_agent=os.getenv("RADAR_USER_AGENT", defaults.user_agent),
        fleet_poll_s=_int("FLEET_POLL_S", defaults.fleet_poll_s),
        board_poll_s=_int("BOARD_POLL_S", defaults.board_poll_s),
        alerts_poll_s=_int("ALERTS_POLL_S", defaults.alerts_poll_s),
        hub_stations=tuple(s.strip() for s in hubs.split(",") if s.strip()) if hubs else defaults.hub_stations,
        db_path=os.getenv("DB_PATH", defaults.db_path),
        kb_dir=os.getenv("KB_DIR", defaults.kb_dir),
        severe_delay_min=_int("SEVERE_DELAY_MIN", defaults.severe_delay_min),
        critical_delay_min=_int("CRITICAL_DELAY_MIN", defaults.critical_delay_min),
        cluster_min=_int("CLUSTER_MIN", defaults.cluster_min),
        ingest_enabled=os.getenv("INGEST_ENABLED", "1") not in ("0", "false", "False"),
        llm_base_url=os.getenv("LLM_BASE_URL", defaults.llm_base_url),
        llm_api_key=os.getenv("LLM_API_KEY", ""),
        llm_model=os.getenv("LLM_MODEL", defaults.llm_model),
        llm_timeout_s=_int("LLM_TIMEOUT_S", defaults.llm_timeout_s),
    )
