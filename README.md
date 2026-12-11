# Jev Trader

Asistente de decisión para trading de **cripto** (Binance spot) y **acciones de EE. UU.** (Alpaca).

```
velas + indicadores ──┐
                      ├──► Jev responde preguntas tipadas ──► REGLAS EN CÓDIGO ──► orden ──► bitácora
noticias y capturas ──┘        (decide)                        (calculan cuánto)    (si confirmas)
   el LLM las ordena
```

**La idea que lo sostiene:** ningún modelo de lenguaje decide si se compra ni cuánto. El LLM
solo ordena el contexto, Jev responde preguntas concretas, y el **código** calcula el dinero:

```
cantidad = capital × riesgo% / (entrada − stop)
```

Por eso unas noticias pegadas no pueden hacer que la app compre: aunque trajeran instrucciones
escondidas, el LLM no tiene por dónde cambiar un monto ni enviar una orden. Está explicado en
[`docs/specs/business-rules.md`](docs/specs/business-rules.md) y dibujado en
[`docs/specs/architecture.md`](docs/specs/architecture.md).

Para usarla no hace falta saber programar: ver [GUIA.md](GUIA.md).

## Arrancar

Doble clic en **`Jev Trader.bat`**. La primera vez crea el entorno e instala las dependencias solo.

A mano, en PowerShell:

```powershell
cd C:\dev\trade
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # si da error de políticas: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt
python check_jev.py                    # verifica la key y lista los modelos
streamlit run app.py
```

## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest
```

No tocan internet ni la API de Jev: todo va con respuestas simuladas. Tienen que pasar antes de
cada despliegue.

Se abre en http://localhost:8501

## API key de Jev

- Se lee de la **variable de entorno de usuario** `JEV_API_KEY`. Si la consola se abrió antes de crearla, se lee del registro del usuario (`HKCU\Environment`).
- No va en `.env` ni en ningún archivo. Nunca se imprime, y los errores la ocultan como `***`.
- Todo lo que llama a Jev se ejecuta en tu PC.

## Caché y versión del modelo

- Cada respuesta cruda se guarda en `jev_cache/<hash>.json`, con el request sin imagen y sin key. Un request idéntico reutiliza la caché. Se puede desactivar en *Ajustes avanzados*.
- Desarrollo: `JEV_MODEL=jev-latest`. Cuando sea estable, fíjalo en `.env` con `JEV_MODEL=jev-1.14.0` (es el modelo que `jev-latest` resuelve hoy). La caché distingue el modelo, porque forma parte del hash.

## Archivos

| Archivo | Qué hace |
|---|---|
| `Jev Trader.bat` | Lanzador de un clic: prepara el entorno si falta y abre la app |
| `GUIA.md` | Manual corto para usarla sin saber programar |
| `markets/` | Adaptadores por fuente. `base.py`: interfaz común y las 6 temporalidades. `binance.py`: velas y reglas del par desde la API pública |
| `indicators.py` | RSI, EMAs, ATR, MACD y el resumen numérico que viaja a Jev |
| `jev.py` | Arma las preguntas y llama a `POST /v1/systemone` (con la captura como asset si la subes) |
| `llm.py` | OpenRouter: resume noticias y redes, y **lee capturas de pantalla** (hasta 25 a la vez) |
| `chat.py` | La conversación: pregunta lo que falta y explica el resultado |
| `decision.py` | Reglas + tamaño de posición por riesgo fijo + pasos para la orden |
| `brokers/` | Envío de órdenes: `binance_broker.py` (límite + OCO), `alpaca_broker.py` (bracket) |
| `agents/` | Orquestador y los seis agentes de la app, con la traza «Cómo se decidió» |
| `mcp_trading.py` | Servidor MCP de **solo lectura** con datos de mercado |
| `journal.py` | Bitácora SQLite (`bitacora.db`) |
| `evaluator.py` | Mira las velas posteriores y juzga si cada decisión acertó |
| `seguimiento.py` | Pregunta al bróker cómo terminaron las órdenes y cierra la bitácora |
| `dashboard.py` | Pestaña *¿Funciona?*: win rate, tramos de confianza y curva de PnL |
| `chart.py` | Gráfico de velas con EMAs, volumen, RSI y los niveles de la decisión |
| `config.py` | Lectura de secretos y `redact()` |
| `app.py` | Interfaz Streamlit: *Analizar*, *Mis operaciones*, *¿Funciona?*, *Ayuda* |
| `check_jev.py` | Prueba la key con `GET /v1/models` |
| `eval/` | Evaluación de modelos de OpenRouter, con casos de prompt injection |
| `tests/` | 654 pruebas con pytest |

## Interfaz

Pensada para alguien que sabe de trading y no de código:

- La barra lateral pide solo **dinero** y **estilo** (Prudente / Normal / Atrevido). Los umbrales quedan fijados por el estilo y se pueden tocar en *Ajustes avanzados*.
- Un botón, **Analizar ahora**, hace todo: mercado, LLM opcional, Jev y reglas.
- El resultado es un veredicto grande, los precios y la cantidad, qué regla falló y cómo lo ve
  Jev en porcentajes. Si quieres, la app **pone la orden**: resumen, casilla de confirmación y
  botón. Con dinero real hay que escribir además el símbolo.
- La pestaña **¿Funciona?** mide si el sistema acierta, comparado con lo que saca el azar en ese
  mismo activo. Si todavía no hay nada resuelto dice «—», no «0 %».
- Si cambias dinero o estilo, la decisión se recalcula sin volver a llamar a Jev.

## Preguntas a Jev

| Nombre | Tipo | Uso en las reglas |
|---|---|---|
| `direccion` | choice: long / short / no_operar | Debe ser long, con confianza y probabilidad mínimas |
| `fuerza_tendencia` | score 0–4 | ≥ 2,5 para comprar (estilo Normal) |
| `noticia_negativa` | noul | ≤ 0,4 |
| `sentimiento_favorable` | noul | Solo entra en el puntaje |
| `sobreextendido` | noul | ≤ 0,6 |
| `grafico_alcista` | noul (solo con captura) | ≥ 0,5 |

Para cambiar o añadir preguntas, edita `build_questions()` en `jev.py` y el árbitro en `decision.py`.

## Desplegar

> **Todavía no está desplegada.** El contenedor, el `docker-compose.yml` y los pasos están hechos
> y probados; publicarlo en el VPS es la etapa E8. El estado real de cada criterio está en
> [`docs/specs/acceptance-criteria.md`](docs/specs/acceptance-criteria.md).

La app corre en un contenedor, pensada para publicarse en `/trade` detrás del proxy del VPS.

```powershell
docker compose up -d --build
```

Los pasos completos —proxy, primer arranque y cómo actualizar— están en
[deploy.md](deploy.md). Tres cosas que conviene saber:

- Los secretos **no** van en la imagen: el VPS los carga de un `.env` fuera del repo
  (`/opt/trader/.env`, `chmod 600`). Las claves del VPS son distintas a las del PC.
- La bitácora, la caché de Jev y las evaluaciones viven en un volumen, así que un
  `up --build` no se las lleva.
- `.streamlit/secrets.toml` (el login de Google) existe solo en el VPS y nunca va a Git.

## Cómo se construyó: un equipo de agentes

Este repo es también el entregable de un proyecto de la asignatura *Tópicos Especiales 2*, cuya
pregunta es **cómo usar IA multiagente para acelerar el desarrollo sin sacrificar calidad**.

El trabajo no lo hizo un asistente suelto, sino **seis agentes con un rol cada uno**, definidos
en [`.claude/agents/`](.claude/agents/):

| Agente | Qué hace | Qué no hace |
|---|---|---|
| `planificador` | convierte una etapa del PRD en issues con criterios verificables | escribir código |
| `arquitecto` | specs y diagramas; decide dónde vive cada pieza | implementar |
| `implementador` | programa el issue en su propia rama, con commits pequeños | aprobar su trabajo ni mergear |
| `tester` | pruebas, incluidas las de riesgo y de prompt injection | aprobar lo que probó |
| `revisor` | revisa el PR contra su issue y los specs, y comenta en el PR | escribir el código que revisa |
| `devops` | Docker, CI y despliegue | tocar el proxy sin permiso |

El ciclo es siempre el mismo: **issue → rama → PR → CI → revisión de otro agente → Axel
mergea**. Ningún agente aprueba su propio trabajo y **ninguno mergea**: eso lo decide Axel.
Los commits llevan el rol delante (`[agente:implementador] fix: …`), así que el historial dice
quién hizo cada cosa. El registro por tarea —qué agente, qué modelo, qué se aceptó, qué se
corrigió y qué decidió Axel— está en [`docs/specs/ai-log.md`](docs/specs/ai-log.md).

**¿Funciona la parte de «sin sacrificar calidad»?** La respuesta honesta está en el ai-log: el
revisor encontró fallos reales en casi todos los PR, varios de ellos sobre dinero. Un ejemplo
que vale por todos: la primera versión de la evaluación automática decía que el sistema
acertaba el 56 % de las veces… y al medirlo resultó que **echarlo a cara o cruz sacaba lo
mismo**. El número medía que los mercados suben, no que el sistema acertara. Lo encontró la
revisión, no las pruebas.

Las *skills* del proyecto están en [`.claude/skills/`](.claude/skills/): el flujo de trabajo,
cómo dejar el registro en el ai-log, y la comprobación de secretos que se corre antes de cada
push.

## Documentación

| Documento | Qué contiene |
|---|---|
| [GUIA.md](GUIA.md) | manual para usarla sin tecnicismos |
| [docs/PRD-fase3.md](docs/PRD-fase3.md) | requisitos y plan por etapas |
| [docs/specs/architecture.md](docs/specs/architecture.md) | arquitectura real y la frontera de confianza |
| [docs/specs/business-rules.md](docs/specs/business-rules.md) | reglas de decisión, riesgo y vetos |
| [docs/specs/data-model.md](docs/specs/data-model.md) | bitácora, caché y evaluaciones |
| [docs/specs/api.md](docs/specs/api.md) | Jev, OpenRouter, Binance, Alpaca y el MCP |
| [docs/specs/acceptance-criteria.md](docs/specs/acceptance-criteria.md) | qué se prometió, qué está hecho y cómo se comprobó |
| [docs/specs/ai-log.md](docs/specs/ai-log.md) | AI Development Log |
| [CHANGELOG.md](CHANGELOG.md) | historial de cambios |
| [deploy.md](deploy.md) | despliegue en el VPS |

## Importante

- La **confianza** de Jev mide qué tan clara es su lectura de los datos. No es la probabilidad de ganar.
- En spot, con stops ajustados, el riesgo del 1 % suele pedir más capital del que tienes. Por eso la app limita la cantidad a tu capital y te avisa.
- Haz 30–50 operaciones en papel o con montos mínimos y revisa la bitácora antes de subir montos.
- Nunca subas `.env` a GitHub.
