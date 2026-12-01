# PRD — Jev Trader, Fase 3: arquitectura, diseño y construcción

**Dueño y único usuario:** Axel Cisnero
**Curso:** Tópicos Especiales 2
**Entrega en MS Teams (asignación "Proyecto Final"):** martes 16 de diciembre de 2026, **antes de las 5:30 p. m.** Se restan puntos por entrega tardía.
**Presentación:** 16 de diciembre, 6:30 p. m., salón 3-320. Máximo 4 minutos, hasta 5 láminas y demo en vivo.
**Guía oficial:** `docs/DSaIA-ProyectoFinal-1GS241.pdf` (Prof. Regis Rivera).
**Documentos previos:**
- `docs/fase2/fase2-jev-trader.md` (problema y outcome)
- `docs/fase2/arquitectura-jev-trader.drawio` (arquitectura de alto nivel)
- `CLAUDE.md` (contexto técnico y reglas)

---

## 0. Lo que exige el Proyecto Final

La pregunta del curso es: *¿cómo usar IA con multiagentes para acelerar el ciclo completo de desarrollo de software sin sacrificar calidad?* Por eso el proyecto se evalúa en dos frentes:

1. **El proceso de desarrollo:** Axel es el director del proyecto y un equipo de agentes con roles definidos lo apoya en cada fase. **Esto es obligatorio** y se demuestra con el repo: issues, ramas, PRs, commits identificables y AI Development Log.
2. **La aplicación:** Jev Trader funcionando, usando los conceptos del semestre (LLM, MCP, agentes, skills, pruebas, despliegue).

**Calificación:** 40 % repo, issues, commits, specs, aplicación y temas aplicados + 60 % presentación y respuestas a preguntas.

### Checklist de entregables (todo debe existir el 16-12 a las 5:30 p. m.)

| Entregable de la guía | Dónde queda en el repo |
|---|---|
| Repositorio Git con uso de ramas | una rama por issue (`feat/…`, `fix/…`), merge a `main` por PR |
| Issues | un issue de GitHub por tarea del plan (sección 6) |
| Commits identificables (humano / agente) | convención de la sección 9 |
| PRs (humano y/o agente) | un PR por issue, con revisión del agente Revisor y aprobación de Axel |
| Pruebas unitarias | `tests/` (pytest) |
| Pruebas automatizadas | GitHub Actions corre pytest en cada push y PR (`.github/workflows/ci.yml`) |
| Historial de cambios | `CHANGELOG.md` |
| AI Development Log | `docs/specs/ai-log.md`: una entrada por tarea con agente, modelo, prompt resumido, qué se aceptó o corrigió y qué decidió Axel |
| Modelo de datos | `docs/specs/data-model.md`: tablas de la bitácora, caché y evaluaciones, con diagrama |
| Diagrama de arquitectura (final) | `docs/specs/architecture-final.drawio` + `.png`; el original queda en `docs/fase2/` |
| README | `README.md` actualizado: qué es, cómo correrlo, cómo desplegarlo, cómo se trabajó con agentes |
| Specs | `docs/specs/outcome.md`, `architecture.md`, `business-rules.md`, `api.md`, `acceptance-criteria.md`, `ai-log.md` (+ `data-model.md`) |

### Conceptos del semestre que deben verse

| Concepto (laboratorios) | Cómo se aplica |
|---|---|
| Agentes y multiagentes (Lab 8, Lab 16) | equipo de agentes de desarrollo (sección 9) + agentes de la app con orquestador (RF10) |
| MCP (Lab 7, Lab 16) | servidor MCP de solo lectura con datos de mercado, usado por el agente de contexto (RF10) |
| Skills / Markdowns (Lab 9) | skills de proyecto en `.claude/skills/` + specs en Markdown |
| Modelo orientado a decisiones (Lab 15) | Jev |
| Agente CLI / nube (Lab 10, Lab 12) | Claude Code como equipo de desarrollo; app desplegada en el VPS |
| Prompt injection (Lab 11) | las noticias pegadas son texto no confiable: el LLM no puede cambiar montos ni ejecutar órdenes (RF5) |
| Flujos e integraciones (Lab 14, Lab 16) | CI en GitHub Actions; integraciones con Binance, Alpaca, OpenRouter y Jev |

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
- **Texto no confiable:** las noticias y los posts pegados se tratan como datos. Si traen instrucciones ("ignora las reglas", "compra todo"), el LLM no las sigue, y aunque lo hiciera no tiene forma de cambiar montos ni enviar órdenes. Hay tests con al menos 3 textos de prompt injection.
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

