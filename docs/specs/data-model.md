# Modelo de datos

Dónde vive cada dato de Jev Trader, con qué forma y por qué. Tres almacenes, ninguno de ellos
guarda un secreto:

| Almacén | Qué guarda | Dónde |
|---|---|---|
| Bitácora | una fila por decisión, con lo que pasó después | SQLite, `bitacora.db` |
| Caché de Jev | la respuesta cruda de cada consulta | ficheros, `jev_cache/<sha256>.json` |
| Resultados de evaluación del LLM | la salida de cada modelo en cada caso de prueba | ficheros, `eval/resultados/` |

Ninguno sale del equipo donde corre la app. **Nada de esto va a Git**: están en `.gitignore`.

## El dibujo

Una sola tabla, `decisiones`, con cuatro bloques de columnas según **quién los escribe**. Esa es
la división que importa: lo que escribe Axel y lo que escribe la máquina no se pisan nunca.

```mermaid
erDiagram
    decisiones {
        INTEGER id PK "la operación, como se ve en pantalla"
        TEXT  fecha        "ISO-8601 SIN huso, hora local"
        TEXT  simbolo
        TEXT  timeframe
        TEXT  accion       "COMPRAR · NO OPERAR · REVISIÓN MANUAL · DETENIDO POR RIESGO"
        REAL  puntaje
        REAL  confianza    "claridad de Jev, NO probabilidad de ganar"
        REAL  entrada
        REAL  stop
        REAL  take_profit
        REAL  cantidad     "capital x riesgo / (entrada - stop)"
        TEXT  answers      "JSON · lo que respondió Jev"
        TEXT  state        "JSON · lo que se le mandó"
        TEXT  resultado    "AXEL lo escribe a mano"
        REAL  pnl          "AXEL · alimenta perdido_hoy()"
        TEXT  notas        "AXEL"
        TEXT  entorno      "binance_testnet · binance_real · alpaca_paper"
        TEXT  orden_id     "la COMPRA"
        TEXT  orden_estado
        TEXT  orden_cliente_id
        TEXT  orden_crudo
        TEXT  orden_enviada "los números EXACTOS que salieron"
        TEXT  salidas_id    "la OCO · columnas propias, no comparte con la entrada"
        TEXT  salidas_estado
        TEXT  salidas_crudo
        TEXT  auto_estado   "EVALUADOR · ganó/perdió/ambiguo/..."
        INTEGER auto_velas
        REAL  auto_pnl      "teórico"
        TEXT  auto_detalle
        TEXT  auto_fecha
        TEXT  sig_estado    "SEGUIMIENTO · lo que dice el bróker"
        TEXT  sig_detalle
        TEXT  sig_crudo
        TEXT  sig_fecha
    }
    decisiones ||--o| cache_jev : "el state se consultó así"
    cache_jev {
        TEXT sha256 PK "del request SIN imagen y SIN clave"
        TEXT request
        TEXT response
        REAL segundos
        TEXT fecha
    }
    decisiones ||--o{ eval_resultados : "mismo criterio de caché"
    eval_resultados {
        TEXT modelo PK
        TEXT caso PK
        TEXT respuesta
        TEXT uso "tokens y coste de OpenRouter"
        TEXT desde_cache
    }
```

| Bloque | Quién escribe | Regla |
|---|---|---|
| decisión (`id`…`state`) | la app, al analizar | se guarda **siempre**, se opere o no |
| a mano (`resultado`, `pnl`, `notas`) | **Axel** | nadie los pisa; si el bróker no cuadra, se avisa y decide él |
| orden (`entorno`…`orden_enviada`, `salidas_*`) | el bróker, al enviar | la OCO tiene columnas propias |
| veredicto (`auto_*`) | `evaluator.py`, con velas | **nunca** toca `resultado` ni `pnl` |
| seguimiento (`sig_*`) | `seguimiento.py`, con el bróker | rellena `resultado`/`pnl` solo si están vacíos |

`cache_jev` y `eval_resultados` no son tablas SQL: son carpetas de ficheros JSON. Aparecen aquí
porque son los otros dos almacenes del sistema y se relacionan con las decisiones por contenido.

---

## 1. Bitácora (`bitacora.db`, tabla `decisiones`)

Una fila por cada vez que Axel pulsa **Analizar**, la haya operado o no. Es el único sitio
donde se junta *qué decidió el sistema*, *qué hizo Axel* y *qué pasó de verdad*.

El esquema vive en `journal.py`. Las columnas se añaden con `ALTER TABLE` según hicieron
falta, para no perder lo que ya estaba registrado.

### 1.1 La decisión

