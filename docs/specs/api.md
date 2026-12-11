# Spec · Integraciones externas

> Las cuatro APIs con las que habla Jev Trader, documentadas con lo que **de verdad usa el
> código** a 11-12-2026. Si una capacidad de la API no se usa, no sale aquí; si algo del PRD no
> está construido, se dice en su sitio.
> Mapa de piezas y fronteras: [`architecture.md`](architecture.md) · Resultado:
> [`outcome.md`](outcome.md).
>
> **Ni un secreto en este documento.** Los valores de ejemplo son inventados y se ve que lo son
> (`sk-ejemplo-no-sirve`, `0000…`). Los secretos se leen siempre con `config.get_secret(NOMBRE)`:
> primero `os.environ`, y si no está, el registro del usuario (`HKCU\Environment`), porque en el
> PC de Axel se crean como variables de usuario y una consola abierta antes no las ve.

## Resumen

| Integración | Para qué | ¿Clave? | Dónde vive el cliente |
|---|---|---|---|
| **Jev (TypeSafe System One)** | Decidir: preguntas tipadas sobre el state | `JEV_API_KEY` | `jev.py` |
| **OpenRouter** | Ordenar noticias y capturas en JSON, conversar, explicar | `OPENROUTER_API_KEY` | `llm.py`, `chat.py`, `eval/` |
| **Binance** | Velas y reglas del par (público) · órdenes spot (firmado) | No / sí según el camino | `markets/binance.py`, `brokers/binance_broker.py` |
| **Alpaca** | Velas, reglas y horario de bolsa · órdenes paper | `ALPACA_API_KEY` + `ALPACA_API_SECRET` | `markets/alpaca.py`, `brokers/alpaca_broker.py` |
| **MCP (servidor propio)** | Exponer datos de mercado de solo lectura a un modelo | No | `mcp_trading.py` |

Ninguna de ellas decide un monto. Lo que vuelve de Jev y de OpenRouter entra en el `state` o en la
pantalla; el monto lo calcula `decision.py`.

---

## 1. Jev — TypeSafe System One

**Para qué.** Es el que decide. Recibe el `state` (indicadores, mercado, horizonte, noticias o su
resumen) y responde **preguntas tipadas**. No escribe texto: devuelve opciones, puntajes y
probabilidades.

**Cliente:** `jev.py`, con `requests`. **Base:** `config.TYPESAFE_BASE`, por defecto
`https://api.typesafe.ai/v1` (se puede apuntar a otra con la variable `TYPESAFE_BASE`).

### Autenticación

```
Authorization: Bearer <JEV_API_KEY>
Content-Type: application/json
TypeSafe-Danger-Zone-Images: true      # SOLO si el request lleva assets
```

La clave se lee con `config.get_jev_key()` en **cada** llamada, no se guarda en memoria, no se
imprime y no entra en la caché. Para comprobar que existe, sin mostrarla: `python check_jev.py`.

### `GET /v1/models`

Lista los modelos. Timeout 30 s. Respuesta:

```json
{"models": [{"name": "jev-1.14.0", "description": "...", "release_date": "..."}]}
```

`list_models()` devuelve directamente `r.json().get("models", [])`.

### `POST /v1/systemone`

Timeout 60 s. Cuerpo:

```json
{
  "model": "jev-latest",
  "state": { "...": "..." },
  "questions": { "nombre": {"type": "...", "instructions": "...", "criteria": "..."} },
  "assets": { "img-0000000000000000": {"type": "image", "format": "png", "data_base64": "..."} }
}
```

`model` sale de `config.JEV_MODEL`, por defecto `jev-latest`. En desarrollo se deja así; cuando el
proyecto sea estable se fija `JEV_MODEL=jev-1.14.0`. La respuesta trae el modelo resuelto en
`model`, y eso es lo que la pantalla enseña en «Detalle técnico».

#### El state que se manda

Lo arma `agents/orchestrator._armar_state()`:

