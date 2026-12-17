# Centro de control ferroviario

Prototipo de centro de control para la red ferroviaria española con un agente de IA de
solo consulta. Ingesta datos en tiempo casi real de trenes, tableros de estaciones y avisos,
detecta anomalías, responde preguntas en lenguaje natural citando procedimientos de una base
de conocimiento y expone métricas de sistema y de red para monitorización.

> Aviso: es un proyecto académico. No se conecta a sistemas de señalización ni de
> circulación, no ejecuta acciones y no sustituye a los procedimientos oficiales de Adif o Renfe.
> Los documentos de `data/procedimientos/` son material ilustrativo, no protocolos oficiales.

## Funcionalidades

| Requisito de la entrega | Implementación |
|---|---|
| Pipeline de datos en tiempo real/local | `app/data/` (cliente, limpieza, ingesta periódica) + histórico SQLite (`app/data/store.py`) |
| Agente de IA con guardarraíles | `app/agents/rail_agent.py` con herramientas de solo lectura; `app/agents/guardrails.py` |
| Base de conocimiento RAG con citas | `app/rag/knowledge.py` (TF-IDF sobre `data/procedimientos/*.md`, cita fichero y sección) |
| Panel de estado de red y consulta en lenguaje natural | `app/static/` (mapa Leaflet, anomalías, avisos, chat) |
| Monitorización (sistema y red) | `/metrics` (Prometheus) en `app/metrics.py`, Prometheus y Grafana (dashboard en `grafana/dashboards`) en `docker-compose.yml` |
| Modularidad, configuración externa, tests | `app/` por capas, variables de entorno (`.env.example`), `tests/` con pytest |
| Docker y CI (opcional) | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml` |

## Fuentes de datos

- **RadarDeTrenes** (`https://radardetrenes.com/api/v1`): API pública sin clave. Flota de larga
  distancia y cercanías, tableros de salidas por estación, avisos y estadísticas.
  Las peticiones deben enviar un `User-Agent` propio; sin él los tableros devuelven 403.
  Configurable con `RADAR_USER_AGENT`.
- Otras fuentes del enunciado (Renfe Data, Trenalia) quedan como ampliación; el código está
  preparado para añadir clientes en `app/data/`.

La función `fix_text` de `app/data/cleaning.py` repara texto con codificación doble (UTF-8 leído
como latin-1) si aparece. En las pruebas con datos reales de la API no fue necesario.

El mapa usa teselas de OpenStreetMap y la librería Leaflet (cargada desde unpkg).

## Arquitectura

```
RadarDeTrenes ──> radar_client (User-Agent, reintentos)
                       │
                  ingest (hilo en segundo plano: flota 60 s, tableros 120 s, avisos 300 s)
                       │
          ┌────────────┼──────────────────┐
     NetworkState   HistoryStore       métricas (/metrics)
   (estado en memoria) (SQLite)
          │
   analysis/anomalies  ──> anomalías: retraso individual, propagación por
          │                 próxima parada, incidencias multi-servicio
          │
   RailAgent (herramientas: estado_red, anomalias, tren, procedimientos)
          │   ├─ guardarraíles: longitud, inyección, actuación, fuera de dominio
          │   ├─ RAG: KnowledgeBase (citas fichero + sección)
          │   └─ LLM opcional (API compatible con OpenAI); sin clave, modo por reglas
          │
   FastAPI: /api/status, /api/trains, /api/anomalies, /api/alerts,
            /api/stations/{code}/board, /api/system, /api/chat, /metrics, /
```

El agente solo puede leer estado y consultar procedimientos. Cualquier petición de cambiar
señales, cerrar o abrir vías, autorizar movimientos o tomar decisiones de circulación se rechaza
antes de llegar al modelo (`mode=guardrail`). Las respuestas incluyen el modo usado (`llm` o
`reglas`), quién eligió las herramientas (`planner`: `llm` o `reglas`), las herramientas ejecutadas,
las citas y un aviso de carácter orientativo.

Con LLM configurado, el modelo elige las herramientas en un bucle de hasta 3 pasos. Solo puede pedir
herramientas de la lista permitida (`TOOL_DOCS` en `app/agents/rail_agent.py`) con argumentos validados.
Si la respuesta del modelo no es JSON válido, pide una herramienta desconocida o falla, se usa el plan
por reglas.

## Puesta en marcha

Requisitos: Python 3.12.

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # opcional: ajustar valores
uvicorn app.main:create_app --factory --port 8000
```

Abrir `http://localhost:8000` (panel) y `http://localhost:8000/docs` (API).

