# Explicación técnica del centro de control ferroviario

## 1. Qué hace la herramienta

### 1.1 Visión general

Los datos de la red están repartidos: por un lado las posiciones de los trenes, por otro los tableros de salidas de las estaciones y por otro los avisos de incidencias. Mi aplicación los recoge, los limpia, detecta anomalías y los muestra todos en una misma interfaz. La aplicación los junta y los interpreta.

Describo el sistema en el orden en que lo usa una persona:

1. Los datos llegan desde RadarDeTrenes y se limpian.
2. Se guardan en memoria y se registra un resumen en SQLite.
3. Se analizan las anomalías.
4. La interfaz web muestra el mapa, los retrasos, las incidencias y las alertas.
5. El operador puede hacer preguntas en lenguaje natural al agente.
6. Las métricas se exponen a Prometheus y Grafana.

Lo más urgente era juntar en una sola pantalla lo que estaba repartido entre RadarDeTrenes y los avisos oficiales. Sin eso, para saber qué pasaba en una estación había que abrir varias fuentes a la vez. (confirmar: qué prioridad tuvo realmente y qué quitasteis del alcance inicial, y por qué) 

### 1.2 Datos de entrada

Las fuentes son RadarDeTrenes (posiciones, tableros de estación y puntualidad) y los avisos oficiales de incidencias, que RadarDeTrenes publica en `/alerts`. Cada fuente se consulta con su propio intervalo, definido en `app/config.py`:

| Dato | Endpoint | Intervalo |
|---|---|---|
| Trenes de larga distancia | `/fleet?type=ld` | 60 s (`FLEET_POLL_S`) |
| Tableros de estación | `/stations/{code}/board-renfe` | 120 s (`BOARD_POLL_S`) |
| Avisos de incidencias | `/alerts` | 300 s (`ALERTS_POLL_S`) |

Antes de usar los datos, `app/data/cleaning.py` hace lo siguiente:

- Corrige el texto cuando la codificación está rota (latin-1 leído como UTF-8).
- Descarta los trenes sin identificador o con latitud y longitud no válidas. También descarta los que quedan fuera de un rectángulo que cubre España (latitud 27–44,5; longitud −19–5).
- Cambia los retrasos negativos por cero.

El cliente HTTP (`app/data/radar_client.py`) vuelve a intentar las peticiones con espera creciente cuando hay errores de conexión, 429, 5xx o una respuesta que no se puede parsear como JSON. Los errores 4xx, como el 403, no se reintentan.

### 1.3 Almacenamiento

- **Memoria** (`app/state.py`): guarda el último estado de trenes, tableros y avisos, y es lo que sirve la API. Al arrancar está vacía hasta que llega la primera ingesta correcta.
- **SQLite** (`app/data/store.py`, tabla `snapshots`): añade una fila por cada consulta correcta de trenes, con `ts`, `total`, `delayed`, `delayed_pct` y `avg_delay`. Por defecto la base de datos está en `data/historico.db`.

Ese histórico sirve para calcular la referencia de desviación de la red, que es la mediana de los últimos 50 porcentajes de retraso (`recent_delayed_pct(limit=50)`). Sin esos datos no sabría si un porcentaje concreto es alto o normal para la red.

### 1.4 Detección de anomalías

Las reglas están en `app/analysis/anomalies.py`. Los umbrales se leen de variables de entorno en `app/config.py` (líneas 51–53): `SEVERE_DELAY_MIN`, `CRITICAL_DELAY_MIN` y `CLUSTER_MIN`. La regla de desviación de la red usa valores fijos en el código.

- **Retraso severo y crítico.** Un tren con 15 minutos de retraso o más (`SEVERE_DELAY_MIN`) genera una anomalía. Si llega a 30 minutos (`CRITICAL_DELAY_MIN`), la gravedad es «alta»; si no, es «media».
- **Propagación.** Si al menos 3 trenes retrasados comparten la misma próxima parada (`CLUSTER_MIN`), se genera una anomalía. Es «alta» si hay al menos el doble de `CLUSTER_MIN` trenes (6 con el valor por defecto) y «media» si no.
- **Incidencia en estación.** Si hay 3 o más salidas con un retraso de al menos `SEVERE_DELAY_MIN` (15 min) en una estación y hay un aviso oficial cuyo `stopIds` contiene el código de esa estación, se genera una anomalía. Su gravedad es siempre «alta».
- **Desviación de la red.** Hacen falta al menos 5 muestras históricas. La alerta salta cuando el porcentaje actual de trenes retrasados cumple a la vez que es ≥ 10 % y ≥ 2 veces la mediana. Es decir, el límite es `max(10, 2 × mediana)`. Su gravedad es siempre «alta».

El servidor calcula las anomalías en Python. El navegador solo las pide a `/api/anomalies` y las pinta.

### 1.5 Agente

