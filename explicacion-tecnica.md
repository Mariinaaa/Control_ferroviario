# **Explicación técnica del centro de control**

## **1. Qué hace la herramienta**
Mi proyecto sirve para consultar el estado de los trenes de larga distancia. En un mapa puedo ver dónde están, si llevan retraso y si existe algún problema durante el trayecto.

También se puede consultar información de estaciones y preguntar al asistente por trenes, rutas (como Madrid-Sevilla) o posibles incidencias.

La idea surgió al conocer Trenes.pro, pero he desarrollado mi propia aplicación. Para obtener los datos utilizo RadarDeTrenes, no Trenes.pro. También he añadido detección de anomalías, avisos, un asistente y herramientas de monitorización.

Los procedimientos incluidos son ejemplos para explicar el funcionamiento. No son instrucciones oficiales de Renfe o Adif.

El mapa muestra los retrasos mediante colores. El tablero de estaciones solo ofrece salidas, no llegadas. Tampoco consulto directamente las incidencias de Adif: muestro los avisos que recibo de RadarDeTrenes.

**Repositorio de GitHub:** [https://github.com/Mariinaaa/Control_ferroviario](https://github.com/Mariinaaa/Control_ferroviario?utm_source=chatgpt.com) (público).

## **2. Cómo obtengo y guardo los datos**
La información llega desde la API de RadarDeTrenes, que puedo consultar sin contraseña.

Utilizo tres endpoints:

Endpoint | Información

`/fleet?type=ld` | Trenes de larga distancia

`/stations/{code}/board-renfe` | Horarios y salidas de estaciones

`/alerts` | Avisos e incidencias de la red

Los datos se actualizan automáticamente: los trenes cada 60 segundos, las estaciones cada 120 y los avisos cada 300.

### **Limpieza de datos**
Antes de mostrar la información compruebo que sea válida. Corrijo caracteres incorrectos, descarto trenes sin identificador o posición válida y reviso sus coordenadas. Si aparece un retraso negativo, lo cambio por cero.

### **Almacenamiento**
Guardo los datos de dos maneras:

- **Memoria:** conserva la información más reciente mientras la aplicación está funcionando.
- **SQLite:** almacena resúmenes para poder consultar información posteriormente.
No guardo todas las posiciones de los trenes. Al iniciar la aplicación, la memoria está vacía hasta que llegan los primeros datos.

He elegido SQLite porque es sencilla y no necesita un servidor adicional. Para un proyecto más grande podría utilizar PostgreSQL.

### **¿Por qué RadarDeTrenes?**
Me proporciona en una sola API las posiciones, las salidas de las estaciones y los avisos. Además, no necesita registro ni credenciales.

Renfe Data también ofrece datos oficiales, pero tendría que conectar y adaptar varias fuentes. Por eso he preferido RadarDeTrenes. Tampoco utilizo Trenalia, aunque podría añadir otras fuentes en el futuro.

Si se producen errores de conexión, respuestas 429 o errores 5xx, vuelvo a intentar la petición. También habría que revisar las condiciones de uso y atribución de los datos.

## **3. Arquitectura y API**
La aplicación tiene una tarea en segundo plano que se conecta a RadarDeTrenes, recoge los datos, los comprueba y los guarda.

La web y el asistente utilizan esa información almacenada. No se conectan directamente a RadarDeTrenes.

### **Rutas de la API**
Están definidas en `app/main.py`:

Ruta | Función

`/` | Página principal

`/api/status` | Estado general

`/api/trains` | Trenes y retrasos

`/api/anomalies` | Anomalías detectadas

`/api/alerts` | Avisos de la red

`/api/stations/{code}/board` | Salidas de una estación

`/api/system` | Información del sistema

`/api/chat` | Asistente

`/api/health` | Comprueba si funciona la API

`/metrics` | Métricas de funcionamiento

Si RadarDeTrenes falla, intento conectarme de nuevo. Mientras tanto, sigo mostrando los últimos datos recibidos, aunque puedan estar desactualizados. Al iniciar la aplicación, los trenes aparecen vacíos hasta recibir información.

### **Tecnologías utilizadas**

- **FastAPI:** lo utilizo para crear las rutas de la API y trabajar con datos JSON.
- **Leaflet y OpenStreetMap:** permiten mostrar los trenes en un mapa interactivo sin tener que desarrollar uno propio.
- **TF-IDF:** lo utilizo para buscar información en los siete documentos de procedimientos. Es sencillo y funciona sin servicios externos.
- **Ollama:** permite utilizar un modelo de inteligencia artificial local. También puedo conectar una API externa compatible. Si no hay modelo disponible, el asistente sigue funcionando mediante reglas.
- **Prometheus y Grafana:** los utilizo para recoger las métricas y mostrarlas en gráficos.
- **Docker Compose:** permite iniciar la aplicación, Prometheus y Grafana con un solo comando.
- **pytest y GitHub Actions:** sirven para ejecutar pruebas automáticas y comprobar que la imagen Docker se construye correctamente.

## **4. Detección de anomalías**
La aplicación busca posibles problemas en los trenes, como retrasos importantes o varios trenes afectados por una misma incidencia.

Los valores se pueden modificar mediante estas variables de entorno:

- `SEVERE_DELAY_MIN`
- `CRITICAL_DELAY_MIN`
- `CLUSTER_MIN`
Por defecto, considero importante un retraso de 15 minutos, crítico uno de 30 y detecto grupos a partir de 3 trenes. Los colores del mapa siguen utilizando siempre los límites de 15 y 30 minutos.

### **Tipos de anomalías**

- **Retrasos individuales:** detecta trenes con 15 minutos o más de retraso.
- **Varios trenes afectados:** busca al menos 3 trenes retrasados con la misma próxima parada.
- **Problemas en estaciones:** detecta al menos 3 trenes retrasados cuando existe un aviso oficial relacionado.
- **Desviación de la red:** compara el porcentaje de retrasos actual con la mediana de registros anteriores. Necesita al menos 5 registros y genera una alerta cuando alcanza el 10 % o el doble de la referencia.

### **Gravedad**

- **Media:** retrasos de entre 15 y menos de 30 minutos, o entre 3 y 5 trenes afectados.
- **Alta:** retrasos de 30 minutos o más, 6 o más trenes afectados, desviaciones de la red o incidencias en estaciones.
Esta parte está implementada en `app/analysis/anomalies.py`.

## **5. Agente y medidas de seguridad**
He incluido un asistente para consultar información sobre trenes, retrasos, anomalías, rutas y procedimientos.

Puede buscar trenes por origen y destino en ambos sentidos, aunque no busca paradas intermedias.

### **¿Cómo funciona?**
Su funcionamiento está en `app/agents/rail_agent.py`.

Cuando tengo un modelo LLM configurado, `_llm_plan` elige qué herramientas utilizar. Puede escoger entre las cinco definidas en `TOOL_DOCS`, ejecutar como máximo tres pasos y utilizar argumentos validados.

Si el modelo falla, no está configurado o devuelve información incorrecta, entra en funcionamiento `_plan`, que utiliza expresiones regulares para seleccionar las herramientas.

El campo `planner` de `/api/chat` indica si se han utilizado `"llm"` o `"reglas"`.

La IA también puede ayudar a redactar las respuestas, pero nunca puede controlar los trenes ni modificar la red ferroviaria.

### **Seguridad**
He añadido varias restricciones:

- Las preguntas no pueden superar los 500 caracteres.
- No se permiten órdenes para cambiar señales o vías.
- Se bloquean intentos de modificar las instrucciones o acceder a información interna.
- Solo responde a cuestiones relacionadas con el ámbito ferroviario.

## **6. Búsqueda de procedimientos (RAG)**
He incorporado un buscador que permite al asistente consultar documentos del proyecto y responder preguntas sobre procedimientos ferroviarios.

Utilizo 7 documentos guardados en `data/procedimientos/`.

Cuando recibe una pregunta, divide los documentos en apartados y busca los que más se parecen a ella. Selecciona como máximo los 2 resultados más relevantes e indica el documento y el apartado de donde procede la información.

Así puedo consultar los procedimientos y conocer la fuente de las respuestas.

Estos documentos son ejemplos orientativos, no documentación oficial de Renfe o Adif.

## **7. Interfaz web**
He creado una página web desde la que se puede consultar toda la información.

Incluye estos apartados:

- **Resumen general:** muestra el estado de los trenes, retrasos y avisos.
- **Mapa:** permite ver la ubicación de los trenes.
- **Anomalías y avisos:** muestra los problemas detectados.
- **Estaciones:** permite consultar las próximas salidas.
- **Estado del sistema:** indica si la aplicación funciona correctamente.
- **Asistente:** permite realizar preguntas sobre los trenes.
La página intenta actualizar los datos cada 30 segundos.

### **Mapa y colores**
Utilizo OpenStreetMap para representar los trenes. Los colores indican el retraso:

- **Verde azulado:** menos de 15 minutos.
- **Naranja:** entre 15 y menos de 30 minutos.
- **Rojo:** 30 minutos o más.
Las anomalías también aparecen en naranja o rojo dependiendo de su gravedad.

### **Avisos y estaciones**
Si no hay un tablero disponible para una estación, el servidor devuelve un error 404 y aparece el mensaje «Sin datos de esta estación todavía.».

También se muestra ese mensaje si ocurre otro error durante la consulta. Si la consulta funciona pero no hay salidas, aparece la tabla vacía con sus encabezados.

## **8. Métricas y Grafana**
Para controlar el funcionamiento del proyecto utilizo **Prometheus y Grafana**.

Registro dos grupos de datos:

- **Aplicación:** peticiones recibidas, latencia HTTP (`ccf_http_request_seconds`), errores, conexiones con RadarDeTrenes, consultas al asistente y uso de IA.
- **Trenes:** número de trenes en circulación, retrasos, porcentaje de retrasos y anomalías.
También cuento los tokens utilizados por la inteligencia artificial. El contador es acumulativo y solo permanece a cero si no se ha realizado ninguna llamada correcta al modelo desde que arrancó la aplicación.

### **Dashboard de Grafana**
El panel está configurado en `grafana/dashboards/centro_control.json` y contiene 11 gráficos.

Docker Compose configura la conexión con Prometheus y carga el panel automáticamente. Algunos gráficos muestran cero cuando todavía no hay datos, para evitar que aparezcan vacíos.

## **9. Docker, pruebas y comprobaciones**
Utilizo Docker para iniciar todos los servicios del proyecto.

Con este comando:

```
docker compose up --build
```

Se inician tres servicios:

- **Aplicación:** ejecuta mi herramienta.
- **Prometheus:** recoge las métricas.
- **Grafana:** muestra los datos mediante gráficos.
También puedo conectar Ollama para utilizar inteligencia artificial. En Docker Compose se utiliza `llama3.2:1b` por defecto y, fuera de Docker, `gpt-4o-mini`. Ambos se pueden cambiar mediante `LLM_MODEL`.

### **Pruebas automáticas**
Utilizo GitHub Actions para comprobar los cambios del código. Primero ejecuta las pruebas con Python 3.12 y después comprueba que la imagen Docker se construye correctamente.

Los resultados se pueden consultar en la pestaña **Actions** de GitHub.

### **Pruebas del proyecto**
Actualmente tengo 22 pruebas automáticas:

- **8 pruebas:** asistente y seguridad.
- **4 pruebas:** detección de anomalías.
- **6 pruebas:** API, chat y métricas.
- **4 pruebas:** limpieza de datos.

## **10. Incidencias y decisiones de diseño**
Durante el desarrollo me encontré con varios problemas que tuve que solucionar.

### **Problemas encontrados**

- **Conexión con RadarDeTrenes:** al principio recibía errores 403 porque la API no identificaba correctamente mi aplicación. Lo solucioné configurando la cabecera `User-Agent`.
- **Configuración de las pruebas:** añadí `pythonpath = .` en `pytest.ini` para que Python encuentre los módulos. No pude consultar el registro de la primera ejecución de GitHub Actions, por lo que desconozco el error exacto.
- **Tiempo de respuesta:** Ollama puede tardar bastante utilizando la CPU. Por eso existe `LLM_TIMEOUT_S`, cuyo valor predeterminado es de 120 segundos. Si falla, el asistente puede recurrir a las reglas.
- **Selección de herramientas:** antes se utilizaban únicamente reglas. Ahora también puede decidir el modelo entre herramientas permitidas, con un máximo de tres pasos.
- **Seguridad:** como una orden puede escribirse de muchas maneras, sigo necesitando probar los filtros con distintas expresiones.
- **Puerto ocupado:** si el puerto 8000 está siendo utilizado, debo liberarlo o configurar otro antes de iniciar la aplicación.

### **Decisiones de diseño**

- **Almacenamiento:** he decidido guardar los datos actuales en memoria y los resúmenes en SQLite para poder consultar información anterior.
- **Búsqueda de procedimientos:** el sistema muestra de qué documento obtiene la información, aunque puede tener dificultades si se utilizan palabras diferentes a las originales.
- **Instalación:** he elegido Docker Compose porque permite iniciar la aplicación, Prometheus y Grafana juntos sin configurarlos por separado.

### **Infraestructura como código (IaC)**
No he utilizado herramientas específicas como Terraform o Ansible. Docker Compose me permite iniciar los servicios, pero no he desarrollado una solución completa de infraestructura como código.

Con esta configuración puedo arrancar todo el proyecto y seguir consultando los últimos datos recibidos aunque RadarDeTrenes deje de responder temporalmente.