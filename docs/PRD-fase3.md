# PRD — Jev Trader, Fase 3: arquitectura, diseño y construcción

**Dueño y único usuario:** Axel Cisnero
**Curso:** Tópicos Especiales 2
**Presentación (semestral):** martes 16 de diciembre de 2026, 6:30 p. m. Se presenta el aplicativo en vivo, sin diapositivas.
**Documentos previos:**
- `docs/fase2/fase2-jev-trader.md` (problema y outcome)
- `docs/fase2/arquitectura-jev-trader.drawio` (arquitectura de alto nivel)
- `CLAUDE.md` (contexto técnico y reglas)

---

## 1. Objetivo

Tener Jev Trader **publicado en `https://axelicisnero.com/trade`**, protegido con login de Google y accesible **solo para Axel**. En vivo debe poder:

1. elegir una cripto o una acción y cambiar de **temporalidad** (15 m, 1 h, 4 h, 1 D, 1 S, 1 M)
2. ver el gráfico de velas con indicadores
3. pegar noticias o contexto en un chat y recibir preguntas del asistente
4. recibir la decisión de Jev con monto, stop loss y take profit
5. **colocar la orden** en Binance (testnet o real) o en Alpaca (paper), con confirmación
6. ver el resultado en la bitácora y en el dashboard

Se quiere funcionando lo antes posible, para que Axel practique con operaciones reales pequeñas antes de la presentación.

## 2. Fuera de alcance

- Futuros, margen, apalancamiento o ventas en corto.
- Operar sin confirmación de Axel en cada orden.
- Cuentas para otros usuarios o registro público.
- Extraer noticias automáticamente de internet: el contexto lo pega Axel.
- Alpaca en cuenta real: solo paper.

## 3. Requisitos funcionales

Cada requisito tiene criterios de aceptación. Se marca hecho solo cuando todos se cumplen.

### RF1. Login solo para Axel
- Login nativo de Streamlit (`st.login()`) con Google como proveedor OIDC.
- Lista de correos permitidos en la variable `ALLOWED_EMAILS` (hoy, solo el correo de Axel).
- **Aceptación:**
  - sin sesión, solo se ve la pantalla de login
  - con un correo de Google que no está en la lista, aparece "Acceso denegado" y no se carga nada más (ni datos ni llamadas a APIs)
  - existe un botón para cerrar sesión
  - la cookie de sesión usa un `cookie_secret` aleatorio guardado como secreto

### RF2. Despliegue en el VPS
- Contenedor Docker con la app, publicado en `/trade` mediante `server.baseUrlPath = "trade"`, detrás del proxy que ya tiene el VPS.
- **Primero hay que identificar si el proxy es Caddy o Nginx.** No se modifica nada sin antes respaldar su configuración.
- No se deben afectar los otros servicios del VPS: el agente de Hardsoft y lo que sirva el dominio.
- **Aceptación:**
  - `https://axelicisnero.com/trade` abre la app con HTTPS válido
  - el WebSocket de Streamlit funciona a través del proxy (la app no se queda en "Connecting")
  - el contenedor se reinicia solo (`restart: unless-stopped`)
  - la bitácora, la caché de Jev y las evaluaciones persisten en un volumen
  - existe `deploy.md` con los pasos para actualizar la app (`git pull` + `docker compose up -d --build`)

### RF3. Mercados y temporalidades
- **Adaptador por fuente**, con una interfaz común `get_candles(symbol, timeframe, limit) -> DataFrame OHLCV` y `get_rules(symbol)`:
  - `BinanceMarket` (cripto, endpoints públicos)
  - `AlpacaMarket` (acciones y ETFs de EE. UU., feed IEX del plan gratis)
- Temporalidades: 15m, 1h, 4h, 1d, 1w, 1M, cada una mapeada al formato de cada API.
- Buscador de símbolo con lista sugerida (BTCUSDT, ETHUSDT, SOLUSDT, AAPL, NVDA, SPY…) y opción de escribir otro.
- Para acciones: mostrar si el mercado está abierto o cerrado, y avisar del retraso de 15 minutos del plan gratis.
- **Aceptación:** cambiar de temporalidad o de símbolo recarga el gráfico en menos de 3 segundos, sin errores, para 3 criptos y 3 acciones.

