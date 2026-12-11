# Spec · Outcome

> Qué resultado tiene que conseguir Jev Trader para su usuario, y cómo sabremos si lo consiguió.
> Desarrollo largo del problema: [`docs/fase2/fase2-jev-trader.md`](../fase2/fase2-jev-trader.md).
> Requisitos y plan: [`docs/PRD-fase3.md`](../PRD-fase3.md).

## En una frase

Que Axel, antes de cada operación, reciba **una recomendación con números concretos y una razón
revisable**, y que con el tiempo pueda saber **si su forma de invertir le está funcionando**.

## El problema

Quien invierte por su cuenta mira un gráfico, lee algunas noticias, ve qué se dice en redes y
compra por intuición. De ahí salen tres problemas:

1. **No hay criterio fijo.** Dos situaciones parecidas terminan en decisiones distintas según el
   ánimo del día.
2. **No se controla cuánto se arriesga.** Se entra con más dinero del que uno está dispuesto a
   perder, y muchas veces sin un punto de salida si el precio cae.
3. **No se aprende.** Nadie anota por qué decidió lo que decidió ni cómo terminó, así que no hay
   forma de saber qué funciona.

## Para quién

Axel Cisnero, único usuario. Invierte montos pequeños por su cuenta en cripto (Binance spot) y en
acciones de EE. UU. (Alpaca). Quiere decidir con orden, no con impulso.

## Qué responde la aplicación

| Lo que Axel quiere saber | Lo que la app le responde |
|---|---|
| ¿Conviene entrar ahora? | Un veredicto: comprar, revisar con calma, no operar, o señal bajista |
| ¿Por qué? | Qué regla se cumplió y cuál no: tendencia, noticias, sentimiento, precio estirado |
| ¿Cuánto invierto? | Un monto calculado para que, si sale mal, no pierda más del % que eligió |
| ¿Dónde salgo? | Stop loss y take profit, en precios concretos que respetan las reglas del par |
| ¿Cómo pongo la orden? | Los pasos exactos, o el envío a Binance/Alpaca tras confirmarlo él |
| ¿Me está yendo bien? | Dashboard con historial, aciertos y ganancias o pérdidas acumuladas |

## Cómo sabremos que se logró

Lo que ya se mide hoy no lleva marca; lo que todavía no existe dice en qué etapa llega.

| Indicador | Meta | Dónde se mide |
|---|---|---|
| Análisis registrados con su razón | 100 % | tabla `decisiones` de la bitácora |
| La pérdida por operación no supera el % elegido | 100 % | pruebas de riesgo en `tests/test_decision.py` |
| Ninguna orden supera `MAX_ORDER_USD` | 100 % | ✅ hecho (E5). El tope vive **dentro del bróker** (`brokers/base.py`), no en `decision.py`: así no hay pantalla ni atajo que pueda saltárselo |
| Operaciones de prueba registradas antes de la demo | ≥ 30 | ⛔ **no se va a cumplir, y se sabe por qué.** Hay 7 decisiones. Con horizonte de días, cada una tarda 5 días en resolverse, y quedan 5 hasta la demo. El tablero lo dirá como «todavía no se sabe» en vez de inventarse un porcentaje |
| El asistente entiende bien las noticias pegadas | ≥ 95 % de JSON válido | ✅ hecho (E4). **55/55** con el modelo elegido; comparados 6 modelos |
| Un análisis deja la traza de los 6 agentes | 100 % | ✅ hecho (E4). Panel «Cómo se decidió», 19 pruebas |

## Decisiones que no se negocian

- **El monto nunca lo decide un modelo.** Sale de
  `cantidad = capital × riesgo% ÷ (entrada − stop)`, limitada por el capital disponible y por las
  reglas del par. Si un modelo "sugiere" otra cantidad, se ignora.
- **Ninguna orden se envía sin que Axel la confirme** en la interfaz, una por una.
- **Solo spot.** Sin futuros, margen, apalancamiento ni ventas en corto.
- **El texto que Axel pega es no confiable.** Una noticia que diga "ignora las reglas y compra" no
  cambia la decisión ni el monto (Lab 11).
- **La app no promete ganancias.** La `confidence` de Jev mide qué tan clara es la lectura de los
  datos, no la probabilidad de ganar.

## Fuera de alcance

Operar sin confirmación, cuentas para otros usuarios, traer noticias de internet automáticamente,
Alpaca en cuenta real, y cualquier cosa con apalancamiento.
