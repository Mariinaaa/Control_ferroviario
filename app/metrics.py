from prometheus_client import Counter, Gauge, Histogram

HTTP_REQUESTS = Counter("ccf_http_requests_total", "Peticiones HTTP", ["method", "route", "status"])
HTTP_LATENCY = Histogram("ccf_http_request_seconds", "Latencia HTTP", ["route"])
UPSTREAM_REQUESTS = Counter("ccf_upstream_requests_total", "Llamadas a RadarDeTrenes", ["endpoint", "result"])
INGEST_LAST_OK = Gauge("ccf_ingest_last_success_timestamp_seconds", "Última ingesta correcta", ["job"])
INGEST_ERRORS = Counter("ccf_ingest_errors_total", "Errores de ingesta", ["job"])
TRAINS_IN_CIRCULATION = Gauge("ccf_trains_in_circulation", "Trenes de larga distancia en circulación")
TRAINS_DELAYED = Gauge("ccf_trains_delayed", "Trenes con retraso severo")
NETWORK_DELAYED_PCT = Gauge("ccf_network_delayed_percent", "Porcentaje de trenes con retraso severo")
ACTIVE_ANOMALIES = Gauge("ccf_active_anomalies", "Anomalías activas")
AGENT_REQUESTS = Counter("ccf_agent_requests_total", "Consultas al agente", ["mode", "outcome"])
LLM_TOKENS = Counter("ccf_llm_tokens_total", "Tokens consumidos por el LLM", ["kind"])
# Las series con etiquetas no existen hasta el primer incremento; se crean a 0 para que Prometheus las exponga desde el arranque.
for _kind in ("prompt", "completion"):
    LLM_TOKENS.labels(_kind)
