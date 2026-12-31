# Jev Trader: contexto del proyecto para Claude Code

> **Fase 3 en curso.** El alcance, los requisitos, el plan por etapas y las instrucciones de trabajo
> están en `docs/PRD-fase3.md`. Léelo después de este archivo y sigue sus etapas en orden.
> Presentación en vivo: 16-12-2026, 6:30 p. m., desde `https://axelicisnero.com/trade`.

## Qué se quiere
Aplicación de escritorio/web local para **Axel** que asiste en trading de cripto en **Binance spot**:

1. Lee **velas** de Binance y calcula indicadores.
2. Axel pega **noticias, posts de redes y contexto del mundo actual**, y opcionalmente una captura del gráfico.
3. Un **LLM (OpenRouter)** conversa con Axel en español, ordena ese contexto, pregunta lo que falte y lo traduce a un `state` estructurado.
4. **Jev (TypeSafe AI)** toma las decisiones: responde preguntas tipadas sobre ese state.
5. El **código** combina las respuestas de Jev con reglas fijas y calcula **cuánto operar, entrada, stop loss y take profit**.
6. La app dice **cómo poner la orden** (y, en una fase posterior, la coloca vía API tras confirmación explícita).
7. Todo queda en una **bitácora** para medir si el sistema funciona.

Idioma de la app y de las respuestas: **español**.

## Reparto de responsabilidades (no mezclar)
| Componente | Hace | NO hace |
|---|---|---|
| `markets/` (código) | Velas y reglas del activo, una clase por fuente | Decidir, calcular montos |
| `indicators.py` (código) | RSI, EMA, ATR, MACD y el resumen del state | ( |
| LLM (OpenRouter) | Chat, resumir noticias/redes en JSON, preguntar datos faltantes, explicar resultados | Decidir comprar/vender ni calcular montos |
| Jev | Responder preguntas tipadas (choice/score/noul/box) sobre el state | Generar texto |
| `decision.py` (código) | Reglas, umbrales, tamaño de posición por riesgo fijo, niveles y pasos | ) |
| Axel | Confirmar cualquier orden real | — |

El **monto nunca lo decide un modelo**: `cantidad = capital × riesgo% / (entrada − stop)`, limitado al capital (spot, sin apalancamiento) y a los filtros del par (stepSize, tickSize, minNotional).

## Reglas de seguridad (obligatorias)
- Los secretos se leen **solo** con `config.get_secret(NOMBRE)`: primero `os.environ`, y si no existe, el registro del usuario (`HKCU\Environment`), por si la consola se abrió antes de crear la variable.
- Nombres de los secretos: `JEV_API_KEY`, `OPENROUTER_API_KEY`, `ALPACA_API_KEY`, `ALPACA_API_SECRET`, `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET`, `BINANCE_API_KEY`, `BINANCE_API_SECRET`. Si se agrega uno nuevo, se añade también a `SECRET_NAMES` en `config.py` para que `redact()` lo oculte.
- **Dónde viven:**
  - **PC de Axel:** variables de entorno de usuario de Windows.
  - **VPS:** un `.env` fuera del repo (por ejemplo `/opt/trader/.env`, `chmod 600`) que Docker carga como variables de entorno. Las claves del VPS son distintas a las del PC. La key real de Binance existe solo en el VPS, restringida a su IP y sin permiso de retiro.
- **Nunca** escribir secretos en código, en la imagen de Docker, en Git, logs, caché, bitácora ni capturas. **Nunca** imprimirlos. Todo error que se muestre pasa por `config.redact()`.
- `.streamlit/secrets.toml` (config del login de Google) solo existe en el VPS y nunca va a Git.
- Las credenciales SSH del VPS están en `C:\dev\_plantillas`: se usan para conectarse, no se copian, no se muestran y nunca entran al repo.
- No ejecutar `echo $env:JEV_API_KEY` ni nada que muestre un secreto. Para comprobar que existe: `python check_jev.py`.
- El código que usa las keys corre en el PC de Axel (desarrollo) o en su VPS (producción), en ningún otro lugar.
- Antes de colocar órdenes reales: **testnet primero**, y confirmación explícita de Axel en la UI por cada orden. Claude Code nunca coloca órdenes reales por su cuenta, ni para probar.

