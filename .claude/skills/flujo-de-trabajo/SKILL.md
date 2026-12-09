---
name: flujo-de-trabajo
description: El ciclo issue → rama → PR → CI → revisión → merge de Jev Trader, con la convención de nombres de rama y de commits. Úsalo al empezar cualquier tarea que cambie el repo, al abrir un PR, o cuando haya dudas sobre cómo nombrar una rama o un commit.
---

# Flujo de trabajo de Jev Trader

El Proyecto Final se evalúa también por **cómo** se construyó. Por eso nada entra a `main` sin pasar
por este ciclo. Axel es el director: él aprueba y él hace el merge.

## El ciclo

1. **Issue.** Toda tarea empieza en un issue de GitHub con criterios de aceptación verificables. Si
   no existe, lo crea el agente Planificador. Anota el número: lo vas a usar en todo lo demás.
2. **Rama.** Desde `main` actualizado:
   ```bash
   git checkout main && git pull
   git checkout -b feat/<issue>-<nombre-corto>
   ```
   `feat/` para funcionalidad, `fix/` para arreglos, `docs/` para documentación.
   **Nunca se trabaja directo en `main`.**
3. **Commits pequeños,** uno por paso entendible (ver abajo).
4. **PR** que referencia el issue con `Closes #N`. La CI tiene que pasar.
5. **Revisión** del agente Revisor como comentario en el PR.
6. **Axel aprueba y hace el merge.** Ningún agente hace merge.
7. **Registro:** entrada en `docs/specs/ai-log.md` y en `CHANGELOG.md` (skill
   `registrar-en-ai-log`).

## Commits

Un commit de agente lleva el prefijo del rol y el número del issue:

```
[agente:implementador] feat: adaptador de Alpaca (#12)
[agente:tester] test: casos de riesgo con capital bajo (#12)
[agente:devops] ci: pytest en cada push y PR (#1)
[agente:arquitecto] docs: spec del modelo de datos (#7)
```

Un commit de Axel va **sin prefijo de agente**:

```
docs: ajusta el outcome (#3)
```

Los commits hechos por Claude terminan con la línea `Co-Authored-By` correspondiente. Los de Axel,
no. Así se distingue quién hizo qué, que es parte de lo que se evalúa.

Tipos: `feat`, `fix`, `test`, `docs`, `ci`, `refactor`, `chore`.

## Abrir el PR

```bash
git push -u origin feat/<issue>-<nombre>
gh pr create --fill --body-file -
```

El cuerpo sigue la plantilla de `.github/pull_request_template.md`: qué cambia, cómo se probó,
riesgos y la casilla de secretos.

## Antes de pedir revisión

- [ ] `python -m pytest` en verde en el PC.
- [ ] `python tools/revisar_secretos.py` sin hallazgos (skill `revisar-secretos`).
- [ ] La CI del PR en verde.
- [ ] El PR dice `Closes #N`.
- [ ] Si el cambio se ve en pantalla, se comprobó de verdad, no "debería funcionar".

## Lo que nunca se hace

- Merge sin aprobación de Axel.
- Push directo a `main`.
- Subir secretos, `.env`, la bitácora, `jev_cache/` o cualquier credencial.
- Colocar una orden real para "probar": eso lo confirma Axel en la interfaz.
