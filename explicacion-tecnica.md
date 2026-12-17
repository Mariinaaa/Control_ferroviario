# **Explicación técnica del centro de control**

<<<<<<< HEAD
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
=======
El mapa representa los retrasos con colores. La aplicación no tiene un tablero de llegadas con demoras, porque el de estaciones solo muestra salidas. Tampoco consultamos por separado una fuente de incidencias de Adif: los avisos que se muestran son los que recibimos de RadarDeTrenes.
 
**Repositorio de GitHub:** https://github.com/Mariinaaa/Control_ferroviario (público).
 
## 2. Cómo se obtienen, limpian y guardan los datos
 
Los datos de los trenes llegan desde RadarDeTrenes. Nos conectamos a su página de datos (API) sin necesidad de contraseña.
 
De esa API sacamos tres tipos de información:
 
| Endpoint | Información que obtiene |
|---|---|
| `/fleet?type=ld` | Información de los trenes de larga distancia |
| `/stations/{code}/board-renfe` | Horarios y salidas de los trenes de una estación |
| `/alerts` | Avisos y problemas que hay en la red ferroviaria |
 
La aplicación actualiza los datos sola. Los trenes se refrescan cada 60 segundos, las estaciones cada 120 y los avisos cada 300.
 
**Limpieza de los datos:**
 
Antes de mostrar nada, revisamos los datos para evitar errores.
 
Algunos textos llegan con letras o símbolos mal codificados, así que los corregimos. Los trenes que no tienen identificador o cuya ubicación no es válida se descartan. También comprobamos que las coordenadas caigan dentro de una zona geográfica aproximada. Si un tren aparece con un retraso negativo, lo ponemos a cero.
 
Gracias a esto no llega a la pantalla, por ejemplo, un tren sin ubicación válida.
 
**Cómo se guarda la información:**
 
Usamos dos formas de guardar los datos. La primera es la memoria: mientras la aplicación está en marcha, ahí se guarda lo más reciente de trenes, estaciones y avisos. La segunda es una base de datos SQLite, donde se almacenan resúmenes que podemos consultar más adelante.
 
La base de datos no guarda todas las posiciones de los trenes, solo resúmenes. Y cuando arrancamos la aplicación, la memoria empieza vacía y se va llenando con los primeros datos que llegan.
 
Elegimos SQLite porque guarda la información en un archivo y no hace falta instalar ningún servidor de base de datos. Para un proyecto de este tamaño nos pareció la opción más sencilla. Si la aplicación creciera mucho, habría que plantearse PostgreSQL.
 
**¿Por qué se utiliza RadarDeTrenes?**
 
Nos decantamos por RadarDeTrenes porque tiene en una sola API todo lo que necesitábamos: posiciones de trenes, tableros de estaciones y avisos. Además, se puede usar sin clave ni registro.
 
Renfe Data también publica datos abiertos oficiales, pero para usarlos habría que conectar y adaptar varios conjuntos de datos distintos. Para simplificar esa parte, preferimos RadarDeTrenes.

Tampoco consultamos Trenalia. Hemos concentrado la integración en RadarDeTrenes para sacar posiciones, salidas y avisos desde una única fuente. Añadir otras fuentes queda como posible ampliación.
 
Para no hacer peticiones innecesarias, la aplicación respeta los intervalos de actualización indicados y vuelve a intentar la consulta si hay errores de conexión, respuestas 429 o errores 5xx. Antes de reutilizar estos datos, habría que revisar las condiciones de uso y atribución de RadarDeTrenes y de las fuentes originales.
 
## 3. Cómo está organizada la herramienta y cómo funciona su API
 
La aplicación tiene una tarea que corre en segundo plano. Se conecta a RadarDeTrenes, recoge los datos, los revisa y los guarda para usarlos después.
 
La página web y el asistente no se conectan directamente a RadarDeTrenes. Leen la información que ya está guardada en la propia aplicación.
 
**Rutas de la API:**
 
Las rutas que dan acceso a cada función están definidas en `app/main.py`:
 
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
 
Si RadarDeTrenes no responde, la aplicación lo intenta de nuevo cuando hay errores de conexión, respuestas 429 o errores del servidor 5xx. Mientras tanto, seguimos enseñando los últimos datos recibidos, aunque ya no estén al día.
 
Si la aplicación acaba de arrancar y todavía no ha recibido datos nuevos, la información de los trenes aparece vacía.
 
### Tecnologías utilizadas
 
