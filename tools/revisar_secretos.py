"""Revisa que ningún secreto ni dato local entre al repo.

    python tools/revisar_secretos.py

Mira los archivos que Git conoce (registrados, preparados y sin registrar pero no ignorados) y
busca:

1. archivos que nunca deben versionarse (.env, secrets.toml, *.db, *.pem, _plantillas/...)
2. patrones de clave (sk-..., ghp_..., PRIVATE KEY, JWT, cadenas que parecen una clave)
3. el valor real de los secretos declarados en SECRET_NAMES, si existen en esta máquina

Nunca imprime el valor de un secreto: solo el nombre de la variable y el archivo.
Termina con código 1 si encuentra algo **o si no pudo revisar**: un control de seguridad que
pasa en verde sin haber mirado nada es peor que no tenerlo.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent

#: Nombres de los secretos del proyecto. Se leen de config.py si se puede importar.
NOMBRES_POR_DEFECTO = ("JEV_API_KEY", "OPENROUTER_API_KEY", "ALPACA_API_KEY", "ALPACA_API_SECRET",
                       "BINANCE_TESTNET_API_KEY", "BINANCE_TESTNET_API_SECRET",
                       "BINANCE_API_KEY", "BINANCE_API_SECRET")

#: Archivos que no pueden estar versionados, pase lo que pase.
RUTAS_PROHIBIDAS = [
    (re.compile(r"(^|/)\.env$"), "archivo de variables de entorno"),
    (re.compile(r"(^|/)\.env\.(?!example$)"), "archivo de variables de entorno"),
    (re.compile(r"(^|/)secrets\.toml$"), "configuración con secretos de Streamlit"),
    (re.compile(r"\.(db|sqlite3?)$"), "base de datos local (bitácora)"),
    (re.compile(r"\.(pem|key|ppk|p12|pfx)$"), "credencial o clave privada"),
    (re.compile(r"(^|/)id_(rsa|ed25519)"), "clave SSH"),
    (re.compile(r"(^|/)_plantillas/"), "credenciales del VPS"),
    (re.compile(r"(^|/)jev_cache/"), "caché de Jev"),
]

#: Lo que delata una clave dentro de un archivo de texto.
PATRONES = [
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"), "clave tipo OpenAI/OpenRouter (sk-...)"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "token de GitHub"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "clave privada"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "clave de AWS"),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"),
     "token tipo JWT"),
]

#: Candidatas a "cadena larga que parece una clave". Sin "/" ni "." para no partir URLs ni rutas.
CANDIDATA_LARGA = re.compile(r"\b[A-Za-z0-9+_\-]{45,}={0,2}\b")

#: Longitudes típicas de un hash (md5, sha1, sha224, sha256, sha512). No son secretos: aparecen en
#: la documentación de la caché de Jev y en los `--hash=sha256:` de requirements.
LARGOS_DE_HASH = {32, 40, 56, 64, 128}

#: No se leen como texto: se revisan solo por su ruta.
BINARIOS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".drawio", ".xlsx", ".zip"}

#: Una línea con esta marca no se revisa por patrón. Es para las claves inventadas de los tests y
#: los ejemplos de la documentación. Dos límites a propósito:
#:   - solo vale dentro de CARPETAS_CON_MARCA; en cualquier otro sitio es un hallazgo
#:   - nunca silencia el valor real de un secreto, que se comprueba siempre
MARCA_PERMITIDA = "secreto-de-prueba"
CARPETAS_CON_MARCA = ("tests/", "docs/", ".claude/")


class ErrorDeGit(RuntimeError):
    """Git no respondió. No se puede afirmar que el repo esté limpio."""


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise ErrorDeGit(f"`git {' '.join(args)}` falló: {(r.stderr or '').strip()[:200]}")
    return r.stdout


def nombres_de_secretos() -> tuple[str, ...]:
    sys.path.insert(0, str(RAIZ))
    try:
        import config
        return tuple(config.SECRET_NAMES)
    except Exception:
        return NOMBRES_POR_DEFECTO


def valores_presentes(nombres: tuple[str, ...]) -> dict[str, str]:
    """Secretos que existen en esta máquina. El valor no se imprime nunca."""
    sys.path.insert(0, str(RAIZ))
    try:
        import config
        leer = lambda n: config.get_secret(n, required=False)
    except Exception:
        leer = os.environ.get
    fuera = {}
    for n in nombres:
        try:
            v = leer(n)
        except Exception:
            v = None
        if v and len(v) >= 8:
            fuera[n] = v
    return fuera


def archivos() -> list[str]:
    """Todo lo que podría acabar en el repo: registrado, preparado y sin registrar.

    Los que están sin registrar importan: la revisión se corre **antes** de hacer commit, que es
    justo cuando un archivo nuevo todavía no lo conoce Git. Los ignorados por .gitignore quedan
    fuera, porque nunca se van a subir.
    """
    rutas: set[str] = set()
    for salida in (git("ls-files"),
                   git("ls-files", "--others", "--exclude-standard"),
                   git("diff", "--cached", "--name-only", "--diff-filter=ACMR")):
        rutas.update(r.strip() for r in salida.splitlines() if r.strip())
    return sorted(rutas)


def parece_clave_larga(texto: str) -> bool:
    """Cadena larga que parece una clave, descartando hashes y texto corrido."""
    for c in CANDIDATA_LARGA.findall(texto):
        c = c.rstrip("=")
        if all(x in "0123456789abcdefABCDEF" for x in c) and len(c) in LARGOS_DE_HASH:
            continue  # es un hash, no un secreto
        if (any(x.islower() for x in c) and any(x.isupper() for x in c)
                and any(x.isdigit() for x in c)):
            return True
    return False


def revisar_linea(ruta: str, numero: int, linea: str, secretos: dict[str, str]) -> list[str]:
    hallazgos = []
    marcada = MARCA_PERMITIDA in linea

    sospechas = [motivo for patron, motivo in PATRONES if patron.search(linea)]
    if parece_clave_larga(linea):
        sospechas.append("cadena larga que parece una clave")

    # Nombrar la marca (en el CHANGELOG, en la skill, aquí mismo) no silencia nada y no es un
    # hallazgo. Solo importa cuando de verdad está tapando algo que parece una clave.
    if sospechas:
        if marcada and ruta.startswith(CARPETAS_CON_MARCA):
            sospechas = []  # clave inventada de un test o de un ejemplo: a propósito
        elif marcada:
            hallazgos.append(f"{ruta}:{numero}: marca «{MARCA_PERMITIDA}» fuera de "
                             f"{' o '.join(CARPETAS_CON_MARCA)}; ahí no silencia nada")
    hallazgos += [f"{ruta}:{numero}: {s}" for s in sospechas]

    # El valor real de un secreto no se puede silenciar con la marca.
    for nombre, valor in secretos.items():
        if valor in linea:
            hallazgos.append(f"{ruta}:{numero}: contiene el valor real de {nombre}")

    return hallazgos


def main() -> int:
    nombres = nombres_de_secretos()
    secretos = valores_presentes(nombres)

    try:
        rutas = archivos()
    except ErrorDeGit as e:
        print(f"No se pudo revisar: {e}")
        print("Se termina en rojo a propósito: sin poder listar los archivos, nadie puede decir "
              "que no haya un secreto.")
        return 1

    if not rutas:
        print("No se pudo revisar: Git no devolvió ningún archivo.")
        return 1

    hallazgos: list[str] = []
    for ruta in rutas:
        for patron, motivo in RUTAS_PROHIBIDAS:
            if patron.search(ruta):
                hallazgos.append(f"{ruta}: no debe versionarse ({motivo})")

        if Path(ruta).suffix.lower() in BINARIOS:
            continue
        archivo = RAIZ / ruta
        if not archivo.is_file():
            continue
        try:
            texto = archivo.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        for numero, linea in enumerate(texto.splitlines(), 1):
            hallazgos += revisar_linea(ruta, numero, linea, secretos)

    print(f"Archivos revisados: {len(rutas)}")
    print(f"Secretos presentes en esta máquina: {len(secretos)} de {len(nombres)}"
          + ("" if secretos else " (ninguno; en la CI es lo normal)"))

    if hallazgos:
        print(f"\n{len(hallazgos)} hallazgo(s):")
        for h in hallazgos:
            print("  -", h)
        print("\nNo subas esto. Si una clave ya se subió, revócala en el proveedor y crea otra.")
        return 1

    print("Sin hallazgos: no hay secretos ni datos locales en lo que se va a subir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
