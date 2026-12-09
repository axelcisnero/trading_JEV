<!-- Flujo completo: .claude/skills/flujo-de-trabajo/SKILL.md -->

Closes #

## Qué cambia

<!-- En dos o tres frases y en español claro: qué hace ahora la app que antes no hacía. -->

## Cómo se probó

<!-- Comando y resultado real. Ejemplo: python -m pytest -> 106 pasaron.
     Si el cambio se ve en pantalla, di qué comprobaste a mano. -->

- [ ] `python -m pytest` en verde en el PC
- [ ] `python tools/revisar_secretos.py` sin hallazgos
- [ ] CI en verde
- [ ] Si se ve en pantalla, se comprobó en la app, no solo en los tests

## Criterios de aceptación del issue

<!-- Copia los del issue y marca los que se cumplen. Si alguno queda fuera, dilo aquí. -->

## Seguridad y dinero

- [ ] No entra ningún secreto, `.env`, base de datos, caché ni credencial
- [ ] Los errores visibles pasan por `config.redact()`
- [ ] El monto sigue saliendo solo de `decision.py`; ningún modelo decide cantidades
- [ ] Ninguna orden se envía sin confirmación explícita de Axel

## Riesgos y qué queda pendiente

<!-- Qué podría romperse, qué no se probó y qué queda para otra etapa. -->

## Agentes que participaron

<!-- Planificador / Arquitecto / Implementador / Tester / Revisor / DevOps, y qué hizo cada uno.
     La entrada detallada va en docs/specs/ai-log.md. -->

- [ ] Entrada agregada en `docs/specs/ai-log.md` y en `CHANGELOG.md`
- [ ] Revisión del agente Revisor en los comentarios

> El merge lo hace Axel.
