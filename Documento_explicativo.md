# Explicación técnica del centro de control.
 
## 1. Qué hace la herramienta
 
Este proyecto sirve para ver cómo están funcionando los trenes de larga distancia. Muestra en un mapa dónde están los trenes, si llevan retraso y si hay algún problema.
 
También permite ver información de algunas estaciones y hacer preguntas sobre los trenes, sus rutas (por ejemplo, Madrid-Sevilla), posibles retrasos o incidencias.
 
El proyecto toma como punto de partida la idea de Trenes.pro de consultar la situación de los trenes en un mapa. A partir de esa idea como referencia, he desarrollado una herramienta propia que obtiene los datos de RadarDeTrenes, no de Trenes.pro, y que también incluye información de estaciones y avisos, detección de anomalías, un asistente y herramientas de monitorización. Los procedimientos que aparecen son ejemplos para explicar cómo funciona la herramienta. No son instrucciones oficiales de Renfe o Adif.

El mapa representa los retrasos con colores. La aplicación no muestra un tablero de llegadas con demora: el de estaciones solo contiene salidas. Tampoco consulta una fuente de incidencias de Adif por separado; muestra los avisos recibidos de RadarDeTrenes.
 
**Repositorio de GitHub:** https://github.com/Mariinaaa/centro-control-ferroviario (público).
 
## 2. Cómo se obtienen, limpian y guardan los datos
 
La herramienta obtiene información de los trenes a través de RadarDeTrenes. Para ello, se conecta a su página de datos (API) sin necesidad de contraseña.
 
De esta página obtiene tres tipos de información:
 
| Endpoint | Información que obtiene |
|---|---|
| `/fleet?type=ld` | Información de los trenes de larga distancia |
| `/stations/{code}/board-renfe` | Horarios y salidas de los trenes de una estación |
| `/alerts` | Avisos y problemas que hay en la red ferroviaria |
 
La herramienta actualiza la información automáticamente: los trenes (cada 60 segundos), las estaciones (cada 120 segundos) y los avisos (cada 300 segundos).
 
**Limpieza de los datos:**
 
Antes de mostrar la información, la herramienta revisa los datos para evitar errores.
 
Por ejemplo:
 
- Corrige algunos textos que aparecen con letras o símbolos incorrectos.
- Elimina los trenes que no tienen un identificador o una ubicación válida.
- Comprueba que las coordenadas estén dentro de una zona geográfica aproximada.
- Si un tren aparece con un retraso negativo, lo cambia a cero.
 
Así se evita mostrar, por ejemplo, un tren sin ubicación válida.
 
**Cómo se guarda la información:**
 
La herramienta utiliza dos formas de guardar los datos:
 
- **Memoria:** guarda la información más reciente de los trenes, estaciones y avisos mientras la aplicación está funcionando.
- **Base de datos SQLite:** guarda resúmenes de la información para poder consultarlos más adelante.
 
La base de datos no guarda todas las posiciones individuales de los trenes. Además, cuando se inicia la aplicación, la memoria empieza vacía y se vuelve a llenar al recibir nuevos datos.
 
Se utiliza SQLite porque permite guardar información en un archivo sin necesidad de instalar un servidor de base de datos. Para el tamaño actual del proyecto veo SQLite suficiente. Si en el futuro la aplicación necesitara gestionar más información, se podría pasar a PostgreSQL.
 
**¿Por qué se utiliza RadarDeTrenes?**
 
He utilizado RadarDeTrenes porque ofrece en una misma API los datos necesarios para el proyecto: posiciones de trenes, tableros de estaciones y avisos. Además, permite acceder a ellos sin necesidad de una clave o registro.
 
Otra opción sería utilizar Renfe Data, aunque para este proyecto habría que conectar varias fuentes y adaptar sus datos. En este proyecto se ha optado por RadarDeTrenes para simplificar esa conexión.

