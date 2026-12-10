"""Comprueba en tu PC que la key funciona: lista los modelos disponibles.

    python check_jev.py

No imprime la key en ningún caso.
"""
import sys

import config
import jev


def simbolo(bonito: str, llano: str) -> str:
    """El símbolo de siempre, o uno sin adornos si la consola no puede con él.

    PowerShell abre a veces con una codificación antigua (cp1252) donde un emoji revienta con
    UnicodeEncodeError. Pasaba justo aquí, que es el comando que las instrucciones del proyecto
    recomiendan para comprobar la clave: fallaba *después* de encontrarla, así que parecía que
    la clave no estaba.
    """
    try:
        bonito.encode(sys.stdout.encoding or "ascii")
        return bonito
    except (UnicodeEncodeError, LookupError):
        return llano


if __name__ == "__main__":
    if not config.jev_key_available():
        raise SystemExit(f"{simbolo('❌', 'ERROR:')} No se encontró JEV_API_KEY "
                         "(ni en el entorno ni en el registro del usuario).")
    print(f"{simbolo('✅', 'OK:')} JEV_API_KEY encontrada.")
    try:
        modelos = jev.list_models()
    except Exception as e:
        raise SystemExit(config.redact(str(e)))
    print("Modelos disponibles:")
    for m in modelos:
        print(f"  - {m.get('name')}  ({m.get('release_date', '')[:10]})  {m.get('description', '')}")
    print(f"Modelo configurado: {config.JEV_MODEL}")