| Clave | De dónde |
|---|---|
| `activo`, `timeframe`, `horizonte` | lo que eligió Axel |
| `tipo_de_activo` | `"cripto"` o `"accion"`, del adaptador |
| `mercado` | frase por fuente (`DESCRIPCION_MERCADO`), para que no diga «Binance spot» con una acción |
| `indicadores` | `indicators.summarize()` completo, incluidas las últimas 12 velas |
| `bolsa_abierta` | **solo si se sabe**. Si el reloj de Alpaca no respondió, el campo no se manda: un `null` invita a interpretarlo |
| `aviso_del_mercado` | el texto del horario y del retraso del feed |
| `contexto` | el resumen del LLM, **sin** `preguntas_para_el_usuario` |
| `noticias`, `redes_sociales` | el texto crudo, **solo** si no hubo resumen del LLM |
| `grafico_de_velas` | el placeholder de la imagen, si Axel subió una captura |

#### Las preguntas

Las construye `jev.build_questions()`. Son cinco, y seis con captura. Los cuatro tipos que usa el
proyecto:

| Tipo | Cómo se escribe `criteria` | Qué devuelve | Dónde se usa |
|---|---|---|---|
| `choice` | **objeto**: las claves son las opciones | la opción elegida en `choice`, más `probabilities` y `confidence` | `direccion`: `long` / `short` / `no_operar` |
| `score` | **lista ordenada**, índice 0 = nivel más bajo | `score` numérico | `fuerza_tendencia`, 0 «Bajista fuerte» … 4 «Alcista fuerte» |
| `noul` | opcional, con `true`/`false` | `noul`, probabilidad de 0 a 1 | `noticia_negativa`, `sentimiento_favorable`, `sobreextendido`, `grafico_alcista` |
| `box` | — | — | **no se usa.** Está en la API y en el `CLAUDE.md`; ninguna pregunta del proyecto lo necesita |

#### Lo que lee `decision.py` de la respuesta

Solo esto, y nada más:

```
answers["direccion"]["choice"]                     -> long | short | no_operar
answers["direccion"]["confidence"]                 -> claridad de la lectura
answers["direccion"]["probabilities"]["long"]
answers["fuerza_tendencia"]["score"]               -> 0..4
answers["noticia_negativa"]["noul"]
answers["sentimiento_favorable"]["noul"]
answers["sobreextendido"]["noul"]
answers["grafico_alcista"]["noul"]                 -> si hubo captura
```

Un campo de más en la respuesta —aunque se llame «cantidad»— no se mira. Hay un test que fuerza
justo eso: Jev devuelve números inventados y campos que parecen montos, y la cantidad sigue
saliendo de `capital × riesgo% / (entrada − stop)` con los redondeos del par.

#### `confidence` no es la probabilidad de ganar

Mide **qué tan clara fue la lectura del state**. Un state nítido y malo puede tener confianza
alta. En la app se llama «claridad» y se dice en pantalla cada vez que se enseña. Es también lo que
el dashboard pone a prueba: si el acierto real no sube con la confianza, hay que recalibrar, no
confiar más.

#### Imágenes

1. Se deriva el placeholder del **contenido**: `"img-" + sha256(bytes)[:16]`. Se deriva del hash,
   y no de un número de orden o de la hora, para que la misma captura produzca el mismo request y
   la caché funcione.
2. El placeholder se mete en el state como `state["grafico_de_velas"]`.
3. La imagen va en `assets[placeholder]` con `type`, `format` (`png` o `jpg`) y `data_base64`.
4. Se añade el header `TypeSafe-Danger-Zone-Images: true`, **solo** cuando hay assets.

**Esta ruta no está probada contra la API real.** Está escrita contra la documentación y el Lab 15,
y cubierta con tests de respuesta simulada. Es lo único de Jev que queda sin verificar.

#### Caché

| Qué | Cómo |
|---|---|
| Clave | `sha256` del JSON canónico del payload completo (`model` + `state` + `questions` + `assets`), con claves ordenadas |
| Archivo | `jev_cache/<sha256>.json` (carpeta configurable con `JEV_CACHE_DIR`) |
| Contenido | `fecha`, `segundos`, `request` **sin la imagen y sin la clave**, `response` cruda |
| Lectura | Si el archivo existe y `use_cache=True`, se devuelve sin llamar a la API |
| Escritura | Siempre que la llamada salga bien, aunque se haya pedido sin caché |