La aplicación tampoco consulta Trenalia. Se ha concentrado la integración en RadarDeTrenes para obtener las posiciones, las salidas y los avisos desde una sola API; añadir otras fuentes queda como posible ampliación.
 
La aplicación respeta los intervalos de actualización indicados y vuelve a intentar las consultas cuando se producen errores de conexión, respuestas 429 o errores 5xx. Antes de reutilizar los datos, convendría consultar las condiciones de uso y atribución de RadarDeTrenes y de las fuentes originales.
 
## 3. Cómo está organizada la herramienta y cómo funciona su API
 
Hay una tarea que se ejecuta en segundo plano y se encarga de actualizar los datos. Esta tarea se conecta a RadarDeTrenes, recoge los datos, los revisa y los guarda para que puedan utilizarse después.
 
La página web y el asistente consultan la información guardada en la propia aplicación, sin conectarse directamente a RadarDeTrenes.
 
**Rutas de la API:**
 
En el archivo `app/main.py` se encuentran las rutas que permiten acceder a las diferentes funciones:
 
| Ruta | Para qué sirve |
|---|---|
| `/` | Muestra la página principal |
| `/api/status` | Muestra el estado general de la aplicación |
| `/api/trains` | Muestra los trenes y sus retrasos |
| `/api/anomalies` | Muestra los posibles problemas detectados |
| `/api/alerts` | Muestra los avisos de la red |
| `/api/stations/{code}/board` | Muestra las salidas de una estación |
| `/api/system` | Muestra información del funcionamiento de la aplicación |
| `/api/chat` | Permite hacer preguntas al asistente |
| `/api/health` | Comprueba si la API funciona |
| `/metrics` | Muestra datos para controlar el funcionamiento |
 
Si RadarDeTrenes no responde, la herramienta intenta realizar de nuevo la conexión cuando se producen errores de conexión, respuestas 429 o errores del servidor 5xx.
 
Mientras tanto, puede seguir mostrando los últimos datos recibidos, aunque no estén actualizados.
 
Si la aplicación acaba de iniciarse y todavía no ha recibido datos nuevos, la información de los trenes aparecerá vacía.
 
### Tecnologías utilizadas
 
- **Python:** es el lenguaje principal de la aplicación. Se utiliza para obtener y procesar los datos, servir la API y ejecutar el asistente; se encarga de estas tareas utilizando las bibliotecas del proyecto.
- **FastAPI:** se utiliza para crear las rutas que permiten acceder a la información. He utilizado FastAPI porque se integra con Python y facilita la creación de las rutas y la validación de los datos.
- **Leaflet:** permite mostrar los trenes en un mapa utilizando OpenStreetMap. He utilizado Leaflet para mostrar las posiciones de los trenes sobre un mapa de OpenStreetMap.
- **TF-IDF:** permite buscar información en los documentos del proyecto y encontrar los textos más relacionados con las preguntas. Con TF-IDF se pueden buscar los textos más relacionados con cada pregunta directamente desde la aplicación, sin recurrir a servicios externos.
- **Cliente compatible con OpenAI y Ollama:** el cliente HTTP de `app/agents/llm.py` permite conectar el asistente con una API de modelos compatible, como Ollama. Esta opción permite usar un modelo local para redactar respuestas; el tiempo de espera se configura mediante la variable `LLM_TIMEOUT_S`, cuyo valor por defecto es de 120 segundos. Si el LLM falla o supera el tiempo de espera, el asistente recurre a sus propias reglas.
- **Prometheus y Grafana:** permiten controlar el funcionamiento de la aplicación y mostrar los resultados mediante gráficos. Se han elegido porque trabajan juntos y permiten ver fácilmente los datos y posibles errores.
- **Docker y Docker Compose:** Docker ejecuta la aplicación en un contenedor y Compose define la aplicación, Prometheus y Grafana como servicios. Así puedo iniciar los tres servicios con un solo comando y tener su configuración guardada en el proyecto.
- **pytest y GitHub Actions:** pytest ejecuta las pruebas automáticas y GitHub Actions las ejecuta en cada `push` o solicitud de extracción, antes de comprobar la construcción de la imagen Docker. Esto permite detectar errores y verificar la imagen de forma automática.
 