## Jev (TypeSafe)
- Endpoint: `POST https://api.typesafe.ai/v1/systemone` con `Authorization: Bearer <JEV_API_KEY>`. Modelos: `GET /v1/models`, que responde `{"models": [{"name","description","release_date"}]}`.
- Referencia: `jev_client.py` del Lab 15, en `C:\Users\Axel Cisnero\OneDrive - tempocargo.com\Documents\Universidad\Topicos Especiales 2\Laboratorios\Lab15-Modelo_Orientado_a_Decisiones_JEV\laboratorio_jev`.
- Request: `{"model", "state", "questions": {nombre: {...}}, "assets"?}`.
  - `choice`: las opciones son las claves de `criteria` (objeto).
  - `score`: `criteria` es una lista ordenada (índice 0 = nivel más bajo).
  - `noul`: devuelve una probabilidad de 0 a 1. `criteria` con `true`/`false` es opcional.
  - Imágenes: un placeholder en el state y `assets: {placeholder: {"type":"image","format":"png","data_base64":...}}`, más el header `TypeSafe-Danger-Zone-Images: true`.
- La `confidence` mide la claridad de la lectura del state, **no** la probabilidad de ganar.
- **Caché:** toda respuesta cruda se guarda en `jev_cache/<sha256>.json` (request sin imagen ni key, response, segundos). Un request idéntico no vuelve a llamar a la API. El placeholder de imagen se deriva del hash de la imagen para que la caché funcione.
- **Versión:** en desarrollo, `jev-latest`. Cuando el proyecto sea estable, fijar `JEV_MODEL=jev-1.14.0` en `.env`, verificando antes que la API acepta el nombre con versión. La respuesta trae el modelo resuelto en `model`.

## Estado actual (probado contra las APIs reales el 19-11-2026)
| Archivo | Estado |
|---|---|
| `config.py` | Lectura de secretos (entorno y registro), `redact()` |
| `markets/base.py` | Interfaz `Market` (`get_candles`, `get_rules`, `get_price`) y las 6 temporalidades del PRD |
| `markets/binance.py` | `BinanceMarket`: velas y reglas del par, endpoints públicos (sin key) |
| `indicators.py` | RSI, EMA, ATR, MACD y `summarize()` para el state |
| `jev.py` | 5–6 preguntas, caché, `list_models()` |
| `llm.py` | Resume noticias/redes a JSON vía OpenRouter (cliente `openai`). `LLM_MODEL` sin elegir aún |
| `decision.py` | Reglas, zona gris → REVISIÓN MANUAL, tamaño por riesgo, pasos para una orden límite + OCO manual |
| `journal.py` | Bitácora SQLite, win rate, PnL |
| `evaluator.py` | Mira las velas posteriores y dice qué pasó: tocó TP o SL, o si el «no comprar» acertó |
| `seguimiento.py` | Pregunta al bróker cómo terminaron las órdenes y cierra la bitácora sola, con el PnL real |
| `dashboard.py` | Pestaña «¿Funciona?»: win rate por activo/entorno, acierto por confianza de Jev, curva de PnL |
| `app.py` | UI Streamlit con pestañas Analizar, Mis operaciones, ¿Funciona? y Ayuda, pensada para uso no técnico |
| `check_jev.py` | Verifica `JEV_API_KEY` y lista modelos |
| `Jev Trader.bat` | Lanzador de un clic: crea el venv si falta, instala y abre la app |
| `GUIA.md` | Manual corto para Axel, sin tecnicismos |
| `tests/` + `conftest.py` | 85 tests con pytest: reglas y montos, adaptadores, caché de Jev, secretos y la pantalla con `AppTest` |

