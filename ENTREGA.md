# Entrega: Proyecto Final

**Jev Trader** · Axel Cisnero · Tópicos Especiales II · U.T.P. · F.I.S.C. · 1GS-241 II 2026
Prof. Regis Rivera · 16 de diciembre de 2026

Aplicación que lee noticias de trading, consulta a un modelo orientado a decisiones (Jev) y
dice si vale la pena operar, cuánto y dónde poner el stop. En vivo:
**https://axelicisnero.com/trade/** (privada, login con Google).

---

## Dónde está cada elemento que pide la guía

| # | Elemento | Dónde | Cuánto (al 16-12, 3:30 p. m.) |
|---|---|---|---|
| 1 | Repositorio Git con uso de branch | [Ramas](https://github.com/axelcisnero/trading_JEV/branches) | 32 ramas |
| 2 | Issues | [Issues](https://github.com/axelcisnero/trading_JEV/issues?q=is%3Aissue) | 27 |
| 3 | Commits identificables (humano, agente) | [Commits](https://github.com/axelcisnero/trading_JEV/commits/main) | 133; los de agente empiezan por `[agente:rol]` |
| 4 | PRs (humano y agente) | [Pull requests](https://github.com/axelcisnero/trading_JEV/pulls?q=is%3Apr) | 30 |
| 5 | Pruebas automatizadas | [CI en GitHub Actions](https://github.com/axelcisnero/trading_JEV/actions) · [workflow](https://github.com/axelcisnero/trading_JEV/blob/main/.github/workflows/ci.yml) | corre en cada push y en cada PR |
| 6 | Historial de cambios | [CHANGELOG.md](https://github.com/axelcisnero/trading_JEV/blob/main/CHANGELOG.md) | |
| 7 | Pruebas unitarias | [tests/](https://github.com/axelcisnero/trading_JEV/tree/main/tests) | 785 |
| 8 | Modelo de datos | [data-model.md](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/data-model.md) | |
| 9 | Diagrama de arquitectura (final) | [architecture-final.png](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/architecture-final.png) · [original](https://github.com/axelcisnero/trading_JEV/blob/main/docs/fase2/arquitectura-jev-trader.png) | |
| 10 | README | [README.md](https://github.com/axelcisnero/trading_JEV/blob/main/README.md) | |
| 11 | AI Development Log | [ai-log.md](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/ai-log.md) | una entrada por tarea, con qué decidió Axel |
| 12 | Specs | [outcome](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/outcome.md) · [architecture](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/architecture.md) · [business-rules](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/business-rules.md) · [api](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/api.md) · [acceptance-criteria](https://github.com/axelcisnero/trading_JEV/blob/main/docs/specs/acceptance-criteria.md) | |

---

## Lo agéntico

Cinco agentes con un rol cada uno, definidos en
[`.claude/agents/`](https://github.com/axelcisnero/trading_JEV/tree/main/.claude/agents):

| Agente | Qué hace | Qué no hace |
|---|---|---|
| Planificador | Convierte una etapa del PRD en issues con criterios de aceptación | No escribe código |
| Arquitecto | Mantiene los specs y decide dónde vive cada pieza | No implementa |
| Implementador | Programa el issue en su propia rama | No aprueba su trabajo ni hace merge |
| Tester | Escribe y corre las pruebas, incluidas las de inyección | No aprueba lo que probó |
| Revisor | Revisa el PR contra su issue y los specs | No escribe el código que revisa |

**Axel aprueba y hace el merge. Ningún agente hace merge.** El ciclo está escrito en
[`.claude/skills/flujo-de-trabajo`](https://github.com/axelcisnero/trading_JEV/tree/main/.claude/skills).

**MCP:** `mcp_trading.py`, servidor de solo lectura con datos de mercado. No tiene ninguna
herramienta para enviar órdenes, por diseño.

---

## El reparto de responsabilidades

Es la decisión de arquitectura que sostiene el proyecto:

| Pieza | Decide | Calcula el monto |
|---|---|---|
| Modelo de lenguaje (OpenRouter) | no | no |
| Jev (TypeSafe) | responde preguntas tipadas | no |
| Código (`decision.py`) | aplica reglas y umbrales | **sí** |

El monto es `capital × riesgo% / (entrada − stop)`, limitado por el capital y por los filtros
del par. **Ningún modelo toca el dinero.**

---

## Dos cosas que conviene saber al revisar

**No opera con dinero real.** Está probado contra el testnet de Binance, con confirmación
explícita por cada orden. El interruptor de dinero real está apagado y hay una prueba que lo
fija.

**El tablero no enseña números que no sabe.** Sin nada resuelto, el win rate dice «—», no
«0 %»: lo primero significa «todavía no se sabe» y lo segundo diría «falla siempre». Y el
acierto se compara siempre contra lo que saldría decidiendo al azar en ese mismo activo,
medido sobre 300 momentos. A 16-12-2026 hay 7 decisiones resueltas con 7 aciertos, y la vara
del azar está en 83,6 %: con siete observaciones tomadas el mismo minuto sobre activos
correlacionados, eso **no** es evidencia de que el sistema funcione, y la pantalla está hecha
para no dejar fingir que sí.

Qué falta, y por qué no está hecho:
[issue #55](https://github.com/axelcisnero/trading_JEV/issues/55).