## 4. Detección de anomalías
 
La herramienta permite detectar posibles problemas en los trenes y en las estaciones, como retrasos importantes o varios trenes afectados por una misma incidencia.
 
Los umbrales de detección se pueden cambiar mediante las variables de entorno `SEVERE_DELAY_MIN`, `CRITICAL_DELAY_MIN` y `CLUSTER_MIN`. Por defecto, considera: retraso importante (a partir de 15 minutos), retraso crítico (a partir de 30 minutos) y grupo de trenes afectados (al menos 3 trenes). Los colores del mapa no se actualizan con estas variables: utilizan límites fijos de 15 y 30 minutos.
 
**¿Qué problemas puede detectar?**
 
Con los valores predeterminados, la herramienta detecta estos tipos de anomalías:
 
- **Retrasos individuales:** detecta los trenes que llevan 15 minutos o más de retraso. Si llegan a 30 minutos, el problema se considera más grave.
- **Varios trenes afectados:** detecta posibles problemas comunes cuando al menos 3 trenes retrasados tienen la misma próxima parada.
- **Problemas en estaciones:** detecta incidencias cuando hay al menos 3 trenes retrasados en una estación y existe un aviso oficial relacionado.
- **Desviación de la red:** compara el porcentaje actual de trenes retrasados con la mediana de los registros anteriores. Necesita al menos 5 registros y genera una alerta cuando el porcentaje alcanza tanto el 10 % como el doble de la referencia.
 
**Gravedad de los problemas con los valores predeterminados:**
 
- **Gravedad media:** cuando un tren tiene entre 15 y menos de 30 minutos de retraso, o cuando hay entre 3 y 5 trenes afectados por un mismo problema.
- **Gravedad alta:** cuando un tren tiene 30 minutos o más de retraso, cuando hay 6 o más trenes afectados por un mismo problema, o cuando se detecta una desviación de la red o una incidencia de estación.
 
La lógica de esta función se encuentra en `app/analysis/anomalies.py`.
 
## 5. Agente y medidas de seguridad
 
La herramienta cuenta con un asistente que permite hacer preguntas sobre el estado de los trenes y la red ferroviaria.
 
Este asistente puede: consultar el estado de los trenes y las anomalías, buscar un tren concreto, buscar trenes por el origen y el destino del trayecto y consultar los procedimientos incluidos en el proyecto. La búsqueda de rutas admite ambos sentidos, pero no busca paradas intermedias.
 
**¿Cómo funciona el asistente?**
 
Cuando recibe una pregunta, el asistente comprueba qué información necesita, consulta los datos correspondientes y prepara la respuesta.
 
Si está conectado a un modelo de inteligencia artificial, este ayuda a redactar la respuesta utilizando la información obtenida. Si la inteligencia artificial falla, el asistente puede responder igualmente utilizando sus propias reglas.
 
Las reglas deciden qué herramientas se pueden utilizar; la inteligencia artificial ayuda a explicar los resultados, pero no decide qué operaciones realizar.
 
**Medidas de seguridad:**
 
Para evitar determinados usos, el asistente cuenta con estas restricciones:
 
- No permite preguntas de más de 500 caracteres.
- No acepta órdenes para modificar el funcionamiento de los trenes, como cambiar señales o vías.
- Bloquea preguntas que intentan cambiar sus instrucciones o acceder a información interna.
- Solo responde a preguntas relacionadas con el ámbito ferroviario.
 
Además, si la conexión con la inteligencia artificial falla o tarda demasiado, la herramienta utiliza su sistema de respuesta por reglas.
 
## 6. Búsqueda de procedimientos (RAG)
 