### RF4. Gráfico de velas
- Gráfico interactivo (Plotly) con velas, EMA 20/50/200 y volumen. RSI en un panel aparte.
- Cuando hay decisión de compra: líneas horizontales de entrada, stop loss y take profit, con etiqueta y precio.
- **Aceptación:** se puede hacer zoom y pasar el mouse para ver los valores de cada vela. Las líneas coinciden con los números de la decisión.

### RF5. Chat con el asistente (LLM vía OpenRouter)
- Chat con `st.chat_input` y `st.chat_message`. Axel pega noticias o comentarios, y el LLM:
  1. resume el contexto en un JSON con esquema fijo (structured outputs)
  2. hace hasta 4 preguntas si falta información
  3. después de la decisión, explica el resultado en lenguaje simple
- El LLM **no** decide ni cambia montos. Si Axel le pide "compra igual", responde que la decisión la toma Jev con las reglas.
- Modelo elegido con la evaluación descrita en `CLAUDE.md` y fijado en `LLM_MODEL`.
- **Aceptación:**
  - el JSON es válido en al menos el 95 % de los casos de prueba
  - si el LLM falla o no hay key, la app sigue funcionando: el texto pegado va directo a Jev
  - se muestra el costo aproximado por conversación

### RF6. Decisión con Jev
- Se mantiene lo que ya existe en `jev.py` y `decision.py`: preguntas tipadas, caché, zona gris y veredictos.
- Las preguntas deben funcionar igual para criptos y acciones, porque el state indica el tipo de activo.
- **Aceptación:** sin regresiones en los tests de `decision.py` (RNF4).

### RF7. Gestión de riesgo por tipo de activo
- Cripto: igual que hoy (stepSize, tickSize, minNotional de Binance).
- Acciones: cantidades fraccionales si Alpaca lo permite para ese símbolo; si no, acciones enteras. Precio con 2 decimales.
- **Tope duro** configurable (`MAX_ORDER_USD`, por defecto 50) que ninguna orden puede superar, sin importar lo que calcule la regla de riesgo.
- **Aceptación:** con distintos capitales y símbolos, la pérdida máxima nunca supera el % configurado y ninguna orden supera `MAX_ORDER_USD`.

### RF8. Ejecución de órdenes
- Selector de entorno visible en todo momento: **Binance Testnet**, **Binance Real** o **Alpaca Paper**. Real se muestra en rojo.
- Flujo de cada orden:
  1. **Resumen:** símbolo, lado, cantidad, precio, stop, objetivo, pérdida máxima y entorno.
  2. **Confirmación:** casilla "Confirmo esta orden" + botón "Enviar orden". En real, además, escribir el símbolo.
  3. **Envío:**
     - Binance: orden límite de compra; cuando se llena, la OCO de venta (take profit + stop loss).
     - Alpaca: orden *bracket* (entrada + take profit + stop) en paper.
  4. **Resultado:** ID de la orden, estado y enlace al broker. Todo queda en la bitácora.
- Botón **"Cancelar órdenes abiertas"** del símbolo activo.
- Interruptor general `TRADING_ENABLED` (por defecto `false` en real): con `false`, el botón de enviar a real no aparece.
- **Aceptación:**
  - orden completa (entrada + OCO o bracket) en Binance Testnet y en Alpaca Paper
  - una orden real mínima en Binance, hecha por Axel
  - doble clic o recarga no duplican órdenes (idempotencia con `newClientOrderId` / `client_order_id`)

### RF9. Bitácora, evaluación automática y dashboard
- Cada análisis se guarda aunque no se opere.
- **Evaluación automática:** para cada análisis, revisar las velas siguientes y anotar qué tocó primero el precio, el take profit o el stop loss, y en cuántas velas. Así se mide también si los "NO OPERAR" acertaron.
- Para órdenes reales, el estado y el resultado se actualizan consultando al broker.
- **Dashboard:**
  - curva de ganancias y pérdidas acumuladas
  - win rate general, por activo y por entorno
  - aciertos según el nivel de confianza de Jev (por tramos)
  - historial con filtros
- **Aceptación:** el dashboard se actualiza con cada evaluación y los números coinciden con la tabla de la bitácora.