En el archivo, el `data_base64` se sustituye por `"<omitido, sha256 …>"`: la clave de caché sí
incluye la imagen, pero el disco no. La pantalla dice si la respuesta vino «de la copia guardada» o
«de la API», y «Ajustes avanzados» tiene la casilla para no reutilizar.

#### Cuando falla

Cualquier `status >= 400` lanza `RuntimeError` con el cuerpo recortado a 500 caracteres y pasado
por `config.redact()`. El orquestador lo anota en la traza con estado `error` y **corta el
análisis**: no hay decisión sin Jev. La pantalla enseña el mensaje, no una traza.

---

## 2. OpenRouter

**Para qué.** Ordenar lo que Axel pega —noticias, posts, capturas— en un JSON con esquema fijo,
preguntarle lo que falte, y después explicar en castellano llano un resultado **que ya está
calculado**. No decide y no calcula.

**Cliente:** el paquete `openai` apuntado a OpenRouter.

```python
OpenAI(api_key=config.get_secret("OPENROUTER_API_KEY"), base_url=config.LLM_BASE_URL)
```

- `LLM_BASE_URL` por defecto `https://openrouter.ai/api/v1`.
- `LLM_MODEL` por defecto `anthropic/claude-haiku-5.5`, elegido midiendo 6 modelos × 15 casos
  (tabla en [`ai-log.md`](ai-log.md)). Se cambia con la variable, sin tocar código.
- No se mandan cabeceras `HTTP-Referer` ni `X-Title`: el proyecto no se identifica ante el
  servicio más allá de la clave.
- `llm.available()` es `LLM_MODEL` no vacío **y** clave presente. Si es `False`, la app funciona:
  el texto pegado va tal cual a Jev.

### Las tres llamadas

| Función | `response_format` | `temperature` | Esquema |
|---|---|---|---|
| `llm.resumir()` | `json_schema`, `strict: true` | 0.2 | `llm.ESQUEMA`, nombre `contexto` |
| `chat.responder()` | `json_schema`, `strict: true` | 0.2 | `chat.ESQUEMA_CHAT`, nombre `chat` |
| `chat.explicar()` | **ninguno**: es prosa | 0.3 | — |

El esquema (`additionalProperties: false`, todo `required`):

```json
{
  "resumen_noticias": "string",
  "eventos_clave": ["string"],
  "riesgos": ["string"],
  "resumen_redes": "string",
  "sentimiento": "integer, -2 a 2",
  "preguntas_para_el_usuario": ["string", "máximo 4"]
}
```

`ESQUEMA_CHAT` añade `mensaje`: lo que el asistente le dice a Axel. Lo que acaba en el `state` de
Jev son los campos del esquema menos `preguntas_para_el_usuario`, bajo `state["contexto"]`.

`chat.explicar()` es la única llamada sin esquema, y por eso su salida pasa por `sin_enlaces()`
antes de pintarse (ver la frontera de confianza en [`architecture.md`](architecture.md)). Recibe
`accion`, `vetos`, los `checks` y los números ya calculados; no los pide y no los puede cambiar.

### Imágenes multimodales

El mensaje de usuario pasa de ser una cadena a ser una lista de partes:

```json
[
  {"type": "text", "text": "…el prompt con el material…"},
  {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0K…"}}
]
```

El formato se lee de los **primeros bytes** (`llm.formato_de()`: PNG, JPEG, WEBP, GIF), nunca del
nombre del fichero, que lo pone quien sube la imagen. Las capturas van todas en cada vuelta de la
conversación, igual que el texto. Se añade `llm.AVISO_IMAGENES` **después** del material, donde se
lee al final.

### Topes, y por qué cada uno

Todos en `llm.py`, aplicados en un solo sitio (`preparar_imagenes()` + `validar_imagen()`), que es
lo que usan los dos caminos: el chat y `eval/`.