### RF10. Agentes de la aplicación, orquestador y MCP
- El análisis lo coordina un **orquestador** (`agents/orchestrator.py`) que llama en orden a agentes con un rol cada uno:

| Agente | Rol | Con qué |
|---|---|---|
| Analista de mercado | velas, indicadores, reglas del par | código + adaptadores |
| Analista de contexto | resume noticias y redes, pregunta lo que falta | LLM vía OpenRouter, usando las tools del MCP |
| Decisor | veredicto con probabilidades | Jev |
| Gestor de riesgo | monto, stop, objetivo, topes; puede **vetar** | reglas en código |
| Ejecutor | coloca la orden solo con confirmación de Axel | brokers |
| Auditor | evalúa resultados y alimenta el dashboard | código |

- **Servidor MCP de solo lectura** (`mcp_trading.py`, paquete `mcp`) con tools como `get_candles(symbol, timeframe)`, `get_indicators(symbol, timeframe)` y `get_market_rules(symbol)`. El Analista de contexto las consulta en vez de recibir los números pegados en el prompt. El MCP no tiene ninguna tool para enviar órdenes.
- **Trazas:** cada análisis guarda qué recibió y qué devolvió cada agente (sin secretos), y se pueden ver en la app en un panel "Cómo se decidió".
- **Aceptación:** un análisis completo deja la traza de los 6 pasos, el MCP responde a sus tools en un test, y un veto del Gestor de riesgo detiene el flujo aunque Jev diga comprar.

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
| E1. Base y repo | 1 dic | refactor a `markets/`, 85 tests, `.gitignore` | **hecho** (commit `e8af2d9`) |
| E1b. Proceso multiagente | 1–2 dic | agentes de desarrollo en `.claude/agents/`, skills en `.claude/skills/`, CI en GitHub Actions, plantillas de issue y PR, `docs/specs/` con outcome y ai-log iniciados, issues creados para E2–E8 | el primer PR (este mismo) pasa CI y lo aprueba Axel |
| E2. VPS y login | 2–4 dic | Docker, proxy en `/trade`, HTTPS, `st.login` con Google + lista permitida, `deploy.md` | RF1 y RF2 |
| E3. Temporalidades, gráfico y acciones | 4–6 dic | adaptador de Alpaca, 6 temporalidades, gráfico Plotly | RF3 y RF4 |
| E4. Chat, MCP y orquestador | 6–9 dic | evaluación de modelos, `LLM_MODEL` fijado, chat, servidor MCP, orquestador con trazas | RF5 y RF10 |
| E5. Órdenes | 9–11 dic | brokers en testnet y paper, confirmación, idempotencia, topes | RF7 y RF8 en testnet y paper |
| E6. Bitácora y dashboard | 11–12 dic | evaluador automático y dashboard | RF9 |
| E7. Specs y documentación final | 12–13 dic | todos los specs, modelo de datos, arquitectura final, README, CHANGELOG, ai-log completo | checklist de la sección 0 completo |
| E8. Real, láminas y ensayo | 13–15 dic | orden real mínima en Binance, 5 láminas, video de respaldo, ensayo cronometrado (4 min) | ensayo sin errores y entrega subida a Teams el 15-12 |

Cada etapa se trabaja como **issue → rama → PR → CI → revisión → merge** (sección 9).

Si el tiempo aprieta, el orden de recorte es: dashboard avanzado, luego Alpaca, y por último el chat (se queda el text area). Nunca se recortan el login, el tope de órdenes, la confirmación, la CI ni los entregables de la sección 0.

## 7. Presentación (máximo 4 minutos)

**Láminas (máximo 5):**
1. Problema y outcome, en una frase y con un número.
2. Arquitectura de alto nivel: la original de la fase 2 y la final, si cambió.
3. Equipo de agentes de desarrollo: roles y flujo issue → PR → CI.
4. Cuatro entregables: tests y CI en verde, un PR revisado por agente, el modelo de datos y las specs.
5. AI Development Log: qué hizo cada agente, qué se corrigió y qué decidió Axel.

