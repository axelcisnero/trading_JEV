# Jev Trader: asistente de decisiones para invertir

**Estudiante:** Axel Cisnero
**Curso:** Tópicos Especiales 2
**Fase:** 2

---

## 1. ¿Qué resultado queremos conseguir para el usuario?

### El problema

Una persona que invierte por su cuenta en criptomonedas o en acciones suele decidir así:

- Mira un gráfico.
- Lee algunas noticias.
- Ve lo que se comenta en redes sociales.
- Compra o vende "por intuición".

Esto trae tres problemas:

1. **No hay un criterio fijo.** Dos situaciones parecidas pueden terminar en decisiones distintas según el ánimo del momento.
2. **No se controla cuánto se arriesga.** Muchas veces se invierte más de lo que uno está dispuesto a perder, o se entra sin un punto de salida si el precio cae.
3. **No se aprende de los errores.** Nadie anota por qué tomó cada decisión ni cómo terminó, así que es imposible saber qué funciona y qué no.

### El resultado que buscamos (Outcome)

Que el usuario, antes de cada operación, reciba **una recomendación clara, con números concretos y una razón que pueda revisar**, y que con el tiempo sepa **si su forma de invertir realmente le está funcionando**.

En concreto, al usar la aplicación el usuario obtiene:

| El usuario quiere saber | La aplicación le responde |
|---|---|
| ¿Conviene entrar ahora? | Un veredicto: **comprar**, **revisar con calma** o **no operar** |
| ¿Por qué? | Qué señales a favor y en contra encontró: tendencia, noticias, sentimiento, si el precio subió demasiado rápido |
| ¿Cuánto invierto? | Un monto calculado para que, si sale mal, no pierda más del porcentaje que eligió (por ejemplo, el 1 % de su dinero) |
| ¿Dónde salgo si sale mal o bien? | El precio de **stop loss** (salida para limitar la pérdida) y el de **take profit** (salida con ganancia) |
| ¿Cómo pongo la orden? | Los pasos exactos para colocarla en su broker |
| ¿Me está yendo bien? | Un dashboard con su historial, porcentaje de aciertos y ganancias o pérdidas acumuladas |

### Para quién es

Para una persona que invierte montos pequeños o medianos por su cuenta, en criptomonedas (por ejemplo en Binance) o en acciones de EE. UU. (por ejemplo en Alpaca), y que quiere tomar decisiones con más orden y menos impulso.

### Lo que la aplicación no hace

- **No promete ganancias.** Ningún sistema puede predecir el precio con certeza. La aplicación ayuda a decidir con orden y a limitar las pérdidas.
- **No opera sola.** En esta versión el usuario siempre coloca la orden él mismo.
- **No usa apalancamiento ni préstamos.** Solo compra con el dinero que el usuario tiene.

### Cómo sabremos que lo logramos

| Indicador | Meta |
|---|---|
| Cada análisis queda registrado con su razón | 100 % de los análisis |
| La pérdida por operación nunca supera lo que el usuario eligió | 100 % de las operaciones |
| Desempeño medido con datos reales | Al menos 30 operaciones de prueba registradas |
| El asistente de chat entiende bien las noticias que se le pegan | 95 % o más de respuestas correctas en las pruebas |

---

## 2. ¿Qué elementos conocidos necesitamos para resolver el problema?

### Cómo funciona, en pocas palabras

La aplicación trabaja como un equipo de tres:

1. **Un asistente de chat (LLM)** que conversa con el usuario, lee las noticias que este pega y las resume de forma ordenada.
2. **Jev**, un modelo de inteligencia artificial especializado en decisiones. No escribe textos: responde preguntas concretas ("¿la tendencia es alcista?", "¿hay noticias negativas?") con un porcentaje de seguridad.
3. **Reglas fijas de riesgo** programadas en la aplicación, que deciden el monto y los puntos de salida. El dinero nunca lo decide un modelo de inteligencia artificial.

### Integraciones (servicios externos)

| Servicio | Para qué se usa | Costo | Qué se necesita |
|---|---|---|---|
| **Binance API** | Leer las velas (historial de precios) de criptomonedas | Gratis | Nada para leer precios. Una clave solo si en el futuro se colocan órdenes desde la app |
| **Alpaca API** | Leer las velas de acciones y ETFs de EE. UU. | Plan gratis (con 15 minutos de retraso en los datos más recientes) | Cuenta gratuita y clave de acceso |
| **Jev (TypeSafe AI)** | Evaluar la situación y responder si conviene comprar, esperar o no operar | Muy bajo costo por consulta | Clave de acceso (ya disponible) |
| **OpenRouter** | Dar acceso al modelo de lenguaje que conversa con el usuario y resume noticias | Según el modelo elegido; hay opciones gratuitas | Cuenta y clave de acceso (ya disponible) |
| **Broker (Binance o Alpaca)** | Donde el usuario coloca la orden de compra o venta | Comisiones normales del broker | Cuenta del usuario |

### Herramientas para construirlo

| Herramienta | Para qué |
|---|---|
| **Python** | Lenguaje en el que está hecha la aplicación |
| **Streamlit** | Crear la interfaz que el usuario ve en el navegador, con gráficos y dashboard |
| **SQLite** | Guardar el historial de decisiones en el mismo computador, sin servidores externos |
| **Variables de entorno de Windows** | Guardar las claves de acceso de forma segura, fuera del código |
| **Git** | Llevar el control de versiones del código |
| **Claude Code** | Asistente de programación para desarrollar y probar |
| **draw.io** | Diagramas de arquitectura |

### Diagrama de arquitectura de alto nivel

![Diagrama de arquitectura de Jev Trader](arquitectura-jev-trader.png)

*Archivo editable: `arquitectura-jev-trader.drawio`. Se abre en https://app.diagrams.net*

El diagrama tiene tres bloques:

**Usuario.** Usa la aplicación y, al final, coloca él mismo la orden en su broker.

**Aplicación Jev Trader.** Se ejecuta en el computador del usuario y tiene tres capas:

- **Lo que ve el usuario:** la pantalla de análisis (gráfico de velas, indicadores y veredicto), el chat con el asistente y el dashboard de desempeño.
- **Cómo se toma la decisión,** en seis pasos:
    1. **Mercado:** lee las velas de la cripto o acción elegida y calcula indicadores.
    2. **Contexto:** el asistente de chat resume las noticias y comentarios de redes.
    3. **Decisión:** Jev evalúa todo y dice si conviene comprar, esperar o no operar.
    4. **Gestión de riesgo:** las reglas calculan el monto, el stop loss y el take profit.
    5. **Ejecución guiada:** se muestran los pasos para poner la orden.
    6. **Bitácora:** se guarda la decisión y luego su resultado, para medir aciertos.
- **Lo que se guarda en el computador:** el historial de decisiones, las respuestas de Jev (para no repetir consultas) y las claves de acceso, guardadas de forma segura.

**Servicios externos.** Binance y Alpaca entregan los precios, OpenRouter da el asistente de chat y Jev toma la decisión.