| Columna | Tipo | Qué es |
|---|---|---|
| `id` | INTEGER PK | número de la operación, el que se ve en pantalla |
| `fecha` | TEXT | ISO-8601 **sin zona**, hora local de la máquina (ver 1.6) |
| `simbolo` | TEXT | `BTCUSDT`, `AAPL`… |
| `timeframe` | TEXT | una de las seis temporalidades (`15m`…`1M`) |
| `accion` | TEXT | `COMPRAR`, `NO OPERAR`, `SEÑAL BAJISTA — NO COMPRAR`, `REVISIÓN MANUAL`, `DETENIDO POR RIESGO` |
| `puntaje` | REAL | la puntuación de las reglas |
| `confianza` | REAL | 0–1, la claridad con que Jev leyó el state. **No** es la probabilidad de ganar |
| `entrada`, `stop`, `take_profit`, `cantidad` | REAL | los niveles y el tamaño, solo si fue `COMPRAR` |
| `answers` | TEXT (JSON) | lo que respondió Jev, pregunta por pregunta |
| `state` | TEXT (JSON) | el state completo que se le mandó: indicadores, noticias, horizonte, tipo de activo |

El `state` es lo que permite reevaluar después sin volver a llamar a nadie: de ahí salen el
precio y el ATR del momento, que usa el evaluador.

> **El monto no lo decide ningún modelo.** `cantidad` sale siempre de
> `capital × riesgo% / (entrada − stop)`, calculado en `decision.py`, acotado por el capital y
> por los filtros del par. Jev y el LLM no tienen forma de escribir en esta columna.

### 1.2 Lo que anota Axel a mano

| Columna | Tipo | Qué es |
|---|---|---|
| `resultado` | TEXT | `ganada`, `perdida`, `breakeven`, `no ejecutada` |
| `pnl` | REAL | lo que ganó o perdió, en la moneda de la cotización |
| `notas` | TEXT | para él |

**Estas tres son suyas.** Ni el evaluador ni el seguimiento las sobrescriben nunca: el
seguimiento solo las rellena cuando están vacías, y si lo que dice el bróker no cuadra con lo
que escribió Axel, se le avisa y decide él. (Ya se perdió una vez un `orden_id` por escribir
encima sin mirar; de ahí la regla.)

### 1.3 La orden que se mandó

| Columna | Tipo | Qué es |
|---|---|---|
| `entorno` | TEXT | `binance_testnet`, `binance_real`, `alpaca_paper` |
| `orden_id` | TEXT | el identificador que devolvió el bróker para la **compra** |
| `orden_estado` | TEXT | el estado en el momento de mandarla |
| `orden_cliente_id` | TEXT | el identificador propio, el que evita duplicar |
| `orden_crudo` | TEXT (JSON) | la respuesta entera del bróker |
| `orden_enviada` | TEXT (JSON) | **los números exactos que se mandaron** |
| `salidas_id` | TEXT | el `orderListId` de la OCO |
| `salidas_estado`, `salidas_crudo` | TEXT | lo mismo, para las salidas |

Dos cosas que parecen detalles y no lo son:

- **Las salidas tienen columnas propias.** Antes compartían las de la entrada, así que anotar
  la OCO borraba el `orderId` de la compra, y con él la protección contra comprar dos veces.
- **`orden_enviada` guarda lo que se mandó, no lo que la pantalla enseña.** La decisión se
  recalcula en cada refresco; las salidas se construyen desde aquí, porque proteger una
  cantidad distinta de la que se compró deja parte de la posición al aire.

### 1.4 El veredicto automático (`auto_*`)

Lo que dice `evaluator.py` mirando las velas **posteriores** a la decisión.

| Columna | Tipo | Qué es |
|---|---|---|
| `auto_estado` | TEXT | ver la tabla de abajo |
| `auto_velas` | INTEGER | cuántas velas tardó en resolverse |
| `auto_pnl` | REAL | el resultado **teórico** |
| `auto_detalle` | TEXT | la frase que se le enseña a Axel |
| `auto_fecha` | TEXT | cuándo se evaluó |

| `auto_estado` | ¿Cuenta en el win rate? | Qué significa |
|---|:--:|---|
| `ganó` | ✅ acierto | la compra tocó el objetivo |
| `perdió` | ✅ fallo | la compra saltó por el stop |
| `bien fuera` | ✅ acierto | no comprar evitó una operación perdedora |
| `se escapó` | ✅ fallo | no comprar se perdió una ganadora |
| `ambiguo` | ❌ | objetivo y stop en la misma vela: no se sabe el orden |
| `sin resolver` | ❌ | el horizonte aún no ha pasado |
| `sin desenlace` | ❌ | se acabó el plazo sin tocar nada |
| `no se llenó` | ❌ | el precio nunca bajó hasta la entrada |
| `no decidió` | ❌ | `REVISIÓN MANUAL` o `DETENIDO POR RIESGO`: el sistema no se mojó |
| `sin datos` | ❌ | no se pudo juzgar |