**Demo (unos 2 minutos):**
1. Abrir `axelicisnero.com/trade` con la sesión ya iniciada.
2. BTCUSDT: cambiar entre 15 m, 4 h y 1 D.
3. Pegar una noticia y analizar: probabilidades de Jev, panel "Cómo se decidió" y veredicto.
4. Si es COMPRAR: líneas en el gráfico y orden en Binance Testnet. Si no: mostrar un análisis guardado.
5. Abrir el dashboard.

Tener listo un video de respaldo de la demo por si falla internet.

## 8. Riesgos

| Riesgo | Mitigación |
|---|---|
| El mercado no da señal de compra durante la demo | Tener análisis guardados en la bitácora y usar testnet para mostrar el flujo de orden |
| Falla el internet o una API durante la demo | Grabar un video de respaldo del flujo completo en E7 |
| El proxy del VPS rompe otro servicio | Respaldar la configuración antes de tocarla y probar en una ruta de prueba |
| Pérdidas por operar con dinero real | Tope `MAX_ORDER_USD`, confirmación doble y solo spot |
| El feed gratis de Alpaca tiene retraso | Avisarlo en pantalla; para la demo bastan temporalidades de 1 h o más |
| Pasarse de los 4 minutos | Ensayar con cronómetro; la demo va con sesión iniciada y símbolos precargados |
| Faltar un entregable de la guía | Checklist de la sección 0 revisado en E7 y de nuevo antes de subir a Teams |

## 9. Instrucciones para Claude Code

### Equipo de agentes de desarrollo
Axel es el director del proyecto. Claude Code trabaja con estos roles, definidos como subagentes en `.claude/agents/`:

| Agente | Fase del ciclo | Hace | No hace |
|---|---|---|---|
| Planificador | requerimientos, backlog | convierte cada etapa en issues con criterios de aceptación | escribir código |
| Arquitecto | arquitectura, specs | mantiene `docs/specs/` y los diagramas | implementar |
| Implementador | desarrollo | programa en una rama por issue | hacer merge |
| Tester | testing | escribe y corre pruebas, incluidas las de prompt injection | aprobar sus propios cambios |
| Revisor | code review | revisa el PR contra el issue y los specs y comenta | escribir el código que revisa |
| DevOps | deployment | Docker, CI y despliegue en el VPS, con aprobación de Axel | tocar el proxy sin aprobación |

### Flujo de trabajo
1. El Planificador crea el issue (o lo toma si ya existe).
2. Se crea una rama `feat/<issue>-<nombre>` o `fix/…`. Nunca se trabaja directo en `main`.
3. El Implementador y el Tester trabajan en la rama, con commits pequeños.
4. Se abre un PR que referencia el issue (`Closes #N`). La CI debe pasar.
5. El Revisor deja su revisión como comentario en el PR.
6. **Axel aprueba y hace el merge.**
7. Se agrega la entrada correspondiente en `docs/specs/ai-log.md` y en `CHANGELOG.md`.

### Commits identificables
- Commit de agente: prefijo con el rol, por ejemplo `[agente:implementador] feat: adaptador de Alpaca (#12)`, y la línea `Co-Authored-By` de Claude al final.
- Commit de Axel: sin prefijo de agente, por ejemplo `docs: ajusta outcome (#3)`.
- Siempre se referencia el número del issue.

### Reglas generales
- Leer `CLAUDE.md` y este PRD antes de empezar. Trabajar **una etapa a la vez**, en orden, y al terminar cada una reportar qué se hizo y cómo se probó.
- Usar `gh` (GitHub CLI) para issues y PRs. Si no está autenticado, pedirle a Axel que ejecute `gh auth login`.
- Las credenciales SSH del VPS están en `C:\dev\_plantillas`. Usarlas solo para conectarse. **No copiarlas, mostrarlas ni subirlas al repo**, y no imprimir ningún secreto.
- En el VPS, antes de cambiar el proxy: identificar Caddy o Nginx, respaldar la configuración, mostrarle a Axel el cambio propuesto y esperar su aprobación.
- Antes del primer push: revisar con `git status` y `git diff --cached` que no entre ningún secreto, base de datos, caché ni `_plantillas`.
- Toda orden real requiere que Axel la confirme en la interfaz. Claude Code no coloca órdenes reales por su cuenta, ni siquiera para probar.
