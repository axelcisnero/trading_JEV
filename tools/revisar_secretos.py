"""Revisa que ningún secreto ni dato local entre al repo.

    python tools/revisar_secretos.py

Mira los archivos que Git tiene registrados (y lo que esté preparado para commit) y busca:

1. archivos que nunca deben versionarse (.env, secrets.toml, *.db, *.pem, _plantillas/...)
2. patrones de clave (sk-..., ghp_..., bloques PRIVATE KEY, cadenas largas)
3. el valor real de los secretos declarados en SECRET_NAMES, si existen en esta máquina

Nunca imprime el valor de un secreto: solo el nombre de la variable y el archivo.
Termina con código 1 si encuentra algo, para que la CI se ponga en rojo.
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
    (re.compile(r"\b[A-Za-z0-9+/]{55,}={0,2}\b"), "cadena larga que parece una clave"),
]

#: No se leen como texto: se revisan solo por su ruta.
BINARIOS = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".drawio", ".xlsx", ".zip"}

#: Una línea con esta marca no se revisa por patrón. Es para las claves inventadas de los tests
#: y los ejemplos de la documentación. **No silencia el valor real de un secreto**: esa
#: comprobación se hace siempre, con marca o sin ella.
MARCA_PERMITIDA = "secreto-de-prueba"


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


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
    registrados = git("ls-files").splitlines()
    preparados = git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
    return sorted(set(r.strip() for r in registrados + preparados if r.strip()))


def main() -> int:
    hallazgos: list[str] = []
    rutas = archivos()
    secretos = valores_presentes(nombres_de_secretos())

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
            if MARCA_PERMITIDA not in linea:
                for patron, motivo in PATRONES:
                    if patron.search(linea):
                        hallazgos.append(f"{ruta}:{numero}: {motivo}")
            # El valor real de un secreto no se puede silenciar con la marca.
            for nombre, valor in secretos.items():
                if valor in linea:
                    hallazgos.append(f"{ruta}:{numero}: contiene el valor real de {nombre}")

    print(f"Archivos revisados: {len(rutas)}")
    print(f"Secretos presentes en esta máquina: {len(secretos)} de {len(nombres_de_secretos())}"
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
