"""El manual de uso, servido dentro de la propia aplicación.

La página vive en `docs/tutorial/index.html` y se puede abrir sola con doble clic. Aquí se
prepara para enseñarla dentro de una pestaña, que es otra cosa: Streamlit la mete en un
`iframe` sin dirección propia, así que una ruta como `img/01-analizar.jpg` no apunta a ningún
sitio y el manual saldría con seis huecos en lugar de las capturas. Por eso las imágenes se
incrustan en el propio HTML.

Se queda en un módulo aparte, y no dentro de `app.py`, porque así se puede probar sin levantar
la pantalla entera.
"""
from __future__ import annotations

import base64
import mimetypes
import re
from pathlib import Path

#: La carpeta del manual. Las rutas de dentro del HTML son relativas a ella.
RAIZ = Path(__file__).parent / "docs" / "tutorial"
PAGINA = RAIZ / "index.html"

#: `src` que NO hay que tocar: ya son autosuficientes.
_YA_ESTA = ("data:", "http://", "https://", "//")


def _incrustar(html: str, raiz: Path) -> str:
    """Devuelve el HTML con cada imagen local metida dentro como data URI."""

    def cambiar(m: re.Match[str]) -> str:
        destino = m.group(1)
        if destino.lower().startswith(_YA_ESTA):
            return m.group(0)

        # `resolve()` en los dos lados para que un `../../algo.jpg` no pueda sacar un archivo
        # de fuera de la carpeta del manual.
        ruta = (raiz / destino).resolve()
        if not ruta.is_file() or raiz.resolve() not in ruta.parents:
            return m.group(0)

        tipo = mimetypes.guess_type(ruta.name)[0] or "application/octet-stream"
        datos = base64.b64encode(ruta.read_bytes()).decode("ascii")
        return f'src="data:{tipo};base64,{datos}"'

    return re.sub(r'src="([^"]*)"', cambiar, html)


def html() -> str | None:
    """El manual listo para enseñar, o `None` si el archivo no está.

    Devuelve `None` en vez de reventar porque un manual que falta no puede tumbar la pantalla
    donde Axel mira sus operaciones.
    """
    if not PAGINA.is_file():
        return None
    return _incrustar(PAGINA.read_text(encoding="utf-8"), RAIZ)


def cuantas_imagenes() -> int:
    """Cuántas capturas acompañan al manual. Sirve para avisar si se quedó sin ellas."""
    carpeta = RAIZ / "img"
    if not carpeta.is_dir():
        return 0
    return len([f for f in carpeta.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png")])
