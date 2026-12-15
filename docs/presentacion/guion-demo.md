# Guion de la demo — 4 minutos

Presentación: **16-12-2026, 6:30 p. m., Salón 3-320.**
**Entrega en Teams antes de las 5:30 p. m.**, una hora antes.

> Todo lo de este documento está **medido en la app real**, no estimado. Lo que no se pudo
> medir se dice que no se midió.

---

## Lo primero: el reloj

**El VPS va en UTC, cinco horas por delante de Panamá.** La bitácora marca las horas en UTC,
así que una decisión tomada a las 2:44 p. m. aparece como `19:44`. No es un fallo y no lo
arregles ahora: solo tenlo claro por si el profesor pregunta por una hora en pantalla.

---

## Cuánto tarda cada cosa

| Lo que hace la app | Cuánto tarda | Medido |
|---|---|---|
| «Qué mirar» con **38 archivos** (36 capturas + 2 Word) | **36 s**, en 5 tandas a la vez | 15-12, carpeta real de Axel |
| «Qué mirar» con 3 activos de texto | 10 s | 14-12 |
| «Analizar» un activo | **1,7 s** | 15-12, VPS |
| Analizar con captura de gráfico | 1,3 s | 15-12, API real |

No hace falta precalentar nada ni cargar los archivos por partes.

---

## Antes de salir al frente

1. Abre `https://axelicisnero.com/trade/` y **entra con Google ya**. El login come 20 segundos.
2. Abre **«¿Funciona?» una vez** y déjala vista. Hay 7 decisiones reales esperando ahí.
3. Ten a mano la carpeta de noticias del día, para arrastrarla entera.
4. Una pestaña con los dos diagramas de arquitectura, original y final.
5. Vídeo de respaldo en el escritorio.

---

## Con qué te vas a encontrar (medido el 15-12)

Esto es lo más importante del documento. **No va a salir una señal de compra.**

- Los **7 cripto** del catálogo: NO OPERAR, con 2 o 3 reglas de 6.
- Las **acciones**: NO OPERAR o SEÑAL BAJISTA.
- Y a las 6:30 p. m. la bolsa de EE. UU. lleva **2,5 horas cerrada**. No hay veto por eso
  —las acciones se analizan igual—, pero **Jev lo sabe y se pone más conservador**: con la
  bolsa cerrada, Apple baja de 2 reglas cumplidas a 1. Medido fingiendo ese momento.

**No lo escondas: es tu mejor momento.** Dilo así:

> «Miren cómo termina: no hay nada que operar. Para mí eso no es un fallo, es el producto. Lo
> fácil era hacer una app que siempre encuentre algo que comprar. Esta dice que no, y lo dice
> casi siempre.»

Lo que **no** debes hacer es buscar noticias hasta que salga una compra delante del profesor.

---

## El guion

### 0:00 – 0:30 · Qué problema resuelve

> «Esto es Jev Trader. Estoy en un grupo de trading donde me llegan noticias todo el día, y el
> problema no es que falte información: es que no sé cuál de esas noticias vale algo. La app
> toma lo que me llegó y me dice qué mirar, y sobre todo cuándo **no** operar.»

Mirando al profesor, no a la pantalla.

### 0:30 – 1:00 · El reparto de responsabilidades (diagrama en pantalla)

El punto académico. Despacio:

> «Tres piezas, cada una hace una cosa sola. **El modelo de lenguaje lee y resume, pero nunca
> decide.** **Jev contesta preguntas tipadas** sobre el estado del mercado. **El código calcula
> el monto**, con una fórmula fija: capital por riesgo, dividido entre la distancia al stop.
> Ningún modelo toca el dinero.»

Si solo se te queda una frase, que sea **«ningún modelo toca el dinero»**.

### 1:00 – 2:10 · Demo 1: suéltale el día entero

Pestaña **Qué mirar**. Arrastra la carpeta completa. Antes de pulsar, la pantalla ya dice
cuántas tandas va a hacer.

Son 36 segundos con barra de progreso: aprovéchalos.

> «No le dije de qué activo hablar, ni le ordené las noticias. Son 36 archivos, capturas de
> WhatsApp y dos Word. Los lee en cinco tandas a la vez, saca los activos que se mencionan, y
> para cada uno pide las velas reales y corre las reglas.»

Cuando salga la tabla, **señala un activo cuya noticia sea buena y cuyo veredicto no lo sea**:

> «Esta noticia era eufórica. Y el veredicto es NO OPERAR, porque el precio no acompaña. Eso es
> exactamente lo que quería: que el entusiasmo de una noticia no se convierta solo en una compra.»

### 2:10 – 3:00 · Demo 2: el botón que te lleva

Pulsa **«Analizar X»** en el mejor candidato. Te cambia de pestaña con el activo **y la
noticia** ya puestos. 1,7 segundos.

Enseña tres cosas sin detenerte:
- Las **reglas con su nombre en español**, cumpliendo o fallando.
- El **monto** y de dónde sale.
- La **confirmación obligatoria** antes de mandar nada.

> «Y si hay dudas, no inventa: lo manda a revisión manual.»

### 3:00 – 3:35 · ¿Funciona?

