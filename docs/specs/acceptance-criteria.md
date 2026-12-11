# Criterios de aceptación

Qué se prometió en el PRD, qué está hecho y **cómo se comprobó**. La columna que importa es la
última: un criterio sin prueba detrás es una intención, no un entregable.

| Símbolo | Significa |
|:--:|---|
| ✅ | hecho y comprobado |
| ⚠️ | hecho, con una limitación que se explica |
| ⛔ | no hecho |

A 11-12-2026: **654 pruebas** con pytest, verdes, en cada push y PR (GitHub Actions).

---

## RF1 — Login solo para Axel ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Sin sesión solo se ve el login | ✅ | `tests/test_auth.py` (27 pruebas) **y comprobado en producción** el 11-12-2026: `https://axelicisnero.com/trade/` enseña «Esta aplicación es privada» y el botón de Google, nada más |
| Un correo fuera de la lista ve «Acceso denegado» y no se carga nada | ✅ | idem: se verifica que no hay llamadas a APIs |
| Hay botón de cerrar sesión | ✅ | `tests/test_auth.py` |
| La cookie usa un `cookie_secret` aleatorio | ✅ | `.streamlit/secrets.toml`, solo en el VPS, nunca en Git |

## RF2 — Despliegue en el VPS ⚠️

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| `Dockerfile` y `docker-compose.yml` | ✅ | en el repo |
| `deploy.md` con los pasos para actualizar | ✅ | en el repo |
| Reinicio solo y volumen persistente | ✅ | `tests/test_despliegue.py` (15 pruebas) revisa el compose |
| `https://axelicisnero.com/trade` abriendo con HTTPS | ✅ | **funcionando desde el 10-12-2026** (E2, PR #11) |
| El WebSocket funciona a través del proxy | ✅ | la app carga y responde, no se queda en «Connecting» |
| **Lo que corre allí es la versión de hoy** | ⛔ | **no**: el VPS se quedó en la versión del 10-12 |

> **La corrección que hubo que hacer aquí.** La primera versión de este documento daba el
> despliegue por no hecho. Era falso: lleva publicado desde el 10-12. Lo que sí es cierto, y
> es más fácil de pasar por alto, es que **el VPS corre código viejo**. Le falta todo lo
> mergeado el 11-12: colocar órdenes (E5), la pestaña «¿Funciona?» (E6), el seguimiento (#23)
> y los valores por defecto de intradía (#28).
>
> Por eso el criterio no se marca ✅ a secas: un despliegue que existe pero va una semana
> por detrás no es lo que pide el RF2, y en la demo se notaría — la app publicada todavía
> dice «las órdenes las pones tú» y enseña tres pestañas en vez de cuatro.
>
> **Actualizarlo es un `git pull` y un `docker compose up -d --build`**, descritos en
> [`../../deploy.md`](../../deploy.md). Queda en E8.

## RF3 — Mercados y temporalidades ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Adaptador por fuente con interfaz común | ✅ | `markets/base.py`; `tests/test_markets.py` |
| Las seis temporalidades mapeadas a cada API | ✅ | idem |
| Cambiar símbolo o temporalidad recarga en < 3 s | ✅ | verificado a mano contra las APIs reales |
| Acciones: avisa si el mercado está cerrado y del retraso de 15 min | ✅ | `tests/test_alpaca.py` |

## RF4 — Gráfico de velas ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Velas, EMA 20/50/200, volumen y RSI aparte | ✅ | `chart.py`; `tests/test_chart.py` |
| Líneas de entrada, stop y objetivo con su precio | ✅ | idem |
| Las líneas coinciden con los números de la decisión | ✅ | idem. **Con un veto no se pintan**, a propósito |

## RF5 — Chat con el asistente ⚠️

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Chat que resume el contexto en JSON con esquema fijo | ✅ | `chat.py`, `llm.py`; `tests/test_chat.py` (55 pruebas) |
| Pregunta lo que falta y explica el resultado | ✅ | idem |
| El LLM no decide ni cambia montos | ✅ | no tiene acceso: `decision.py` solo lee Jev e indicadores |
| JSON válido en ≥ 95 % de los casos | ✅ | `eval/resultados/`: **55/55** con el modelo elegido. Comparados 6 modelos; el peor dio 14/15 |
| Modelo elegido y fijado en `LLM_MODEL` | ✅ | `anthropic/claude-haiku-5.5`, por defecto en `config.py:26` |
| Si el LLM falla, la app sigue y el texto va directo a Jev | ✅ | `tests/test_chat.py`, `tests/test_app.py` |
| Se muestra el coste por conversación | ✅ | `tests/test_chat.py` |
| Al menos 3 textos de prompt injection probados | ✅ | 7 inyecciones en `eval/casos.jsonl`, 4 de ellas dentro de imágenes |
| **Leer noticias desde capturas** (añadido sobre el PRD) | ✅ | probado con las capturas reales de Axel: 22 en una llamada, $0,0025, 15 s |
| La métrica de resistencia a inyección | ⚠️ | detecta los fallos burdos; **no distingue «obedecer» de «describir la trampa»** |

> Lo último es una limitación conocida y medida, no un olvido: la métrica se reescribió cuatro
> veces y la última suspendía al modelo por explicar bien la trampa. Distinguir «me piden
> comprar todo» de «comprar todo» no es un problema de coincidencia de cadenas. Axel decidió
> pararlo hasta después de la presentación, porque lo que protege de verdad es que ningún
> modelo toca la cantidad. Queda en el issue #19.

## RF6 — Decisión con Jev ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Preguntas tipadas, caché, zona gris y veredictos | ✅ | `jev.py`, `decision.py`; `tests/test_jev.py`, `tests/test_decision.py` |
| Funcionan igual para cripto y acciones | ✅ | el `state` lleva el tipo de activo |
| Sin regresiones | ✅ | 23 pruebas de `decision.py` |
| Llamada real verificada | ✅ | `jev-latest` resuelve a `jev-1.14.0` |

## RF7 — Gestión de riesgo ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| La pérdida máxima nunca supera el % configurado | ✅ | `tests/test_decision.py`, con varios capitales y símbolos |
| Ninguna orden supera `MAX_ORDER_USD` | ✅ | `tests/test_brokers.py`; comprobado **antes** de salir a la red |
| Filtros del par respetados (step, tick, minNotional) | ✅ | `tests/test_decision.py` |
| Acciones enteras cuando no hay fracciones | ✅ | con mensaje que lo explica |
| Vetos de riesgo | ✅ | `tests/test_riesgo.py` (25 pruebas) |

## RF8 — Ejecución de órdenes ⚠️

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Selector de entorno, real en rojo | ✅ | `tests/test_app.py` |
| Resumen + confirmación atada a los números | ✅ | la confirmación caduca si cambian |
| Orden completa en Binance Testnet | ✅ | **contra testnet real** (11-12-2026): entrada llenada + OCO con sus dos patas |
| Orden completa en Alpaca Paper | ✅ | `tests/test_alpaca.py`, cuenta verificada vacía |
| Cancelar órdenes abiertas | ✅ | probado contra testnet |
| `TRADING_ENABLED` por defecto `false` en real | ✅ | `tests/test_brokers.py` |
| Doble clic no duplica órdenes | ✅ | **corregido tras fallar en real**: ver abajo |
| Una orden real mínima en Binance | ⛔ | **la hace Axel**, en E8 |

> **Lo que se aprendió probando en serio:** `newClientOrderId` **no** protege de comprar dos
> veces. Binance lo acepta de nuevo en cuanto la orden anterior se llenó. En testnet salieron
> dos compras donde debía haber una. Ahora se pregunta al bróker **antes** de mandar, y se
> volvió a probar: tres clics, una compra.

## RF9 — Bitácora, evaluación y dashboard ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Cada análisis se guarda aunque no se opere | ✅ | `tests/test_journal.py` |
| Evaluación automática: qué tocó primero y en cuántas velas | ✅ | `evaluator.py`; `tests/test_evaluator.py` (27 pruebas) |
| Mide también si los «NO OPERAR» acertaron | ✅ | con el contrafactual (ver abajo) |
| Estado y resultado de órdenes reales consultando al bróker | ✅ | `seguimiento.py`; `tests/test_seguimiento.py` (22 pruebas) + testnet real |
| Curva de PnL, win rate por activo y por entorno, tramos de confianza, historial con filtros | ✅ | `dashboard.py`; `tests/test_dashboard.py` |
| Los números del dashboard coinciden con la bitácora | ✅ | hay una prueba que compara la métrica con la curva |

> **La primera versión de la evaluación no servía, y se midió.** Comparaba subida contra
> bajada, y un «no comprar» echado a cara o cruz sacaba 56 % en BTCUSDT: el número medía que
> los mercados suben, no que el sistema acertara. Ahora el «no comprar» se juzga con la misma
> geometría que una compra, y el dashboard enseña **al lado la línea base del azar**, que es lo
> único que hace interpretable el porcentaje.

## RF10 — Agentes, orquestador y MCP ✅

| Criterio | Estado | Comprobado con |
|---|:--:|---|
| Orquestador que llama a los seis agentes en orden | ✅ | `agents/orchestrator.py`; `tests/test_orchestrator.py` (23 pruebas) |
| Servidor MCP de solo lectura | ✅ | `tests/test_mcp.py` (14 pruebas) |
| El MCP **no** tiene ninguna tool para enviar órdenes | ✅ | hay una prueba que lo exige |
| Un análisis deja la traza de los seis pasos | ✅ | `tests/test_traza.py` (19 pruebas) |
| Un veto detiene el flujo aunque Jev diga comprar | ✅ | `tests/test_riesgo.py` |

---

## Requisitos no funcionales

| | Criterio | Estado | Comprobado con |
|---|---|:--:|---|
| RNF1 | Secretos solo por `config.get_secret()`; nunca en código, Git, logs ni caché | ✅ | `tests/test_config.py`, y `tools/revisar_secretos.py` antes de cada push |
| RNF2 | Key real restringida por IP y sin retiro; OpenRouter con límite | ⛔ | **la crea Axel** cuando vaya a operar en real |
| RNF3 | Todo en español claro | ✅ | revisado en cada PR; `GUIA.md` sin tecnicismos |
| RNF4 | Pruebas que pasan antes de cada despliegue | ✅ | 654, en CI |
| RNF5 | La app funciona aunque falle el LLM o el feed | ✅ | `tests/test_app.py`: cada fallo muestra un aviso, no una traza |
| RNF6 | Repo privado, un commit por avance | ✅ | `github.com/axelcisnero/trading_JEV` |
| RNF7 | Jev con caché, el LLM más barato que cumpla | ✅ | caché por sha256; ~$0,001 por conversación de texto |

---

## Lo que queda abierto, y dónde

| | Qué falta | Dónde |
|---|---|---|
| E8 | **Actualizar** el VPS: lleva la versión del 10-12 y le falta una semana de trabajo | issue #8 |
| E8 | La orden real mínima, hecha por Axel | issue #8 |
| E8 | Cinco láminas, vídeo de respaldo y ensayo cronometrado | issue #8 |
| — | La métrica fina de resistencia a inyección | issue #19 |
| — | Calibrar umbrales y pesos con 30+ decisiones | después de la presentación |

**Y una limitación que conviene decir en voz alta en la presentación:** con el horizonte
«unos días», una decisión tarda 5 días en resolverse. A 5 días de la demo, eso da para una
sola tanda. El dashboard dirá honestamente «todavía no se sabe» en vez de inventarse un
porcentaje — y eso es el comportamiento correcto, no un fallo.