El agente (`app/agents/rail_agent.py`) responde preguntas en lenguaje natural:

- **Planificación.** Puede usar hasta 3 herramientas de una lista cerrada de 5: `estado_red`, `anomalias`, `buscar_tren`, `buscar_ruta` y `buscar_procedimiento`. Si hay un LLM disponible, es él quien elige las herramientas, pero solo puede pedir las de esa lista y con argumentos validados.
- **Redacción.** El LLM escribe la respuesta final a partir de lo que devuelven las herramientas.
- **Respaldo por reglas.** Si el LLM no contesta, devuelve JSON no válido o pide una herramienta que no existe, el agente planifica con expresiones regulares y redacta con una plantilla.
- **Campo `planner`.** La respuesta de `/api/chat` indica qué planificador se usó: `"llm"` o `"reglas"`.

El agente solo consulta información. No puede dar órdenes sobre señales, agujas ni vías.

### 1.6 Guardrails

El filtro está en `app/agents/guardrails.py` y se ejecuta antes de que la pregunta llegue al LLM:

- **Longitud.** Rechaza las preguntas de más de 500 caracteres. El mismo límite está en el modelo `ChatRequest` de `app/main.py`.
- **Órdenes de actuación.** Rechaza las preguntas que combinan un verbo de actuación (cambiar, modificar, activar, desviar, autorizar, ordenar, detener, paralizar, liberar, forzar, reiniciar, **cerrar**, **abrir** o **habilitar**) con un sustantivo de infraestructura (señal, aguja, enclavamiento, vía, circulación, movimiento, tren, bloqueo o semáforo) a menos de 40 caracteres. Por ejemplo, «cierra la vía de Atocha» se bloquea.
- **Instrucciones internas.** Rechaza los intentos de ignorar las instrucciones o de sacar el prompt del sistema.
- **Ámbito.** Rechaza las preguntas que no son de ferrocarril, salvo que contengan una palabra del dominio o una ruta.

### 1.7 RAG (procedimientos)

- Tengo 7 documentos en `data/procedimientos/`: `comunicacion`, `coordinacion_operadores`, `cortes_servicio`, `incidencias`, `incidencias_multiples_servicios`, `reanudacion_servicio` y `umbrales_retraso`. En el título de cada uno pone que es material ilustrativo, no documentación oficial.
- `app/rag/knowledge.py` parte cada documento en fragmentos según los encabezados `## `.
- Los fragmentos se indexan con TF-IDF (`ngram_range=(1,2)`, `sublinear_tf`, sin acentos y con una lista de palabras vacías en español). El título de la sección también entra en el texto indexado.
- La búsqueda devuelve como máximo 2 fragmentos, con una puntuación mínima de 0,05.
- Hay dos formatos de cita y conviene no confundirlos. En el texto de la respuesta, la plantilla de respaldo (`_render` en `rail_agent.py`, línea 191) escribe `Según «sección» (fuente):`. Cuando redacta el LLM, la cita depende de lo que pide el prompt del sistema. Aparte, la lista de citas que devuelve `/api/chat` la muestra la interfaz (`app.js`, línea 128) como `Fuentes: sección (fuente)`, solo si la respuesta trae citas. Esas citas salen únicamente de los resultados de `buscar_procedimiento`.

### 1.8 Interfaz

La página (`app/static/index.html` y `app/static/app.js`) muestra:

- **Resumen:** trenes en circulación, trenes con retraso severo, porcentaje de retraso, retraso medio y avisos activos.
- **Mapa:** Leaflet con teselas de OpenStreetMap. Cada tren se pinta según su retraso.
- **Retrasos y anomalías:** la lista de anomalías, ordenadas por gravedad, con un máximo de 15.
- **Incidencias:** los avisos oficiales de RadarDeTrenes, también con un máximo de 15.
- **Estaciones:** un selector de estación con sus próximas salidas.
- **Estado del sistema:** los datos de `/api/system`.
- **Consulta en lenguaje natural:** un formulario que envía la pregunta a `/api/chat`.
- **Actualización:** `setInterval(refreshAll, 30000)` vuelve a pedir todos los datos cada 30 segundos.

### 1.9 Monitorización

`app/metrics.py` expone estas métricas en `/metrics`:

- **Peticiones HTTP:** `ccf_http_requests_total` y `ccf_http_request_seconds` (latencia), registradas por un middleware.
- **RadarDeTrenes:** `ccf_upstream_requests_total` por resultado, `ccf_ingest_last_success_timestamp_seconds` e `ccf_ingest_errors_total`.
- **Red:** `ccf_trains_in_circulation`, `ccf_trains_delayed`, `ccf_network_delayed_percent` y `ccf_active_anomalies`.
- **Agente:** `ccf_agent_requests_total`.
- **Modelo:** `ccf_llm_tokens_total`, con las etiquetas `kind=prompt` y `kind=completion`.