Verificado en el PC de Axel con Python 3.11 y las APIs reales: velas y filtros de Binance,
`check_jev.py`, una llamada real a Jev (`jev-latest` resuelve hoy a `jev-1.14.0`), la caché,
el tamaño de posición con varios capitales y la bitácora. La pantalla de COMPRAR se verificó con
`streamlit.testing.v1.AppTest` y respuestas simuladas, porque el mercado estaba bajista.

**Ruta con captura de gráfico verificada el 15-12-2026** contra la API real: Jev devuelve
`grafico_alcista` (`noul`), aparece la séptima regla «Tu captura confirma» y la decisión se
calcula con ella. 1,3 s. Ojo con un hueco que esto dejó a la vista: nada comprueba que la
captura sea del activo que se está analizando, así que una captura de otra empresa entra sin
quejarse.

**Alpaca paper verificado el 31-12-2026** contra la cuenta real de papel: compra, consulta,
cancelación, bracket que se llena, seguimiento y PnL con ejecuciones de verdad (compró a
12,30, vendió a 12,28, −0,02 USD). La cuenta quedó plana y en 99.999,98.

La prueba destapó que **Alpaca solo estaba a medias**: `get_fills` y `get_order_list` no
estaban implementados, así que `seguimiento.py` no podía cerrar ninguna operación de papel
y el tablero nunca habría enseñado un resultado. Y peor: ganar o perder se decidía con
`"LIMIT_MAKER" in tipo`, que son los nombres de Binance, de modo que **una operación ganada
en Alpaca se habría apuntado como perdida**, ensuciando el win rate. Las dos cosas
arregladas; ahora se mira si la salida lleva precio de disparo, que distingue un stop en
cualquier bróker.

Una diferencia con Binance que conviene saber: en Alpaca el take profit y el stop loss van
DENTRO de la orden de compra (bracket), así que no hay segundo paso ni hueco en el que la
posición esté sin proteger. En Binance sí lo hay.

Lo que NO está verificado: que una pata salte sola. El mercado no llegó al objetivo durante
la prueba, así que el cierre por take profit o por stop está probado en su lectura (estados
y tipos de las dos patas) pero no visto dispararse.

**Binance testnet verificado el 11-12-2026**, con las claves ya en el PC: firma HMAC a la
primera, entrada límite que se llena, OCO con sus dos patas (`/v3/orderList/oco`), el tope
rechazando antes de salir a la red, y la cancelación. La prueba destapó que el
`newClientOrderId` NO protege de comprar dos veces una vez que la orden se llenó: hubo dos
compras donde debía haber una. Desde entonces se pregunta ANTES de mandar.

**E1 cerrada (01-12-2026):** repo iniciado y subido a `github.com/axelcisnero/trading_JEV` (privado),
`market.py` partido en `markets/` (adaptador por fuente) + `indicators.py`, sin cambiar lo que ve
Axel, y 85 tests con pytest en verde. Dos arreglos de paso: `SECRET_NAMES` ya incluye las claves de
Alpaca, y las reglas del par se muestran como `0.00000001` en vez de `1E-8`.

### Cómo se escribe (texto de pantalla, docs y commits)
- **Nada de guiones largos (—) como puntuación.** Axel los lee como señal de texto escrito por
  una IA, y esto lo presenta y lo defiende él. Un inciso va entre paréntesis o entre comas; un
  separador de etiqueta («Velas de 1 hora: recomendado») va con dos puntos.
- La excepción es el guion suelto que significa **«aquí no hay dato»**: el win rate sin resolver
  dice «—» y una celda vacía de una tabla también. Ese no es estilo, es información, y
  cambiarlo por «0 %» sería decir «falla siempre» donde hay que decir «todavía no se sabe».
- El guion corto (–) entre números («5–6 preguntas», «0–0,4») es tipografía correcta y se queda.
- Sin emojis, como el resto de la app.