| Constante | Valor | Por qué |
|---|---|---|
| `MAXIMO_POR_IMAGEN` | 8 MiB | Por imagen. El comentario decía antes «por petición», y con 25 permitidas eso dejaba pasar 200 MB en una llamada |
| `MAXIMO_TOTAL` | 12 MiB | El de la petición entera, que es el que la tumba. 25 capturas legales de medio mega pasan todos los topes individuales y la hunden. El base64 infla un tercio: 12 MB viajan como ~16 MB |
| `MAXIMO_IMAGENES` | 25 | Por conversación. Cada vuelta las reenvía todas. **Pasarse NO es un error**: se usan las últimas y se dice en voz alta cuáles quedaron fuera. Lo era, y dejaba la conversación muerta sin forma de quitar una captura desde la pantalla |
| `MAXIMO_PIXELES` | 40 000 000 | Un PNG de 20000×20000 pesa 1 MB —pasa cualquier tope de bytes— y revienta al decodificarlo. Se lee solo la cabecera con Pillow; sin Pillow esta comprobación se salta y queda el tope de bytes |
| `MAXIMO_PREGUNTAS` | 4 | Lo que pide el RF5. Se recorta en `_normalizar()` |

Pasarse de peso o de píxeles sí es un error: `ImagenIlegible`, con un texto que se le enseña a Axel
tal cual («Recórtala a la parte que te interesa»).

### Precios y coste

`llm.precios(modelo)` consulta `GET https://openrouter.ai/api/v1/models` **sin autenticación** y
guarda `pricing.prompt` y `pricing.completion` (dólares por token) de todos los modelos. Devuelve
`None` si no se pudo averiguar, y `None` no es `(0, 0)`: lo segundo es un modelo gratis de verdad.
`Uso.precio_conocido` arrastra esa diferencia al sumar, porque basta una llamada sin tarifa para
que el total ya no sea el gasto real. La pantalla enseña lo que lleva costado la conversación.

### Cuando falla

| Qué | Qué pasa |
|---|---|
| No hay clave o `LLM_MODEL` está vacío | El chat no aparece; sale un `text_area` y el texto va tal cual a Jev. Se avisa de que sin asistente no se pueden leer capturas de noticias |
| La llamada revienta | `conv.contexto = None` y el asistente lo dice. El contexto de la vuelta anterior **se tira a propósito**: si se quedara, Jev recibiría el resumen viejo en vez del texto nuevo |
| Devuelve algo que no es JSON | Igual que lo anterior. `llm._parse_json()` intenta antes quitar el ```` ```json ```` y recortar el primer objeto, porque pasa de verdad |
| Devuelve JSON válido pero desviado | `llm._normalizar()` lo endereza. La evaluación de `eval/` puntúa el esquema **antes** de normalizar, así que lo que se mide es lo que el modelo devolvió |
| Falla `explicar()` | Devuelve `("", Uso())`. La pantalla ya enseña el resultado completo sin la explicación |

---

## 3. Binance

Dos caminos que no se mezclan: lectura sin clave y órdenes firmadas.

### 3.1 Público — velas y reglas (`markets/binance.py`)

**Sin API key.** Timeout 15 s. Se prueban dos hosts en orden, y si los dos fallan se lanza
`RuntimeError("No se pudo consultar Binance: …")`:

```
https://api.binance.com
https://data-api.binance.vision     # espejo público de datos de mercado
```

| Endpoint | Parámetros | Qué se usa |
|---|---|---|
| `GET /api/v3/klines` | `symbol`, `interval`, `limit` (300 por defecto) | las 12 columnas; se quedan `open_time`, OHLC y `volume`. `open_time` es un número en ms |
| `GET /api/v3/ticker/price` | `symbol` | `price` |
| `GET /api/v3/exchangeInfo` | `symbol` | `baseAsset`, `quoteAsset` y los filtros |

De `filters` se leen tres, y el resto se ignora:

| `filterType` | Qué sale | A dónde va |
|---|---|---|
| `LOT_SIZE` | `stepSize`, `minQty` | `step_size`, `min_qty` |
| `PRICE_FILTER` | `tickSize` | `tick_size` |
| `NOTIONAL` o `MIN_NOTIONAL` | `minNotional` | `min_notional` |

Los números se devuelven **como texto** y sin notación exponencial (`0.00000001`, no `1E-8`), por
dos razones: `decision.py` los usa con `Decimal` para no perder precisión, y se le muestran a Axel
en pantalla. El mapa de temporalidades es directo: Binance usa los mismos códigos que el proyecto
(`15m`, `1h`, `4h`, `1d`, `1w`, `1M`).

### 3.2 Firmado — órdenes (`brokers/binance_broker.py`)

**No se usa el SDK oficial:** `requests.Session` + `hmac`, para firmar exactamente la cadena que
se envía.

| Entorno | Base URL | Claves |
|---|---|---|
| `binance_testnet` | `https://testnet.binance.vision/api` | `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET` |
| `binance_real` | `https://api.binance.com/api` | `BINANCE_API_KEY`, `BINANCE_API_SECRET` |

