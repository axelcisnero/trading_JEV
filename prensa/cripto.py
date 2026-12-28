"""Noticias de cripto, por RSS.

Hace falta una fuente aparte porque **Alpaca no tiene noticias de cripto** (issue #72), que
es justo el mercado donde Axel opera hoy.

Esta fuente NO pone símbolos a propósito. El titular dice «Dogecoin» y quien traduce eso a
`DOGEUSDT` es `explorador`, con su tabla `ALIAS` y el asistente, que es el camino que ya
existe y ya está probado. Poner símbolos aquí sería un segundo sitio decidiendo de qué activo
habla cada noticia, y dos sitios que deciden lo mismo acaban contradiciéndose.
"""
from __future__ import annotations

import html
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import config
from prensa.base import FuenteNoticias, Noticia, Tanda

#: Un lector de RSS no es un navegador, pero varios sitios devuelven 403 sin esto.
_AGENTE = "Mozilla/5.0 (compatible; JevTrader/1.0; lector de noticias)"

_ETIQUETAS = re.compile(r"<[^>]+>")
_ESPACIOS = re.compile(r"\s+")

#: Cuánto texto se guarda de cada noticia. El resumen de un RSS suele ser el primer párrafo;
#: más que esto es la nota entera, y eso infla la llamada al asistente sin añadir nada.
TOPE_RESUMEN = 400


def _limpiar(t: str | None) -> str:
    if not t:
        return ""
    return _ESPACIOS.sub(" ", html.unescape(_ETIQUETAS.sub(" ", t))).strip()


def _fecha(t: str | None):
    if not t:
        return None
    try:
        return parsedate_to_datetime(t)
    except (TypeError, ValueError):
        return None


class CriptoRSS(FuenteNoticias):
    """Un RSS de noticias de cripto. Se instancia con el sitio concreto."""

    def __init__(self, nombre: str, url: str):
        self.nombre = nombre
        self.url = url

    def traer(self, *, limite: int = 30) -> Tanda:
        try:
            req = urllib.request.Request(self.url, headers={"User-Agent": _AGENTE})
            with urllib.request.urlopen(req, timeout=25) as r:
                crudo = r.read()
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            # Se cuenta, no se traga: una lista vacía por un fallo de red no puede
            # presentarse como «hoy no hay noticias».
            return Tanda(fuente=self.nombre, error=config.redact(str(e)))

        try:
            raiz = ET.fromstring(crudo)
        except ET.ParseError as e:
            return Tanda(fuente=self.nombre, error=f"la respuesta no era un RSS válido ({e})")

        noticias = []
        for it in raiz.findall(".//item")[:limite]:
            titular = _limpiar(it.findtext("title"))
            if not titular:
                continue
            noticias.append(Noticia(
                titular=titular,
                resumen=_limpiar(it.findtext("description"))[:TOPE_RESUMEN],
                url=(it.findtext("link") or "").strip(),
                cuando=_fecha(it.findtext("pubDate")),
                # simbolos se queda vacío a propósito: ver el docstring del módulo.
            ))
        return Tanda(fuente=self.nombre, noticias=noticias)


#: Las probadas el 28-12-2026. Cointelegraph iba al día (última de hacía una hora);
#: CoinJournal funcionaba pero con cinco días de retraso, así que queda de respaldo.
#: CoinDesk se dejó fuera: devolvía HTTP 429 a la primera.
COINTELEGRAPH = "https://cointelegraph.com/rss"
COINJOURNAL = "https://coinjournal.net/feed/"


def fuentes() -> list[CriptoRSS]:
    return [CriptoRSS("Cointelegraph", COINTELEGRAPH)]