La herramienta incluye un sistema que permite buscar información dentro de los documentos del proyecto para responder preguntas sobre procedimientos ferroviarios.
 
Este sistema utiliza 7 documentos guardados en la carpeta `data/procedimientos/`.
 
**¿Cómo funciona?**
 
- Lee los 7 documentos y los divide en pequeños apartados para facilitar la búsqueda.
- Cuando el usuario hace una pregunta, busca los apartados que más se parecen a ella.
- Selecciona como máximo los 2 resultados más relacionados con la pregunta.
- Indica el nombre del documento y el apartado de donde ha obtenido la información.
 
El asistente utiliza esos fragmentos para responder y mostrar de dónde procede la información.
 
Estos procedimientos son ejemplos orientativos y no documentos oficiales de Renfe o Adif.
 
## 7. Interfaz web
 
Desde la página web se puede consultar la información de los trenes y acceder a las distintas funciones del proyecto.
 
En la página se pueden ver:
 
- **Resumen general:** muestra datos sobre los trenes, los retrasos y los avisos.
- **Mapa:** muestra dónde se encuentran los trenes.
- **Anomalías y avisos:** muestra los problemas detectados y los avisos oficiales.
- **Estaciones:** permite elegir una estación y consultar las próximas salidas de trenes.
- **Estado del sistema:** muestra si la aplicación está funcionando correctamente.
- **Asistente:** permite hacer preguntas sobre los trenes y consultar información.
 
La página obtiene los datos de la propia aplicación e intenta actualizarlos automáticamente cada 30 segundos.
 
**Mapa y colores:**
 
El mapa utiliza OpenStreetMap para mostrar la ubicación de los trenes.
 
Los trenes aparecen con diferentes colores según su retraso: **verde azulado** (menos de 15 minutos), **naranja** (entre 15 y menos de 30 minutos) y **rojo** (30 minutos o más).
 
Así se puede distinguir en el mapa qué trenes llevan más retraso.
 
**Avisos y estaciones:**
 
Las anomalías también aparecen con colores según su gravedad: **rojo** (problemas graves) y **naranja** (problemas de gravedad media).
 
Si el servidor no tiene tablero para la estación, responde con un error 404 y la página muestra «Sin datos de esta estación todavía.». La página también muestra ese mensaje ante otros errores de consulta. Si la consulta funciona, pero no hay salidas registradas, la tabla muestra los encabezados sin filas de salidas.
 
## 8. Métricas y Grafana
 
La herramienta utiliza **Prometheus y Grafana** para controlar cómo funciona la aplicación y mostrar sus datos mediante gráficos.
 
**¿Qué información se controla?**
 
Se recogen dos tipos de datos:
 
- **Funcionamiento de la aplicación:** número de peticiones recibidas, latencia HTTP por ruta (`ccf_http_request_seconds`), errores, conexiones con RadarDeTrenes, consultas al asistente y uso de la inteligencia artificial.
- **Estado de los trenes:** número de trenes en circulación, trenes con retraso, porcentaje de retrasos y anomalías detectadas.
 
> También se controla el uso de la inteligencia artificial mediante un contador de tokens. Si no se utiliza el modelo, no se suman nuevos tokens. Este contador es acumulado, por lo que solo permanece en cero si no ha habido ninguna llamada correcta al modelo desde que se inició la aplicación.
 
**Dashboard de Grafana:**
 
El archivo `grafana/dashboards/centro_control.json` contiene la configuración de un panel de Grafana con 11 gráficos para mostrar toda esta información.
 
Docker Compose configura automáticamente la conexión con Prometheus y carga el panel de Grafana.
 
Además, algunos gráficos muestran un cero cuando todavía no hay datos disponibles, para evitar que aparezcan vacíos.
 
## 9. Docker, pruebas y comprobaciones
 
La herramienta utiliza Docker para iniciar y ejecutar sus diferentes partes de forma sencilla.
 
Al ejecutar `docker compose up --build`, se inician tres servicios:
 