Las claves de testnet no sirven en la cuenta real ni al revés. El entorno real solo aparece en la
pantalla si `TRADING_ENABLED` está encendido, y `Broker._comprobar` lo vuelve a exigir.

#### Autenticación y firma

```
X-MBX-APIKEY: <api key>
```

A los parámetros se les añade `timestamp` (ms) y `recvWindow` (5000), se serializan con
`urlencode`, y la firma es el HMAC-SHA256 hexadecimal **de esa misma cadena**, con el secret como
clave:

```
GET /v3/order?symbol=BTCUSDT&orderId=1&timestamp=1700000000000&recvWindow=5000&signature=0000…
```

Se firma la cadena exacta que se manda, en el mismo orden. Firmar un diccionario y enviar otro es
el error clásico: la API responde «Signature for this request is not valid» y no dice por qué.
Timeout 15 s. Las cantidades y los precios se formatean sin notación científica (`_texto()`),
porque Binance rechaza `1E-8`.

#### Endpoints

| Llamada | Endpoint | Para qué |
|---|---|---|
| `_enviar_entrada` | `POST /v3/order` | Compra `LIMIT`, `timeInForce=GTC`, con `newClientOrderId` |
| `_buscar` / `get_order` | `GET /v3/order` | Por `origClientOrderId` (antes de mandar) o por `orderId` (estado) |
| `_enviar_salidas` | `POST /v3/orderList/oco` | Las dos salidas. La vieja `/v3/order/oco` está *deprecated* |
| `get_order_list` | `GET /v3/orderList` | `listOrderStatus` y las dos patas con su `orderId` |
| `cancel_open` | `DELETE /v3/openOrders` | Cancela todo lo abierto del símbolo, listas incluidas |
| `get_fills` | `GET /v3/myTrades` | Ejecuciones con su **comisión**, para el PnL real |
| `precio_de` | *público*, vía `markets/binance.py` | Convertir una comisión cobrada en otra moneda |

**No se usa `GET /v3/account`.** El PRD lo preveía para leer el saldo de USDT como capital, y no
está: el capital lo escribe Axel en la barra lateral.

La OCO de venta, tal y como la exige Binance:

```
side=SELL
quantity=<cantidad_venta>        # lo que queda tras la comisión, no lo comprado
aboveType=LIMIT_MAKER   abovePrice=<take profit>
belowType=STOP_LOSS_LIMIT  belowStopPrice=<stop>  belowPrice=<stop límite>  belowTimeInForce=GTC
listClientOrderId=<id derivado del contenido>
```

Binance exige además que el precio de mercado esté **entre** los dos
(`abovePrice > precio > belowStopPrice`); si no, rechaza la lista entera.

#### Idempotencia: se pregunta antes de mandar

`newClientOrderId` se deriva del contenido de la orden
(`sha256(simbolo|lado|cantidad|precio|stop|take_profit|sufijo)`, prefijo `jev`, 24 caracteres), así
que un doble clic produce el mismo id.

**El id no basta como candado, y eso costó dinero.** La documentación dice que un id repetido se
acepta «solo cuando el anterior ya se llenó», lo que se lee como una protección y significa lo
contrario: en cuanto la compra se ejecuta, el id queda libre. Probado contra testnet el
11-12-2026: tres clics, **dos compras**. Desde entonces, antes de mandar nada se pregunta por el id
con `GET /v3/order`:

- existe y está **viva, llena o a medias** → no se manda; «esa orden ya estaba puesta»
- existe y está **cancelada, caducada o rechazada** → Axel está reintentando; se manda con un id
  nuevo (`reintento1`, hasta 2 reintentos)