- **FastAPI:** crea la API que usa la página y el asistente. Nos permite definir las rutas y trabajar con JSON de forma sencilla. Podríamos usar Flask, pero necesitaríamos adaptar la API.
- **Leaflet y OpenStreetMap:** muestran los trenes en un mapa interactivo sin tener que hacerlo desde cero. Otra opción sería Google Maps, teniendo en cuenta sus condiciones y posibles costes. Sin el mapa, los datos se consultarían principalmente en tablas.
- **TF-IDF:** busca en los siete documentos de procedimientos. Es sencillo para una colección pequeña y funciona sin modelos de embeddings. Estos podrían reconocer mejor palabras distintas, pero añadirían complejidad. Sin el buscador, el asistente no podría recuperar y citar los fragmentos de la misma manera.
- **Ollama:** permite usar un modelo local para elegir herramientas y redactar respuestas. También se puede conectar una API externa compatible, aunque dependeríamos de otro servicio y de sus posibles costes. Sin modelo, el asistente sigue funcionando con reglas, pero es menos flexible. En CPU, Ollama puede tardar en responder.
- **Prometheus y Grafana:** recogen y muestran métricas de la aplicación y los trenes. Podríamos revisar solo los registros, pero sería más difícil ver cómo evolucionan los datos. Sin ellos tendríamos menos información sobre el funcionamiento del sistema.
- **Docker Compose:** arranca la aplicación, Prometheus y Grafana juntos. También se pueden instalar por separado, pero hay que configurarlos y conectarlos manualmente.
- **pytest y GitHub Actions:** pytest comprueba partes de la aplicación y el workflow está configurado para ejecutar las pruebas y construir la imagen Docker. Sin ellos habría que hacer más comprobaciones a mano.
 
## 4. Detección de anomalías
 
La aplicación intenta detectar posibles problemas en trenes y estaciones, como retrasos importantes o varios trenes afectados por la misma incidencia.
 
Los umbrales se pueden cambiar con las variables de entorno `SEVERE_DELAY_MIN`, `CRITICAL_DELAY_MIN` y `CLUSTER_MIN`. Si no se tocan, se usan estos valores: retraso importante a partir de 15 minutos, retraso crítico a partir de 30 y grupo de trenes afectados con al menos 3 trenes. Ojo con esto: los colores del mapa no cambian con estas variables, porque siempre usan los límites fijos de 15 y 30 minutos.
 
**¿Qué problemas puede detectar?**
 
Con los valores predeterminados, la aplicación detecta cuatro tipos de anomalías:
 
- **Retrasos individuales:** marca los trenes que llevan 15 minutos o más de retraso. Si llegan a 30, el problema pasa a considerarse más grave.
- **Varios trenes afectados:** detecta posibles problemas comunes cuando al menos 3 trenes retrasados tienen la misma próxima parada.
- **Problemas en estaciones:** salta una incidencia cuando hay al menos 3 trenes retrasados en una estación y existe un aviso oficial relacionado.
- **Desviación de la red:** compara el porcentaje actual de trenes retrasados con la mediana de los registros anteriores. Necesita al menos 5 registros y genera una alerta cuando el porcentaje llega tanto al 10 % como al doble de la referencia.
 
**Gravedad con los valores predeterminados:**
 
- **Gravedad media:** cuando un tren tiene entre 15 y menos de 30 minutos de retraso, o cuando entre 3 y 5 trenes se ven afectados por el mismo problema.
- **Gravedad alta:** cuando un tren tiene 30 minutos o más de retraso, cuando 6 o más trenes se ven afectados por el mismo problema, o cuando se detecta una desviación de la red o una incidencia de estación.
 
La lógica de esta función está en `app/analysis/anomalies.py`.
 
## 5. Agente y medidas de seguridad
 
La aplicación incluye un asistente para hacer preguntas sobre el estado de los trenes y de la red ferroviaria.
 
El asistente puede consultar el estado de los trenes y las anomalías, buscar un tren concreto, buscar trenes según el origen y el destino del trayecto y consultar los procedimientos incluidos en el proyecto. La búsqueda de rutas funciona en los dos sentidos, pero no tiene en cuenta las paradas intermedias.
 
**¿Cómo funciona el asistente?**

El funcionamiento está en `app/agents/rail_agent.py`. Cuando hay un modelo LLM configurado, `_llm_plan` decide qué herramientas consultar. Solo puede escoger entre las cinco definidas en `TOOL_DOCS`, ejecutar como máximo tres pasos y recibir argumentos validados. La respuesta de `/api/chat` incluye `planner: "llm"` o `planner: "reglas"` para indicar quién tomó esa decisión.
 