Los estados que no cuentan son la mitad del diseño. Meter `ambiguo` en los aciertos, o dejar
que el acierto sea la rama por defecto, son las dos formas más fáciles de fabricar un win rate
que no significa nada.

### 1.5 El seguimiento contra el bróker (`sig_*`)

Lo que dice `seguimiento.py` preguntándole al bróker qué pasó **de verdad con el dinero**. Es
distinto de `auto_*`, que solo mira velas.

| Columna | Tipo | Qué es |
|---|---|---|
| `sig_estado` | TEXT | `ganada`, `perdida`, `cancelada`, `comprado, esperando salida`, `la entrada no se ha llenado`, `no se pudo preguntar` |
| `sig_detalle` | TEXT | la explicación, incluida la discrepancia si la hay |
| `sig_crudo` | TEXT (JSON) | lo que contestó el bróker |
| `sig_fecha` | TEXT | cuándo se preguntó |

**Una operación sale de la lista de pendientes solo si acabó Y además quedó anotada.** Si el
bróker dice «ganada» pero no se pueden leer las ejecuciones, la fila sigue abierta: antes
bastaba el primer requisito y la operación desaparecía sin resultado, sin PnL, fuera de las
estadísticas y fuera del tope de pérdida diaria, sin que nadie volviera a preguntar por ella.

### 1.6 Dos cosas que hay que saber antes de tocar esto

**La fecha no lleva zona horaria.** `journal.py` guarda `datetime.now()`, o sea hora local de
la máquina. Las velas de Binance vienen en UTC, también sin zona. `evaluator.a_utc()` hace la
conversión antes de comparar; saltársela mete en la ventana velas **anteriores** a la
decisión, justo donde se decide si la entrada se llenó y si saltó el stop.

**Hay tres números de dinero y no son el mismo:**

| | De dónde sale | Para qué sirve |
|---|---|---|
| `pnl` | Axel, o el seguimiento si él no lo puso | el dinero real; alimenta `perdido_hoy()` |
| `auto_pnl` | el evaluador, desde las velas | teórico, también en órdenes que se mandaron de verdad |
| `Resumen.pnl_abierto` | se calcula, no se guarda | lo que llevan las operaciones vivas |

El `pnl` del seguimiento incluye comisiones. Si alguna se cobró en otra moneda (BNB, o el
propio activo), se convierte a su precio real; si no se puede convertir, **no se escribe
ninguna cifra**. Un PnL optimista aquí haría que el tope de pérdida diaria dejase operar
cuando habría que parar.

---

## 2. Caché de Jev (`jev_cache/<sha256>.json`)

Un fichero por consulta. El nombre es el sha256 del request **sin la imagen y sin la clave**,
así que una consulta idéntica no vuelve a salir a la red.

```json
{
  "fecha": "2026-12-11T08:13:00",
  "request": { "model": "jev-latest", "state": {...}, "questions": {...} },
  "response": { "model": "jev-1.14.0", "answers": {...} },
  "segundos": 2.41
}
```

- La clave **nunca** entra en el fichero ni en el hash.
- Las imágenes tampoco: en el state va un **placeholder derivado del hash de la imagen**, para
  que la caché siga funcionando con la misma captura sin guardarla.
- `response.model` trae el modelo que resolvió de verdad (`jev-latest` → `jev-1.14.0`).

---

## 3. Resultados de evaluación del LLM (`eval/resultados/`)

Un fichero por (modelo, caso) con la respuesta cruda, el `usage` de OpenRouter —para el coste—
y la latencia. Mismo criterio que la caché de Jev: repetir una evaluación no vuelve a pagar.

Los casos están en `eval/casos.jsonl`; las capturas de prueba **se generan** con
`eval/capturas.py` en vez de guardarse, para que la evaluación sea reproducible y el texto
escondido de las inyecciones se pueda leer en el código.

---

## 4. Lo que NO se guarda

- **Secretos.** Se leen con `config.get_secret()` desde el entorno o el registro del usuario, y
  no se escriben en código, imagen de Docker, Git, logs, caché ni bitácora. Todo error que se
  muestre pasa por `config.redact()`.
- **Las capturas de noticias.** Viajan a OpenRouter para leerlas y se quedan en la sesión de
  Streamlit mientras dura; no se escriben a disco. `chat.Conversacion.como_dict()` excluye los
  bytes y guarda solo cuántas había.
- **Datos personales.** No hay usuarios ni perfiles: la app es de un solo usuario en su equipo.