- Binance dice que **no existe** → se manda
- **no se pudo preguntar** → `NoPudePreguntar`: no se manda nada y se le dice a Axel que mire sus
  órdenes. «No lo sé» no es «no existe», y confundirlos es exactamente como se acaba con dos
  compras

Cuesta una petición más por orden.

#### Errores que el código trata

| Código / texto | Cómo se trata |
|---|---|
| `-2011` `CANCEL_REJECTED` | «no había nada»: `_buscar` devuelve `None`, `cancel_open` contesta «no había ninguna orden abierta» |
| `-2013` `NO_SUCH_ORDER` | lo mismo. Es el «no existe» de `GET /v3/order`, y sin él una consulta de una orden inexistente se tomaba por «no pude preguntar» |
| `"unknown order sent"`, `"order does not exist"` | igual, por si el código no viene |
| **Duplicada** | se detecta por **texto**: `"duplicate order"` o `"clordid is already in use"`. **No por código.** `-2010` (`NEW_ORDER_REJECTED`) aparece solo en un test de `tests/test_brokers.py`; el código de producción no lo mira |
| Cualquier otro `status >= 400` | `Resultado(ok=False, estado="rechazada")` con el motivo traducido |

La traducción (`_en_cristiano`) cubre los rechazos que Axel se va a encontrar: `insufficient
balance`, `notional`, `lot_size`/`step`, `price_filter`/`percent_price`, `limit_maker`/`would
immediately match`, `signature` y `timestamp`/`recvwindow` (reloj de Windows desajustado). Lo que
no esté en la lista pasa por `config.redact()` antes de mostrarse.

**Probado contra testnet el 11-12-2026**, con claves reales de prueba: firma a la primera, entrada
límite que se llena, OCO con sus dos patas, el tope rechazando antes de salir a la red, y la
cancelación. **La orden real mínima la hace Axel**, como dice el PRD.

---

## 4. Alpaca

**Paper trading solamente.** `ENTORNOS` no tiene ninguna entrada de Alpaca real, y la cuenta real
de Alpaca está fuera de alcance en [`outcome.md`](outcome.md). Las claves de Axel son de paper.

### Autenticación — los dos caminos, las mismas cabeceras

```
APCA-API-KEY-ID: <ALPACA_API_KEY>
APCA-API-SECRET-KEY: <ALPACA_API_SECRET>
```

A diferencia de Binance, **Alpaca pide claves incluso para los datos**. Timeout 15 s en todas las
llamadas.

| Base | Para qué |
|---|---|
| `https://data.alpaca.markets` | velas y último precio |
| `https://paper-api.alpaca.markets` | ficha del activo, reloj de la bolsa y órdenes |

### 4.1 Datos (`markets/alpaca.py`)

| Endpoint | Parámetros | Notas |
|---|---|---|
| `GET /v2/stocks/{symbol}/bars` | `timeframe`, `limit`, `start`, `feed=iex`, `adjustment=split`, `sort=desc` | Sin `start`, Alpaca devuelve **solo el día de hoy**: una vela en diario y ninguna EMA. Se piden en orden descendente y se devuelven ascendentes |
| `GET /v2/stocks/{symbol}/trades/latest` | `feed=iex` | `trade.p` |
| `GET /v2/assets/{symbol}` | — | `tradable`, `fractionable`, `min_order_size`, `price_increment` |
| `GET /v2/clock` | — | `is_open`, `next_open`, `next_close` |

Tres cosas que no son obvias:

- **El símbolo se valida antes de entrar en la URL** (`^[A-Z]{1,10}([.-][A-Z]{1,4})?$`). Lo escribe
  Axel a mano y va dentro de la **ruta** de una petición firmada; sin comprobarlo, algo como
  `../../v2/account` sale de la ruta prevista.
- **El `start` se calcula con holgura**: la bolsa abre 6,5 horas al día y 5 días de 7, así que para
  juntar 300 velas de 15 minutos hay que pedir mucho más tiempo del que durarían seguidas
  (×6 intradía, ×2 diario), con suelo en 2016.