Si el LLM no está configurado, falla, devuelve JSON no válido o pide una herramienta o argumento inválido, `_plan` selecciona las herramientas con expresiones regulares y es el plan de respaldo. El LLM se puede usar también para redactar la respuesta final, pero el agente nunca ejecuta operaciones sobre la red ni controla trenes.
 
**Medidas de seguridad:**
 
Hemos añadido varias medidas para evitar usos incorrectos:
 
- No se aceptan preguntas de más de 500 caracteres.
- No se admiten órdenes para modificar el funcionamiento de los trenes, como cambiar señales o vías.
- Se bloquean las preguntas que intentan cambiar las instrucciones del asistente o acceder a información interna.
- Solo se responde a preguntas relacionadas con el ámbito ferroviario.
 
## 6. Búsqueda de procedimientos (RAG)
 
Para responder preguntas sobre procedimientos ferroviarios, hemos montado un sistema que busca información dentro de los documentos del proyecto.
 
Este sistema usa 7 documentos guardados en la carpeta `data/procedimientos/`.
 
**¿Cómo funciona?**
 
- Lee los 7 documentos y los divide en apartados pequeños para que la búsqueda sea más precisa.
- Cuando el usuario hace una pregunta, busca los apartados que más se parecen a ella.
- Se queda como máximo con los 2 resultados más relacionados.
- Muestra el nombre del documento y el apartado de donde ha salido la información.
 
El asistente usa esos fragmentos para contestar y, al mismo tiempo, enseña de dónde procede lo que dice.
 
Estos procedimientos son ejemplos orientativos y no documentos oficiales de Renfe o Adif.
 
## 7. Interfaz web
 
La aplicación tiene una página web donde se puede consultar toda la información de los trenes de forma sencilla.
 
En la página se encuentran:
 
- **Resumen general:** datos sobre los trenes, los retrasos y los avisos.
- **Mapa:** dónde están los trenes en cada momento.
- **Anomalías y avisos:** los problemas detectados y los avisos oficiales.
- **Estaciones:** se elige una estación y se consultan sus próximas salidas.
- **Estado del sistema:** indica si la aplicación funciona correctamente.
- **Asistente:** para hacer preguntas sobre los trenes y consultar información.
 
La página toma los datos de la propia aplicación y trata de actualizarlos sola cada 30 segundos.
 
**Mapa y colores:**
 
El mapa usa OpenStreetMap para situar los trenes. Cada tren se pinta de un color según su retraso: **verde azulado** si lleva menos de 15 minutos, **naranja** si va entre 15 y menos de 30 minutos y **rojo** si acumula 30 minutos o más.
 
Así se ve de un vistazo qué trenes van más retrasados.
 
**Avisos y estaciones:**
 
Las anomalías también se marcan con colores según su gravedad: **rojo** para los problemas graves y **naranja** para los de gravedad media.
 
Si el servidor no tiene tablero para una estación, responde con un error 404 y la página muestra el mensaje «Sin datos de esta estación todavía.». Ese mismo mensaje aparece ante cualquier otro error de consulta. Y si la consulta funciona pero no hay salidas registradas, la tabla se muestra con sus encabezados, pero sin filas.
 
## 8. Métricas y Grafana
 
Para controlar el funcionamiento de la aplicación y ver sus datos en gráficos usamos **Prometheus y Grafana**.
 
**¿Qué información controlamos?**
 
Recogemos dos tipos de datos:
 
- **Funcionamiento de la aplicación:** número de peticiones, latencia HTTP por ruta (`ccf_http_request_seconds`), errores, conexiones con RadarDeTrenes, consultas al asistente y uso de la inteligencia artificial.
- **Estado de los trenes:** número de trenes en circulación, trenes con retraso, porcentaje de retrasos y anomalías detectadas.
 
> También controlamos el uso de la IA con un contador de tokens. Si no se usa el modelo, no se suman tokens nuevos. Es un contador acumulado, así que solo se queda en cero si desde que arrancó la aplicación no ha habido ninguna llamada correcta al modelo.
 
**Dashboard de Grafana:**
 
El archivo `grafana/dashboards/centro_control.json` contiene la configuración de un panel de Grafana con 11 gráficos que muestran toda esta información.
 
