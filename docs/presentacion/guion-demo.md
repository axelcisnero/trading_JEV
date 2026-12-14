# Guion de la demo — 4 minutos

Presentación: martes 16-12-2026, 6:30 p. m., Salón 3-320.
**Entrega en Teams antes de las 5:30 p. m.**, una hora antes.

Los tiempos de abajo están medidos en la app real, no estimados:

| Lo que hace la app | Cuánto tarda |
|---|---|
| «Qué mirar» con 3 activos | **10 s** |
| «Qué mirar» con 2 activos | **6 s** |
| «Analizar» un activo | **1–2 s** |

Con caché o sin ella da casi lo mismo, así que no hace falta precalentar nada.

---

## Antes de salir al frente (hazlo con el proyector ya conectado)

1. Abre `https://axelicisnero.com/trade/` y **entra con Google ya**. No lo dejes para el
   momento de hablar: el login come 20 segundos y puede fallar.
2. Deja una segunda pestaña abierta con `docs/fase2/arquitectura-jev-trader.png` (el diagrama
   original) y el final al lado.
3. Ten `docs/presentacion/noticias-demo.txt` abierto para copiar y pegar de un tirón.
4. Comprueba que el vídeo de respaldo está en el escritorio, por si cae la red del salón.

---

## El guion

### 0:00 – 0:30 · Qué problema resuelve

> «Esto es Jev Trader. Yo estoy en un grupo de trading donde me llegan noticias todo el día,
> y el problema no es que falte información: es que no sé cuál de esas noticias vale algo.
> La app toma lo que me llegó y me dice qué mirar, y sobre todo cuándo **no** operar.»

No leas la pantalla. Esto se dice mirando al profesor.

### 0:30 – 1:00 · El reparto de responsabilidades (con el diagrama en pantalla)

Este es el punto académico del proyecto. Dilo despacio:

> «Hay tres piezas y cada una hace una cosa sola. **El modelo de lenguaje lee y resume, pero
> nunca decide.** **Jev contesta preguntas tipadas** sobre el estado del mercado. **El código
> calcula el monto**, con una fórmula fija: capital por riesgo, dividido entre la distancia al
> stop. Ningún modelo toca el dinero.»

Si solo se te queda una frase de toda la presentación, que sea «ningún modelo toca el dinero».

### 1:00 – 2:10 · Demo 1: pegar noticias y que diga qué mirar

Pestaña **Qué mirar**. Pega el texto. Pulsa. Son 10 segundos: aprovéchalos para decir qué está
pasando por dentro.

> «No le dije de qué activo hablar. El modelo leyó el texto y sacó tres: Nvidia, Bitcoin y
> Tesla. Ahora el código va a pedir las velas reales de cada uno y a correr las reglas.»

Cuando salga la tabla, **señala la fila de Nvidia**:

> «Miren esto. La noticia de Nvidia era eufórica, subía 6 %. Y el veredicto es NO OPERAR.
> Porque el precio no acompaña. Eso es exactamente lo que quería: que el entusiasmo de una
> noticia no se convierta solo en una compra.»

### 2:10 – 3:00 · Demo 2: el veredicto completo

Pestaña **Analizar**, el activo que haya salido mejor. 1–2 segundos.

Enseña tres cosas, sin detenerte en ninguna:
- Las **reglas con su nombre en español**, cada una cumpliendo o fallando.
- El **monto calculado**, y de dónde sale.
- La **confirmación obligatoria** antes de mandar nada.

> «Y si hay dudas, no inventa: lo manda a revisión manual.»

### 3:00 – 3:35 · ¿Funciona?

Pestaña **¿Funciona?**.

> «Esta pestaña es la que más me costó, y es la que más me importa. Compara mi win rate contra
> lo que saldría tirando una moneda con ese mismo activo. Y si todavía no hay datos, pone una
> raya, no un cero. Un cero diría "falla siempre"; una raya dice "todavía no se sabe". Si el
> tablero miente para verse bien, yo voy a poner dinero de verdad confiando en un número falso.»