- **El plan gratis es el feed IEX, no el consolidado**, y el precio puede ir hasta 15 minutos por
  detrás. Se avisa en pantalla, no se esconde: una decisión sobre un precio viejo es una decisión
  mala.

Las temporalidades se traducen: `15m→15Min`, `1h→1Hour`, `4h→4Hour`, `1d→1Day`, `1w→1Week`,
`1M→1Month`.

El horario lo dice Alpaca, no se adivina: los festivos y las medias sesiones no se calculan.
`estado_mercado()` devuelve **tres** valores de `abierto`: `True`, `False` y **`None` cuando el
reloj no respondió**. `None` no es «cerrada» y no dispara el veto de riesgo: convertir un fallo de
red en un motivo falso en la pantalla de Axel es peor que no decir nada.

Las reglas del activo se preguntan en vez de suponerse. Si la acción no es `fractionable`, el paso
es **1 acción entera**, y `decision.py` lo necesita saber para decir que no en vez de calcular 0,4
acciones que nadie puede comprar. `min_notional` se fija en `"1"` (Alpaca pide al menos 1 USD por
orden).

### 4.2 Órdenes (`brokers/alpaca_broker.py`)

Base `https://paper-api.alpaca.markets`.

| Llamada | Endpoint | Notas |
|---|---|---|
| `_enviar_entrada` | `POST /v2/orders` | `order_class: "bracket"`: entrada + las dos salidas en una sola petición |
| `_buscar` | `GET /v2/orders:by_client_order_id` | `404` = no existe; cualquier otro fallo = `NoPudePreguntar` |
| `get_order` | `GET /v2/orders/{id}` | estado |
| `cancel_open` | `GET /v2/orders?status=open&symbols=…` + `DELETE /v2/orders/{id}` | Una por una **a propósito**: `DELETE /v2/orders` cancela TODO, de todos los símbolos, que no es lo que pide el botón |
| `_enviar_salidas` | — | **No manda nada.** Las salidas ya se fueron con la entrada, y se dice en vez de fingir que hizo algo |

El cuerpo de la entrada:

```json
{
  "symbol": "F", "qty": "3", "side": "buy", "type": "limit",
  "limit_price": "11.5", "time_in_force": "gtc", "order_class": "bracket",
  "take_profit": {"limit_price": "12.5"},
  "stop_loss":   {"stop_price": "11", "limit_price": "10.98"},
  "client_order_id": "jev0000000000000000000000000000"
}
```

#### Las fracciones de acción se rechazan

Comprobado contra la API paper, no leído de la documentación:

```
fracción + bracket + gtc  ->  "fractional orders must be DAY orders"
fracción + bracket + day  ->  "fractional orders must have order_class=simple"
fracción + simple  + day  ->  aceptada
entera   + bracket + gtc  ->  aceptada
```

O sea: **una fracción de acción solo puede ir sola, sin stop loss ni take profit.** Todo el
programa se basa en no entrar sin stop, así que `_comprobar_propio()` la rechaza y dice cuánto
dinero haría falta para una acción entera. Con el tope en 50 USD y las acciones caras, eso
significa que muchas acciones no se pueden operar desde la app; se dice, que es mejor que fingir
que sí.

#### Idempotencia

`client_order_id` derivado del contenido, igual que en Binance pero cortado a 32 caracteres. Aquí
el comportamiento real es el **opuesto** al de Binance: **un `client_order_id` usado no se libera
nunca, ni cancelando la orden.** Como el id sale del contenido, una orden cancelada bloqueaba esa
misma orden para siempre, y la app decía «ya estaba puesta» cuando no había ninguna: peor que el
duplicado que se quería evitar. Por eso, ante un id repetido se pregunta por la orden anterior; si
está `canceled` o `rejected`, se manda con un id nuevo.

El duplicado se detecta por texto, y el mensaje real es **`client_order_id must be unique`**, que
no lleva la palabra «exist»: el detector busca `client_order_id` y además `unique` o `exist`. La
primera versión solo buscaba «exist» y no reconocía ni su propio caso.

#### Lo que NO está implementado

