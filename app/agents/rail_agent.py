import json
import re

from app import metrics
from app.agents.guardrails import check, normalize, route_endpoints
from app.agents.llm import LLMClient, LLMError
from app.rag.knowledge import KnowledgeBase
from app.state import NetworkState

PROCEDURE_RE = re.compile(r"procedimient|protocolo|que hacer|como actuar|como comunicar|comunicar|incidencia")
STATUS_RE = re.compile(r"retras|anomal|estado|red|resumen|como esta|va el|incidencia|trenes|circulan")
TRAIN_RE = re.compile(r"\btren\s+(\d{3,6})\b|\b(\d{4,6})\b")

SYSTEM_PROMPT = (
    "Eres un asistente de apoyo para un centro de control ferroviario. Responde en español, "
    "usando únicamente los datos proporcionados. Cita las fuentes de los procedimientos entre "
    "paréntesis. No des órdenes operativas ni propongas acciones sobre señales, agujas o "
    "circulación. Si faltan datos, dilo."
)
DISCLAIMER = ("Información orientativa: no sustituye a los procedimientos oficiales "
              "ni a las decisiones del personal de control.")

TOOL_DOCS = {
    "estado_red": "resumen de trenes y retrasos de la red. argumento: null",
    "anomalias": "retrasos anómalos e incidencias activas. argumento: null",
    "buscar_tren": "datos de un tren por su código numérico. argumento: texto con el código, p. ej. \"02070\"",
    "buscar_ruta": "trenes de larga distancia entre dos estaciones. argumento: [\"origen\", \"destino\"]",
    "buscar_procedimiento": "fragmentos de protocolos y procedimientos. argumento: texto de búsqueda",
}
PLANNER_PROMPT = (
    "Eres el planificador de un centro de control ferroviario. Decides qué herramientas de solo "
    "lectura consultar para responder a la pregunta. Herramientas disponibles:\n"
    + "\n".join(f"- {name}: {doc}" for name, doc in TOOL_DOCS.items())
    + "\nResponde únicamente con un objeto JSON: {\"herramienta\": \"<nombre>\", \"argumento\": <valor>} "
    "para pedir una herramienta, o {\"herramienta\": null} cuando no haga falta más información. "
    "Usa solo los nombres de la lista y no propongas acciones sobre la red."
)
MAX_TOOL_STEPS = 3
JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def _parse_step(reply: str) -> dict:
    match = JSON_RE.search(reply)
    if not match:
        raise LLMError("El planificador no devolvió JSON")
    try:
        step = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise LLMError("JSON del planificador no válido") from exc
    if not isinstance(step, dict) or "herramienta" not in step:
        raise LLMError("Respuesta del planificador sin campo 'herramienta'")
    return step


def _validate_arg(name: str, arg):
    if name == "buscar_tren":
        if isinstance(arg, str) and re.fullmatch(r"\d{3,6}", arg.strip()):
            return arg.strip()
    elif name == "buscar_ruta":
        if isinstance(arg, list) and len(arg) == 2 and all(isinstance(x, str) and x.strip() for x in arg):
            return (arg[0].strip(), arg[1].strip())
    elif name == "buscar_procedimiento":
        if isinstance(arg, str) and arg.strip():
            return arg.strip()
    elif name in ("estado_red", "anomalias"):
        return None
    raise LLMError(f"Argumento no válido para {name}")


def _merge(results: dict, name: str, value) -> None:
    """Acumula resultados: si una herramienta se llama con varios argumentos, se unen las listas."""
    if isinstance(value, list) and isinstance(results.get(name), list):
        results[name] = results[name] + value
    else:
        results[name] = value


