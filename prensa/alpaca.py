"""Noticias de acciones de EE. UU., por la API de Alpaca.

Esta sí trae el símbolo **puesto por el proveedor**, y por eso se puede usar: el dato viene
de quien publica la noticia, no de una traducción nuestra.

## Por qué aquí se rechaza cualquier símbolo de cripto

Comprobado contra la API real el 28-12-2026 (issue #72). Alpaca no tiene noticias de cripto:
`BTCUSD`, `BTC/USD`, `BTCUSDT` y `CRYPTO` devuelven cero, y de 50 noticias sin filtro las 50
eran de acciones.

Lo peligroso es lo que sí devuelve:

| Pides | Te dan |
|---|---|
| `BTC` | London BTC Company Limited, una minera de oro y plata |
| `ETH` | Eurotech, una industrial |
| `SOL` | SOL S.p.A., una gasística italiana |

Tickers de bolsa que coinciden de nombre con las criptos. Traducir `BTCUSDT` a `BTC` para
pedir noticias habría metido una minera de oro en la decisión de comprar Bitcoin, por
`noticia_negativa` y `sentimiento_favorable`, y sin dar ningún error.

Por eso el rechazo es explícito y hay una prueba que lo fija. Fallar aquí es silencioso, y lo
silencioso es lo que no se arregla nunca.
"""
from __future__ import annotations

import config
from prensa.base import FuenteNoticias, Noticia, Tanda

BASE = "https://data.alpaca.markets"

#: Si el símbolo acaba así, es un par de cripto y esta fuente no sabe nada de él.
SUFIJOS_CRIPTO = ("USDT", "USDC", "BUSD", "USD")

#: Cuánto texto se guarda de cada noticia, igual que en el RSS de cripto.
TOPE_RESUMEN = 400


def es_cripto(simbolo: str) -> bool:
    """`BTCUSDT` sí, `AAPL` no. `BTC` a secas también, que es el caso que muerde.

    `BTC`, `ETH` y `SOL` son tickers reales de bolsa, así que no basta con mirar el sufijo:
    hay que nombrarlos. Si alguna vez se quieren noticias de London BTC Company, se pide por
    su nombre y no por aquí.
    """
    s = simbolo.upper().strip()
    return s.endswith(SUFIJOS_CRIPTO) or s in {"BTC", "ETH", "SOL", "XRP", "ADA", "DOGE"}


class AlpacaNoticias(FuenteNoticias):
    nombre = "Alpaca (acciones de EE. UU.)"

    def traer(self, *, limite: int = 30, simbolos: tuple[str, ...] = ()) -> Tanda:
        descartados = tuple(s for s in simbolos if es_cripto(s))
        pedibles = tuple(s for s in simbolos if not es_cripto(s))
        if simbolos and not pedibles:
            return Tanda(fuente=self.nombre, error=(
                "solo le pediste activos de cripto, y esta fuente es de acciones. "
                "Las noticias de cripto salen de otra fuente."))

        params = {"limit": min(max(limite, 1), 50)}
        if pedibles:
            params["symbols"] = ",".join(pedibles)

        try:
            from markets.alpaca import _get           # reutiliza claves y manejo de errores
            datos = _get(BASE, "/v1beta1/news", params)
        except Exception as e:                        # noqa: BLE001 - se reporta, no se traga
            return Tanda(fuente=self.nombre, error=config.redact(str(e)))

        noticias = []
        for a in datos.get("news", []):
            titular = (a.get("headline") or "").strip()
            if not titular:
                continue
            noticias.append(Noticia(
                titular=titular,
                resumen=(a.get("summary") or "").strip()[:TOPE_RESUMEN],
                url=(a.get("url") or "").strip(),
                cuando=_fecha(a.get("created_at")),
                # Estos SÍ vienen puestos por el proveedor, que es lo que los hace de fiar.
                simbolos=tuple(a.get("symbols") or ()),
            ))
        t = Tanda(fuente=self.nombre, noticias=noticias)
        if descartados:
            t.error = ""          # hubo respuesta; el descarte se cuenta aparte, no es fallo
        return t


def _fecha(iso: str | None):
    if not iso:
        return None
    from datetime import datetime
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