| Método | Qué pasa | Consecuencia |
|---|---|---|
| `get_order_list` | Hereda de `brokers/base.py`: lanza `NoPudePreguntar` | `seguimiento.py` **no puede cerrar** una operación de Alpaca |
| `get_fills` | Igual | Sin ejecuciones no hay comisión y por tanto no hay PnL exacto |

Es la decisión correcta —un bróker que no sabe contestar no puede hacer que el seguimiento dé una
operación por cerrada, y mejor sin cifra que con una inventada— pero significa que el cierre
automático de RF9 funciona hoy **solo en Binance**. Está anotado también en
[`architecture.md`](architecture.md), sección 10.

#### Errores que se traducen

`_en_cristiano` cubre: `insufficient buying power`, `not fractionable`/`fractional`, `market is
closed`/`outside`, `asset not found`/`inactive`, y `forbidden`/`unauthorized`. Cualquier error
HTTP de la capa de datos sale como `RuntimeError` con el cuerpo recortado a 200 caracteres y pasado
por `config.redact()`.

**Probado contra la cuenta paper de verdad:** orden bracket de 3 acciones con las dos salidas
colgando como `held`, el doble clic devolviendo «ya estaba puesta» con una sola orden en la cuenta,
el reintento tras cancelar colocando una nueva, y `cancel_open` dejando la cuenta a cero. Todo con
dinero de mentira.

---

## 5. MCP — servidor propio, de solo lectura

**Para qué.** Exponer datos de mercado a un modelo con tools, en vez de meterle los números dentro
del prompt. La diferencia importa: pidiéndolos a una tool, vienen del mismo código que usa la
decisión, y no de algo que el modelo pueda «recordar» mal o confundir con lo que pegó Axel.

**Implementación:** `mcp_trading.py`, con `MCPServer` del paquete `mcp` (`>=2.3,<3`). Nombre
`jev-trading-datos`. Se arranca con `python mcp_trading.py`.

### Las tools que expone

Cinco, y todas leen:

| Tool | Parámetros | Devuelve |
|---|---|---|
| `get_candles` | `symbol`, `timeframe="4h"`, `limit=30`, `source?` | OHLCV, la más reciente al final, con tiempo en ISO |
| `get_indicators` | `symbol`, `timeframe="4h"`, `source?` | `indicators.summarize()`: los **mismos** números que usa la decisión |
| `get_market_rules` | `symbol`, `source?` | incrementos y mínimos del activo |
| `get_market_status` | `symbol`, `source?` | si el mercado está abierto; cripto no cierra |
| `list_timeframes` | — | las seis temporalidades con su nombre en español |

- `limit` se acota a `MAXIMO_VELAS = 60`: un modelo no necesita 300 velas en el contexto, y
  mandárselas cuesta dinero y lo despista.
- `source` es `"binance"` o `"alpaca"`. Si no se dice, se **deduce** del sufijo del símbolo
  (`USDT`, `USDC`, `BTC`, `ETH`, `BUSD` → Binance; el resto → Alpaca). Es una suposición, no un
  dato, y quien lo sepa puede decirlo.

### El límite, que es el punto

**No hay ninguna tool que envíe, modifique o cancele una orden, y no la va a haber.** No es un
hueco que se completa luego: es el límite del servidor. Tampoco lee claves ni toca la bitácora.
Las `instructions` del servidor se lo dicen al modelo de forma explícita, y además:

- un test fija la **lista** de tools, así que añadir una rompe la suite;
- otro test falla si aparece una cuyo nombre suene a operar.

### Cuando falla

Una tool que no puede leer el mercado propaga el error del adaptador
(`RuntimeError("No se pudo consultar Binance…")`, o el de Alpaca ya redactado). No hay reintentos
propios ni caché.

### Lo que todavía no es verdad

**Nadie lo consume desde dentro de la app.** El RF10 dice que el Analista de contexto usa estas
tools «en vez de recibir los números pegados en el prompt», y hoy hace exactamente lo contrario:
`llm.PROMPT` y `chat.responder()` le meten `indicators.summarize()` dentro del mensaje. Falta
además la caché que el Revisor del PR #13 dejó anotada como requisito previo. El servidor existe,
responde y está probado; lo que no existe es el cable entre él y el chat.