## 4. Requisitos no funcionales

| # | Requisito |
|---|---|
| RNF1 | **Secretos.** En el PC: variables de usuario de Windows, leídas con `config.get_secret()`. En el VPS: un archivo `.env` fuera del repo (por ejemplo `/opt/jev-trader/.env`, `chmod 600`) que Docker carga como variables de entorno. Las claves del VPS son distintas a las del PC. Nunca en código, imagen de Docker, Git, logs, caché, bitácora ni capturas. Todo error visible pasa por `config.redact()`. |
| RNF2 | **Binance real:** key restringida a la IP del VPS, sin permiso de retiro. **OpenRouter:** key exclusiva para Jev Trader con límite de crédito. |
| RNF3 | **Idioma:** toda la interfaz en español claro, sin tecnicismos innecesarios. |
| RNF4 | **Tests:** pytest para `decision.py` (riesgo y topes), adaptadores de mercado (con respuestas simuladas), mapeo de temporalidades y ejecución (con mocks). Deben pasar antes de cada despliegue. |
| RNF5 | **Disponibilidad para la demo:** la app tiene que funcionar aunque falle el LLM o el feed de acciones. Cada fallo muestra un aviso claro, no un error técnico. |
| RNF6 | **Versionado:** repo privado `github.com/axelcisnero/trading_JEV`. Un commit por avance, con mensaje claro. `C:\dev\_plantillas` y cualquier credencial nunca entran al repo. |
| RNF7 | **Costos:** Jev con caché, OpenRouter con el modelo más barato que cumpla RF5, y datos de mercado gratis. |

## 5. Arquitectura y diseño

### Componentes
```
app.py                  UI Streamlit: login, análisis, chat, órdenes, dashboard
auth.py                 st.login + lista de correos permitidos
config.py               secretos (entorno -> registro de Windows), redact()
markets/
  base.py               interfaz Market y mapeo de temporalidades
  binance.py            velas, reglas del par
  alpaca.py             velas, reglas, horario de mercado
indicators.py           RSI, EMA, ATR, MACD (hoy dentro de market.py)
llm.py                  chat, structured outputs, explicación
jev.py                  preguntas tipadas, caché
decision.py             reglas, veredicto, tamaño de posición, topes
brokers/
  base.py               interfaz Broker: place_entry, place_exits, cancel_open, get_order
  binance_broker.py     testnet y real, firma HMAC
  alpaca_broker.py      paper, órdenes bracket
journal.py              bitácora SQLite
evaluator.py            evaluación automática TP/SL
dashboard.py            gráficos de desempeño
Dockerfile, docker-compose.yml, deploy.md
tests/
```

### Reglas de diseño
- Jev, `decision.py` y la bitácora no saben de qué broker o mercado viene el dato. Solo los adaptadores conocen cada API.
- `decision.py` sigue siendo el único lugar donde se calculan montos.
- Los brokers solo ejecutan lo que `decision.py` produjo y Axel confirmó.

### Despliegue
```
Internet -> Caddy/Nginx (HTTPS, axelicisnero.com) -> /trade -> contenedor jev-trader:8501
                                                               volumen: /data (bitácora, caché, evaluaciones)
                                                               env_file: /opt/jev-trader/.env
```
- Streamlit: `server.baseUrlPath="trade"`, `server.headless=true`.
- Login de Google: crear un cliente OAuth en Google Cloud Console (tipo "Aplicación web"). La URI de redirección debe ser la que pide `st.login` bajo la subruta, probablemente `https://axelicisnero.com/trade/oauth2callback`; verificarla en la documentación de Streamlit al configurarlo. La configuración va en `.streamlit/secrets.toml` dentro del VPS, nunca en Git.
- Requiere `streamlit[auth]` (Authlib).

### Variables de entorno

| Variable | PC | VPS | Notas |
|---|---|---|---|
| `JEV_API_KEY` | sí | sí (otra key) | |
| `OPENROUTER_API_KEY` | sí | sí (otra key) | key "Jev Trader" con límite |
| `ALPACA_API_KEY`, `ALPACA_API_SECRET` | sí | sí | paper |
| `BINANCE_TESTNET_API_KEY`, `BINANCE_TESTNET_API_SECRET` | sí | sí | |
| `BINANCE_API_KEY`, `BINANCE_API_SECRET` | no | sí | real, restringida a la IP del VPS |
| `ALLOWED_EMAILS` | — | sí | correo de Axel |
| `LLM_MODEL`, `JEV_MODEL` | sí | sí | no secretos |
| `MAX_ORDER_USD`, `TRADING_ENABLED` | sí | sí | tope y kill switch |