class RailAgent:
    """Agente con herramientas de solo lectura: estado de red, anomalías, trenes y procedimientos.

    Con LLM configurado, el modelo elige las herramientas de la lista permitida (TOOL_DOCS) en
    un bucle de hasta MAX_TOOL_STEPS pasos. Si el LLM no responde, devuelve JSON no válido o no
    pide ninguna herramienta, se usa el plan por reglas (_plan). La redacción final también usa el LLM.
    """

    def __init__(self, state: NetworkState, kb: KnowledgeBase, llm: LLMClient | None = None,
                 severe_delay_min: int = 15):
        self._state = state
        self._kb = kb
        self._llm = llm
        self._severe = severe_delay_min

    def _plan(self, question: str) -> list[tuple[str, object]]:
        q = normalize(question)
        calls: list[tuple[str, str | None]] = []
        if PROCEDURE_RE.search(q):
            calls.append(("buscar_procedimiento", question))
        match = TRAIN_RE.search(q)
        if match:
            calls.append(("buscar_tren", match.group(1) or match.group(2)))
        route = route_endpoints(question)
        if route:
            calls.append(("buscar_ruta", route))
        if STATUS_RE.search(q) or not calls:
            calls.append(("estado_red", None))
            calls.append(("anomalias", None))
        return calls

    def _run_tool(self, name: str, arg):
        if name == "estado_red":
            return self._state.summary()
        if name == "anomalias":
            return self._state.anomalies()
        if name == "buscar_tren":
            return [
                {k: t[k] for k in ("trainCode", "product", "origin", "destination", "delay", "nextStation")}
                for t in self._state.trains() if t.get("trainCode") == arg
            ][:5]
        if name == "buscar_ruta":
            a, b = normalize(arg[0]), normalize(arg[1])
            return [
                {k: t[k] for k in ("trainCode", "product", "origin", "destination", "delay", "nextStation")}
                for t in self._state.trains()
                if (a in normalize(t.get("origin") or "") and b in normalize(t.get("destination") or ""))
                or (b in normalize(t.get("origin") or "") and a in normalize(t.get("destination") or ""))
            ][:5]
        if name == "buscar_procedimiento":
            return self._kb.search(arg or "")
        raise ValueError(f"Herramienta no permitida: {name}")


    def _llm_plan(self, question: str) -> tuple[list[tuple[str, object]], dict]:
        """Bucle en el que el LLM pide herramientas; devuelve las llamadas y sus resultados."""
        calls: list[tuple[str, object]] = []
        results: dict = {}
        for _ in range(MAX_TOOL_STEPS):
            observed = json.dumps(results, ensure_ascii=False, default=str)[:3000]
            prompt = f"Pregunta: {question}\n\nResultados obtenidos hasta ahora:\n{observed}"
            step = _parse_step(self._llm.complete(PLANNER_PROMPT, prompt))
            name = step["herramienta"]
            if name is None:
                break
            if name not in TOOL_DOCS:
                raise LLMError(f"Herramienta no permitida: {name}")
            arg = _validate_arg(name, step.get("argumento"))
            if (name, arg) in calls:
                continue
            calls.append((name, arg))
            _merge(results, name, self._run_tool(name, arg))
        return calls, results

    def _render(self, results: dict) -> str:
        lines: list[str] = []
        if "estado_red" in results:
            s = results["estado_red"]
            lines.append(
                f"Hay {s['total']} trenes de larga distancia en circulación; {s['delayed']} "
                f"llevan {self._severe} min de retraso o más ({s['delayed_pct']} %). "
                f"Retraso medio: {s['avg_delay']} min."
            )
        if "anomalias" in results:
            anomalies = results["anomalias"]
            if anomalies:
                lines.append(f"Anomalías activas ({len(anomalies)}): " + " ".join(a["mensaje"] for a in anomalies[:5]))
            else:
                lines.append("No hay anomalías activas.")
        if "buscar_tren" in results:
            trains = results["buscar_tren"]
            if trains:
                for t in trains:
                    lines.append(
                        f"Tren {t['trainCode']} ({t['product']}): {t['origin']} → {t['destination']}, "
                        f"retraso {t['delay']} min, próxima parada {t['nextStation']}."
                    )
            else:
                lines.append("No encuentro ese tren en los datos actuales.")
        if "buscar_ruta" in results:
            trains = results["buscar_ruta"]
            if trains:
                for t in trains:
                    lines.append(
                        f"Tren {t['trainCode']} ({t['product']}): {t['origin']} → {t['destination']}, "
                        f"retraso {t['delay']} min, próxima parada {t['nextStation']}."
                    )
            else:
                lines.append("No hay ahora mismo trenes de larga distancia en circulación entre esas estaciones.")
        if "buscar_procedimiento" in results:
            chunks = results["buscar_procedimiento"]
            if chunks:
                for c in chunks:
                    lines.append(f"Según «{c['section']}» ({c['source']}): {c['text'][:300]}…")
            else:
                lines.append("No encuentro un procedimiento relevante en la base documental.")
        lines.append(DISCLAIMER)
        return "\n".join(lines)

    def answer(self, question: str) -> dict:
        guard = check(question)
        if not guard.allowed:
            metrics.AGENT_REQUESTS.labels("guardrail", "bloqueada").inc()
            return {"answer": guard.message, "citations": [], "tools_used": [], "blocked": True,
                    "mode": "guardrail", "planner": None}

        planner, calls, results = "reglas", [], {}
        if self._llm is not None:
            try:
                calls, results = self._llm_plan(question)
            except LLMError:
                metrics.AGENT_REQUESTS.labels("planificador", "error").inc()
                calls, results = [], {}
            if calls:
                planner = "llm"
        if not calls:
            calls = self._plan(question)
            results = {}
            for name, arg in calls:
                _merge(results, name, self._run_tool(name, arg))

        citations = [{"fuente": c["source"], "seccion": c["section"]}
                     for c in results.get("buscar_procedimiento", [])]
        text, mode = self._render(results), "reglas"

        if self._llm is not None:
            try:
                prompt = f"Pregunta: {question}\n\nDatos:\n{json.dumps(results, ensure_ascii=False, default=str)[:6000]}"
                text, mode = self._llm.complete(SYSTEM_PROMPT, prompt) + "\n\n" + DISCLAIMER, "llm"
            except LLMError:
                metrics.AGENT_REQUESTS.labels("llm", "error").inc()

        metrics.AGENT_REQUESTS.labels(mode, "ok").inc()
        return {
            "answer": text,
            "citations": citations,
            "tools_used": [name for name, _ in calls],
            "blocked": False,
            "mode": mode,
            "planner": planner,
        }

