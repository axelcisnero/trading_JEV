"""Hace la copia autocontenida del paso a paso, con las imágenes dentro.

    python docs/paso-a-paso/generar.py

El archivo que sale se abre en cualquier navegador sin la carpeta `img/` al lado, así que
sirve para enviarlo por correo o llevarlo en una memoria. No se versiona: es un derivado de
`index.html`, y sus imágenes en base64 hacen saltar al revisor de secretos.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import manual  # noqa: E402

RAIZ = pathlib.Path(__file__).parent
SALIDA = RAIZ / "paso-a-paso-completo.html"

if __name__ == "__main__":
    html = manual._incrustar((RAIZ / "index.html").read_text(encoding="utf-8"), RAIZ)
    SALIDA.write_text(html, encoding="utf-8")
    print(f"{SALIDA}  ({SALIDA.stat().st_size / 1024:.0f} KB, "
          f"{html.count('data:image')} imágenes dentro)")
