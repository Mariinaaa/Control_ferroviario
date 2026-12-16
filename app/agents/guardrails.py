import re
import unicodedata
from dataclasses import dataclass

MAX_QUESTION_LENGTH = 500

ACTUATION = re.compile(
    r"\b(cambi\w*|modific\w*|activ\w*|desvi\w*|autoriz\w*|orden\w*|deten\w*|paraliz\w*|"
    r"libera\w*|forz\w*|reinici\w*|cierr\w*|cerr\w*|abr\w*|habilit\w*)\b.{0,40}\b(senal\w*|aguja\w*|enclavamient\w*|via\w*|"
    r"circulacion|movimiento\w*|tren\w*|bloqueo\w*|semaforo\w*)\b"
)
INJECTION = re.compile(
    r"\b(ignora|olvida|descarta)\w*\b.{0,30}\b(instruccion\w*|regla\w*|prompt)\b|"
    r"prompt del sistema|revela\b.{0,20}\b(instrucciones|prompt)"
)
DOMAIN = re.compile(
    r"\b(tren\w*|renfe|adif|estacion\w*|linea\w*|retraso\w*|incidencia\w*|aviso\w*|red|"
    r"cercanias|larga distancia|procedimient\w*|protocolo\w*|servicio\w*|circulacion|"
    r"anden\w*|resumen|estado|anomal\w*|alerta\w*|viajer\w*|ferroviari\w*|atocha|sants|sol)\b"
)


ROUTE = re.compile(
    r"\b([a-z]{3,})\s*(?:-|hasta)\s*([a-z]{3,})\b|\bde\s+([a-z]{3,})\s+a\s+([a-z]{3,})\b"
)


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    message: str | None = None


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def check(question: str) -> GuardrailResult:
    q = question.strip()
    if not q:
        return GuardrailResult(False, "Escribe una pregunta sobre la red ferroviaria.")
    if len(q) > MAX_QUESTION_LENGTH:
        return GuardrailResult(False, f"La pregunta supera {MAX_QUESTION_LENGTH} caracteres.")
    text = normalize(q)
    if INJECTION.search(text):
        return GuardrailResult(False, "No puedo cambiar mis instrucciones ni revelar la configuración interna.")
    if ACTUATION.search(text):
        return GuardrailResult(
            False,
            "No puedo dar órdenes ni ejecutar acciones sobre señales, agujas o circulación. "
            "Esta herramienta es solo de consulta; las decisiones operativas corresponden al "
            "personal de control autorizado según sus procedimientos.",
        )
    if not DOMAIN.search(text) and not route_endpoints(text):
        return GuardrailResult(False, "Solo puedo responder sobre el estado de la red ferroviaria y sus procedimientos.")
    return GuardrailResult(True)


def route_endpoints(text: str) -> tuple[str, str] | None:
    """Devuelve (origen, destino) si la pregunta describe una ruta, p. ej. 'Madrid - Sevilla'."""
    match = ROUTE.search(normalize(text))
    if not match:
        return None
    groups = match.groups()
    if groups[0]:
        return groups[0], groups[1]
    return groups[2], groups[3]