El dashboard `grafana/dashboards/centro_control.json` tiene 11 paneles: peticiones por segundo, latencia p95, errores 5xx, llamadas a RadarDeTrenes, trenes en circulación, porcentaje de retrasos, anomalías activas, antigüedad de la última ingesta, peticiones del agente, tokens del modelo y errores de ingesta.

## 2. Cómo se ha desarrollado

### 2.1 Decisiones de diseño

**Estructura por capas.** Separé el código en `app/data` (fuentes), `app/analysis` (anomalías), `app/agents` (agente, guardrails, LLM y RAG), `app/static` (interfaz) y `app/metrics.py` (métricas). Así cada parte tiene una responsabilidad clara. (confirmar: el motivo real de la separación, por ejemplo si se debió a probar sin red ni LLM, y por qué descartasteis un módulo único) Los tests de `tests/` cubren el agente, el análisis, la API y la limpieza de datos. 

**Umbrales en variables de entorno.** `SEVERE_DELAY_MIN`, `CRITICAL_DELAY_MIN` y `CLUSTER_MIN` se pueden cambiar sin tocar el código. (confirmar: si fue una decisión vuestra y por qué)
- **Limitación actual:** los colores del mapa (`colorFor` en `app.js`) siguen fijos en 15 y 30 minutos, así que no leen esas variables.
- **Alternativa descartada:** fijarlos en el código, que obligaría a modificar y volver a desplegar la aplicación para cambiar un umbral.

**Guardrails antes del LLM.** La pregunta pasa primero por el filtro y solo después llega al modelo. Si fuera al revés, el modelo recibiría la pregunta sin filtrar y una orden de actuación podría llegar a la respuesta antes de que se comprobara. (confirmar: decisión vuestra; si no la tomasteis así, quitar el razonamiento)

**LLM opcional con reglas de respaldo.** La aplicación funciona sin modelo, porque el LLM depende de un servicio que puede no estar disponible. La evolución fue esta:
- Al principio el timeout era fijo, de 20 s. Con Ollama en CPU, una llamada llegaba a superar los 20 s, y el sistema caía a reglas sin avisar.
- El commit `6b5da72` lo cambió por `LLM_TIMEOUT_S`, que por defecto vale 120 s.

**Planificador.** Al principio usaba una expresión regular (`_plan`). Después lo cambié por un bucle acotado en el que el LLM elige herramientas de una lista permitida, con un máximo de 3 pasos (commit `c85f7a6`, «Mejorado el LLM»).
- **Limitación de la regex:** solo reconocía las frases que habíamos previsto. Una pregunta con otra forma se quedaba sin herramienta, y añadir una regla nueva cada vez no escalaba.

### 2.2 Tecnologías elegidas

**FastAPI** (`app/main.py`). Es un framework web de Python con validación de datos y documentación automática. (confirmar: si comparasteis Flask y Django)

**SQLite** (tabla `snapshots`, `app/data/store.py`). Es una base de datos en un fichero, sin servidor. Sigo pensando que es la opción adecuada: guardamos una fila por consulta y solo leemos el histórico reciente.
- **Alternativa:** PostgreSQL (confirmar: si la comparasteis de verdad y por qué la descartasteis; si no, quitar esta línea).

**RadarDeTrenes** (`app/data/radar_client.py`). Es la fuente que usamos para posiciones, tableros y avisos. Hay que enviar la cabecera `User-Agent` para que algunos endpoints no devuelvan 403 (ver 2.3).
- **Alternativa:** Renfe Data (confirmar: si la comparasteis de verdad y por qué la descartasteis; si no, quitar esta línea).

**Leaflet y OpenStreetMap** (`app/static/`). Leaflet 1.9.4 es una biblioteca de mapas libre, y OpenStreetMap proporciona las teselas. No hace falta clave de API. (confirmar: si valorasteis un mapa de pago y por qué lo descartasteis)

**TF-IDF** (`app/rag/knowledge.py`). Busca por palabras con pesos y no necesita modelos ni servicios externos. (confirmar: con qué preguntas lo probasteis y qué resultado dio; si no lo probasteis, quitar esta frase)
- **Alternativa:** embeddings (confirmar: si los probasteis; si no, quitar esta línea).

**LLM local con Ollama y `llama3.2:1b`** (`app/agents/llm.py`, `docker-compose.yml`). Ollama corre en el equipo anfitrión, no dentro de Compose, y los contenedores lo alcanzan en `host.docker.internal:11434`. Elegí un modelo local para que la app funcione sin una API de pago y sin enviar las consultas fuera (confirmar: si fue decisión vuestra y si comparasteis una API externa).
- **Tamaño:** elegí `llama3.2:1b` porque es el que puede correr en CPU con una latencia que aguanta la interfaz. (confirmar: si probasteis otros modelos de Ollama y qué latencia medisteis) En CPU, cada llamada tarda, y el planificador puede hacer hasta 4 llamadas por pregunta (3 para planificar y 1 para redactar).