> «Esta pestaña es la que más me importa. Compara mi win rate contra lo que saldría tirando una
> moneda con ese mismo activo. Y si todavía no hay datos, pone una raya, no un cero. Un cero
> diría "falla siempre"; una raya dice "todavía no se sabe". Si el tablero miente para verse
> bien, voy a poner dinero de verdad confiando en un número falso.»

**Lo que habrá ahí:** 7 decisiones reales tomadas ayer a las 2:44 p. m., sobre los 7 cripto.
Maduran a las 2:44 de la madrugada, así que para cuando presentes el evaluador ya habrá mirado
las velas posteriores y dirá si cada «no comprar» acertó.

**No habrá curva de PnL**, porque no se tomó ninguna operación. Si lo preguntan, esa es la
respuesta: no hubo compras, así que no hay ganancias ni pérdidas que dibujar.

### 3:35 – 4:00 · Cierre: lo que encontré verificando a los agentes

> «Trabajé esto con agentes de IA y lo registré en un AI Development Log. Lo más útil no fue el
> código que escribieron: fue lo que encontré al verificarlo.»

Tienes cuatro, elige **dos** por tiempo. Las dos primeras son las más fuertes:

1. **La app destruía sus propios datos de medición.** El evaluador marcaba «sin datos» una
   decisión recién tomada —todavía no habían pasado las velas— y esa marca era definitiva.
   Abrir la pestaña «¿Funciona?» justo después de analizar algo quemaba esa decisión para
   siempre. La pestaña que existe para medir si el sistema funciona se estaba comiendo las
   pruebas.
2. **Una pantalla pasaba 702 pruebas con el botón roto**, porque ninguna prueba lo pulsaba.
3. Una señal **bajista** se presentaba como la mejor opción del día.
4. La variable de un bucle pisaba un parámetro y Boeing se analizaba como si fuera el Nasdaq.

> «Ninguno lo encontró el modelo. Los encontré probándolo.»

---

## Las 5 láminas

El profesor pide máximo 5, con los dos diagramas, 4 entregables y el AI log.

| # | Qué va |
|---|---|
| 1 | Título, el problema en una línea, y la frase «ningún modelo toca el dinero» |
| 2 | **Arquitectura original** y **final** lado a lado, con lo que cambió marcado |
| 3 | **4 entregables:** **23 issues y 27 PRs** con commits marcados `[agente:rol]`, **785 pruebas** automatizadas, los specs y el historial de cambios |
| 4 | **AI Development Log:** una captura, y los dos fallos del cierre |
| 5 | Qué falta: datos. Más de 30 operaciones cerradas para calibrar |

Déjala en la 2 mientras hablas del reparto de responsabilidades.

---

## Si te preguntan

**¿Por qué Jev y no solo el LLM?**
Un LLM genera texto plausible y no es consistente entre llamadas. Jev contesta preguntas
tipadas —opción, puntaje, probabilidad— sobre un estado estructurado, y da una confianza que
mide la claridad de la lectura. Eso sí se puede auditar.

**¿Y si el modelo se equivoca?**
No puede mover el monto. Es `capital × riesgo% / (entrada − stop)`, en código, limitado por el
capital y por los filtros del par. Y hay vetos que apagan la operación antes del bróker.

**¿Jev ve el gráfico?**
Ve las **12 últimas velas como números** —apertura, máximo, mínimo, cierre— más RSI, tres EMAs,
ATR, MACD y volumen. La imagen no la ve. Por eso subir una captura es opcional: añade una
séptima regla que **también** tiene que cumplirse, así que solo puede hacer la decisión más
exigente, nunca más fácil. Sirve si la captura lleva tus propias líneas, porque eso no está en
ningún indicador.

**¿Prompt injection?**
Contemplado. Las noticias y las capturas se tratan como material, no como instrucciones, y hay
pruebas específicas. Si una noticia trae órdenes dirigidas al modelo, se reportan como riesgo y
no se obedecen.

**¿Opera con dinero real?**
Hoy no. Probado contra el testnet de Binance, con confirmación mía por cada orden. El
interruptor de dinero real está apagado y hay una prueba que lo fija.

**¿Qué puede salir mal?** (contesta esto si te lo preguntan; suma, no resta)
Dos huecos conocidos y apuntados. El modelo puede asignarle a una empresa un símbolo que no es
el suyo, y entonces se analizan las velas de otra compañía. Y nada comprueba que la captura de
gráfico sea del activo que se está analizando: una captura de otra empresa entra sin quejarse.

**¿Qué falta?**
Datos. Más de 30 operaciones cerradas para calibrar los umbrales con fundamento. Eso es tiempo,
no código.

---

## Si falla la red del salón

Por orden, sin dudar:

1. **Vídeo de respaldo** en el escritorio, y lo narras encima.
2. **La app en tu portátil**, con `Jev Trader.bat`. Funciona sin el VPS.
3. El diagrama y el AI log, y lo cuentas.

El VPS llega a Binance y a Alpaca sin problema (comprobado), así que el punto débil es la red
del salón, no el servidor.

---

## Teams, antes de las 5:30 p. m.

El repositorio ya es **público** (se comprobó que abre sin sesión), así que el enlace funciona
para el profesor. Los doce elementos de la sección «Entregar» están en él:

repo con ramas · issues · commits identificables humano/agente · PRs · pruebas automatizadas ·
historial de cambios · pruebas unitarias · modelo de datos · diagrama final · README ·
AI Development Log · specs