Docker Compose conecta Prometheus automáticamente y carga el panel de Grafana, así que no hay que configurarlo a mano. Además, algunos gráficos muestran un cero cuando todavía no hay datos, para que no aparezcan vacíos.
 
## 9. Docker, pruebas y comprobaciones
 
Usamos Docker para arrancar y ejecutar las distintas partes del proyecto sin complicaciones.
 
Al ejecutar `docker compose up --build` se inician tres servicios:
 
- **Aplicación:** donde corre la herramienta.
- **Prometheus:** recoge los datos sobre el funcionamiento.
- **Grafana:** muestra esos datos en gráficos.
 
La aplicación también se puede conectar con Ollama para usar inteligencia artificial. Para eso hay que configurar la dirección de conexión. Dentro de Docker Compose, el modelo por defecto es `llama3.2:1b`; fuera de Docker, la configuración usa `gpt-4o-mini`. En ambos casos se puede cambiar con `LLM_MODEL`.
 
**Pruebas automáticas:**
 
Usamos GitHub Actions para que cada cambio en el código o cada nuevo envío se compruebe solo. Primero ejecuta las pruebas con Python 3.12 y, después, comprueba que la imagen de Docker se puede construir.
 
Los resultados se pueden ver en la pestaña Actions de GitHub.
 
**Pruebas del proyecto:**
 
El proyecto tiene 22 pruebas automáticas que cubren distintas partes de la herramienta:
 
- **8 pruebas:** comprueban el funcionamiento del asistente y sus medidas de seguridad.
- **4 pruebas:** comprueban la detección de anomalías.
- **6 pruebas:** comprueban las rutas de la API, el chat y las métricas.
- **4 pruebas:** comprueban que los datos se limpian correctamente.
 
## 10. Incidencias y decisiones de diseño
 
Durante el desarrollo nos encontramos con algunos problemas que tuvimos que resolver.
 
**Problemas encontrados:**
 
- **Conexión con RadarDeTrenes:** al principio, la API devolvía un error 403 porque no identificaba bien a la aplicación. Lo solucionamos configurando una cabecera `User-Agent`, que sirve para identificar al cliente que hace las peticiones.
- **Configuración de las pruebas:** en `pytest.ini` añadimos `pythonpath = .` para que Python encuentre los módulos del proyecto al lanzar las pruebas. No hemos podido consultar el registro de la primera ejecución de GitHub Actions, así que no podemos precisar cuál fue el error.
- **Tiempo de respuesta del modelo:** Ollama puede tardar en CPU. Por eso se puede ajustar `LLM_TIMEOUT_S`, que por defecto es de 120 segundos. Si el modelo falla, el asistente puede recurrir a las reglas.
- **Selección de herramientas:** antes el asistente elegía las herramientas mediante reglas. Ahora el modelo también puede elegirlas de una lista permitida, con un máximo de tres pasos. Si falla, se usan las reglas.
- **Seguridad:** una misma orden se puede escribir de muchas formas. Los filtros intentan bloquear peticiones para actuar sobre la red, pero conviene seguir probándolos con distintas expresiones.
- **Puerto ocupado:** si el puerto 8000 ya está en uso, hay que liberar el puerto o configurar otro antes de arrancar la aplicación.
 
**Decisiones de diseño:**
 
Durante el desarrollo tomamos varias decisiones para que la herramienta funcionara mejor:
 
- **Guardar los datos de dos formas:** lo actual de los trenes vive en la memoria de la aplicación, mientras que los resúmenes se guardan en SQLite para poder consultar datos anteriores.
- **Búsqueda de procedimientos:** la aplicación busca en los documentos del proyecto y muestra de qué documento y apartado sale cada resultado. Eso sí, si el usuario emplea palabras distintas a las de los documentos, puede costarle encontrar lo que busca.
- **Facilidad de instalación:** usamos Docker Compose para levantar la aplicación, Prometheus y Grafana a la vez, sin tener que configurar cada servicio por separado.
 
**Infraestructura como código (IaC):**
 
El proyecto no usa herramientas específicas de infraestructura como código, como Terraform o Ansible. Docker Compose se encarga de arrancar los servicios, pero no hemos desarrollado una configuración completa de infraestructura con herramientas de IaC.
 
Con esta configuración, los servicios arrancan juntos y se pueden consultar los últimos datos recibidos aunque la conexión con RadarDeTrenes falle temporalmente.
>>>>>>> 6b9d41554637f6d639c6b8a2c41dd50aa621794c