## 6. Plan por etapas

| Etapa | Fechas | Entregable | Hecho cuando |
|---|---|---|---|
| E1. Base y repo | 1–2 dic | `.gitignore` revisado, primer push, refactor a `markets/` sin cambiar el comportamiento, tests de `decision.py` | tests en verde y la app local funciona igual que antes |
| E2. VPS y login | 2–4 dic | Docker, proxy en `/trade`, HTTPS, `st.login` con Google + lista permitida, `deploy.md` | RF1 y RF2 |
| E3. Temporalidades, gráfico y acciones | 4–6 dic | adaptador de Alpaca, 6 temporalidades, gráfico Plotly | RF3 y RF4 |
| E4. Chat | 6–8 dic | evaluación de modelos, `LLM_MODEL` fijado, chat | RF5 |
| E5. Órdenes | 8–11 dic | brokers en testnet y paper, confirmación, idempotencia, topes | RF7 y RF8 en testnet y paper |
| E6. Bitácora y dashboard | 11–13 dic | evaluador automático y dashboard | RF9 |
| E7. Real y ensayo | 13–15 dic | key real de Binance en el VPS, una orden real mínima, ensayo completo del guion de la demo | demo de punta a punta sin errores |

Si el tiempo aprieta, el orden de recorte es: dashboard avanzado, luego Alpaca, y por último el chat (se queda el text area). Nunca se recortan el login, el tope de órdenes ni la confirmación.

## 7. Guion de la demo (unos 10 minutos)

1. Abrir `axelicisnero.com/trade` e iniciar sesión con Google. Mostrar que otro correo no entra.
2. Elegir BTCUSDT. Cambiar entre 15 m, 1 h, 4 h, 1 D y 1 S.
3. Pegar 2 o 3 noticias recientes en el chat y responder las preguntas del asistente.
4. Analizar: mostrar las probabilidades de Jev, las reglas que se cumplieron y el veredicto.
5. Si es COMPRAR: mostrar las líneas en el gráfico y el monto, y enviar la orden en Binance Testnet (o una orden real mínima). Mostrarla en Binance.
6. Cambiar a una acción (por ejemplo NVDA) y repetir en Alpaca Paper.
7. Abrir el dashboard con las operaciones de práctica de las semanas previas.

## 8. Riesgos

| Riesgo | Mitigación |
|---|---|
| El mercado no da señal de compra durante la demo | Tener análisis guardados en la bitácora y usar testnet para mostrar el flujo de orden |
| Falla el internet o una API durante la demo | Grabar un video de respaldo del flujo completo en E7 |
| El proxy del VPS rompe otro servicio | Respaldar la configuración antes de tocarla y probar en una ruta de prueba |
| Pérdidas por operar con dinero real | Tope `MAX_ORDER_USD`, confirmación doble y solo spot |
| El feed gratis de Alpaca tiene retraso | Avisarlo en pantalla; para la demo bastan temporalidades de 1 h o más |

## 9. Instrucciones para Claude Code

- Leer `CLAUDE.md` y este PRD antes de empezar. Trabajar **una etapa a la vez**, en orden, y al terminar cada una reportar qué se hizo y cómo se probó.
- Las credenciales SSH del VPS están en `C:\dev\_plantillas`. Usarlas solo para conectarse. **No copiarlas, mostrarlas ni subirlas al repo**, y no imprimir ningún secreto.
- En el VPS, antes de cambiar el proxy: identificar Caddy o Nginx, respaldar la configuración, mostrarle a Axel el cambio propuesto y esperar su aprobación.
- Antes del primer push: revisar con `git status` y `git diff --cached` que no entre ningún secreto, base de datos, caché ni `_plantillas`.
- Toda orden real requiere que Axel la confirme en la interfaz. Claude Code no coloca órdenes reales por su cuenta, ni siquiera para probar.