### Decisiones de interfaz (no deshacer sin motivo)
- La barra lateral pide solo **dinero** y **estilo** (Prudente / Normal / Atrevido). Cada estilo fija
  los umbrales; quien quiera tocarlos los tiene en *Ajustes avanzados*, colapsado.
- Un solo botón hace todo el flujo. Nada de "cargar velas" como paso aparte.
- Los nombres de las reglas en `decision.py` son frases en español corriente, porque se muestran tal
  cual en pantalla. Si cambias uno, revisa la comparación de la zona gris, que compara por nombre.
- La decisión se recalcula en cada rerun a partir de las respuestas guardadas, así cambiar dinero o
  estilo actualiza los números sin volver a llamar a Jev.
- **El tablero nunca enseña un número que no sabe.** Sin nada resuelto, el win rate es «—», no
  «0 %»: lo primero dice «todavía no se sabe» y lo segundo diría «falla siempre». Un evaluador
  optimista es peor que ninguno, porque Axel va a decidir con esos números si opera con dinero
  de verdad. Por lo mismo, una vela que toca el objetivo Y el stop es `ambiguo` y no cuenta: una
  vela OHLC no guarda el orden de lo que pasó dentro, y suponerlo infla el win rate.
- El veredicto automático vive en columnas `auto_*` y **no toca** `resultado` ni `pnl`, que son
  lo que Axel escribe a mano en «Mis operaciones».

## Próximos pasos
La lista vigente es el plan por etapas de `docs/PRD-fase3.md`. Lo de abajo queda como historial.

1. ~~**Primer arranque real**~~ hecho el 19-11-2026: venv, dependencias, `check_jev.py`, app en
   http://localhost:8501 y una operación de prueba de punta a punta. No hizo falta arreglar nada del
   código de mercado ni de Jev.
2. **Evaluación de modelos de OpenRouter** (ver la sección siguiente) y fijar `LLM_MODEL`.
3. **Chat:** reemplazar los text areas sueltos por un chat (`st.chat_input` / `st.chat_message`). El LLM conversa, extrae el state con **structured outputs**, pregunta lo que falte y, cuando el state está completo, la app llama a Jev. Después el LLM explica el resultado. El LLM no puede cambiar la decisión ni los montos.
4. **Tests:** pytest para `decision.py` (casos long, noticia negativa, short, capital bajo, zona gris, límite por capital) y para la caché de `jev.py` con mocks.
5. **Binance autenticado en testnet:** saldo real de USDT para el capital, envío de orden límite y OCO con confirmación. Usar el SDK oficial o firmar con HMAC.
6. ~~**Seguimiento**~~ hecho el 11-12-2026: `seguimiento.py` pregunta al bróker por la entrada
   y por las dos patas de la OCO, saca el PnL real de las ejecuciones con sus comisiones y
   cierra la bitácora. Tres reglas: lo que Axel anota a mano no se pisa (se avisa si no
   cuadra); «no pude preguntar» nunca se trata como «no pasó nada»; y si la comisión se cobró
   en otra moneda, el PnL se marca como no exacto, porque alimenta `perdido_hoy()` y ahí
   equivocarse por optimismo es el lado peligroso. Probado contra el testnet real.
7. **Calibración:** con más de 30 operaciones en bitácora, revisar umbrales y pesos de preguntas; considerar fijar `jev-1.14.0`.

## Evaluación del LLM (OpenRouter)
Objetivo: elegir el modelo que mejor convierte texto libre (noticias y redes) en el state para Jev, conversa bien en español y es barato y rápido.

1. Listar modelos en vivo: `GET https://openrouter.ai/api/v1/models`. Filtrar los que soporten structured outputs o `response_format` (ver `supported_parameters` de cada modelo) y anotar precio y contexto.
2. Elegir 4–6 candidatos de familias distintas: uno gratis, uno barato y rápido, uno intermedio y uno fuerte como referencia. No adivinar IDs: tomarlos de la lista en vivo.
3. Crear `eval/casos.jsonl` con unas 15 entradas reales o realistas (noticias y posts mezclados, con ruido, en español e inglés) y el JSON esperado:
   - `resumen_noticias`
   - `eventos_clave`
   - `riesgos`
   - `sentimiento` (−2..2)
   - `preguntas_para_el_usuario`