- **Aplicación:** donde funciona la herramienta.
- **Prometheus:** recoge los datos sobre el funcionamiento.
- **Grafana:** muestra esos datos mediante gráficos.
 
También se puede conectar la aplicación con Ollama para utilizar inteligencia artificial. Para ello, se configura la dirección de conexión. En Docker Compose, el modelo predeterminado es `llama3.2:1b`; fuera de Docker, la configuración de la aplicación usa `gpt-4o-mini` por defecto. Ambos se pueden cambiar mediante `LLM_MODEL`.
 
**Pruebas automáticas:**
 
El proyecto utiliza GitHub Actions para comprobar automáticamente que todo funciona correctamente cada vez que se realizan cambios en el código o se envían nuevas modificaciones.
 
Primero ejecuta las pruebas con Python 3.12 y después comprueba que la imagen de Docker se puede construir correctamente.
 
Los resultados de estas comprobaciones se pueden consultar en la pestaña Actions de GitHub.
 
**Pruebas del proyecto:**
 
El proyecto cuenta con 19 pruebas automáticas, que comprueban diferentes partes de la herramienta:
 
- **5 pruebas:** comprueban el funcionamiento del asistente y sus medidas de seguridad.
- **4 pruebas:** comprueban la detección de anomalías.
- **6 pruebas:** comprueban las rutas de la API, el chat y las métricas.
- **4 pruebas:** comprueban que los datos se limpian correctamente.
 
## 10. Incidencias y decisiones de diseño
 
Durante el desarrollo del proyecto aparecieron algunas dificultades que fue necesario solucionar.
 
**Problemas encontrados:**
 
- **Conexión con RadarDeTrenes:** al principio, la API podía devolver un error 403 porque no identificaba correctamente la aplicación. Se solucionó configurando una cabecera llamada `User-Agent`, que permite identificar al cliente que realiza las peticiones.
- **Configuración de las pruebas:** el archivo `pytest.ini` incluye `pythonpath = .` para que Python encuentre los módulos del proyecto al ejecutar las pruebas. No se ha podido consultar el registro de la ejecución inicial de GitHub Actions, por lo que no se puede precisar su error.
 
**Decisiones de diseño:**
 
También tuve que decidir cómo organizar algunas partes del proyecto y cómo resolver ciertos aspectos de su funcionamiento:
 
- **Guardar los datos de dos formas:** la información actual de los trenes se guarda en la memoria de la aplicación, mientras que los resúmenes se almacenan en SQLite para poder consultar datos anteriores.
- **Funcionamiento del asistente:** el asistente utiliza unas reglas para decidir qué información consultar. Si se utiliza inteligencia artificial, esta solo ayuda a redactar las respuestas, pero no puede realizar operaciones ni controlar los trenes.
- **Búsqueda de procedimientos:** la herramienta busca información en los documentos del proyecto y muestra de qué documento y apartado obtiene los resultados. Sin embargo, puede tener dificultades para encontrar información si se utilizan palabras diferentes a las de los documentos.
- **Colores y umbrales:** los umbrales de anomalías se pueden configurar, pero los colores del mapa están fijados en 15 y 30 minutos. Si se cambian los umbrales, el color y la gravedad pueden dejar de coincidir; habría que adaptar también el mapa para mantenerlos sincronizados.
- **Facilidad de instalación:** se utiliza Docker Compose para iniciar la aplicación, Prometheus y Grafana de forma conjunta, sin tener que configurar cada servicio por separado.
 
**Infraestructura como código (IaC):**
 
El proyecto no utiliza herramientas específicas de infraestructura como código (IaC), como Terraform o Ansible. Se utiliza Docker Compose para iniciar los servicios de la aplicación, pero no se ha desarrollado una configuración completa de infraestructura mediante herramientas de IaC.
 
Con esta configuración se pueden iniciar los servicios juntos y consultar los últimos datos recibidos aunque falle temporalmente la conexión con RadarDeTrenes.
