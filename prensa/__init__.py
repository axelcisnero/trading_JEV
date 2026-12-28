"""De dónde salen las noticias.

Qué fuentes existen se decide aquí, no en la pantalla: `app.py` pide «las de hoy» y no tiene
por qué saber que hoy son Cointelegraph y Alpaca y mañana puede ser otra.
"""
from prensa.base import FuenteNoticias, Noticia, Tanda, juntar

__all__ = ["FuenteNoticias", "Noticia", "Tanda", "juntar", "fuentes", "de_hoy"]


def fuentes() -> list[FuenteNoticias]:
    """Todas las fuentes, cripto y acciones.

    Son dos porque Alpaca no tiene noticias de cripto (issue #72), que es justo el mercado
    donde se opera hoy.
    """
    import prensa.alpaca as _alpaca
    import prensa.cripto as _cripto
    return [*_cripto.fuentes(), _alpaca.AlpacaNoticias()]


def de_hoy(limite: int = 25) -> list[Tanda]:
    """Pregunta a todas. Si una falla, las demás siguen y el fallo viaja en su `Tanda`.

    Perder una fuente en silencio dejaría un análisis hecho a medias presentado como entero.
    """
    return [f.traer(limite=limite) for f in fuentes()]