4. Crear `eval/evaluar_llm.py`, que mide por modelo:
   - % de JSON válido según el esquema
   - eventos inventados (alucinaciones: penalizar fuerte)
   - acierto del sentimiento
   - calidad de las preguntas
   - latencia y costo por llamada (`usage` de OpenRouter)
5. Guardar resultados crudos en `eval/resultados/` (mismo criterio de caché que Jev). Generar una tabla resumen y elegir `LLM_MODEL`.
6. Opcional: probar si el state generado por cada LLM cambia las respuestas de Jev en los mismos casos (estabilidad de la decisión).

## Comandos (PowerShell)
```powershell
cd C:\dev\trade
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python check_jev.py
streamlit run app.py
```

Tests (no tocan internet ni Jev; deben pasar antes de cada despliegue, RNF4):

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

## Guía para Axel: claves y API de Binance

### A. Solo leer velas (lo que hace hoy la app)
No se necesita key: se usan endpoints públicos (`/api/v3/klines`, `/api/v3/exchangeInfo`, `/api/v3/ticker/price`), con `data-api.binance.vision` como respaldo.

### B. Testnet (para probar órdenes sin dinero real); hacer esto primero
1. Entra a https://testnet.binance.vision e inicia sesión.
2. Genera una key **HMAC_SHA256** y copia la API key y el Secret. El Secret se muestra una sola vez.
3. Guárdalas como variables de usuario sin que queden en el historial:
   ```powershell
   $k = Read-Host "Testnet API key"; [Environment]::SetEnvironmentVariable("BINANCE_TESTNET_API_KEY", $k, "User"); Remove-Variable k
   $s = Read-Host "Testnet secret";  [Environment]::SetEnvironmentVariable("BINANCE_TESTNET_API_SECRET", $s, "User"); Remove-Variable s
   ```
4. Base URL de testnet: `https://testnet.binance.vision/api`. Las keys de testnet no sirven en la cuenta real, ni al revés.

### C. Cuenta real (solo cuando testnet funcione)
1. Requisitos de Binance: 2FA activado, identidad verificada y un depósito en la Spot Wallet.
2. Perfil → **API Management** → **Create API**. Opciones:
   - **System generated (HMAC):** más simple.
   - **Self-generated (Ed25519):** recomendada por Binance. Tú creas el par de llaves y subes la pública.
3. Permisos:
   - ✅ Enable Reading
   - ✅ Enable Spot & Margin Trading (solo cuando la app vaya a colocar órdenes)
   - ❌ **Nunca** Enable Withdrawals
4. **Restringe la key a tu IP pública.** Con HMAC, Binance exige esa restricción para habilitar el trading.
5. Guárdalas igual que en B, con los nombres `BINANCE_API_KEY` y `BINANCE_API_SECRET`.
6. Si ves actividad rara: borra la key en API Management de inmediato.

### D. OpenRouter
1. https://openrouter.ai → Keys → Create key. Ponle un límite de crédito.
2. Guárdala:
   ```powershell
   $o = Read-Host "OpenRouter key"; [Environment]::SetEnvironmentVariable("OPENROUTER_API_KEY", $o, "User"); Remove-Variable o
   ```
3. Abre una consola nueva, o la app la leerá del registro igualmente.

### Cómo firma Binance (referencia para implementar el paso 5)
Las peticiones privadas llevan el header `X-MBX-APIKEY` y los parámetros `timestamp`, `recvWindow` y `signature`. Con HMAC, `signature` = HMAC-SHA256 en hexadecimal del query string, usando el secret como clave. El SDK oficial de Python (`binance-sdk-spot`) firma y reintenta solo. Docs: https://developers.binance.com/docs/binance-spot-api-docs
