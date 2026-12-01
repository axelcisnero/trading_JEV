# AI Development Log

Registro de cómo se construyó Jev Trader con un equipo de agentes. Una entrada por tarea, la más
reciente arriba. Formato y reglas: [`.claude/skills/registrar-en-ai-log/SKILL.md`](../../.claude/skills/registrar-en-ai-log/SKILL.md).

**Director del proyecto:** Axel Cisnero. Los agentes proponen y ejecutan; **las decisiones y el
merge son suyos.**

**Agentes de desarrollo** (definidos en [`.claude/agents/`](../../.claude/agents/)): Planificador,
Arquitecto, Implementador, Tester, Revisor y DevOps.

> La columna "Qué se corrigió" es la importante: si siempre dijera "nada", no se estaría contando la
> verdad.

---

### 2026-12-01 · E1b · Proceso multiagente (#1)

| | |
|---|---|
| **Agentes** | Planificador, Arquitecto, Implementador, Tester, DevOps, Revisor |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Rama / PR** | `feat/1-proceso-multiagente` |

**Qué se pidió.** Axel actualizó el PRD con los requisitos del Proyecto Final y pidió hacer la etapa
E1b siguiendo la sección 9, en una rama con PR, sin merge: él lo aprueba.

**Qué hizo cada agente.**
- *Planificador:* creó las etiquetas y los issues #1 a #8 (E1b y E2–E8), cada uno con tareas y
  criterios de aceptación verificables tomados del PRD.
- *Arquitecto:* escribió `docs/specs/outcome.md` con los indicadores medibles y las decisiones que
  no se negocian, y este log.
- *Implementador:* definió los seis agentes en `.claude/agents/` y las tres skills de
  `.claude/skills/`, con las reglas reales del proyecto (secretos, montos, confirmación de órdenes),
  no descripciones genéricas.
- *Tester:* `tests/test_revisar_secretos.py`, 21 casos que comprueban que el detector encuentra
  claves de verdad y no se queja de lo normal.
- *DevOps:* CI en GitHub Actions con dos trabajos, pruebas y revisión de secretos, en cada push y
  cada PR; plantillas de issue y de PR.

**Qué se aceptó tal cual.** La estructura de agentes y el flujo issue → rama → PR → CI → revisión,
tal como los define la sección 9 del PRD.

**Qué se corrigió.** Dos cosas, y la primera la encontró la CI en su primera ejecución:

1. **La CI se puso roja por el propio archivo de pruebas.** `tools/revisar_secretos.py` detectó las
   claves inventadas de `tests/test_revisar_secretos.py` y falló, con razón. En el PC no había
   saltado porque el archivo todavía no estaba registrado en Git y el detector solo mira lo que Git
   conoce. Se añadió la marca `secreto-de-prueba`, que silencia los patrones en esa línea pero
   **no** el valor real de un secreto, y una prueba que comprueba justo esa diferencia. Útil de
   verdad: la CI encontró en Linux algo que la revisión manual en Windows no veía.
2. **El agente afirmó una corrección que nunca ocurrió.** Al redactar esta misma entrada escribió
   que había tenido que excluir el PDF de la guía y el `.drawio` de la arquitectura porque el
   detector los marcaba como sospechosos. Al ir a comprobarlo, resultó falso: la exclusión de
   binarios estaba desde la primera versión y, quitándola, esos archivos tampoco saltan, porque ni
   siquiera se leen como texto. Se reescribió la entrada. Queda anotado porque es justo lo que este
   log tiene que mostrar: algo verosímil afirmado sin verificar, detectado al verificarlo.

**Qué decidió Axel.** Que E1b fuera en rama con PR y que el merge lo hace él; el PR queda esperando
su aprobación.

**Cómo se probó.** `python -m pytest` → 107 pasaron. `python tools/revisar_secretos.py` → sin
hallazgos, 52 archivos revisados. La CI de GitHub Actions corre lo mismo en Linux, y fue ella la que
encontró el problema del punto 1.

---

### 2026-12-01 · E1 · Base del repo, adaptadores de mercado y pruebas (#1)

| | |
|---|---|
| **Agentes** | Arquitecto, Implementador, Tester |
| **Modelo** | Claude Opus 5 (Claude Code, app de escritorio) |
| **Commit** | `e8af2d9` (anterior al flujo de PRs, que empieza en E1b) |

**Qué se pidió.** Empezar por la etapa E1: revisar `.gitignore`, iniciar el repo y hacer el primer
push, partir `market.py` en `markets/` sin cambiar el comportamiento, y escribir las pruebas de
`decision.py`.

**Qué hizo cada agente.**
- *Arquitecto:* definió la interfaz `Market` (`get_candles`, `get_rules`, `get_price`) y dejó las
  seis temporalidades del PRD en `markets/base.py`, para que E3 solo tenga que agregar Alpaca al
  registro de fuentes.
- *Implementador:* movió el código de Binance a `markets/binance.py`, los indicadores a
  `indicators.py` y reconectó `app.py`. En pantalla no cambió nada: siguen las mismas cuatro
  temporalidades.
- *Tester:* 85 pruebas, ninguna con internet ni con llamadas reales.

**Qué se aceptó tal cual.** El reparto `markets/` + `indicators.py` que ya pedía el PRD, y la idea
de dejar las seis temporalidades definidas desde E1 aunque la UI todavía ofrezca cuatro.

**Qué se corrigió.** Tres cosas, y dos las encontraron las propias pruebas:
1. Las velas simuladas de los tests traían la fecha como texto, cuando Binance la manda como número.
   El test fallaba por culpa del test, no del código.
2. `Decimal.normalize()` dejaba las reglas del par como `1E-8` o `1E+1`, y eso se le muestra a Axel
   en pantalla. Se cambió por un formato sin notación exponencial.
3. `fuente("BINANCE")` y `fuente("binance")` devolvían dos objetos distintos, porque la caché
   guardaba el texto sin normalizar.

**Hallazgo de seguridad.** `SECRET_NAMES` en `config.py` no incluía `ALPACA_API_KEY` ni
`ALPACA_API_SECRET`, que ya estaban en el PC desde el 1-12. Si una de ellas hubiera aparecido en un
error en pantalla, `redact()` no la habría tapado. Se corrigió y se agregó una prueba que falla si
se agrega una clave nueva y se olvida declararla.

**Qué decidió Axel.** Empezar por E1 y, al verla cerrada, pasar a E1b.

**Cómo se probó.** `python -m pytest` → 85 pasaron. Datos reales de Binance por el adaptador nuevo
(BTCUSDT 4h, ETHUSDT 1h, SOLUSDT 1d, más 1w y 1M). La app abierta en `localhost:8501` cargando igual
que antes, sin errores. Revisión del `git diff --cached` contra las cuatro claves presentes en el
PC: ninguna aparecía.
