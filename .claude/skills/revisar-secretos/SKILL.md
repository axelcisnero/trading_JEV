---
name: revisar-secretos
description: Comprueba que ningún secreto, credencial ni dato local entre al repo, antes de hacer commit, push o abrir un PR. Úsalo siempre antes de subir algo, cuando se agregue una clave nueva, o si se sospecha que algo sensible quedó registrado.
---

# Revisar que no se filtre nada

Las claves de Jev, OpenRouter, Alpaca y Binance viven en variables de entorno de usuario (en el PC
de Axel) o en `/opt/jev-trader/.env` (en el VPS). **Nunca** en el repo, la imagen de Docker, los
logs, la caché, la bitácora ni una captura.

## Antes de subir

```powershell
python tools/revisar_secretos.py
```

Revisa los archivos que Git tiene registrados y lo que esté preparado para commit, y busca:

- archivos que nunca deben estar en el repo: `.env`, `secrets.toml`, `*.db`, `*.pem`, `*.key`,
  `_plantillas/`, `jev_cache/`
- patrones de clave: `sk-…`, `gh[pousr]_…`, bloques `BEGIN … PRIVATE KEY`, cadenas largas
- en el PC de Axel, además, el **valor real** de cada secreto declarado en `SECRET_NAMES`

Si encuentra algo, **imprime solo el nombre de la variable y el archivo, nunca el valor**, y
termina con código 1. La misma comprobación corre en la CI (`.github/workflows/ci.yml`), así que un
PR con un secreto se pone en rojo solo.

### Claves inventadas en tests y ejemplos

Un test que comprueba que el detector funciona necesita claves falsas, y el detector las encuentra
(pasó en el primer PR: la CI se puso roja por el propio archivo de pruebas). Para eso está la marca
`secreto-de-prueba` al final de la línea:

```python
"OPENROUTER_API_KEY=sk-or-v1-0123456789abcdef"  # secreto-de-prueba
```

Se usa **solo** para claves inventadas en `tests/` y para ejemplos de la documentación, nunca para
callar un aviso incómodo. La marca silencia los patrones, pero **no** silencia el valor real de un
secreto: esa comprobación se hace siempre, con marca o sin ella. Si ves esta marca en un PR fuera
de un test o un ejemplo, es un hallazgo que bloquea.

## Si algo se filtró

1. No hagas push.
2. Si ya está en un commit local: sácalo del índice, bórralo del archivo y rehaz el commit.
3. Si ya se subió: avísale a Axel **de inmediato**. Hay que **revocar la clave en el proveedor**
   (Binance → API Management, OpenRouter → Keys, Alpaca, TypeSafe) y crear una nueva. Reescribir la
   historia no basta: la clave ya salió.
4. Deja la entrada correspondiente en `docs/specs/ai-log.md`.

## Al agregar una clave nueva

1. Se guarda como variable de entorno de usuario, nunca en un archivo del repo:
   ```powershell
   $k = Read-Host "Nombre de la clave"; [Environment]::SetEnvironmentVariable("NOMBRE", $k, "User"); Remove-Variable k
   ```
2. Se añade su nombre a `SECRET_NAMES` en `config.py`, para que `redact()` la tape en cualquier
   error que se muestre. Hay un test que falla si se olvida.
3. Se lee **solo** con `config.get_secret("NOMBRE")`.
4. Se documenta en la tabla de variables de entorno del PRD y en `.env.example` (sin valor).

## Lo que nunca se hace

- `echo $env:JEV_API_KEY` ni nada que imprima un secreto. Para saber si existe:
  `python check_jev.py`.
- Pegar una clave en un issue, un PR, un commit o un mensaje de chat.
- Copiar las credenciales SSH de `C:\dev\_plantillas`: se usan para conectarse y nada más.