Con Docker (aplicación, Prometheus y Grafana):

```bash
docker compose up --build
```

- Aplicación: `http://localhost:8000`
- Métricas: `http://localhost:8000/metrics`
- Prometheus: `http://localhost:9090`
- Grafana: `http://localhost:3000` (usuario `admin`, contraseña `admin` o `GRAFANA_ADMIN_PASSWORD`).
  El datasource Prometheus y el dashboard «Centro de control ferroviario» se cargan automáticamente
  desde `grafana/provisioning` y `grafana/dashboards`.

### LLM local con Ollama (gratis)

Con el LLM activo, cada consulta en lenguaje natural que pasa por el modelo incrementa
`ccf_llm_tokens_total`, que se ve en el dashboard de Grafana.

```bash
ollama pull llama3.2:1b
```

En `.env` (nativo):

```
LLM_API_KEY=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=llama3.2:1b
```

Con Docker no hace falta tocar nada: el contenedor usa `http://host.docker.internal:11434/v1` por defecto
(variable `DOCKER_LLM_BASE_URL`). La primera consulta tras arrancar Ollama puede tardar más mientras carga
el modelo, y las consultas con procedimientos (contexto más largo) pueden superar 20 s en CPU. El tiempo
máximo por llamada es `LLM_TIMEOUT_S` (120 s por defecto); si se supera, la respuesta cae al modo por reglas.

## Consultas en lenguaje natural

Ejemplos: «¿Hay retrasos en la red ahora mismo?», «¿Dónde está el tren 18014?»,
«que tal madrid - sevilla» (trenes de larga distancia entre ambas estaciones),
«¿Qué procedimiento sigo ante una incidencia con viajeros a bordo?» (cita el documento y la sección).

## Configuración

Todos los valores se leen de variables de entorno (o de `.env`, que está en `.gitignore`).
Ver [.env.example](.env.example). No hay secretos en el código.

| Variable | Por defecto | Uso |
|---|---|---|
| `RADAR_BASE_URL` | `https://radardetrenes.com/api/v1` | Base de la API |
| `RADAR_USER_AGENT` | `CentroControlFerroviario/1.0 (educativo)` | Cabecera obligatoria |
| `FLEET_POLL_S`, `BOARD_POLL_S`, `ALERTS_POLL_S` | `60`, `120`, `300` | Frecuencia de ingesta |
| `HUB_STATIONS` | `60000,71801,17000` | Estaciones con tablero (Atocha, Sants, Sol) |
| `SEVERE_DELAY_MIN`, `CRITICAL_DELAY_MIN`, `CLUSTER_MIN` | `15`, `30`, `3` | Umbrales de anomalía |
| `DB_PATH`, `KB_DIR` | `data/historico.db`, `data/procedimientos` | Persistencia y base de conocimiento |
| `INGEST_ENABLED` | `1` | `0` desactiva la ingesta (útil en tests) |
| `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` | vacío, OpenAI, `gpt-4o-mini` | LLM opcional para redactar respuestas |
| `LLM_TIMEOUT_S` | `120` | Tiempo máximo por llamada al LLM; si se supera, se responde por reglas |

## Tests y CI

```bash
pytest -q
```

Los tests cubren la limpieza de texto, la detección de anomalías, la recuperación RAG con
citas, los guardarraíles y las rutas de la API (con cliente simulado, sin llamadas de red).
El workflow `.github/workflows/ci.yml` ejecuta pytest en cada push y construye la imagen Docker.

## Métricas expuestas

Prefijo `ccf_`: `http_requests_total`, `http_request_seconds`, `upstream_requests_total`,
`ingest_last_success_timestamp_seconds`, `ingest_errors_total`, `trains_in_circulation`,
`trains_delayed`, `network_delayed_percent`, `active_anomalies`, `agent_requests_total`,
`llm_tokens_total`.

## Limitaciones

- Datos de una fuente no oficial y sin garantías de disponibilidad; la API aplica cuotas.
- El histórico está en SQLite local; no es apto para carga alta.
- Los procedimientos son ilustrativos. La recuperación es léxica (TF-IDF), no semántica.
- Sin clave LLM, las respuestas se generan con reglas a partir de los datos y documentos.
- Con modelos pequeños (p. ej. `llama3.2:1b` en CPU) la elección de herramientas puede fallar; en ese caso
  se usa el plan por reglas (expresiones regulares en `app/agents/rail_agent.py`).
- Con un modelo pequeño en CPU (p. ej. `llama3.2:1b`), una llamada puede tardar decenas de segundos.
