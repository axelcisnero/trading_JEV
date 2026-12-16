# Historial de cambios

Todo cambio que se note queda aquí. Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).
Las fechas van en `AAAA-MM-DD`. El detalle de qué hizo cada agente está en
[`docs/specs/ai-log.md`](docs/specs/ai-log.md).

## [No publicado]

### Añadido
- **Se sueltan todas las noticias del día de una vez.** Había un tope de 25 capturas por
  llamada y la respuesta honesta a «tengo 37» era «cárgalas en dos tandas», que sirve para uso
  propio y no sirve para enseñarle el programa a nadie. Ahora se trocea por dentro y las
  llamadas corren a la vez. Medido con las 38 del martes (36 capturas y 2 Word): **36
  segundos, 16 activos encontrados, 14 analizados** (#45).
- **Barra de progreso de verdad.** Dice si está leyendo el material o analizando activos, y
  cuántos van de cuántos. Con 38 archivos la espera deja de ser instantánea y un reloj que
  gira no dice si queda mucho (#45).
- **El veredicto de «Qué mirar» ahora te lleva al activo.** Decía «hoy miraría MRVL» y después
  te dejaba buscarlo: cambiar de pestaña, cambiar de mercado y escribir el símbolo, con
  «Analizar» abriendo siempre en Bitcoin. Un botón **«Analizar MRVL»** deja todo puesto, y los
  activos de la zona gris tienen el suyo (#44).
- **La app lee las noticias que vienen en Word.** Antes había que abrir el documento,
  seleccionar todo y pegarlo a mano; con tres días de noticias del grupo eso era justo la
  fricción que esta parte venía a quitar. Ahora se sueltan los `.docx` (y `.txt`) en la misma
  caja que las capturas (#41).
- **Se dice cuántas capturas se quedaron fuera.** El tope son 25 por llamada, y el aviso se
  estaba tirando: con 40 capturas de un día, 15 no se miraban y nadie lo decía (#41).
 (E6 y E7)
- Pestaña **«¿Funciona?»**: la app mira las velas posteriores a cada decisión y te dice si
  acertó. Para las compras, qué tocó antes, el objetivo o el stop; para los «no comprar», si
  quedarte fuera salió bien (#6).
- **La comparación con el azar.** Al lado de tu porcentaje, el tablero mide qué saca decidir al
  azar en ese activo. Sin eso, un «aciertas el 74 %» no se puede interpretar (#6).
- **Seguimiento de órdenes:** un botón pregunta al bróker cómo terminaron las operaciones,
  calcula lo que ganaste o perdiste **de verdad** (comisiones incluidas, convertidas a su
  precio si se cobraron en otra moneda) y cierra la bitácora sola (#23).
- **Subir muchas capturas de golpe.** El tope pasó de 6 a 25, medido con las capturas reales:
  22 entran en una llamada por $0,0025 y 15 segundos (#17).
- Specs finales: `architecture.md`, `business-rules.md`, `api.md`, `data-model.md` y
  `acceptance-criteria.md` (#7).

### Corregido
- **Evaluar una decisión demasiado pronto ya no la condena.** «No hay velas todavía» se
  guardaba como «sin datos», que es definitivo, así que una decisión recién tomada quedaba
  sellada y no se volvía a mirar nunca. Como el tablero evalúa en cada carga, abrir
  «¿Funciona?» después de analizar algo quemaba esa decisión: el uso normal de la app
  destruía sus propios datos de medición. Ahora eso es «aún pronto» y se reintenta (#49).

### Corregido
- **La noticia ahora viaja con el activo.** «Qué mirar» analizaba NET con lo que decía la
  noticia y «Analizar» lo analizaba sin ella: dos veredictos distintos del mismo activo en el
  mismo minuto. Y como las noticias solo pueden frenar una compra, nunca aprobarla, perderlas
  por el camino aflojaba la decisión siempre hacia el mismo lado (#47).
- **El botón «Analizar X» ahora te lleva.** Dejaba el activo elegido y se quedaba en la misma
  pestaña, así que parecía que no hacía nada (#47).
- **La explicación ya no dice que no hay noticias cuando sí las hay.** Decía «no hay texto de
  contexto de noticias» encima de un «riesgo por noticias 6%» calculado con esa noticia (#47).

### Cambiado
- **Se quitó el deslizador «¿cuántos activos analizo como mucho?»**. Era un tope que había que
  entender para que el programa funcionara bien. El freno sigue existiendo, pero dentro: se
  analizan todos los activos que salgan (#45).
- **El mismo activo nombrado en dos tandas se analiza una vez.** Una tanda dice «Nvidia» y
  otra «NVDA»: eran dos llamadas a Jev y una fila repetida en la comparación (#45).
- **La columna «Qué dice la noticia» ya enseña la noticia.** Enseñaba el nombre de la empresa
  («Marvell Technology») mientras la frase que el asistente sí había extraído («BofA mejoró su
  calificación de Neutral a Compra») no se veía en ninguna parte. Ahora son dos columnas,
  «Empresa o moneda» y «Qué dice la noticia», y cada una enseña lo que promete (#44).
- **La app arranca en intradía con velas de 1 hora**, en vez de swing con velas de 4 horas.
  El motivo: con swing, cada decisión tarda **5 días** en resolverse, así que la pestaña
  «¿Funciona?» no podía decir nada antes del 16-12. Con 1h el horizonte son 12 velas (medio
  día), y da tiempo a juntar unas diez decisiones ya juzgadas (#28).
- Ojo con esto: con velas de 1h el stop queda **más estrecho** (−1,6 % en BTC frente a
  −3,8 % con 4h), así que para el mismo riesgo la orden sale **más del doble de grande**.
  Con 100 USD de capital ya pasa del tope de 50 USD por orden, y la app te lo avisa **antes**
  de analizar (#28).
- El tablero **nunca enseña un número que no sabe**: sin nada resuelto dice «—», no «0 %». Lo
  primero significa «todavía no se sabe» y lo segundo diría «falla siempre» (#6).
- Si pegas más capturas de las que puedo leer, ya no se queda mudo: usa las últimas y te lo
  dice (#17).
- **La ayuda y el manual decían que la app no pone órdenes**, y las pone desde E5. En `GUIA.md`
  llegaba a prometer, bajo «Lo que nunca hace la app», que no tocaba tu cuenta de Binance.
  Corregido en los dos sitios, explicando que puede ponerlas pero **nunca sin tu confirmación**,
  y añadiendo el veredicto «Detenido por riesgo», que faltaba en las dos listas (#7).

### Cambiado
- **La app cambió de aspecto: negro y dorado, sin emojis** (#34). Pensado para verse
  proyectada en un salón: fondo casi negro, texto claro, letra algo mayor y el dorado solo
  como acento. El veredicto ya no lo marca un emoji sino un bloque grande con una barra de
  color a la izquierda (verde, naranja, rojo o gris), que se lee desde el fondo de la sala.
  Lo que un emoji decía, ahora lo dicen el color y una palabra escrita (insignias «Cumple» y
  «Falta», estados «OMITIDO», «ERROR», «DETENIDO»), así que un proyector que lave los colores
  no borra información. Todo el estilo vive en `estilo.py` y en `.streamlit/config.toml`.
- **Las velas del gráfico siguen verdes y rojas**, a propósito: es la única excepción al negro
  y dorado, porque un gráfico dorado no se lee de un vistazo. El fondo y la rejilla sí pasaron
  a oscuro, y la línea de entrada es ahora dorada; el stop se queda rojo y el objetivo verde,
  que ahí el color significa «aquí pierdes» y «aquí ganas» (#34).
- **Por ahora la app solo opera con dinero de mentira.** En la barra lateral salen Binance
  Testnet y Alpaca Paper, y nada más. Ya era así, pero ahora hay pruebas que lo fijan: si
  alguien quitara ese filtro, se pondrían rojas (#26).

### Añadido
- **Pestaña «Qué mirar»: pegas las noticias y te dice qué activo mirar.** Antes había que
  elegir el activo ANTES de pegar la noticia, así que una noticia de Nvidia pegada con Bitcoin
  seleccionado se descartaba entera. Ahora el material se lee primero, el asistente dice de qué
  activos habla, y el análisis de siempre se corre sobre cada uno. Quién gana lo deciden las
  reglas y Jev con precios reales, no el asistente (#38).
- Alcanza empresas que no están en el desplegable: si la noticia habla de Boeing, se analiza
  Boeing (#38).

### Corregido
- **El tablero comparaba tu acierto contra la vara equivocada, y a tu favor.** El horizonte de
  la «línea base del azar» estaba escrito a mano como «días (swing)». Desde que la app arranca
  en intradía de 1h, eso dejó de coincidir: al azar sale **85 %** con 12 velas de 1h y **77 %**
  con 30 de 4h. Con un acierto del 82 % te habría dicho «le saca 5 puntos al azar» cuando la
  cuenta buena dice «3 por debajo» (#32).
- Si mezclas decisiones de temporalidades distintas, ya no se inventa una referencia: no enseña
  comparación y te dice por qué (#32).
- **Cancelar órdenes abiertas no pasaba por el interruptor del dinero real.** Cancelar en una
  posición viva le quita el stop y el objetivo, así que ahora se niega igual que al colocar
  (#32).
- El consejo de la GUIA para el mínimo de Binance estaba **al revés**: decía «usa una
  temporalidad mayor» cuando con velas más cortas la orden sale mayor. Medido con 10 USDT en
  BTCUSDT: 1h da 6,73 y pasa; 4h da 2,59 y no llega (#32).
- La medida de si acertaban los «no comprar» **no servía, y se midió**: echándolo a cara o cruz
  ya sacaba 56 % en BTCUSDT, o sea que el número medía el mercado y no al sistema. Ahora se
  juzga con la misma vara que una compra (#6).
- Una vela que tocaba el objetivo y el stop a la vez se contaba como ganada. No se sabe cuál
  llegó primero: ahora es «ambiguo» y no cuenta (#6).
- El resultado «solo lo cerrado» incluía dinero de operaciones aún abiertas: decía +105
  mientras la curva de al lado acababa en +6 (#6).
- Las decisiones se comparaban con velas en otro huso horario, así que entraban velas
  **anteriores** a la decisión (#6).
- Una operación que el bróker daba por ganada, pero cuyas ejecuciones no se podían leer,
  **desaparecía de la bitácora** sin cerrarse ni volver a revisarse (#23).
- Una compra llena **a medias** y luego cancelada decía «nunca llegaste a entrar», con la
  moneda ya en la cuenta (#23).
- El aviso de una captura ilegible, y el de «compraste y ya no hay salidas», se perdían al
  refrescar la pantalla sin llegar a verse (#17, #23).

### Añadido (E5)
- La app puede **poner la orden por ti** en Binance Testnet o Alpaca Paper: resumen, casilla
  de confirmación y botón. Nada sale sin que lo confirmes, y con dinero real hay que escribir
  además el símbolo (#5).
- **Tope duro por orden** (`MAX_ORDER_USD`, 50 USD por defecto) e **interruptor del dinero
  real** (`TRADING_ENABLED`, apagado). El tope se comprueba dentro del bróker, así que no hay
  pantalla ni atajo que pueda saltárselo (#5).
- Mandar la misma orden dos veces no la duplica: el identificador sale del contenido de la
  orden, y además queda anotada en la bitácora, así que recargar la página no vuelve a
  ofrecerla (#5).
- Botón para **cancelar las órdenes abiertas** del símbolo (#5).
- Si con tu dinero solo sale una **fracción de acción**, la app no manda la orden: Alpaca no
  deja ponerle stop loss ni take profit a una fracción, y entrar sin stop no es una opción.
  Te dice cuánto haría falta para una acción entera (#5).

### Añadido
- **Chat con el asistente**: le pegas noticias, posts o rumores y te dice qué entendió, te
  pregunta lo que falta y, después de analizar, te explica el resultado en cristiano. Debajo
  del chat se ve lo que llevas gastado. Sin clave de OpenRouter la app funciona igual: vuelve
  el cuadro de texto y lo pegado va tal cual a Jev (#4).
- **Panel «Cómo se decidió»**: los seis pasos del análisis, en orden, con lo que recibió y
  devolvió cada uno y cuánto tardó. El paso que usa IA de texto no devuelve ningún monto, que
  es justo lo que demuestra que no puede tocarlos (#4).
- **Gestor de riesgo con veto**: detiene una compra aunque Jev diga que sí, si la bolsa está
  cerrada, si las velas llevan demasiado tiempo sin actualizarse, si ya perdiste tres stops hoy
  en operaciones cerradas, o si la orden no cabe en tu dinero. Dice cuál saltó y por qué (#4).
- **Servidor MCP de solo lectura** (`mcp_trading.py`) con velas, indicadores, reglas del activo
  y estado del mercado. No tiene ninguna herramienta que envíe órdenes, y hay un test que se
  cae si alguien añade una (#4).
- **Gráfico de velas de verdad** en vez de una línea de cierres: velas, EMA 20/50/200, volumen y
  RSI en su propio panel, con las líneas de entrada, stop y objetivo dibujadas sobre el precio (#3).
- Las **seis temporalidades** del PRD: 15 m, 1 h, 4 h, 1 día, 1 semana y 1 mes (#3).
- **Acciones de EE. UU.** por Alpaca, en la misma pantalla que cripto: avisa si la bolsa está
  cerrada y de que los datos del plan gratis pueden ir 15 minutos por detrás (#3).
- El activo se busca escribiendo, y se acepta cualquier símbolo que no esté en la lista (#3).
- El gráfico de acciones se dibuja en hora de Nueva York, la misma que dice el aviso de la
  bolsa (#3).

### Cambiado
- Modelo de texto elegido midiendo, no a ojo: `anthropic/claude-haiku-5.5`. Aguanta las tres
  inyecciones del banco de pruebas y, de los dos modelos que las aguantan, es el único que
  pregunta lo que falta. Los casos y el script están en `eval/` y la medición se puede
  repetir (#4).
- El análisis lo coordina un **orquestador** (`agents/orchestrator.py`) en vez de estar suelto
  dentro de la pantalla. Lo que ve Axel no cambia, salvo el panel nuevo (#4).
- Con una acción en pantalla, el dinero se cuenta en USD y los pasos para poner la orden ya no
  mandan a Binance (#3).

### Arreglado
- El texto del asistente se pintaba como markdown, así que una imagen escondida en su respuesta
  se habría descargado sola al abrir la página, sin pulsar nada, y el modelo que escribe la
  explicación tiene delante tu entrada, tu stop y tu cantidad. Ahora no sale nada a la red
  desde ahí (#4).
- Si el asistente fallaba en mitad de una conversación, el análisis mandaba a Jev el resumen
  anterior en vez de lo último que habías pegado, mientras la pantalla decía lo contrario (#4).
- La explicación del resultado se quedaba en pantalla después de cambiar el dinero, explicando
  unos números que ya no eran los de arriba (#4).
- Si Alpaca no respondía, la app decía "la bolsa está cerrada" en vez de "no pude comprobarlo",
  y con el Gestor de riesgo eso se habría convertido en un motivo falso para detener una
  compra correcta (#4).
- Cambiar de cripto a acciones reiniciaba el dinero a 100 y recalculaba en silencio los números
  de un análisis ya guardado (#3).
- Con una acción que no admite fracciones, el aviso decía "mínimo de Binance" (#3).
- El símbolo escrito a mano entraba sin comprobar en la ruta de una petición firmada con las
  claves de Alpaca (#3).
- Los tests llamaban a las APIs reales en vez de a las simuladas. Ahora el corte está en
  `conftest.py` y vale para la suite entera (#3).
- El login no encontraba el proveedor de Google y el botón "Entrar con Google" daba un error sin
  explicación: `st.secrets` devuelve `AttrDict`, que es un `Mapping` pero no un `dict` (#2).
- Una configuración de login a medias ya no cuenta como válida: con `REQUIRE_LOGIN=1` la app se
  cierra explicando qué falta, en vez de reventar al pulsar el botón (#2).
- `check_jev.py` ya no se rompe en consolas que no son UTF-8.
- La comprobación del despliegue en `deploy.md` daba una alarma falsa siempre: buscaba con `curl`
  un texto que Streamlit nunca manda en el HTML.

## [E2] - 2026-12-10

**La app está publicada en https://axelicisnero.com/trade**, con HTTPS y login de Google.
Corre en Docker detrás del nginx que ya servía el dominio, sin tocar el portafolio, la rifa ni el
entrenador de japonés.

### Agregado
- Login de Google con `st.login()`: solo entran los correos de `ALLOWED_EMAILS`. Si la lista está
  vacía o mal escrita no entra nadie, y una cuenta no autorizada ve "Acceso denegado" sin que se
  cargue ningún dato ni se llame a ninguna API (#2).
- `Dockerfile` y `docker-compose.yml` para publicar la app en `/trade` detrás del nginx del VPS,
  sin root, con healthcheck y con la bitácora y la caché en un volumen (#2).
- `deploy.md`: pasos de despliegue, cambio de nginx con su respaldo, rollback y tabla de fallas (#2).
- `.streamlit/secrets.toml.example` como plantilla del login (el archivo real vive solo en el VPS) (#2).
- `config.get_setting()` para la configuración que no es secreta (#2).

## [E1b] - 2026-12-09

### Agregado
- Equipo de agentes de desarrollo en `.claude/agents/`: Planificador, Arquitecto, Implementador,
  Tester, Revisor y DevOps, cada uno con lo que hace y lo que no hace (#1).
- Skills de proyecto en `.claude/skills/`: flujo de trabajo, revisión de secretos y registro en el
  AI Development Log (#1).
- Integración continua en GitHub Actions: pytest y revisión de secretos en cada push y cada PR (#1).
- `tools/revisar_secretos.py`: busca claves, credenciales y datos locales antes de subir, y nunca
  imprime un valor. Revisa también lo que todavía no tiene `git add`, detecta JWT, descarta hashes
  para no dar falsos positivos y **falla en rojo si no puede revisar**. Las claves inventadas de los
  tests se marcan con `secreto-de-prueba`, que solo vale en `tests/`, `docs/` y `.claude/` y nunca
  silencia el valor real de un secreto (#1).
- Plantillas de issue y de PR en `.github/` (#1).
- `docs/specs/outcome.md` y `docs/specs/ai-log.md` (#1).
- Issues de las etapas E2 a E8 (#1).

## [E1] - 2026-12-01

### Agregado
- Repositorio Git y primer push a `github.com/axelcisnero/trading_JEV` (privado).
- Paquete `markets/` con la interfaz `Market` (`get_candles`, `get_rules`, `get_price`) y las seis
  temporalidades del PRD; `markets/binance.py` como primer adaptador.
- `indicators.py` con RSI, EMA, ATR, MACD y el resumen que viaja a Jev.
- 85 pruebas con pytest: reglas y tamaño de posición, adaptadores con respuestas simuladas, caché de
  Jev, secretos y la pantalla completa con `AppTest`.

### Cambiado
- `market.py` se repartió entre `markets/` e `indicators.py`. La app se comporta igual que antes.
- Las reglas del par se muestran como `0.00000001` en vez de `1E-8`.

### Seguridad
- `SECRET_NAMES` ahora incluye `ALPACA_API_KEY` y `ALPACA_API_SECRET`, que faltaban para que
  `redact()` las oculte.
- `.gitignore` reescrito: secretos, credenciales, bitácora, caché y datos locales.
