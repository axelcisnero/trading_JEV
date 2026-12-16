---
name: registrar-en-ai-log
description: Deja la entrada del AI Development Log y del CHANGELOG al cerrar una tarea. Úsalo al terminar un PR o una etapa, que es cuando el Proyecto Final exige dejar registro de qué hizo cada agente y qué decidió Axel.
---

# Registrar el trabajo

El **AI Development Log** es un entregable obligatorio del Proyecto Final: tiene que mostrar qué
hizo cada agente, qué se aceptó, qué se corrigió y qué decidió Axel. Se escribe al terminar cada
tarea, no el 15 de diciembre de memoria.

## Dónde

- `docs/specs/ai-log.md` ( una entrada por tarea, la más reciente arriba.
- `CHANGELOG.md` ) una línea por cambio que se note, bajo `## [No publicado]`.

## Entrada del ai-log

```markdown
### 2026-12-02 · E2 · Login de Google y Docker (#2)

| | |
|---|---|
| **Agentes** | Arquitecto, Implementador, Tester, DevOps |
| **Modelo** | Claude Opus 5 (Claude Code) |
| **Rama / PR** | `feat/2-vps-y-login` · PR #11 |

**Qué se pidió.** Resumen en una o dos frases del prompt de Axel.

**Qué hizo cada agente.** Arquitecto: … Implementador: … Tester: … DevOps: …

**Qué se aceptó tal cual.** …

**Qué se corrigió.** Lo que el agente hizo mal o de más y hubo que cambiar. *Esta parte es la que
más vale: si siempre dice "nada", no se está siendo honesto.*

**Qué decidió Axel.** La decisión humana: aprobar, pedir cambios, recortar alcance, elegir entre dos
caminos.

**Cómo se probó.** Comando y resultado real (`python -m pytest` → 85 pasaron), y lo que se
comprobó a mano.
```

## Reglas

- En español, concreto y corto. Sin secretos, sin rutas con credenciales, sin capturas con claves.
- El prompt se **resume**; no se pega entero.
- Si un agente se equivocó, se escribe. El log sirve para mostrar el proceso real, no para quedar
  bien.
- Si Axel decidió algo que contradice lo que propuso un agente, esa es la entrada más importante:
  déjala clara.
- La fecha en formato `AAAA-MM-DD`, y siempre con el número del issue.