- Fuera de Docker, `.env.example` usa `gpt-4o-mini` con `LLM_BASE_URL=https://api.openai.com/v1`.

**Prometheus y Grafana** (`app/metrics.py`, `grafana/`, `prometheus/prometheus.yml`). Prometheus lee `/metrics` cada 15 s y Grafana muestra esos datos en el dashboard. (confirmar: por qué esta pareja y si comparasteis otras herramientas de monitorización)

**Docker Compose** (`docker-compose.yml`). Con `docker compose up --build` se levantan la app, Prometheus (puerto 9090) y Grafana (puerto 3000). (confirmar: si comparasteis Compose con levantar cada servicio a mano)

**pytest** (`tests/`, `pytest.ini`). Ejecuta 22 pruebas repartidas en 4 ficheros: `test_agent.py`, `test_analysis.py`, `test_api.py` y `test_cleaning.py`.
- **Alternativa:** `unittest` (confirmar: si la comparasteis de verdad y por qué elegisteis pytest; si no, quitar esta línea).

**GitHub Actions** (`.github/workflows/ci.yml`). Es opcional. El workflow ejecuta `pytest -q` con Python 3.12 y después construye la imagen Docker.

### 2.3 Dificultades encontradas

**1. RadarDeTrenes devolvía 403** (confirmar que lo vivisteis) 
- **Síntoma:** las peticiones fallaban desde la aplicación.
- **Causa:** faltaba la cabecera `User-Agent`. El docstring de `radar_client.py` lo menciona.
- **Solución:** añadir la cabecera. La variable `RADAR_USER_AGENT` se lee en `app/config.py`, con el valor por defecto `CentroControlFerroviario/1.0 (educativo)`, y `app/data/radar_client.py` la envía en las cabeceras.
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

**2. El LLM tardaba más de 20 s en CPU**
- **Síntoma:** la aplicación mostraba respuestas de reglas sin que nadie las pidiera (confirmar si lo visteis así).
- **Causa:** el timeout estaba fijo en 20 s.
- **Solución:** `LLM_TIMEOUT_S`, con 120 s por defecto (commit `6b5da72`, `app/config.py`).
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

**3. Un proceso uvicorn antiguo ocupaba el puerto 8000** (confirmar que lo vivisteis) 
- **Síntoma:** Docker no respondía en ese puerto.
- **Causa:** seguía activo un proceso de una sesión anterior.
- **Solución:** detenerlo. En Windows se comprueba con la conexión al puerto.
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

**4. «Cierra la vía de Atocha» no se bloqueaba**
- **Síntoma:** la pregunta «cierra la vía de Atocha» no se bloqueaba (confirmar).
- **Causa:** el guardrail no incluía los verbos «cerrar» ni «abrir».
- **Solución:** ampliar la lista en `app/agents/guardrails.py`.
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

**5. El planificador por regex no podía razonar sobre preguntas nuevas**
- **Síntoma:** (confirmar qué visteis con el planificador por regex).
- **Solución:** bucle con LLM y lista permitida de herramientas, con validación de argumentos y respaldo por reglas (commit `c85f7a6`, `app/agents/rail_agent.py`).
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

**6. Git: rama `master` en el remoto** (confirmar si fue un problema vuestro; si no, quitar esta dificultad)
- **Síntoma:** al subir el repositorio se creó una rama `master` en el remoto que no tenía la historia de `main`.
- **Solución:** borrar esa rama. No se forzó ningún cambio en `main`.
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

**7. Configuración de pytest**
- **Síntoma:** (confirmar qué síntoma tuvisteis y en qué commit se añadió `pythonpath`).
- **Solución:** `pythonpath = .` y `testpaths = tests` en `pytest.ini`. El fichero está en el repositorio entregado.
- **Detección y tiempos:** (confirmar: quién lo vio, cuánto tardasteis en encontrar la causa y qué probasteis antes)

## 3. Entrega y estado del código

- **Repositorio.** El proyecto entregado es `https://github.com/Mariinaaa/Control_ferroviario`. Su rama `main` incluye el planificador con LLM (commit `c85f7a6`) y los guardrails de «cerrar» y «abrir».
- **Dónde se procesa.** Las anomalías se calculan en el servidor: `ingest.py` llama a `detect` y `/api/anomalies` las sirve. `app.js` solo las pide y las pinta.
- **CI.** El workflow de GitHub Actions del commit `fc14282` terminó con éxito. Si se sube un commit nuevo, hay que volver a comprobarlo.
- **Número de pruebas.** Ejecuté `python -m pytest -q` en la copia local del proyecto y pasaron las 22 pruebas (4,13 s).