### 3:35 – 4:00 · Cierre

> «Trabajé esto con agentes de IA, y lo registré todo en un AI Development Log. Lo más útil no
> fue el código que escribieron: fue lo que encontré al verificarlo. Tres ejemplos: una señal
> **bajista** se estaba presentando como la mejor opción del día; una variable de un bucle
> pisaba un parámetro y hacía que Boeing se analizara como si fuera el Nasdaq; y una pantalla
> entera pasaba 702 pruebas mientras su botón reventaba, porque ninguna prueba lo pulsaba.
> Ninguno lo encontró el modelo. Los encontré probándolo.»

---

## Si te preguntan

**¿Por qué Jev y no solo el LLM?**
Porque un LLM genera texto plausible y no es consistente entre llamadas. Jev contesta preguntas
tipadas —opción, puntaje, probabilidad— sobre un estado estructurado, y da una confianza que
mide la claridad de la lectura. Eso sí se puede auditar.

**¿Y si el modelo se equivoca?**
No puede mover el monto. El monto es `capital × riesgo% / (entrada − stop)`, en código, limitado
por el capital y por los filtros del par. Y hay vetos de riesgo que apagan la operación antes de
llegar al bróker.

**¿Prompt injection?**
Sí, está contemplado. Las noticias y las capturas se tratan como material, no como
instrucciones, y hay pruebas específicas de eso. Si una noticia trae órdenes dirigidas al
modelo, se reportan como riesgo y no se obedecen.

**¿Opera con dinero real?**
Hoy no. Está probado contra el testnet de Binance, con confirmación mía por cada orden. El
interruptor de dinero real está apagado y hay una prueba que lo fija.

**¿Qué falta?**
Datos. Necesito más de 30 operaciones cerradas para calibrar los umbrales con fundamento, y eso
es tiempo, no código.

---

## El riesgo que nadie ve venir: que el mercado no dé señal

Probado desde el VPS el 14-12-2026, con esas mismas noticias: los tres activos salieron
**NO OPERAR**. Es muy posible que el martes pase lo mismo, y que la demo termine diciendo
«hoy no hay nada que operar».

**No lo escondas: úsalo.** Es el mejor momento de la presentación si lo dices así:

> «Y miren cómo termina: no hay nada que operar. Eso para mí no es un fallo, es el producto.
> Lo fácil era hacer una app que siempre encuentre algo que comprar. Esta dice que no, y lo
> dice la mayoría de las veces.»

Lo que **no** debes hacer es buscar noticias hasta que salga una señal de compra delante del
profesor. Si te pregunta «¿y cuándo sí compra?», contesta con el tablero: ahí están las
decisiones que sí dieron señal y cómo terminaron.

Diez minutos antes, corre la demo una vez para saber con qué te vas a encontrar.

---

## Si falla la red del salón

Por orden, sin dudar en el momento:

1. **Vídeo de respaldo** en el escritorio. Lo pones y lo narras encima.
2. **La app en tu portátil**, con `Jev Trader.bat`. Funciona sin el VPS.
3. Si no hay nada, el diagrama y el AI log, y lo cuentas.

El VPS llega a Binance y a Alpaca sin problema (comprobado), así que el punto débil es la red
del salón, no el servidor.

---

## Una advertencia sobre lo de «mostrar el aplicativo sin presentación»

El documento del profesor pedía que las diapositivas tuvieran los **dos diagramas de
arquitectura** (el original y el final), **4 entregables** y el **AI Development Log**. Que te
deje mostrar la app no quiere decir que esos puntos dejen de contar.

Por eso este guion te hace abrir el diagrama en los primeros 30 segundos y cerrar con el AI
log: te cuesta medio minuto y cubre lo que pedía el documento. Si puedes, lleva **una sola
diapositiva** con los dos diagramas lado a lado y déjala puesta mientras hablas. Una, no cinco.
